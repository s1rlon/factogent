-- Multi-tick agent jobs: path finish + per-tick walk / mining_state / craft-stats.

local util = require("util")
local agent = require("agent")
local move = require("move")
local mine = require("mine")
local craft_stats = require("craft_stats")
local milestone_snapshot = require("milestone_snapshot")

local tick = {}

local function walk_mark_progress(walk, character)
  walk.last_progress_tick = game.tick
  walk.last_progress_pos = { x = character.position.x, y = character.position.y }
end

local function walk_has_progress(walk, character)
  local last = walk.last_progress_pos
  if not last then
    return true
  end
  local eps = util.WALK_PROGRESS_EPS
  return util.dist2(character.position, last) > (eps * eps)
end

function tick.register()
  -- AAI-style walk: request_path + walking_state (no travel teleport; no AAI mod).
  -- Path-start ≤2-tile micro-unstick lives in move.request_walk (#626).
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
      -- Cliff-pocket: name cliffs + at most one bounded walk escape (#630).
      local cliffs_near = (
        character
        and character.valid
        and move.has_nearby_cliffs(character, surface)
      )
      if (
        cliffs_near
        and character
        and character.valid
        and not storage.agent_cliff_escape_attempted
      ) then
        local escape = move.find_cliff_escape_stand(character, surface)
        if escape then
          storage.agent_cliff_escape_attempted = true
          storage.agent_path_try_again = 0
          storage.agent_pending_mine = nil
          storage.agent_pending_move = escape
          storage.agent_path_request_id = move.request_walk(
            character,
            surface,
            force,
            escape
          )
          util.flog(
            "cliff escape repath id="
              .. tostring(storage.agent_path_request_id)
              .. " stand="
              .. tostring(escape.x)
              .. ","
              .. tostring(escape.y)
          )
          return
        end
      end
      -- Wedged between nearby buildings/blockers (#949): when path_start_is_clear
      -- passed in a narrow gap but request_path failed, try one ≤2-tile micro-unstick
      -- to a clearer stand and retry the original goal before giving up.
      if (
        not cliffs_near
        and not storage.agent_cliff_escape_attempted
        and character
        and character.valid
        and storage.agent_pending_move
        and not storage.agent_wedged_unstick_attempted
      ) then
        if move.ensure_pathable_start(character, surface, true) then
          storage.agent_wedged_unstick_attempted = true
          storage.agent_path_try_again = 0
          local retry_goal = storage.agent_pending_move
          storage.agent_path_request_id = move.request_walk(
            character,
            surface,
            force,
            retry_goal
          )
          util.flog(
            "wedged unstick repath id="
              .. tostring(storage.agent_path_request_id)
              .. " goal="
              .. tostring(retry_goal.x)
              .. ","
              .. tostring(retry_goal.y)
          )
          return
        end
      end
      local named_cliffs = cliffs_near or storage.agent_cliff_escape_attempted
      storage.agent_pending_mine = nil
      storage.agent_pending_move = nil
      storage.agent_path_try_again = 0
      storage.agent_cliff_escape_attempted = nil
      storage.agent_wedged_unstick_attempted = nil
      if named_cliffs then
        storage.agent_last_error = move.UNREACHABLE_CLIFFS
      else
        local wedged_err = move.wedged_unreachable_error(character, surface)
        if wedged_err then
          storage.agent_last_error = wedged_err
        else
          storage.agent_last_error = "unreachable"
        end
      end
      return
    end
    local goal = storage.agent_pending_move or { x = 0, y = 0 }
    storage.agent_pending_move = nil
    storage.agent_path_try_again = 0
    storage.agent_cliff_escape_attempted = nil
    storage.agent_wedged_unstick_attempted = nil
    storage.agent_walk = {
      path = event.path,
      index = 1,
      goal = goal,
    }
    if character and character.valid then
      walk_mark_progress(storage.agent_walk, character)
    else
      storage.agent_walk.last_progress_tick = game.tick
    end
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
    local has_jobs = (
      storage.agent_walk
      or storage.agent_mine
      or storage.agent_path_request_id
      or storage.agent_pending_move
      or storage.agent_pending_mine
    )
    local surface = util.agent_surface()
    local force = game.forces["player"]
    -- Early out when no agent jobs (avoid work every tick before character exists).
    -- Still allow throttled chart-tag + orphan vision chart while idle (#341 / #366).
    local has_character = surface and force and storage.agent_character_unit_number
    local tag_due = (
      has_character
      and (game.tick - (storage.agent_chart_tag_last_sync_tick or 0) >= 30)
    )
    local vision_due = (
      has_character
      and (game.tick - (storage.agent_vision_chart_last_tick or 0) >= 30)
    )
    if not has_jobs and not craft_watch then
      if tag_due or vision_due then
        local idle_character = agent.find_agent_character(surface, force)
        if idle_character and idle_character.valid then
          if vision_due then
            agent.maybe_chart_vision(idle_character, force)
          end
          if tag_due then
            agent.maybe_sync_chart_tag(idle_character, force)
          end
        end
      end
      return
    end
    if not surface or not force then
      if craft_watch then
        craft_stats.clear()
      end
      return
    end
    local character = agent.find_agent_character(surface, force)
    if not character or not character.valid then
      -- Missing/invalid character with in-flight jobs: clear once, stop flog spam (#198).
      if has_jobs then
        move.cancel_jobs(nil)
        storage.agent_last_error = "no agent character"
      end
      if craft_watch then
        craft_stats.clear()
      end
      return
    end

    -- Credit force item production stats for completed agent hand-crafts (#235).
    if craft_watch then
      craft_stats.tick(character, force, surface)
    end

    if vision_due then
      agent.maybe_chart_vision(character, force)
    end
    if tag_due then
      agent.maybe_sync_chart_tag(character, force)
    end

    -- Walk along path (unattached character keeps walking_state until cleared).
    local walk = storage.agent_walk
    if walk and walk.path then
      local idx = walk.index or 1
      if idx > #walk.path then
        move.stop_walking(character)
        storage.agent_walk = nil
        storage.agent_character_position = { x = character.position.x, y = character.position.y }
        agent.chart_vision(character, force)
        agent.sync_chart_tag(character, force)
        mine.try_start_pending_mine(character, surface)
      else
        local progressed = false
        local wp = walk.path[idx].position
        if util.dist2(character.position, wp) <= (util.WALK_WAYPOINT_EPS * util.WALK_WAYPOINT_EPS) then
          walk.index = idx + 1
          progressed = true
        else
          character.walking_state = {
            walking = true,
            direction = util.direction_toward(character.position, wp),
          }
          if walk_has_progress(walk, character) then
            progressed = true
          end
        end
        if progressed then
          walk_mark_progress(walk, character)
        else
          local last_tick = walk.last_progress_tick or game.tick
          if game.tick - last_tick >= util.WALK_STUCK_TICKS then
            move.stop_walking(character)
            storage.agent_walk = nil
            storage.agent_pending_mine = nil
            -- Named stuck when a local collider is nearby (#642); bare stuck fallback.
            storage.agent_last_error = move.stuck_last_error(character, surface)
            util.flog(
              "walk stuck tick="
                .. tostring(game.tick)
                .. " err="
                .. tostring(storage.agent_last_error)
            )
          end
        end
      end
    end

    -- Drive progressive mining_state until duration elapses; verify target each tick (#198).
    local job = storage.agent_mine
    if job then
      if game.tick >= job.end_tick then
        mine.stop_mining(character)
        storage.agent_character_position = { x = character.position.x, y = character.position.y }
        util.flog("mine duration complete tick=" .. tostring(game.tick))
      else
        local target = mine.find_job_target(surface, job)
        if not target or not target.valid then
          -- Depleted / felled mid-job is success (wood/ore already looted). Do not
          -- set last_error=no resource — that thrash signal made agents remine
          -- unminable *-stump corpses after an honest tree fell (#474 / #390).
          mine.stop_mining(character)
          storage.agent_character_position = { x = character.position.x, y = character.position.y }
          util.flog("mine target depleted tick=" .. tostring(game.tick))
        elseif not character.can_reach_entity(target) then
          mine.stop_mining(character)
          storage.agent_last_error = "out of range"
          util.flog("mine target out of range tick=" .. tostring(game.tick))
        else
          local pos = mine.select_mining_target(character, target)
          job.position = pos
        end
      end
    end
  end)

  -- #873 peak-1m sampler: latch the last watched {items, surfaces} into the
  -- milestone peak storage every 10s (600 ticks) so a peak reached between
  -- get_milestones calls survives a belt back-up. No-op while nothing is
  -- watched; never spawns the agent character (storage-only high-water
  -- marks; milestone_snapshot.sample_peaks guards every path).
  script.on_nth_tick(600, function()
    local ok, err = pcall(milestone_snapshot.sample_peaks)
    if not ok then
      util.flog("milestone peak sample error: " .. tostring(err))
    end
  end)
end

return tick
