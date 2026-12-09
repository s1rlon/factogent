-- Full (uncapped) inventory read for the mod-managed agent character.
-- Never spawns; never aliases agent.inventory_summary or any top-N cap.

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

local function full_contents(inv)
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
    inventories[entry.key] = full_contents(character.get_inventory(entry.define))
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
    tick = game.tick,
    inventories = inventories,
  })
end

return inventory
