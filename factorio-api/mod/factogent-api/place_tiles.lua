-- Place a tile item (walkways, landfill, Space Age platforms) across an
-- integer tile rectangle in one call (#914). Honesty mirrors place.lua /
-- place_line.lua: real build_distance reach per tile center, real
-- inventory spend, Factorio tile collision rules enforced here —
-- surface.set_tiles is a raw setter and does NOT validate — and replaced
-- minable tiles refund their products.

local util = require("util")
local agent = require("agent")

local place_tiles = {}

-- Hard cap on rectangle area per call (#914).
place_tiles.MAX_TILES = 100

--- True for finite numbers (NaN / +/-inf rejected).
local function is_finite_number(value)
  return type(value) == "number"
    and value == value
    and value > -math.huge
    and value < math.huge
end

--- pcall-guarded field read: nil on raise or absent value (strict
--- userdata indexing raises on missing keys — repo convention).
local function read_field(obj, key)
  local ok, value = pcall(function()
    return obj[key]
  end)
  if ok then
    return value
  end
  return nil
end

--- Allowed-source name set from an item's tile_condition (array of tile
--- prototypes). nil when empty/absent -> membership check skipped.
local function allowed_tile_names(tile_condition)
  if not tile_condition then
    return nil
  end
  local names = {}
  local count = 0
  for _, proto in ipairs(tile_condition) do
    local name = read_field(proto, "name")
    if type(name) == "string" and name ~= "" then
      names[name] = true
      count = count + 1
    end
  end
  if count == 0 then
    return nil
  end
  return names
end

--- Forbidden-mask check: the item's collision mask lists layers whose
--- collision forbids placement; reject when the current tile collides
--- with any listed layer (2.1 data: stone-brick/concrete carry
--- water_tile -> blocked on water; landfill carries ground_tile ->
--- blocked on land). Fail closed when a layer read raises.
local function mask_blocks(cur_tile, condition)
  if not condition then
    return false
  end
  local layers = read_field(condition, "layers")
  if not layers then
    return false
  end
  for layer, on in pairs(layers) do
    if on then
      local ok_hit, hit = pcall(function()
        return cur_tile.collides_with(layer)
      end)
      if not ok_hit or hit then
        return true
      end
    end
  end
  return false
end

--- Allowed-source membership: with a non-empty tile_condition the current
--- tile must be one of the listed prototypes. Load-bearing for foundation
--- (empty condition layers — legality rests entirely on its source list),
--- ice-platform, and landfill source lists.
local function tile_allowed(cur_tile, allowed)
  if not allowed then
    return true
  end
  local name = read_field(cur_tile, "name")
  return type(name) == "string" and allowed[name] == true
end

function place_tiles.run(args)
  local iname = args.name
  local x1 = args.x1
  local y1 = args.y1
  local x2 = args.x2
  local y2 = args.y2
  if
    type(iname) ~= "string"
    or iname == ""
    or not is_finite_number(x1)
    or not is_finite_number(y1)
    or not is_finite_number(x2)
    or not is_finite_number(y2)
  then
    return util.err_result("bad arguments")
  end

  -- Normalize to an inclusive integer tile rectangle (math.floor; the
  -- engine rounds tile positions down; corners may be given reversed).
  local min_x = math.floor(x1)
  local max_x = math.floor(x2)
  if min_x > max_x then
    min_x, max_x = max_x, min_x
  end
  local min_y = math.floor(y1)
  local max_y = math.floor(y2)
  if min_y > max_y then
    min_y, max_y = max_y, min_y
  end
  local width = max_x - min_x + 1
  local height = max_y - min_y + 1
  if width * height > place_tiles.MAX_TILES then
    return util.err_result(
      "bad arguments: rectangle exceeds max 100 tiles"
    )
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end
  -- Tiles have no owning force; force is validated for API parity only.
  local _, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end
  local agent_force, aferr = util.resolve_force("player")
  if aferr then
    return util.err_result(aferr)
  end

  local pat = prototypes.item[iname]
  if not pat then
    return util.err_result("unknown item")
  end
  -- place_as_tile_result: PlaceAsTileResult {result ::
  -- LuaTilePrototype, condition :: CollisionMask, condition_size,
  -- invert, tile_condition :: array[LuaTilePrototype]} — RUNTIME stage
  -- (runtime-api.json; same accessor as move_speed_modifiers). The
  -- data-stage field place_as_tile (TileID strings) is NOT what
  -- prototypes.item returns at control stage — do not switch to it.
  local ok_pat, place_result = pcall(function()
    return pat.place_as_tile_result
  end)
  if not ok_pat or not place_result then
    return util.err_result("item cannot be placed as tile")
  end
  local tile_proto = read_field(place_result, "result")
  local tile_name = tile_proto and read_field(tile_proto, "name")
  if
    not tile_proto
    or type(tile_name) ~= "string"
    or tile_name == ""
  then
    return util.err_result("item cannot be placed as tile")
  end
  local condition = read_field(place_result, "condition")
  local tile_condition = read_field(place_result, "tile_condition")
  local allowed = allowed_tile_names(tile_condition)
  local invert = read_field(place_result, "invert")

  local character, cerr = agent.ensure_agent_character(surface, agent_force)
  if cerr then
    return util.err_result(cerr)
  end

  local inv = character.get_main_inventory()
  local available = 0
  if inv then
    available = inv.get_item_count(iname) or 0
  end
  -- Empty-tile writes have no entity for can_reach_entity —
  -- build_distance per tile center (#198 / place_line precedent).
  local build_distance = character.prototype.build_distance or 0
  local reach2 = build_distance * build_distance

  local to_place = {}
  local replaced = {}
  local refunded = nil
  local skipped_count = 0
  local blocked_count = 0
  local remaining_count = 0
  local stopped_reason = nil
  local first_reason = nil
  local total_tiles = width * height
  local index = 0

  --- Per-tile walk (row-major). Returns (reason, kind): "placed" queued
  --- the tile; "skipped" already the target tile; "blocked" counted and
  --- continued; "stop" halted the walk (partial progress); "error"
  --- aborts the whole call before any spend.
  local function walk_tile(tx, ty)
    local center = { x = tx + 0.5, y = ty + 0.5 }
    if util.dist2(character.position, center) > reach2 then
      return "out of range", "blocked"
    end
    -- Tile read: fail closed on ungenerated / invalid positions (the
    -- reach gate bounds the scan; no charted gate — place precedent).
    local ok_read, cur = pcall(function()
      return surface.get_tile(tx, ty)
    end)
    if not ok_read or not cur then
      return "cannot place tile", "blocked"
    end
    local valid = read_field(cur, "valid")
    local cur_name = read_field(cur, "name")
    if valid ~= true or type(cur_name) ~= "string" then
      return "cannot place tile", "blocked"
    end
    -- Already the target tile: never spend an item (#914).
    if cur_name == tile_name then
      return nil, "skipped"
    end
    -- Legality: set_tiles is a raw setter — the forbidden mask, the
    -- allowed-source list, and the invert reject are the only gate
    -- (order: mask -> membership -> invert; no ghost-based tile
    -- validation — #806 invented-field trap class).
    if mask_blocks(cur, condition) then
      return "cannot place tile", "blocked"
    end
    if not tile_allowed(cur, allowed) then
      return "cannot place tile", "blocked"
    end
    if invert then
      -- Only space-platform-foundation ships invert (out of scope per
      -- plan #914); honest reject beats guessing inverted-mask semantics.
      return "unsupported tile condition", "error"
    end
    -- Inventory budget: stop adding once queued >= available.
    if #to_place >= available then
      return "missing items", "stop"
    end
    to_place[#to_place + 1] = {
      name = tile_name,
      position = { x = tx, y = ty },
    }
    replaced[#replaced + 1] = cur_name
    return nil, "placed"
  end

  for ty = min_y, max_y do
    if stopped_reason then
      break
    end
    for tx = min_x, max_x do
      index = index + 1
      local reason, kind = walk_tile(tx, ty)
      if kind == "error" then
        return util.err_result(reason)
      elseif kind == "placed" then
        -- queued; continue the rectangle
      elseif kind == "skipped" then
        skipped_count = skipped_count + 1
      elseif kind == "blocked" then
        blocked_count = blocked_count + 1
        first_reason = first_reason or reason
      else
        stopped_reason = reason
        first_reason = first_reason or reason
        remaining_count = total_tiles - index
        break
      end
    end
  end

  if #to_place == 0 then
    -- Fail-closed parity with place/place_line: all-skipped with no
    -- blockers and no stop -> ok zero-spend result; otherwise error.
    if not (
      skipped_count > 0
      and blocked_count == 0
      and not stopped_reason
    ) then
      return util.err_result(
        first_reason or stopped_reason or "cannot place tile"
      )
    end
  else
    local removed = inv.remove({ name = iname, count = #to_place })
    if removed < #to_place then
      if removed > 0 then
        inv.insert({ name = iname, count = removed })
      end
      return util.err_result("missing items")
    end
    -- correct_tiles = true: Factorio updates transitions/edges cleanly.
    surface.set_tiles(to_place, true)
    -- Refund replaced minable tiles (e.g. stone-path -> stone-brick x1
    -- when upgrading to concrete).
    for _, old_name in ipairs(replaced) do
      local ok_mp, mp = pcall(function()
        return prototypes.tile[old_name].mineable_properties
      end)
      if ok_mp and mp then
        local minable = read_field(mp, "minable")
        local products = read_field(mp, "products")
        if minable == true and products then
          for _, product in ipairs(products) do
            local p_name = read_field(product, "name")
            local p_count = read_field(product, "amount") or 1
            if type(p_name) == "string" and p_name ~= "" then
              local inserted = inv.insert({
                name = p_name,
                count = p_count,
              }) or 0
              local remainder = p_count - inserted
              if remainder > 0 then
                surface.spill_item_stack({
                  position = character.position,
                  stack = { name = p_name, count = remainder },
                  enable_looted = false,
                  force = character.force,
                  allow_belts = false,
                })
              end
              refunded = refunded or {}
              refunded[p_name] = (refunded[p_name] or 0) + p_count
            end
          end
        end
      end
    end
  end

  local payload = {
    item = iname,
    tile = tile_name,
    placed_count = #to_place,
    skipped_count = skipped_count,
    blocked_count = blocked_count,
    remaining_count = remaining_count,
  }
  if refunded then
    payload.refunded = refunded
  end
  if stopped_reason then
    payload.stopped_reason = stopped_reason
  end
  storage.agent_character_position = {
    x = character.position.x,
    y = character.position.y,
  }
  util.flog(
    "place_tiles item=" .. iname
      .. " tile=" .. tile_name
      .. " placed=" .. #to_place
      .. " skipped=" .. skipped_count
      .. " blocked=" .. blocked_count
  )
  return util.ok_result(payload)
end

return place_tiles