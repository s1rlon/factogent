-- Blueprint capture / ghost-only stamp / pre-bot hand revival (#96).
-- capture_blueprint: read-only explored-box capture into a native
--   0eNr... blueprint string + compact BOM summary (store in player
--   ai-memory layouts/, never in the character backpack).
-- place_blueprint: import a blueprint string via a temporary script
--   inventory and stamp GHOSTS ONLY (defines.build_mode.normal — zero
--   free entities, zero force-build), charted-only FoW gate (#468),
--   cross-surface OK (#560).
-- build_ghosts: early-game pre-bot revival — spend real character-main
--   items within build_distance (authentic left-click equivalent);
--   construction robots take over once unlocked.
-- Never call update_connections() (#732). No blueprint books, no
-- deconstruction/upgrade planners, no forced/superforced modes, no
-- flip fields (2.1 build_blueprint exposes none — #806).

local util = require("util")
local agent = require("agent")
local place = require("place")
local ground_items = require("ground_items")

local blueprint = {}

-- Mirrors agent.lua chunk bookkeeping (local there, same constant here).
local CHUNK_SIZE = 32
-- Lua-side twin of mcp_constants.BLUEPRINT_STRING_MAX_BYTES.
local BLUEPRINT_STRING_MAX_BYTES = 15872
-- Capture box cap: (max_x - min_x) * (max_y - min_y) tiles.
local CAPTURE_AREA_MAX_TILES = 4096
-- Per-call revival cap for build_ghosts.
local MAX_BUILD_GHOSTS = 100
-- place_blueprint direction is cardinal-only (plan #96 lock).
local CARDINALS = {
  north = true,
  east = true,
  south = true,
  west = true,
}
-- Native blueprint strings: ^0[A-Za-z0-9+/=]+$ — automatically rejects
-- apostrophes, quotes, newlines, and non-base64 payloads.
local BLUEPRINT_STRING_PATTERN = "^0[%a%d+/=]+$"

local function is_finite_number(v)
  return type(v) == "number"
    and v == v
    and v ~= math.huge
    and v ~= -math.huge
end

-- Temporary single-slot script inventory holding the blueprint stack.
-- Guaranteed destroy() on every exit path: zero leaked script
-- inventories, character backpack never touched (plan #96).
local function with_temp_blueprint(fn)
  local inv = game.create_inventory(1)
  local ok, res = pcall(function()
    local stack = inv[1]
    stack.set_stack("blueprint")
    return fn(stack)
  end)
  if inv and inv.valid then
    inv.destroy()
  end
  if not ok then
    error(res, 0)
  end
  return res
end

-- Aggregate stack.cost_to_build (array[ItemWithQualityCount]) into
-- {[item_name] = count}; nil-safe under pcall by the caller.
local function aggregate_cost(cost_list)
  local cost = {}
  if type(cost_list) ~= "table" then
    return cost
  end
  for _, entry in pairs(cost_list) do
    if type(entry) == "table" and type(entry.name) == "string" then
      local count = tonumber(entry.count) or 0
      cost[entry.name] = (cost[entry.name] or 0) + count
    end
  end
  return cost
end

-- Footprint tile span for a captured entity row (cardinal rotations
-- swap the tw/th span; fine 16-way directions are not captured here).
local function row_tile_size(name, direction)
  local tw, th = util.prototype_tile_size(prototypes.entity[name])
  tw = tw or 1
  th = th or 1
  if direction == defines.direction.east
    or direction == defines.direction.west then
    tw, th = th, tw
  end
  return tw, th
end

-- ---------------------------------------------------------------------
-- capture_blueprint (read-only; find-only — never spawns)
-- ---------------------------------------------------------------------

function blueprint.capture(args)
  local x1 = args.x1
  local y1 = args.y1
  local x2 = args.x2
  local y2 = args.y2
  if not is_finite_number(x1) or not is_finite_number(y1)
    or not is_finite_number(x2) or not is_finite_number(y2) then
    return util.err_result("bad arguments")
  end
  local min_x = math.min(x1, x2)
  local max_x = math.max(x1, x2)
  local min_y = math.min(y1, y2)
  local max_y = math.max(y1, y2)
  if max_x <= min_x or max_y <= min_y then
    return util.err_result("bad arguments")
  end
  if (max_x - min_x) * (max_y - min_y) > CAPTURE_AREA_MAX_TILES then
    return util.err_result("bad arguments")
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end
  local force, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end

  local include_tiles = args.include_tiles == true
  local include_modules = args.include_modules ~= false
  local include_station_names = args.include_station_names == true

  local label = args.label
  if label ~= nil then
    if type(label) ~= "string" then
      return util.err_result("bad arguments")
    end
    label = (label:gsub("^%s+", "")):gsub("%s+$", "")
    if #label > 80 or label:find("'", 1, true) then
      return util.err_result("bad arguments")
    end
    if label == "" then
      label = nil
    end
  end

  -- FoW gate (#468): every chunk overlapping the box must be explored
  -- (engine charted OR orphan vision bookkeeping). Fail closed.
  local cx0 = math.floor(min_x / CHUNK_SIZE)
  local cx1 = math.floor(max_x / CHUNK_SIZE)
  local cy0 = math.floor(min_y / CHUNK_SIZE)
  local cy1 = math.floor(max_y / CHUNK_SIZE)
  for cx = cx0, cx1 do
    for cy = cy0, cy1 do
      if not agent.is_chunk_explored(force, surface, { x = cx, y = cy }) then
        return util.err_result("uncharted")
      end
    end
  end

  return with_temp_blueprint(function(stack)
    stack.create_blueprint({
      surface = surface,
      force = force,
      area = { { min_x, min_y }, { max_x, max_y } },
      always_include_tiles = include_tiles,
      include_entities = true,
      include_modules = include_modules,
      include_station_names = include_station_names,
    })
    if not stack.is_blueprint_setup() then
      return util.err_result("empty blueprint")
    end
    if label then
      stack.label = label
    end
    local bp_string = stack.export_stack()
    if type(bp_string) ~= "string" or #bp_string == 0
      or #bp_string > BLUEPRINT_STRING_MAX_BYTES then
      return util.err_result("blueprint too large")
    end

    local rows = stack.get_blueprint_entities() or {}
    local tiles = stack.get_blueprint_tiles() or {}
    local entities = {}
    local tile_counts = {}
    local recipes = {}
    local min_bx, max_bx, min_by, max_by = nil, nil, nil, nil
    local function extend(bx, by)
      if not min_bx or bx < min_bx then min_bx = bx end
      if not max_bx or bx > max_bx then max_bx = bx end
      if not min_by or by < min_by then min_by = by end
      if not max_by or by > max_by then max_by = by end
    end
    for _, row in ipairs(rows) do
      if type(row.name) == "string" then
        entities[row.name] = (entities[row.name] or 0) + 1
        local bx = math.floor(row.position.x)
        local by = math.floor(row.position.y)
        local tw, th = row_tile_size(row.name, row.direction)
        extend(bx, by)
        extend(bx + tw - 1, by + th - 1)
        if type(row.recipe) == "string" and row.recipe ~= "" then
          recipes[row.recipe] = true
        end
      end
    end
    for _, tile in ipairs(tiles) do
      if type(tile.name) == "string" then
        tile_counts[tile.name] = (tile_counts[tile.name] or 0) + 1
        extend(math.floor(tile.position.x), math.floor(tile.position.y))
      end
    end

    local cost_ok, cost_list = pcall(function()
      return stack.cost_to_build
    end)
    local cost_to_build = cost_ok and aggregate_cost(cost_list) or nil

    local recipe_names = nil
    local recipe_count = 0
    for _ in pairs(recipes) do
      recipe_count = recipe_count + 1
    end
    if recipe_count > 0 then
      recipe_names = {}
      for name in pairs(recipes) do
        recipe_names[#recipe_names + 1] = name
      end
      table.sort(recipe_names)
    end

    local payload = {
      surface = surface.name,
      width = (max_bx and (max_bx - min_bx + 1)) or 0,
      height = (max_by and (max_by - min_by + 1)) or 0,
      entity_count = stack.get_blueprint_entity_count(),
      tile_count = #tiles,
      entities = entities,
      blueprint_string = bp_string,
    }
    if label then
      payload.label = label
    end
    if next(tile_counts) ~= nil then
      payload.tiles = tile_counts
    end
    if recipe_names then
      payload.recipes = recipe_names
    end
    if cost_to_build and next(cost_to_build) ~= nil then
      payload.cost_to_build = cost_to_build
    end
    return util.ok_result(payload)
  end)
end

-- ---------------------------------------------------------------------
-- place_blueprint (write — ghosts only)
-- ---------------------------------------------------------------------

-- Rotate a relative blueprint offset by a cardinal stamp direction.
-- Screen coords (+x east, +y south): north identity, east 90° cw,
-- south 180°, west 270° cw.
local function rotate_offset(bx, by, direction)
  if direction == defines.direction.east then
    return -by, bx
  elseif direction == defines.direction.south then
    return -bx, -by
  elseif direction == defines.direction.west then
    return by, -bx
  end
  return bx, by
end

function blueprint.place(args)
  local bp_string = args.blueprint_string
  if type(bp_string) ~= "string" or #bp_string == 0
    or #bp_string > BLUEPRINT_STRING_MAX_BYTES
    or not bp_string:match(BLUEPRINT_STRING_PATTERN) then
    return util.err_result("bad arguments")
  end
  local x = args.x
  local y = args.y
  if not is_finite_number(x) or not is_finite_number(y) then
    return util.err_result("bad arguments")
  end

  local direction_name = args.direction or "north"
  if type(direction_name) ~= "string"
    or not CARDINALS[direction_name] then
    return util.err_result("bad arguments")
  end
  local direction = defines.direction[direction_name]

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end
  local force, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end

  return with_temp_blueprint(function(stack)
    local code = stack.import_stack(bp_string)
    if code == 1 or not stack.valid_for_read then
      return util.err_result("invalid blueprint string")
    end
    -- Sparse flag (#96): -1 = import succeeded with errors (e.g. a
    -- missing modded prototype). 0 = clean.
    local import_warning = code == -1
    if not stack.is_blueprint then
      return util.err_result("not a blueprint")
    end
    if not stack.is_blueprint_setup() then
      return util.err_result("empty blueprint")
    end

    -- Rotated world bbox (tile indices) for the FoW gate + blocker scan.
    local rows = stack.get_blueprint_entities() or {}
    local tiles = stack.get_blueprint_tiles() or {}
    local min_rx, max_rx, min_ry, max_ry = nil, nil, nil, nil
    local function extend_rel(rx, ry)
      if not min_rx or rx < min_rx then min_rx = rx end
      if not max_rx or rx > max_rx then max_rx = rx end
      if not min_ry or ry < min_ry then min_ry = ry end
      if not max_ry or ry > max_ry then max_ry = ry end
    end
    for _, row in ipairs(rows) do
      if type(row.name) == "string" and type(row.position) == "table" then
        local bx = math.floor(row.position.x)
        local by = math.floor(row.position.y)
        local tw, th = row_tile_size(row.name, row.direction)
        extend_rel(bx, by)
        extend_rel(bx + tw - 1, by + th - 1)
      end
    end
    for _, tile in ipairs(tiles) do
      if type(tile.position) == "table" then
        extend_rel(math.floor(tile.position.x), math.floor(tile.position.y))
      end
    end
    if not min_rx then
      -- Setup non-empty but no positional rows: degenerate; treat the
      -- anchor tile only (keeps the FoW gate meaningful).
      min_rx, max_rx, min_ry, max_ry = 0, 0, 0, 0
    end

    -- Headless FoW gate (#468): rotate the relative bbox around the
    -- anchor and require every covered chunk explored BEFORE stamping.
    local corners = {
      { min_rx, min_ry },
      { min_rx, max_ry },
      { max_rx, min_ry },
      { max_rx, max_ry },
    }
    local wmin_x, wmax_x, wmin_y, wmax_y = nil, nil, nil, nil
    for _, corner in ipairs(corners) do
      local ox, oy = rotate_offset(corner[1], corner[2], direction)
      local wx = x + ox
      local wy = y + oy
      if not wmin_x or wx < wmin_x then wmin_x = wx end
      if not wmax_x or wx > wmax_x then wmax_x = wx end
      if not wmin_y or wy < wmin_y then wmin_y = wy end
      if not wmax_y or wy > wmax_y then wmax_y = wy end
    end
    local cx0 = math.floor(wmin_x / CHUNK_SIZE)
    local cx1 = math.floor(wmax_x / CHUNK_SIZE)
    local cy0 = math.floor(wmin_y / CHUNK_SIZE)
    local cy1 = math.floor(wmax_y / CHUNK_SIZE)
    for cx = cx0, cx1 do
      for cy = cy0, cy1 do
        if not agent.is_chunk_explored(force, surface, { x = cx, y = cy }) then
          return util.err_result("uncharted")
        end
      end
    end

    -- Ghost-only stamp: build_mode.normal (no free entities, no
    -- force-build); skip_fog_of_war=false so headless zero-player
    -- saves do not silently drop ghosts on explored chunks (#468).
    local ghosts = stack.build_blueprint({
      surface = surface,
      force = force,
      position = { x = x, y = y },
      direction = direction,
      build_mode = defines.build_mode.normal,
      skip_fog_of_war = false,
    }) or {}

    if #ghosts > 0 then
      local entity_ghosts = 0
      local tile_ghosts = 0
      local ghost_counts = {}
      local gmin_x, gmax_x, gmin_y, gmax_y = nil, nil, nil, nil
      for _, g in ipairs(ghosts) do
        if g.type == "entity-ghost" then
          entity_ghosts = entity_ghosts + 1
        elseif g.type == "tile-ghost" then
          tile_ghosts = tile_ghosts + 1
        end
        local gname = g.ghost_name or g.name or "ghost"
        ghost_counts[gname] = (ghost_counts[gname] or 0) + 1
        local bx = math.floor(g.position.x)
        local by = math.floor(g.position.y)
        if g.type == "entity-ghost" then
          local tw, th = row_tile_size(gname, g.direction)
          if gmin_x == nil or bx < gmin_x then gmin_x = bx end
          if gmax_x == nil or bx + tw - 1 > gmax_x then
            gmax_x = bx + tw - 1
          end
          if gmin_y == nil or by < gmin_y then gmin_y = by end
          if gmax_y == nil or by + th - 1 > gmax_y then
            gmax_y = by + th - 1
          end
        else
          if gmin_x == nil or bx < gmin_x then gmin_x = bx end
          if gmax_x == nil or bx > gmax_x then gmax_x = bx end
          if gmin_y == nil or by < gmin_y then gmin_y = by end
          if gmax_y == nil or by > gmax_y then gmax_y = by end
        end
      end
      local cost_ok, cost_list = pcall(function()
        return stack.cost_to_build
      end)
      local cost_to_build = cost_ok and aggregate_cost(cost_list) or nil
      local payload = {
        position = { x = x, y = y },
        direction = direction_name,
        entity_ghosts = entity_ghosts,
        tile_ghosts = tile_ghosts,
        total_ghosts = #ghosts,
        ghost_counts = ghost_counts,
        bbox = {
          min_x = gmin_x,
          min_y = gmin_y,
          max_x = gmax_x,
          max_y = gmax_y,
        },
      }
      if cost_to_build and next(cost_to_build) ~= nil then
        payload.cost_to_build = cost_to_build
      end
      if import_warning then
        payload.import_warning = true
      end
      return util.ok_result(payload)
    end

    -- #ghosts == 0: classify blocked vs already-present (plan #96).
    local area = {
      { math.floor(wmin_x), math.floor(wmin_y) },
      { math.floor(wmax_x) + 1, math.floor(wmax_y) + 1 },
    }
    local found = surface.find_entities_filtered({ area = area })
    local blueprint_names = {}
    for _, row in ipairs(rows) do
      if type(row.name) == "string" then
        blueprint_names[row.name] = true
      end
    end
    local blocker = nil
    local foreign_seen = false
    local own_seen = false
    for _, ent in ipairs(found) do
      if ent.valid and ent.type ~= "entity-ghost"
        and ent.type ~= "tile-ghost"
        and ent.type ~= "item-entity"
        and ent.type ~= "character" then
        if blueprint_names[ent.name] then
          own_seen = true
        else
          foreign_seen = true
          if not blocker then
            blocker = ent
          end
        end
      end
    end
    if blocker then
      return util.err_result(
        "cannot place blueprint: blocked by " .. blocker.name
          .. " at (" .. math.floor(blocker.position.x)
          .. "," .. math.floor(blocker.position.y) .. ")"
      )
    end
    if foreign_seen then
      -- Defensive: unreachable while blocker tracks the first foreign.
      return util.err_result("cannot place blueprint: blocked")
    end
    if own_seen then
      -- Every site already holds an identically-named entity; the
      -- engine created no ghosts and reported no collision.
      local cost_ok, cost_list = pcall(function()
        return stack.cost_to_build
      end)
      local cost_to_build = cost_ok and aggregate_cost(cost_list) or nil
      local payload = {
        position = { x = x, y = y },
        direction = direction_name,
        entity_ghosts = 0,
        tile_ghosts = 0,
        total_ghosts = 0,
        already_present = true,
        ghost_counts = {},
        bbox = {
          min_x = math.floor(wmin_x),
          min_y = math.floor(wmin_y),
          max_x = math.floor(wmax_x),
          max_y = math.floor(wmax_y),
        },
      }
      if cost_to_build and next(cost_to_build) ~= nil then
        payload.cost_to_build = cost_to_build
      end
      if import_warning then
        payload.import_warning = true
      end
      return util.ok_result(payload)
    end
    return util.err_result("cannot place blueprint: blocked")
  end)
end

-- ---------------------------------------------------------------------
-- build_ghosts (write — pre-bot hand revival; zero cheat)
-- ---------------------------------------------------------------------

function blueprint.build_ghosts(args)
  local x = args.x
  local y = args.y
  if (x == nil) ~= (y == nil) then
    return util.err_result("bad arguments")
  end
  if x ~= nil and (not is_finite_number(x) or not is_finite_number(y)) then
    return util.err_result("bad arguments")
  end
  local radius = args.radius
  if radius == nil then
    radius = 10
  elseif not is_finite_number(radius) or radius < 1 then
    return util.err_result("bad arguments")
  elseif radius > 16 then
    radius = 16
  end
  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return util.err_result("bad arguments")
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end
  -- Ghost ownership force (query + revival owner); agent is always
  -- force "player".
  local place_force, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end
  local agent_force, aferr = util.resolve_force("player")
  if aferr then
    return util.err_result(aferr)
  end

  local character, cerr = agent.ensure_agent_character(surface, agent_force)
  if not character then
    return util.err_result(cerr or "no agent character")
  end
  if character.surface ~= surface then
    return util.err_result("character on different surface")
  end

  local inv = character.get_main_inventory()
  local build_distance = character.prototype.build_distance or 0
  local center = { x = x, y = y }
  if center.x == nil then
    center = { x = character.position.x, y = character.position.y }
  end

  local query = {
    force = place_force,
    type = { "entity-ghost", "tile-ghost" },
    position = center,
    radius = radius,
  }
  local ghosts = surface.find_entities_filtered(query)

  -- Deterministic order: distance² from character asc, then x, y, name.
  local candidates = {}
  for _, g in ipairs(ghosts) do
    if g.valid then
      candidates[#candidates + 1] = {
        ghost = g,
        d2 = util.dist2(character.position, g.position),
        name = g.ghost_name or g.name or "",
      }
    end
  end
  table.sort(candidates, function(a, b)
    if a.d2 ~= b.d2 then
      return a.d2 < b.d2
    end
    if a.ghost.position.x ~= b.ghost.position.x then
      return a.ghost.position.x < b.ghost.position.x
    end
    if a.ghost.position.y ~= b.ghost.position.y then
      return a.ghost.position.y < b.ghost.position.y
    end
    return a.name < b.name
  end)
  if #candidates > MAX_BUILD_GHOSTS then
    local kept = {}
    for i = 1, MAX_BUILD_GHOSTS do
      kept[i] = candidates[i]
    end
    candidates = kept
  end

  local built_count = 0
  local built_entities = 0
  local built_tiles = 0
  local built = {}
  local missing_items = {}
  local missing_items_count = 0
  local out_of_range_count = 0
  local blocked_count = 0

  for _, cand in ipairs(candidates) do
    local g = cand.ghost
    local gname = cand.name
    if g.valid and (name_filter == nil or gname == name_filter) then
      -- Reach gate: normal character build_distance (plan #96).
      if util.dist2(character.position, g.position)
        > build_distance * build_distance then
        out_of_range_count = out_of_range_count + 1
      else
        -- Item cost: ghost prototype items_to_place_this first;
        -- place_item_for_entity fallback for entity-ghost.
        local item_name, item_count
        local proto_ok, proto = pcall(function()
          return g.ghost_prototype
        end)
        if proto_ok and proto and proto.items_to_place_this
          and #proto.items_to_place_this > 0 then
          local first = proto.items_to_place_this[1]
          item_name = first.name
          item_count = first.count or 1
        elseif g.type == "entity-ghost" then
          item_name, item_count = place.place_item_for_entity(gname)
        end
        if not item_name then
          blocked_count = blocked_count + 1
        elseif not inv or inv.get_item_count(item_name) < item_count then
          missing_items[item_name] =
            (missing_items[item_name] or 0) + item_count
          missing_items_count = missing_items_count + 1
        else
          -- Spend & revive: remove first, refund on failure.
          local removed = inv.remove({ name = item_name, count = item_count })
          if removed ~= item_count then
            if removed > 0 then
              inv.insert({ name = item_name, count = removed })
            end
            blocked_count = blocked_count + 1
          else
            -- Cache the type BEFORE revive: a successful revival
            -- invalidates the ghost entity (live probe #96).
            local is_entity = g.type == "entity-ghost"
            local collided, revived = g.revive({
              raise_revive = false,
              overflow = inv,
            })
            if collided == nil then
              inv.insert({ name = item_name, count = item_count })
              blocked_count = blocked_count + 1
            else
              built_count = built_count + 1
              if is_entity then
                built_entities = built_entities + 1
              else
                built_tiles = built_tiles + 1
              end
              built[gname] = (built[gname] or 0) + 1
              -- Vanilla hand-build vacuum: piles under the new entity.
              if revived and revived.valid then
                ground_items.collect_in_area(
                  surface, inv, revived.bounding_box
                )
              end
            end
          end
        end
      end
    end
  end

  local remaining = #surface.find_entities_filtered(query)

  storage.agent_character_position = {
    x = character.position.x,
    y = character.position.y,
  }
  util.flog(
    "build_ghosts surface=" .. surface.name
      .. " built=" .. built_count
      .. " entities=" .. built_entities
      .. " tiles=" .. built_tiles
      .. " missing=" .. missing_items_count
      .. " out_of_range=" .. out_of_range_count
      .. " blocked=" .. blocked_count
      .. " remaining=" .. remaining
  )

  local payload = {
    built_count = built_count,
    built_entities = built_entities,
    built_tiles = built_tiles,
    missing_items_count = missing_items_count,
    out_of_range_count = out_of_range_count,
    blocked_count = blocked_count,
    remaining_ghosts = remaining,
  }
  if next(built) ~= nil then
    payload.built = built
  end
  if next(missing_items) ~= nil then
    payload.missing_items = missing_items
  end
  return util.ok_result(payload)
end

return blueprint