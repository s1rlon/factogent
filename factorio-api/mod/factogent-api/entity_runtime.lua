-- Shared runtime entity helpers (#505). recipe_name(ent) is the single
-- recipe extraction used by observe today; get_entity (#771) will extend
-- this module with live machine runtime state (inventories, progress, …).

local entity_runtime = {}

--- Current recipe name of a crafting machine (assembling machine, furnace,
--- rocket silo, chem plant, foundry, …) or a crafting-machine ghost, else
--- nil. Dot-call get_recipe() inside pcall: unsupported entity types and
--- engine errors surface as nil, never as a scan failure (#505).
function entity_runtime.recipe_name(ent)
  if not ent or not ent.valid then
    return nil
  end
  local ok_get, recipe = pcall(function()
    return ent.get_recipe()
  end)
  if not ok_get or recipe == nil then
    return nil
  end
  local ok_name, name = pcall(function()
    return recipe.name
  end)
  if not ok_name or type(name) ~= "string" then
    return nil
  end
  return name
end

return entity_runtime