-- Set or clear recipe on a reachable player-force assembling-machine (#253).
-- Furnaces / other entities → not assembling-machine (Factorio 2.1 AssemblingMachine-only).

local util = require("util")
local agent = require("agent")
local entity_inventory = require("entity_inventory")

local set_recipe = {}

local function recipe_fits_machine(entity, proto)
  local cats = entity.prototype and entity.prototype.crafting_categories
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

local function return_removed_items(character, entity, removed)
  local out = {}
  if not removed then
    return out
  end
  local main = character.get_main_inventory()
  local surface = entity.surface
  local pos = entity.position
  for _, entry in pairs(removed) do
    local name = entry.name
    local count = entry.count
    if type(name) == "string" and type(count) == "number" and count > 0 then
      local stack = { name = name, count = count }
      if type(entry.quality) == "string" and entry.quality ~= "" then
        stack.quality = entry.quality
      end
      local inserted = 0
      if main then
        inserted = main.insert(stack) or 0
      end
      local remainder = count - inserted
      if remainder > 0 and surface then
        local spill = { name = name, count = remainder }
        if stack.quality then
          spill.quality = stack.quality
        end
        surface.spill_item_stack({
          position = pos,
          stack = spill,
          enable_looted = false,
          force = entity.force,
          allow_belts = false,
        })
      end
      out[#out + 1] = { name = name, count = count }
    end
  end
  return out
end

local function current_recipe_name(entity)
  local recipe = entity.get_recipe()
  if recipe then
    return recipe.name
  end
  return nil
end

function set_recipe.run(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end

  local recipe_arg = args.recipe
  if recipe_arg ~= nil and type(recipe_arg) ~= "string" then
    return util.err_result("bad arguments")
  end

  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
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

  -- Fail closed on the SEED chunk before lookup (#966).
  if entity_inventory.aim_uncharted(force, surface, x, y) then
    return util.err_result("uncharted")
  end

  local entity, blocker =
    entity_inventory.find_entity_target(surface, x, y, name_filter)
  if not entity then
    return util.err_result(
      entity_inventory.no_entity_error(force, surface, blocker)
    )
  end

  -- Aim box can cross a chunk edge: re-gate the entity's own chunk
  -- before wrong force / reach.
  if entity_inventory.aim_uncharted(
    force, surface, entity.position.x, entity.position.y
  ) then
    return util.err_result("uncharted")
  end

  if entity.force ~= character.force then
    return util.err_result("wrong force")
  end

  if not character.can_reach_entity(entity) then
    return util.err_result("out of range")
  end

  if entity.type ~= "assembling-machine" then
    return util.err_result("not assembling-machine")
  end

  local clear = recipe_arg == nil or recipe_arg == ""
  local removed_payload = {}

  if clear then
    local ok_call, removed_or_err = pcall(function()
      return entity.set_recipe(nil)
    end)
    if not ok_call then
      util.flog("set_recipe clear pcall: " .. tostring(removed_or_err))
      return util.err_result("cannot set recipe")
    end
    removed_payload = return_removed_items(character, entity, removed_or_err)
    util.flog(
      "set_recipe clear name="
        .. entity.name
        .. " unit="
        .. tostring(entity.unit_number)
    )
    local payload = {
      name = entity.name,
      position = { x = entity.position.x, y = entity.position.y },
      unit_number = entity.unit_number,
      recipe = nil,
    }
    if #removed_payload > 0 then
      payload.removed = removed_payload
    end
    return util.ok_result(payload)
  end

  local proto = prototypes.recipe[recipe_arg]
  if not proto then
    return util.err_result("unknown recipe")
  end

  local force_recipe = force.recipes[recipe_arg]
  if not force_recipe or force_recipe.enabled ~= true then
    return util.err_result("recipe locked")
  end

  if entity.recipe_locked then
    return util.err_result("cannot set recipe")
  end

  if not recipe_fits_machine(entity, proto) then
    return util.err_result("cannot set recipe")
  end

  local ok_call, removed_or_err = pcall(function()
    return entity.set_recipe(recipe_arg)
  end)
  if not ok_call then
    util.flog("set_recipe set pcall: " .. tostring(removed_or_err))
    return util.err_result("cannot set recipe")
  end

  local applied = current_recipe_name(entity)
  if applied ~= recipe_arg then
    return util.err_result("cannot set recipe")
  end

  removed_payload = return_removed_items(character, entity, removed_or_err)
  util.flog(
    "set_recipe recipe="
      .. recipe_arg
      .. " name="
      .. entity.name
      .. " unit="
      .. tostring(entity.unit_number)
  )
  local payload = {
    name = entity.name,
    position = { x = entity.position.x, y = entity.position.y },
    unit_number = entity.unit_number,
    recipe = applied,
  }
  if #removed_payload > 0 then
    payload.removed = removed_payload
  end
  return util.ok_result(payload)
end

return set_recipe
