-- Character-centered F-like ground item pickup (#582).
-- Sync collect of item-entity piles within item_pickup_distance; no mining_state.

local util = require("util")
local agent = require("agent")
local ground_items = require("ground_items")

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
    ground_items.collect_pile(main, ent, picked_map)
  end

  local picked = ground_items.sorted_picked(picked_map)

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
