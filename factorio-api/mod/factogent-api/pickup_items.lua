-- Character-centered F-like ground item pickup (#582).
-- Sync collect of item-entity piles within item_pickup_distance; no mining_state.

local util = require("util")
local agent = require("agent")

local pickup_items = {}

local DEFAULT_RADIUS = 1.0

local function resolve_radius(character)
  local proto = character and character.prototype
  if proto and type(proto.item_pickup_distance) == "number" then
    return proto.item_pickup_distance
  end
  return DEFAULT_RADIUS
end

local function count_piles(surface, position, radius)
  local ents = surface.find_entities_filtered({
    position = position,
    radius = radius,
    type = "item-entity",
  })
  local n = 0
  for _, ent in pairs(ents) do
    if ent.valid then
      n = n + 1
    end
  end
  return n
end

local function collect_pile(main, ent, picked_map)
  if not ent.valid or ent.type ~= "item-entity" then
    return
  end
  local stack = ent.stack
  if not stack or not stack.valid_for_read then
    return
  end
  local name = stack.name
  local count = stack.count
  if type(name) ~= "string" or type(count) ~= "number" or count <= 0 then
    return
  end
  local inserted = main.insert({ name = name, count = count }) or 0
  if inserted <= 0 then
    return
  end
  picked_map[name] = (picked_map[name] or 0) + inserted
  if inserted >= count then
    if ent.valid then
      ent.destroy()
    end
  else
    -- Leave uninserted remainder on the pile; never free-delete.
    stack.count = count - inserted
  end
end

function pickup_items.run(args)
  args = args or {}
  if args.surface ~= nil and type(args.surface) ~= "string" then
    return util.err_result("bad arguments")
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  local force, ferr = util.resolve_force("player")
  if ferr then
    return util.err_result(ferr)
  end

  local character, cerr = agent.ensure_agent_character(surface, force)
  if cerr then
    return util.err_result(cerr)
  end

  local radius = resolve_radius(character)
  local main = character.get_main_inventory()
  if not main then
    return util.err_result("no agent character")
  end

  local pos = character.position
  local ents = surface.find_entities_filtered({
    position = pos,
    radius = radius,
    type = "item-entity",
  })

  local picked_map = {}
  for _, ent in pairs(ents) do
    collect_pile(main, ent, picked_map)
  end

  local names = {}
  for name, _ in pairs(picked_map) do
    names[#names + 1] = name
  end
  table.sort(names)
  local picked = {}
  for _, name in ipairs(names) do
    picked[#picked + 1] = { name = name, count = picked_map[name] }
  end

  -- remaining = still-present item-entity pile count in the same radius (not leftover item count).
  local remaining = count_piles(surface, character.position, radius)

  return util.ok_result({
    picked = picked,
    remaining = remaining,
    radius = radius,
    inventory = agent.inventory_summary(character),
  })
end

return pickup_items
