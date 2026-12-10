-- Mod-owned agent character: find/ensure + status snippets for tool payloads.

local util = require("util")

local agent = {}

-- Preferred spawn search: widen once if the first radius is fully blocked.
local SPAWN_RADIUS = 64
local SPAWN_RADIUS_WIDE = 256
local SPAWN_PRECISION = 1

-- Vanilla freeplay created_items fallback when freeplay remote is absent.
local FALLBACK_CREATED_ITEMS = {
  ["iron-plate"] = 8,
  ["wood"] = 1,
  ["pistol"] = 1,
  ["firearm-magazine"] = 10,
  ["burner-mining-drill"] = 1,
  ["stone-furnace"] = 1,
}

local function resolve_created_items()
  local ok, items = pcall(function()
    if remote.interfaces.freeplay and remote.interfaces.freeplay.get_created_items then
      return remote.call("freeplay", "get_created_items")
    end
    return nil
  end)
  if ok and type(items) == "table" then
    return items
  end
  return FALLBACK_CREATED_ITEMS
end

-- Create-time grant only: guns → weapon slot, ammo → ammo, else main (insert_safe spirit).
local function grant_starter_inventory(character)
  local items = resolve_created_items()
  local guns = character.get_inventory(defines.inventory.character_guns)
  local ammo = character.get_inventory(defines.inventory.character_ammo)
  local main = character.get_main_inventory()

  for name, count in pairs(items) do
    if type(name) == "string" and type(count) == "number" and count > 0 then
      local proto = prototypes.item[name]
      if proto then
        if proto.type == "gun" and guns then
          guns.insert({ name = name, count = count })
        elseif proto.type == "ammo" and ammo then
          ammo.insert({ name = name, count = count })
        elseif main then
          main.insert({ name = name, count = count })
        else
          character.insert({ name = name, count = count })
        end
      end
    end
  end
end

-- Capped main-inventory summary for tool payloads.
function agent.inventory_summary(character)
  local inv = character.get_main_inventory()
  if not inv then
    return {}
  end
  local contents = inv.get_contents()
  local rows = {}
  if contents then
    for _, stack in pairs(contents) do
      if type(stack) == "table" and stack.name then
        rows[#rows + 1] = { name = stack.name, count = stack.count or 0 }
      end
    end
  end
  table.sort(rows, function(a, b)
    return (a.count or 0) > (b.count or 0)
  end)
  local out = {}
  for i = 1, math.min(#rows, util.INV_CAP) do
    out[i] = rows[i]
  end
  return out
end

-- Capped crafting-queue snippet for get_state / craft results.
function agent.craft_queue_snippet(character)
  local items = {}
  local queue = character.crafting_queue
  if queue then
    for i = 1, math.min(#queue, util.QUEUE_CAP) do
      local q = queue[i]
      items[i] = {
        recipe = q.recipe,
        count = q.count,
        index = q.index,
      }
    end
  end
  return {
    size = character.crafting_queue_size or 0,
    progress = character.crafting_queue_progress or 0,
    items = items,
  }
end

function agent.mining_snippet(character)
  local job = storage.agent_mine
  local state = character.mining_state
  local mining = (state and state.mining) or (job ~= nil)
  if not mining then
    return nil
  end
  local out = { mining = true }
  local pos = (job and job.position) or (state and state.position)
  if pos then
    out.position = { x = pos.x, y = pos.y }
  end
  if job then
    out.name = job.name
    out.remaining_ticks = math.max(0, (job.end_tick or 0) - game.tick)
    out.duration_ticks = job.duration_ticks
  end
  return out
end

function agent.moving_snippet()
  local walk = storage.agent_walk
  local pending = storage.agent_path_request_id
  if not walk and not pending then
    return nil
  end
  local out = { moving = true }
  if walk and walk.goal then
    out.goal = { x = walk.goal.x, y = walk.goal.y }
    out.path_index = walk.index
    out.path_len = walk.path and #walk.path or 0
  elseif storage.agent_pending_move then
    out.goal = {
      x = storage.agent_pending_move.x,
      y = storage.agent_pending_move.y,
    }
    out.pathing = true
  end
  return out
end

-- Recover existing mod-owned agent character (no spawn). Never touches connected players.
function agent.find_agent_character(surface, force)
  local unit = storage.agent_character_unit_number
  if not unit then
    return nil
  end
  local surf_name = storage.agent_character_surface
  local surf = (surf_name and game.surfaces[surf_name]) or surface
  if not surf then
    return nil
  end
  local found = surf.find_entities_filtered({ name = "character", force = force })
  for _, ent in pairs(found) do
    if ent.valid and ent.unit_number == unit then
      storage.agent_character_position = { x = ent.position.x, y = ent.position.y }
      storage.agent_character_surface = surf.name
      return ent
    end
  end
  util.flog("agent character missing unit=" .. tostring(unit) .. " tick=" .. tostring(game.tick))
  return nil
end

local function resolve_spawn_position(spawn_surface, preferred)
  local pos = spawn_surface.find_non_colliding_position(
    "character",
    preferred,
    SPAWN_RADIUS,
    SPAWN_PRECISION
  )
  if pos then
    return pos
  end
  -- Widen once; if still nil, create fails with cannot spawn character (#198.4 / #225).
  return spawn_surface.find_non_colliding_position(
    "character",
    preferred,
    SPAWN_RADIUS_WIDE,
    SPAWN_PRECISION
  )
end

-- Create-if-missing mod-owned agent character. Never touches connected players.
function agent.ensure_agent_character(surface, force)
  local existing = agent.find_agent_character(surface, force)
  if existing then
    return existing
  end

  local preferred = storage.agent_character_position or { x = 0, y = 0 }
  local spawn_surface = surface
  if storage.agent_character_surface and game.surfaces[storage.agent_character_surface] then
    spawn_surface = game.surfaces[storage.agent_character_surface]
  end
  local pos = resolve_spawn_position(spawn_surface, preferred)
  if not pos then
    return nil, "cannot spawn character"
  end
  local character = spawn_surface.create_entity({
    name = "character",
    position = pos,
    force = force,
  })
  if not character or not character.valid then
    return nil, "cannot spawn character"
  end
  storage.agent_character_unit_number = character.unit_number
  storage.agent_character_surface = spawn_surface.name
  storage.agent_character_position = { x = character.position.x, y = character.position.y }
  local starters_note = "starters skipped (already granted)"
  if not storage.agent_starters_granted then
    grant_starter_inventory(character)
    storage.agent_starters_granted = true
    starters_note = "starters granted"
  end
  util.flog(
    "agent character created tick="
      .. tostring(game.tick)
      .. " unit="
      .. tostring(character.unit_number)
      .. " "
      .. starters_note
  )
  return character
end

-- World-ready ensure once per save (#225). Never call from on_load.
-- Sets agent_world_bootstrapped after the attempt so a failed spawn does not spin.
function agent.bootstrap_if_needed(surface, force)
  if storage.agent_world_bootstrapped then
    return
  end
  if not surface or not force then
    return
  end
  if agent.find_agent_character(surface, force) then
    storage.agent_world_bootstrapped = true
    return
  end
  local character, err = agent.ensure_agent_character(surface, force)
  storage.agent_world_bootstrapped = true
  if not character then
    util.flog("bootstrap ensure failed: " .. tostring(err))
  else
    util.flog(
      "bootstrap ensure ok unit="
        .. tostring(character.unit_number)
        .. " tick="
        .. tostring(game.tick)
    )
  end
end

return agent
