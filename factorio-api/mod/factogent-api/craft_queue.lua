-- Full (uncapped) crafting-queue read for the mod-managed agent character.
-- Never spawns; never aliases agent.craft_queue_snippet or any first-N bound.

local util = require("util")
local agent = require("agent")

local craft_queue = {}

function craft_queue.run()
  -- Same surface/force lookup as get_state (no surface arg; never ensure/spawn).
  local surface = game.surfaces["nauvis"] or game.surfaces[1]
  local force = game.forces["player"]
  if not surface or not force then
    return util.err_result("no agent character")
  end

  local character = agent.find_agent_character(surface, force)
  if not character or not character.valid then
    return util.err_result("no agent character")
  end

  local items = {}
  local total_count = 0
  local entries = 0
  local queue = character.crafting_queue
  if queue then
    entries = #queue
    for i = 1, entries do
      local q = queue[i]
      local count = q.count or 0
      items[i] = {
        index = q.index,
        recipe = q.recipe,
        count = count,
        prerequisite = q.prerequisite,
      }
      total_count = total_count + count
    end
  end

  util.flog(
    "get_craft_queue tick="
      .. tostring(game.tick)
      .. " entries="
      .. tostring(entries)
  )
  return util.ok_result({
    entries = entries,
    size = character.crafting_queue_size or 0,
    progress = character.crafting_queue_progress or 0,
    total_count = total_count,
    items = items,
  })
end

return craft_queue
