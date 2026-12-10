-- Queue real crafts via begin_crafting (game time / ingredients).
-- Error taxonomy (#227): unknown recipe → recipe locked → not hand-craftable
-- → missing ingredients (true shortage only).

local util = require("util")
local agent = require("agent")
local craft_stats = require("craft_stats")

local craft = {}

local function has_fluid(entries)
  if not entries then
    return false
  end
  for _, entry in pairs(entries) do
    if entry.type == "fluid" then
      return true
    end
  end
  return false
end

-- Character can hand-craft when category matches, no fluids, and force allows it.
local function is_hand_craftable(character, force, recipe_name, proto)
  if force.get_hand_crafting_disabled_for_recipe(recipe_name) then
    return false
  end
  if has_fluid(proto.ingredients) or has_fluid(proto.products) then
    return false
  end
  local cats = character.prototype.crafting_categories
  if not cats then
    return false
  end
  for cat, _ in pairs(cats) do
    if proto.has_category(cat) then
      return true
    end
  end
  return false
end

function craft.run(args)
  local recipe = args.recipe
  if type(recipe) ~= "string" or recipe == "" then
    return util.err_result("bad arguments")
  end
  local count = args.count or 1
  if type(count) ~= "number" then
    return util.err_result("bad arguments")
  end
  count = math.floor(count)
  count = math.min(math.max(count, 1), util.CRAFT_COUNT_MAX)

  local proto = prototypes.recipe[recipe]
  if not proto then
    return util.err_result("unknown recipe")
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end
  local force, ferr = util.resolve_force(nil)
  if ferr then
    return util.err_result(ferr)
  end

  local force_recipe = force.recipes[recipe]
  if not force_recipe or force_recipe.enabled ~= true then
    return util.err_result("recipe locked")
  end

  local character, cerr = agent.ensure_agent_character(surface, force)
  if cerr then
    return util.err_result(cerr)
  end

  if not is_hand_craftable(character, force, recipe, proto) then
    return util.err_result("not hand-craftable")
  end

  local can = character.get_craftable_count(recipe)
  if can < 1 then
    return util.err_result("missing ingredients")
  end

  local queued = character.begin_crafting({ recipe = recipe, count = count, silent = true })
  if not queued or queued < 1 then
    return util.err_result("missing ingredients")
  end

  -- Arm tick watch so completed crafts credit force item production stats (#235).
  craft_stats.arm(character, force, surface)

  util.flog(
    "craft recipe="
      .. recipe
      .. " queued="
      .. tostring(queued)
      .. " unit="
      .. tostring(character.unit_number)
  )
  return util.ok_result({
    recipe = recipe,
    queued = queued,
    inventory = agent.inventory_summary(character),
    crafting_queue = agent.craft_queue_snippet(character),
  })
end

return craft
