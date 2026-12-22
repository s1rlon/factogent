-- Full (uncapped) inventory read for the mod-managed agent character.
-- Never spawns; never aliases the compact get_state.agent.inventory slot
-- summary or any top-N cap.

local util = require("util")
local agent = require("agent")

local inventory = {}

local INV_KEYS = {
  { key = "main", define = defines.inventory.character_main },
  { key = "guns", define = defines.inventory.character_guns },
  { key = "ammo", define = defines.inventory.character_ammo },
  { key = "armor", define = defines.inventory.character_armor },
  { key = "trash", define = defines.inventory.character_trash },
}

function inventory.run()
  -- Same surface/force lookup as get_craft_queue / get_state (never ensure/spawn).
  local surface = game.surfaces["nauvis"] or game.surfaces[1]
  local force = game.forces["player"]
  if not surface or not force then
    return util.err_result("no agent character")
  end

  local character = agent.find_agent_character(surface, force)
  if not character or not character.valid then
    return util.err_result("no agent character")
  end

  local inventories = {}
  for _, entry in ipairs(INV_KEYS) do
    inventories[entry.key] = util.inventory_contents(character.get_inventory(entry.define))
  end

  util.flog(
    "get_inventory tick="
      .. tostring(game.tick)
      .. " unit="
      .. tostring(character.unit_number)
      .. " main_distinct="
      .. tostring(inventories.main.distinct)
  )
  return util.ok_result({
    unit_number = character.unit_number,
    inventories = inventories,
  })
end

return inventory
