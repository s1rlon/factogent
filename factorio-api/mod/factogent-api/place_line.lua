-- Place an axis-aligned line of entities in one call (drag-build mirror,
-- #910). Per-site walk mirrors place.lua exactly: real build_distance,
-- real inventory spend, real can_place_entity(..., manual), footprint
-- vacuum, and NO update_connections() (#732). Synchronous within
-- build_distance — no walk, no teleport, no async job queueing.

local util = require("util")
local agent = require("agent")
local ground_items = require("ground_items")
local place_cannot_place = require("place_cannot_place")
local place = require("place")

local place_line = {}

-- Hard cap on candidate sites per call (#910).
place_line.MAX_SITES = 50

-- Axis-aligned / endpoint-inclusion tolerance (#910).
local AXIS_EPS = 1e-6
local STEP_EPS = 1e-6

--- Oriented footprint span along the travel axis (default step, #910).
--- tile_width along X / tile_height along Y; East/West 90-degree rotations
--- swap width/height (same convention as placeable_orientation.snap_position).
--- Unknown tile dims fall back to build_grid_size (rails snap to a 2-grid —
--- straight-rail tile dims are live-gated, #910), then to 1.
local function default_step(proto, horizontal, direction_name)
  local tw, th = util.prototype_tile_size(proto)
  if not tw or not th then
    local ok_g, g = pcall(function()
      return proto.build_grid_size
    end)
    if ok_g and type(g) == "number" and g > 1 then
      return g
    end
    return 1
  end
  if direction_name == "east" or direction_name == "west" then
    tw, th = th, tw
  end
  return horizontal and tw or th
end

--- Auto-infer direction when args.direction is omitted (#910).
--- Belts: travel direction, matching Factorio belt drag. Straight rails:
--- track orientation (rails are 180-degree symmetric — east/north is
--- honest). Single point / other types: nil -> caller defaults to north.
local function infer_direction(proto, x1, y1, x2, y2)
  if proto.type == "transport-belt" then
    if x2 > x1 + AXIS_EPS then
      return "east"
    end
    if x2 < x1 - AXIS_EPS then
      return "west"
    end
    if y2 > y1 + AXIS_EPS then
      return "south"
    end
    if y2 < y1 - AXIS_EPS then
      return "north"
    end
    return nil
  end
  if proto.type == "straight-rail" then
    if math.abs(y2 - y1) < AXIS_EPS and math.abs(x2 - x1) >= AXIS_EPS then
      return "east"
    end
    if math.abs(x2 - x1) < AXIS_EPS and math.abs(y2 - y1) >= AXIS_EPS then
      return "north"
    end
    return nil
  end
  return nil
end

--- Candidate positions from (x1, y1) toward (x2, y2) in `step` increments
--- (inclusive of endpoint within 1e-6 of a step multiple; stops once the
--- distance exceeds len + 1e-6). Returns nil when #sites > MAX_SITES.
local function compute_sites(x1, y1, x2, y2, step, horizontal)
  local dx = x2 - x1
  local dy = y2 - y1
  local len = horizontal and math.abs(dx) or math.abs(dy)
  local signed = horizontal and dx or dy
  local sign = signed >= 0 and 1 or -1
  local sites = {}
  local d = 0
  while d <= len + STEP_EPS do
    if horizontal then
      sites[#sites + 1] = { x = x1 + sign * d, y = y1 }
    else
      sites[#sites + 1] = { x = x1, y = y1 + sign * d }
    end
    if #sites > place_line.MAX_SITES then
      return nil
    end
    d = d + step
  end
  return sites
end

function place_line.run(args)
  local ename = args.name
  local x1 = args.x1
  local y1 = args.y1
  local x2 = args.x2
  local y2 = args.y2
  if
    type(ename) ~= "string"
    or ename == ""
    or type(x1) ~= "number"
    or type(y1) ~= "number"
    or type(x2) ~= "number"
    or type(y2) ~= "number"
  then
    return util.err_result("bad arguments")
  end

  -- Axis-aligned only (#910): y1 == y2 (horizontal) or x1 == x2
  -- (vertical); a single point is valid (1 site).
  local horizontal = math.abs(y2 - y1) < AXIS_EPS
  if not horizontal and math.abs(x2 - x1) >= AXIS_EPS then
    return util.err_result(
      "bad arguments: place_line requires an axis-aligned line "
        .. "(x1 == x2 or y1 == y2)"
    )
  end

  -- step: optional positive number; default = oriented footprint span.
  local step = args.step
  if step ~= nil and (type(step) ~= "number" or step <= 0) then
    return util.err_result("bad arguments")
  end

  local proto = prototypes.entity[ename]
  if not proto then
    return util.err_result("unknown entity")
  end

  -- Direction: explicit resolves via util (invalid -> error); omitted
  -- infers belt travel / rail orientation, else defaults north (#910).
  local direction, direction_name, derr
  if args.direction ~= nil then
    direction, direction_name, derr = util.resolve_direction(args.direction)
    if derr then
      return util.err_result(derr)
    end
  else
    direction, direction_name, derr =
      util.resolve_direction(infer_direction(proto, x1, y1, x2, y2))
    if derr then
      return util.err_result(derr)
    end
  end

  if step == nil then
    step = default_step(proto, horizontal, direction_name)
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  -- Entity ownership force (placement only). Agent character is always
  -- force "player".
  local place_force, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end
  local agent_force, aferr = util.resolve_force("player")
  if aferr then
    return util.err_result(aferr)
  end

  local sites = compute_sites(x1, y1, x2, y2, step, horizontal)
  if not sites then
    return util.err_result("bad arguments: line exceeds max 50 placements")
  end

  local character, cerr = agent.ensure_agent_character(surface, agent_force)
  if cerr then
    return util.err_result(cerr)
  end

  local item_name, item_count = place.place_item_for_entity(ename)
  if not item_name then
    return util.err_result("unknown entity")
  end

  local inv = character.get_main_inventory()
  -- Empty-tile place has no entity for can_reach_entity — use
  -- build_distance (#198 precedent, per site).
  local build_distance = character.prototype.build_distance or 0
  local reach2 = build_distance * build_distance

  local placed = {}
  local skipped_count = 0
  local stopped_at = nil
  local remaining_count = 0

  --- Per-site walk: reach -> inventory -> engine -> spend -> create ->
  --- vacuum. Mirrors place.lua invariants exactly (#910). Returns a stop
  --- reason, or nil when the entity was placed (row appended to `placed`).
  local function place_site(pos)
    if util.dist2(character.position, pos) > reach2 then
      return "out of range"
    end
    if not inv or inv.get_item_count(item_name) < item_count then
      return "missing items"
    end
    if
      not surface.can_place_entity({
        name = ename,
        position = pos,
        direction = direction,
        force = place_force,
        build_check_type = defines.build_check_type.manual,
      })
    then
      return place_cannot_place.place_error(
        surface, ename, pos, direction_name, character
      )
    end
    local removed = inv.remove({ name = item_name, count = item_count })
    if removed < item_count then
      if removed > 0 then
        inv.insert({ name = item_name, count = removed })
      end
      return "missing items"
    end
    local entity = surface.create_entity({
      name = ename,
      position = pos,
      direction = direction,
      force = place_force,
    })
    if not entity then
      inv.insert({ name = item_name, count = item_count })
      return place_cannot_place.place_error(
        surface, ename, pos, direction_name, character
      )
    end
    -- Vanilla hand-place vacuum: collect item-on-ground piles inside the
    -- new collision (#598). Never call update_connections() (#732).
    if entity.valid then
      ground_items.collect_in_area(surface, inv, entity.bounding_box)
    end
    local row = { x = entity.position.x, y = entity.position.y }
    if type(entity.unit_number) == "number" then
      row.unit_number = entity.unit_number
    end
    placed[#placed + 1] = row
    return nil
  end

  for i = 1, #sites do
    if stopped_at then
      break
    end
    local pos = sites[i]
    -- skip_existing: a concrete place_force entity of the exact same name
    -- already sits here -> count it and continue without spending (#910).
    if
      args.skip_existing == true
      and surface.count_entities_filtered({
        force = place_force,
        name = ename,
        position = pos,
      }) > 0
    then
      skipped_count = skipped_count + 1
    else
      local reason = place_site(pos)
      if reason then
        -- x/y = the site coordinate that blocked the line (Issue #910
        -- review nit): agents see the blocker without recomputing.
        stopped_at = { reason = reason, x = pos.x, y = pos.y }
        remaining_count = #sites - i + 1
      end
    end
  end

  -- Fail-closed parity with place: nothing placed, nothing skipped, and a
  -- stop reason -> error result (#910).
  if #placed == 0 and skipped_count == 0 and stopped_at then
    return util.err_result(stopped_at.reason)
  end

  storage.agent_character_position = {
    x = character.position.x,
    y = character.position.y,
  }
  util.flog(
    "place_line name=" .. ename
      .. " placed=" .. #placed
      .. " skipped=" .. skipped_count
      .. " stopped=" .. tostring(stopped_at and stopped_at.reason or "none")
  )
  local payload = {
    name = ename,
    direction = direction_name,
    placed_count = #placed,
    skipped_count = skipped_count,
    remaining_count = remaining_count,
    placed = placed,
  }
  if stopped_at then
    payload.stopped_at = stopped_at
  end
  return util.ok_result(payload)
end

return place_line