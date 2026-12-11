-- Read-only place preview via surface.can_place_entity (#369 / #468).
-- Charted-only for every candidate (single-point and scan); no fog oracle.

local util = require("util")
local agent = require("agent")
local place_cannot_place = require("place_cannot_place")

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

  if not prototypes.entity[ename] then
    return util.err_result("unknown entity")
  end

  -- Single-point (radius 0).
  if radius == 0 then
    local charted = position_chunk_charted(chart_force, surface, x, y)
    local checks = {}
    local character = nil
    if charted then
      -- Optional reason uses agent character when present; preview stays read-only.
      local agent_force = game.forces["player"]
      if agent_force then
        character = agent.find_agent_character(surface, agent_force)
      end
    end
    for _, dir in ipairs(directions) do
      local placeable = false
      local reason = nil
      -- Charted-only gate before engine: never call can_place_entity on fog.
      if charted then
        local pos = { x = x, y = y }
        placeable = engine_placeable(surface, ename, pos, dir.value, place_force)
        if not placeable then
          -- Same classifier as place (#506); omit when unclassified / fog.
          reason = place_cannot_place.reason(surface, ename, pos, dir.name, character)
        end
      end
      local row = {
        direction = dir.name,
        placeable = placeable,
      }
      if reason then
        row.reason = reason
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

  -- Bounded scan: integer tile centers; skip uncharted; cap hits nearest-first.
  local ox = math.floor(x)
  local oy = math.floor(y)
  local candidates = {}
  local charted_tiles_checked = 0

  for ty = oy - radius, oy + radius do
    for tx = ox - radius, ox + radius do
      if position_chunk_charted(chart_force, surface, tx, ty) then
        charted_tiles_checked = charted_tiles_checked + 1
        local pos = { x = tx, y = ty }
        for _, dir in ipairs(directions) do
          if engine_placeable(surface, ename, pos, dir.value, place_force) then
            local dx = tx - x
            local dy = ty - y
            candidates[#candidates + 1] = {
              x = tx,
              y = ty,
              direction = dir.name,
              _d2 = dx * dx + dy * dy,
            }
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
    valid[#valid + 1] = {
      x = row.x,
      y = row.y,
      direction = row.direction,
    }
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
