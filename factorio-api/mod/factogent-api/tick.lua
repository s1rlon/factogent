-- Multi-tick agent jobs: path finish + per-tick walk / mining_state / craft-stats.

local util = require("util")
local agent = require("agent")
local move = require("move")
local mine = require("mine")
local craft_stats = require("craft_stats")

local tick = {}

function tick.register()
  -- AAI-style walk: request_path + walking_state (no teleport; no AAI mod dependency).
  script.on_event(defines.events.on_script_path_request_finished, function(event)
    if storage.agent_path_request_id == nil or event.id ~= storage.agent_path_request_id then
      return
    end
    storage.agent_path_request_id = nil
    local surface = util.agent_surface()
    local force = game.forces["player"]
    local character = surface and force and agent.find_agent_character(surface, force)
    if not event.path then
      util.flog(
        "path request failed id="
          .. tostring(event.id)
          .. " try_again="
          .. tostring(event.try_again_later)
      )
      local tries = storage.agent_path_try_again or 0
      if (
        event.try_again_later
        and character
        and character.valid
        and storage.agent_pending_move
        and tries < util.PATH_TRY_AGAIN_MAX
      ) then
        -- Pathfinder asked for a retry; re-issue with the same pending goal/mine.
        storage.agent_path_try_again = tries + 1
        storage.agent_path_request_id = move.request_walk(
          character,
          surface,
          force,
          storage.agent_pending_move
        )
        return
      end
      storage.agent_pending_mine = nil
      storage.agent_pending_move = nil
      storage.agent_path_try_again = 0
      storage.agent_last_error = "unreachable"
      return
    end
    local goal = storage.agent_pending_move or { x = 0, y = 0 }
    storage.agent_pending_move = nil
    storage.agent_path_try_again = 0
    storage.agent_walk = {
      path = event.path,
      index = 1,
      goal = goal,
    }
    util.flog("path ok waypoints=" .. tostring(#event.path))
    if character and character.valid and #event.path == 0 then
      storage.agent_walk = nil
      mine.try_start_pending_mine(character, surface)
    end
  end)

  script.on_event(defines.events.on_tick, function()
    -- Characterless loads: one-shot world-ready ensure (not in on_load; #225).
    -- Mid-session destroy leaves agent_world_bootstrapped set → no tick auto-respawn.
    if not storage.agent_world_bootstrapped then
      agent.bootstrap_if_needed(util.agent_surface(), game.forces["player"])
    end

    local craft_watch = craft_stats.is_armed()
    -- Early out when no agent jobs (avoid work every tick before character exists).
    if (
      not storage.agent_walk
      and not storage.agent_mine
      and not storage.agent_path_request_id
      and not craft_watch
    ) then
      return
    end
    local surface = util.agent_surface()
    local force = game.forces["player"]
    if not surface or not force then
      if craft_watch then
        craft_stats.clear()
      end
      return
    end
    local character = agent.find_agent_character(surface, force)
    if not character or not character.valid then
      -- Missing/invalid character: drop craft watch so we do not spin (#198 caution).
      if craft_watch then
        craft_stats.clear()
      end
      return
    end

    -- Credit force item production stats for completed agent hand-crafts (#235).
    if craft_watch then
      craft_stats.tick(character, force, surface)
    end

    -- Walk along path (unattached character keeps walking_state until cleared).
    local walk = storage.agent_walk
    if walk and walk.path then
      local idx = walk.index or 1
      if idx > #walk.path then
        move.stop_walking(character)
        storage.agent_walk = nil
        storage.agent_character_position = { x = character.position.x, y = character.position.y }
        mine.try_start_pending_mine(character, surface)
      else
        local wp = walk.path[idx].position
        if util.dist2(character.position, wp) <= (util.WALK_WAYPOINT_EPS * util.WALK_WAYPOINT_EPS) then
          walk.index = idx + 1
        else
          character.walking_state = {
            walking = true,
            direction = util.direction_toward(character.position, wp),
          }
        end
      end
    end

    -- Drive progressive mining_state until duration elapses.
    local job = storage.agent_mine
    if job then
      if game.tick >= job.end_tick then
        mine.stop_mining(character)
        storage.agent_character_position = { x = character.position.x, y = character.position.y }
        util.flog("mine duration complete tick=" .. tostring(game.tick))
      else
        character.update_selected_entity(job.position)
        character.mining_state = { mining = true, position = job.position }
      end
    end
  end)
end

return tick
