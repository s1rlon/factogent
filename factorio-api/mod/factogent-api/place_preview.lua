-- Read-only place preview via surface.can_place_entity (#369 / #468).
-- Charted-only for every candidate; no fog oracle. #733: snapped bounds,
-- projected ports, would_cover_resources, cover_tile/drop_at filters —
-- lookups only on the final ≤HIT_CAP candidates (each chunk-charted).
-- No update_connections() — same guard rule as place.lua (#732).

local util = require("util")
local agent = require("agent")
local place_cannot_place = require("place_cannot_place")
local placeable_orientation = require("placeable_orientation")
local observe_entity_detail = require("observe_entity_detail")

local place_preview = {}

local DEFAULT_RADIUS = 0
local MAX_RADIUS = 16
local HIT_CAP = 20

local CARDINALS = {
  { value = defines.direction.north, name = "north" },
  { value = defines.direction.east, name = "east" },
  { value = defines.direction.south, name = "south" },
  { value = defines.direction.west, name = "west" },
}

-- Never a port target (#733): moving / non-collector types keep charted
-- map-fog from leaking units or ground piles (aligns #66).
local PORT_TARGET_SKIP = {
  resource = true, ["item-entity"] = true, corpse = true,
  character = true, decorative = true, unit = true, car = true,
  ["spider-vehicle"] = true, ["land-mine"] = true, ["spider-unit"] = true,
  ["segmented-unit"] = true, segment = true, ["entity-ghost"] = true,
}

local function clamp_radius(raw)
  if raw == nil then
    return DEFAULT_RADIUS
  end
  if type(raw) ~= "number" or raw ~= raw or raw < 0 then
    return nil
  end
  return math.min(math.floor(raw), MAX_RADIUS)
end

local function position_chunk_charted(chart_force, surface, x, y)
  local chunk = { x = math.floor(x / 32), y = math.floor(y / 32) }
  return agent.is_chunk_explored(chart_force, surface, chunk)
end

local function resolve_directions(args)
  local has_direction = args.direction ~= nil
  local dirs_mode = args.directions
  if dirs_mode ~= nil then
    if type(dirs_mode) ~= "string" or dirs_mode ~= "cardinals" then
      return nil, "bad arguments"
    end
    if has_direction then
      return nil, "bad arguments"
    end
    return CARDINALS, nil
  end
  local direction, direction_name, derr = util.resolve_direction(args.direction)
  if derr then
    return nil, derr
  end
  return { { value = direction, name = direction_name } }, nil
end

local function engine_placeable(surface, ename, pos, direction, place_force)
  return surface.can_place_entity({
    name = ename,
    position = pos,
    direction = direction,
    force = place_force,
    build_check_type = defines.build_check_type.manual,
  }) == true
end

-- #733: optional {x, y} scan filter arg. nil → absent; false → malformed.
local function validate_point_arg(value)
  if value == nil then
    return nil
  end
  if type(value) ~= "table" then
    return false
  end
  local vx, vy = value.x, value.y
  if type(vx) ~= "number" or type(vy) ~= "number" then
    return false
  end
  if vx ~= vx or vy ~= vy then
    return false
  end
  return { x = vx, y = vy }
end

local function is_mining_drill(eproto)
  local ok, etype = pcall(function()
    return eproto.type
  end)
  return ok and etype == "mining-drill"
end

-- #733: pure-Lua projection geometry (no engine queries): world bounding
-- box + cardinal drop/pickup/fluid ports; non-cardinals omit ports.
local function project_geometry(eproto, orientation, snapped_pos, direction_name)
  local box = placeable_orientation.world_bounding_box(
    eproto, snapped_pos, direction_name
  )
  local drop = nil
  local pickup = nil
  if is_mining_drill(eproto) then
    local vpr = placeable_orientation.drill_drop_offset(eproto)
    local rot = vpr
      and placeable_orientation.rotate_offset(vpr, direction_name)
    if rot then
      drop = { x = snapped_pos.x + rot.x, y = snapped_pos.y + rot.y }
    end
  end
  if orientation and orientation.inserter then
    local pr = placeable_orientation.rotate_offset(
      orientation.inserter.pickup, direction_name
    )
    local dr = placeable_orientation.rotate_offset(
      orientation.inserter.drop, direction_name
    )
    if pr then
      pickup = { x = snapped_pos.x + pr.x, y = snapped_pos.y + pr.y }
    end
    if dr then
      drop = { x = snapped_pos.x + dr.x, y = snapped_pos.y + dr.y }
    end
  end
  local fluid = nil
  if orientation
    and orientation.fluid_ports_by_direction
    and direction_name
  then
    local ports = orientation.fluid_ports_by_direction[direction_name]
    if ports then
      fluid = {}
      for _, port in ipairs(ports) do
        local p = port.position
        fluid[#fluid + 1] = {
          box_index = port.box_index,
          position = {
            x = p.x + snapped_pos.x,
            y = p.y + snapped_pos.y,
          },
          production_type = port.production_type,
          filter = port.filter,
          flow_direction = port.flow_direction,
        }
      end
    end
  end
  return box, drop, pickup, fluid
end

-- #733: charted-only "what sits on this port tile". nil → uncharted (omit);
-- "ground" → nothing catchable; else entity_link_ref (#732, amendment 3).
local function port_target_scan(surface, q)
  for _, ent in pairs(surface.find_entities_filtered(q) or {}) do
    local ok_v, valid = pcall(function() return ent.valid end)
    local ok_t, etype = pcall(function() return ent.type end)
    if ok_v and valid and ok_t and not PORT_TARGET_SKIP[etype] then
      return ent
    end
  end
end

local function port_target_at(surface, chart_force, pos)
  if not position_chunk_charted(chart_force, surface, pos.x, pos.y) then
    return nil
  end
  -- #760: exact position first; quantized drill drops can miss a furnace
  -- collision_box by ~0.003 tiles → inset drop-tile fallback (same tile).
  local fx, fy = math.floor(pos.x), math.floor(pos.y)
  local first = port_target_scan(surface, { position = pos })
    or port_target_scan(surface, { area = {
      { fx + 0.01, fy + 0.01 }, { fx + 0.99, fy + 0.99 } } })
  if not first then
    return "ground"
  end
  return observe_entity_detail.entity_link_ref(first) or "ground"
end

-- #804: first valid type=resource at the drop point, then the #760 inset
-- tile so a quantized drop a few thousandths off the resource still counts.
local function resource_at(surface, q)
  for _, ent in pairs(surface.find_entities_filtered(q) or {}) do
    local ok_v, valid = pcall(function() return ent.valid end)
    local ok_t, etype = pcall(function() return ent.type end)
    if ok_v and valid and ok_t and etype == "resource" then
      return ent
    end
  end
end

-- #804: sparse {name, amount} when the charted drop tile holds a resource.
-- Uncharted drop-tile chunk, no resource, or missing name → nil (omit).
-- Missing LuaEntity.amount (ResourceEntity only) → 0.
local function drop_tile_resource_at(surface, chart_force, pos)
  if not position_chunk_charted(chart_force, surface, pos.x, pos.y) then
    return nil
  end
  local fx, fy = math.floor(pos.x), math.floor(pos.y)
  local first = resource_at(surface, {
      position = pos, type = "resource" })
    or resource_at(surface, { area = {
      { fx + 0.01, fy + 0.01 }, { fx + 0.99, fy + 0.99 } },
      type = "resource" })
  if not first then
    return nil
  end
  local ok_n, name = pcall(function()
    return first.name
  end)
  if not (ok_n and type(name) == "string" and name ~= "") then
    return nil
  end
  local amount = 0
  local ok_a, raw = pcall(function()
    return first.amount
  end)
  if ok_a and type(raw) == "number" then
    amount = raw
  end
  return { name = name, amount = amount }
end

-- #733: charted ore under a drill's mining area → [{name, tiles, amount}]
-- sorted by amount desc; nil when not a drill / no radius / zero charted ore.
local function cover_resources(surface, chart_force, eproto, snapped_pos)
  if not is_mining_drill(eproto) then
    return nil
  end
  local ok_r, radius = pcall(function()
    return eproto.get_mining_drill_radius()
  end)
  if not ok_r or type(radius) ~= "number" or radius <= 0 then
    return nil
  end
  local area = {
    { snapped_pos.x - radius, snapped_pos.y - radius },
    { snapped_pos.x + radius, snapped_pos.y + radius },
  }
  local hits = surface.find_entities_filtered({ area = area, type = "resource" })
  local agg = {}
  local order = {}
  for _, ent in pairs(hits or {}) do
    local ok_v, valid = pcall(function()
      return ent.valid
    end)
    if ok_v and valid then
      local ok_p, pos = pcall(function()
        return ent.position
      end)
      if
        ok_p
        and pos
        and position_chunk_charted(chart_force, surface, pos.x, pos.y)
      then
        local ok_n, name = pcall(function()
          return ent.name
        end)
        local ok_a, amount = pcall(function()
          return ent.amount
        end)
        if ok_n and type(name) == "string" and name ~= "" then
          local row = agg[name]
          if not row then
            row = { name = name, tiles = 0, amount = 0 }
            agg[name] = row
            order[#order + 1] = name
          end
          row.tiles = row.tiles + 1
          if ok_a and type(amount) == "number" then
            row.amount = row.amount + amount
          end
        end
      end
    end
  end
  if #order == 0 then
    return nil
  end
  table.sort(order, function(a, b)
    local ra, rb = agg[a], agg[b]
    if ra.amount ~= rb.amount then
      return ra.amount > rb.amount
    end
    return a < b
  end)
  local out = {}
  for i = 1, #order do
    out[i] = agg[order[i]]
  end
  return out
end

-- #733: attach sparse projection fields (lookups here run on the final
-- ≤HIT_CAP scan rows / single-point charted rows only).
local function attach_projection(
  row, surface, chart_force, eproto, orientation, snapped_pos, direction_name
)
  local box, drop, pickup, fluid = project_geometry(
    eproto, orientation, snapped_pos, direction_name
  )
  if box then
    row.bounding_box = box
  end
  if drop then
    row.drop_position = drop
  end
  if pickup then
    row.pickup_position = pickup
  end
  if fluid then
    row.fluid_ports = fluid
  end
  if drop then
    local target = port_target_at(surface, chart_force, drop)
    if target ~= nil then
      row.would_drop_on = target
    end
    -- Mining-drill only. Occupancy of ore is independent of the receiver.
    if is_mining_drill(eproto) then
      local dtr = drop_tile_resource_at(surface, chart_force, drop)
      if dtr then
        row.drop_tile_resource = dtr
      end
    end
  end
  if pickup then
    local target = port_target_at(surface, chart_force, pickup)
    if target ~= nil then
      row.would_pickup_from = target
    end
  end
  local resources = cover_resources(surface, chart_force, eproto, snapped_pos)
  if resources then
    row.would_cover_resources = resources
  end
end

-- #733 cover_tile: [floor, floor+1) tile overlap (subsumes point-in-box) —
-- integer {11,4} and centre {11.5,4.5} coords both work.
local function cover_tile_match(box, ct)
  if not box then
    return false
  end
  local fx, fy = math.floor(ct.x), math.floor(ct.y)
  return box.left_top.x < fx + 1
    and fx < box.right_bottom.x
    and box.left_top.y < fy + 1
    and fy < box.right_bottom.y
end

-- #733 drop_at: projected drop tile floor must equal the target tile floor.
local function drop_at_match(drop, target)
  return drop ~= nil
    and math.floor(drop.x) == math.floor(target.x)
    and math.floor(drop.y) == math.floor(target.y)
end

function place_preview.run(args)
  local ename = args.name
  local x = args.x
  local y = args.y
  if type(ename) ~= "string" or ename == "" or type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end
  if x ~= x or y ~= y then
    return util.err_result("bad arguments")
  end

  local radius = clamp_radius(args.radius)
  if radius == nil then
    return util.err_result("bad arguments")
  end

  local directions, derr = resolve_directions(args)
  if derr then
    return util.err_result(derr)
  end

  -- #733 scan filters (valid in both modes; malformed → bad arguments).
  local cover_tile = validate_point_arg(args.cover_tile)
  if cover_tile == false then
    return util.err_result("bad arguments")
  end
  local drop_at = validate_point_arg(args.drop_at)
  if drop_at == false then
    return util.err_result("bad arguments")
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  local place_force, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end

  local chart_force = game.forces["player"]
  if not chart_force then
    return util.err_result("unknown force")
  end

  local eproto = prototypes.entity[ename]
  if not eproto then
    return util.err_result("unknown entity")
  end

  -- Single-point (radius 0).
  if radius == 0 then
    local charted = position_chunk_charted(chart_force, surface, x, y)
    local checks = {}
    local character = nil
    local orientation = nil
    if charted then
      -- Optional reason uses agent character when present; preview stays read-only.
      local agent_force = game.forces["player"]
      if agent_force then
        character = agent.find_agent_character(surface, agent_force)
      end
      orientation = placeable_orientation.build(eproto)
    end
    for _, dir in ipairs(directions) do
      local placeable = false
      local reason = nil
      -- Charted-only gate before engine: never call can_place_entity on fog.
      if charted then
        local pos = { x = x, y = y }
        placeable = engine_placeable(
          surface, ename, pos, dir.value, place_force
        )
        if not placeable then
          -- Same classifier as place (#506 / #769); omit if unclassified.
          -- chart_force: class 4 under-claims uncharted mining-area chunks.
          reason = place_cannot_place.reason(
            surface, ename, pos, dir.name, character, chart_force
          )
        end
      end
      local row = {
        direction = dir.name,
        placeable = placeable,
      }
      if reason then
        row.reason = reason
      end
      if charted then
        local snapped = placeable_orientation.snap_position(
          eproto, x, y, dir.name
        )
        -- #733: with a filter arg, the single candidate must match to get
        -- the sparse projection fields (scan filters candidates instead).
        local matches = true
        if cover_tile or drop_at then
          local box, drop = project_geometry(
            eproto, orientation, snapped, dir.name
          )
          matches = (not cover_tile or cover_tile_match(box, cover_tile))
            and (not drop_at or drop_at_match(drop, drop_at))
        end
        if matches then
          row.snapped_position = snapped
          attach_projection(
            row, surface, chart_force, eproto, orientation, snapped, dir.name
          )
        end
      end
      checks[#checks + 1] = row
    end
    util.flog(
      "place_preview single name="
        .. ename
        .. " x="
        .. tostring(x)
        .. " y="
        .. tostring(y)
        .. " charted="
        .. tostring(charted)
    )
    return util.ok_result({
      name = ename,
      position = { x = x, y = y },
      radius = 0,
      charted = charted,
      checks = checks,
    })
  end

  -- Bounded scan: integer tile centers, skip uncharted, cap nearest-first.
  -- #733: cheap pure-Lua filters run during collection; surface lookups
  -- (would_*) only on the final ≤HIT_CAP rows.
  local ox = math.floor(x)
  local oy = math.floor(y)
  local orientation = placeable_orientation.build(eproto)
  local candidates = {}
  local charted_tiles_checked = 0

  for ty = oy - radius, oy + radius do
    for tx = ox - radius, ox + radius do
      if position_chunk_charted(chart_force, surface, tx, ty) then
        charted_tiles_checked = charted_tiles_checked + 1
        local pos = { x = tx, y = ty }
        for _, dir in ipairs(directions) do
          if engine_placeable(surface, ename, pos, dir.value, place_force) then
            local snapped = placeable_orientation.snap_position(
              eproto, tx, ty, dir.name
            )
            local keep = true
            if cover_tile or drop_at then
              local box, drop = project_geometry(
                eproto, orientation, snapped, dir.name
              )
              keep = (not cover_tile or cover_tile_match(box, cover_tile))
                and (not drop_at or drop_at_match(drop, drop_at))
            end
            if keep then
              local dx = snapped.x - x
              local dy = snapped.y - y
              candidates[#candidates + 1] = {
                x = snapped.x,
                y = snapped.y,
                direction = dir.name,
                _d2 = dx * dx + dy * dy,
              }
            end
          end
        end
      end
    end
  end

  table.sort(candidates, function(a, b)
    if a._d2 ~= b._d2 then
      return a._d2 < b._d2
    end
    if a.x ~= b.x then
      return a.x < b.x
    end
    if a.y ~= b.y then
      return a.y < b.y
    end
    return a.direction < b.direction
  end)

  local truncated = #candidates > HIT_CAP
  local valid = {}
  local limit = math.min(#candidates, HIT_CAP)
  for i = 1, limit do
    local row = candidates[i]
    local out_row = {
      x = row.x,
      y = row.y,
      direction = row.direction,
    }
    -- #733: sparse projection + charted port/resource lookups, final ≤20 only.
    local snapped = { x = row.x, y = row.y }
    attach_projection(
      out_row,
      surface,
      chart_force,
      eproto,
      orientation,
      snapped,
      row.direction
    )
    valid[#valid + 1] = out_row
  end

  local payload = {
    name = ename,
    center = { x = x, y = y },
    radius = radius,
    charted_tiles_checked = charted_tiles_checked,
    valid = valid,
  }
  if truncated then
    payload.truncated = true
  end

  util.flog(
    "place_preview scan name="
      .. ename
      .. " r="
      .. tostring(radius)
      .. " charted_tiles="
      .. tostring(charted_tiles_checked)
      .. " hits="
      .. tostring(#valid)
      .. (truncated and " truncated" or "")
  )
  return util.ok_result(payload)
end

return place_preview