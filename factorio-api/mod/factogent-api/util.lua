-- Shared helpers and constants for factogent-api.

local util = {}

util.PREFIX = "[factogent-api] "
util.INV_CAP = 20
util.QUEUE_CAP = 10
util.MINE_RADIUS = 1
util.CRAFT_COUNT_MAX = 50
util.ENTITY_INV_COUNT_MAX = 1000
-- Tree-safe default: vanilla trees fell in one gated call (#390).
util.MINE_DURATION_DEFAULT = 10
util.MINE_DURATION_MAX = 30
util.WALK_WAYPOINT_EPS = 0.55
-- No walk progress for this many ticks → last_error=stuck (#198).
util.WALK_STUCK_TICKS = 300
-- Character must move at least this far (or advance a waypoint) to count as progress.
util.WALK_PROGRESS_EPS = 0.05
util.PATH_TRY_AGAIN_MAX = 3

-- Direction octants: Factorio north = -y.
util.DIR_OCTANTS = {
  defines.direction.north,
  defines.direction.northeast,
  defines.direction.east,
  defines.direction.southeast,
  defines.direction.south,
  defines.direction.southwest,
  defines.direction.west,
  defines.direction.northwest,
}

function util.flog(message)
  log(util.PREFIX .. message)
end

function util.json_encode(value)
  return helpers.table_to_json(value)
end

function util.err_result(msg)
  return util.json_encode({ ok = false, error = msg })
end

function util.ok_result(extra)
  extra.ok = true
  -- Single source of truth for the ok-tick stamp (#800): every ok_result
  -- caller gets game.tick unless it already set one explicitly.
  if extra.tick == nil and game then
    extra.tick = game.tick
  end
  return util.json_encode(extra)
end

function util.resolve_surface(name)
  if name and name ~= "" then
    local s = game.surfaces[name]
    if not s then
      return nil, "unknown surface"
    end
    return s, nil
  end
  return game.surfaces["nauvis"] or game.surfaces[1], nil
end

function util.resolve_force(name)
  local force_name = name or "player"
  local force = game.forces[force_name]
  if not force then
    return nil, "unknown force"
  end
  return force, nil
end

function util.direction_toward(from, to)
  local dx = to.x - from.x
  local dy = to.y - from.y
  if math.abs(dx) < 1e-6 and math.abs(dy) < 1e-6 then
    return defines.direction.north
  end
  -- atan2(dx, -dy): 0 = north in Factorio map coords.
  local angle = math.atan2(dx, -dy)
  local octant = math.floor((angle / (math.pi / 4)) + 0.5) % 8
  return util.DIR_OCTANTS[octant + 1]
end

-- Resolve place.direction string names via defines.direction (Factorio 2.1).
-- Returns direction_value, canonical_name, err. Numbers are never accepted.
function util.resolve_direction(name)
  if name == nil then
    return defines.direction.north, "north", nil
  end
  if type(name) ~= "string" or name == "" then
    return nil, nil, "bad arguments"
  end
  local value = defines.direction[name]
  if value == nil then
    return nil, nil, "bad arguments"
  end
  return value, name, nil
end

-- Reverse map defines.direction id → Factorio 2.1 string name (same enum as place).
local DIRECTION_NAMES = {}
for name, id in pairs(defines.direction) do
  if type(name) == "string" and type(id) == "number" then
    DIRECTION_NAMES[id] = name
  end
end

util.DIRECTION_NAMES = DIRECTION_NAMES

--- Map a defines.direction value to its canonical string name, or nil.
function util.direction_name(value)
  if type(value) ~= "number" then
    return nil
  end
  return DIRECTION_NAMES[value]
end

--- Integer tile footprint from a LuaEntityPrototype (Factorio 2.1).
function util.prototype_tile_size(proto)
  if not proto then
    return nil, nil
  end
  local tw = proto.tile_width
  local th = proto.tile_height
  if type(tw) == "number" and type(th) == "number" then
    return tw, th
  end
  return nil, nil
end

function util.dist2(a, b)
  local dx = a.x - b.x
  local dy = a.y - b.y
  return dx * dx + dy * dy
end

function util.agent_surface()
  local name = storage.agent_character_surface
  if name then
    local s = game.surfaces[name]
    if s then
      return s
    end
  end
  return game.surfaces["nauvis"] or game.surfaces[1]
end

-- Full (uncapped) inventory contents object shared by character + entity reads.
function util.inventory_contents(inv)
  if not inv then
    return {
      slots = 0,
      free_slots = 0,
      distinct = 0,
      count = 0,
      items = {},
    }
  end

  local items = {}
  local contents = inv.get_contents()
  if contents then
    for _, stack in pairs(contents) do
      if type(stack) == "table" and stack.name then
        local row = { name = stack.name, count = stack.count or 0 }
        local quality = stack.quality
        if quality and quality ~= "normal" then
          row.quality = quality
        end
        items[#items + 1] = row
      end
    end
  end

  table.sort(items, function(a, b)
    if a.name ~= b.name then
      return a.name < b.name
    end
    local qa = a.quality or "normal"
    local qb = b.quality or "normal"
    return qa < qb
  end)

  return {
    slots = #inv,
    free_slots = inv.count_empty_stacks(),
    distinct = #items,
    count = inv.get_item_count(),
    items = items,
  }
end

return util
