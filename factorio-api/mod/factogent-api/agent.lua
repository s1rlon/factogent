-- Connected player Clanker: find/ensure + status snippets for tool payloads.
-- Actor SoT is game.get_player("Clanker") (connected + character), not orphan create_entity.

local util = require("util")

local agent = {}

-- Exact multiplayer username for the AI actor (ops client service-username).
agent.CLANKER_NAME = "Clanker"
-- Documented ensure error when the Clanker client is missing/disconnected.
agent.CLANKER_NOT_CONNECTED = "Clanker not connected"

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

local function sync_character_storage(character)
  if not character or not character.valid then
    return
  end
  storage.agent_character_unit_number = character.unit_number
  storage.agent_character_surface = character.surface and character.surface.name or nil
  storage.agent_character_position = { x = character.position.x, y = character.position.y }
end

--- Connected LuaPlayer named Clanker, or nil.
function agent.get_clanker_player()
  local player = game.get_player(agent.CLANKER_NAME)
  if player and player.valid and player.connected then
    return player
  end
  return nil
end

local function configure_clanker_player(player)
  if not player or not player.valid then
    return
  end
  player.show_on_map = true
end

-- Destroy a legacy mod-owned orphan character (pre-Clanker actor) once.
function agent.destroy_legacy_orphan(keep_character)
  local unit = storage.agent_character_unit_number
  if not unit then
    return
  end
  local keep_unit = keep_character and keep_character.valid and keep_character.unit_number or nil
  if keep_unit and keep_unit == unit then
    return
  end
  local surf_name = storage.agent_character_surface
  local surf = surf_name and game.surfaces[surf_name]
  if not surf then
    surf = game.surfaces["nauvis"] or game.surfaces[1]
  end
  if not surf then
    return
  end
  local force = game.forces["player"]
  local found = surf.find_entities_filtered({ name = "character", force = force })
  for _, ent in pairs(found) do
    if ent.valid and ent.unit_number == unit then
      -- Never destroy Clanker's (or any connected player's) attached character.
      local associated = ent.player
      if associated and associated.valid then
        util.flog(
          "skip orphan destroy; character owned by player="
            .. tostring(associated.name)
            .. " unit="
            .. tostring(unit)
        )
        return
      end
      util.flog("destroying legacy orphan character unit=" .. tostring(unit))
      ent.destroy()
      return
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

-- Resolve Clanker's character (no spawn). Never drives any other connected player.
function agent.find_agent_character(surface, force)
  local player = agent.get_clanker_player()
  if not player then
    return nil
  end
  configure_clanker_player(player)
  local character = player.character
  if character and character.valid then
    sync_character_storage(character)
    return character
  end
  return nil
end

-- Ensure Clanker is connected with a character. No orphan create_entity path.
function agent.ensure_agent_character(surface, force)
  local player = agent.get_clanker_player()
  if not player then
    return nil, agent.CLANKER_NOT_CONNECTED
  end
  configure_clanker_player(player)

  local existing = player.character
  if existing and existing.valid then
    sync_character_storage(existing)
    agent.destroy_legacy_orphan(existing)
    return existing
  end

  local ok = player.create_character()
  local character = player.character
  if not ok or not character or not character.valid then
    util.flog("Clanker create_character failed tick=" .. tostring(game.tick))
    return nil, "cannot spawn character"
  end

  sync_character_storage(character)
  agent.destroy_legacy_orphan(character)

  local starters_note = "starters skipped (already granted)"
  if not storage.agent_starters_granted then
    grant_starter_inventory(character)
    storage.agent_starters_granted = true
    starters_note = "starters granted"
  end
  util.flog(
    "Clanker character created tick="
      .. tostring(game.tick)
      .. " unit="
      .. tostring(character.unit_number)
      .. " "
      .. starters_note
  )
  return character
end

-- Sync when Clanker is already present; otherwise wait (no orphan spawn). Never call from on_load.
function agent.bootstrap_if_needed(surface, force)
  if storage.agent_world_bootstrapped then
    return
  end
  local player = agent.get_clanker_player()
  if not player then
    -- Wait for Clanker client join; do not mark bootstrapped or spawn an orphan.
    return
  end
  configure_clanker_player(player)
  local character = player.character
  if character and character.valid then
    sync_character_storage(character)
    agent.destroy_legacy_orphan(character)
    storage.agent_world_bootstrapped = true
    util.flog(
      "bootstrap Clanker present unit="
        .. tostring(character.unit_number)
        .. " tick="
        .. tostring(game.tick)
    )
    return
  end
  local created, err = agent.ensure_agent_character(surface, force)
  if created then
    storage.agent_world_bootstrapped = true
    util.flog(
      "bootstrap Clanker ensure ok unit="
        .. tostring(created.unit_number)
        .. " tick="
        .. tostring(game.tick)
    )
  else
    util.flog("bootstrap Clanker ensure failed: " .. tostring(err))
  end
end

-- on_player_joined_game: map blip + orphan cleanup when Clanker connects.
function agent.on_player_joined(player)
  if not player or not player.valid then
    return
  end
  if player.name ~= agent.CLANKER_NAME then
    return
  end
  configure_clanker_player(player)
  local character = player.character
  if character and character.valid then
    sync_character_storage(character)
    agent.destroy_legacy_orphan(character)
  end
  -- Allow bootstrap to complete on next tick / immediate ensure path.
  if not storage.agent_world_bootstrapped then
    local surface = game.surfaces["nauvis"] or game.surfaces[1]
    agent.bootstrap_if_needed(surface, game.forces["player"])
  end
  util.flog("Clanker joined show_on_map tick=" .. tostring(game.tick))
end

return agent
