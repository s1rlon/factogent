-- Time-gated mining_state; optional nested move delegates to shared walk; never teleports.
-- Duration unit: seconds (default 10 tree-safe, max 30). No amount= loot knob.
-- Trees: caller duration below default is raised to MINE_DURATION_DEFAULT (#474).
-- Stump corpses (*-stump) are not minable — remine after a fell is expected no resource.
-- Mid-job deplete/fell clears the job without last_error (success, not thrash).

local util = require("util")
local agent = require("agent")
local move = require("move")
local entity_inventory = require("entity_inventory")

local mine = {}

function mine.stop_mining(character)
  if character and character.valid then
    character.mining_state = { mining = false }
  end
  storage.agent_mine = nil
end

local function job_candidate_ok(ent, job)
  if not ent.valid or ent.name == "character" then
    return false
  end
  if job.name and job.name ~= "" and ent.name ~= job.name then
    return false
  end
  local props = ent.prototype and ent.prototype.mineable_properties
  local minable = props and props.minable
  return minable or ent.type == "resource"
end

-- Resolve an in-flight mine job. Prefer unit_number when present (anti-stale).
-- Nil unit_number (resources / trees / item-on-ground on 2.1.25): name + tight
-- area around last job.position — never map-wide, never blind position alone (#319).
function mine.find_job_target(surface, job)
  if not surface or not job then
    return nil
  end

  if job.unit_number ~= nil then
    local filter = {}
    if job.name and job.name ~= "" then
      filter.name = job.name
    end
    if job.position then
      local px = job.position.x
      local py = job.position.y
      -- Search a small box around the last known tile; unit_number is the SoT.
      filter.area = {
        { px - util.MINE_RADIUS * 4, py - util.MINE_RADIUS * 4 },
        { px + util.MINE_RADIUS * 4, py + util.MINE_RADIUS * 4 },
      }
    end
    local ents = surface.find_entities_filtered(filter)
    for _, ent in pairs(ents) do
      if ent.valid and ent.unit_number == job.unit_number then
        if job.name and job.name ~= "" and ent.name ~= job.name then
          return nil
        end
        return ent
      end
    end
    return nil
  end

  if not job.position then
    return nil
  end
  local px = job.position.x
  local py = job.position.y
  local filter = {
    area = {
      { px - util.MINE_RADIUS, py - util.MINE_RADIUS },
      { px + util.MINE_RADIUS, py + util.MINE_RADIUS },
    },
  }
  if job.name and job.name ~= "" then
    filter.name = job.name
  end
  local ents = surface.find_entities_filtered(filter)
  local best
  local best_d2
  for _, ent in pairs(ents) do
    if job_candidate_ok(ent, job) then
      local dx = ent.position.x - px
      local dy = ent.position.y - py
      local d2 = dx * dx + dy * dy
      if not best_d2 or d2 < best_d2 then
        best = ent
        best_d2 = d2
      end
    end
  end
  return best
end

function mine.find_mine_target(surface, x, y, name_filter)
  local area = {
    { x - util.MINE_RADIUS, y - util.MINE_RADIUS },
    { x + util.MINE_RADIUS, y + util.MINE_RADIUS },
  }
  local filter = { area = area }
  if name_filter and name_filter ~= "" then
    filter.name = name_filter
  end
  local ents = surface.find_entities_filtered(filter)
  local best
  local best_d2
  for _, ent in pairs(ents) do
    if ent.valid and ent.name ~= "character" then
      local props = ent.prototype and ent.prototype.mineable_properties
      local minable = props and props.minable
      if minable or ent.type == "resource" then
        local dx = ent.position.x - x
        local dy = ent.position.y - y
        local d2 = dx * dx + dy * dy
        if not best_d2 or d2 < best_d2 then
          best = ent
          best_d2 = d2
        end
      end
    end
  end
  if not best then
    return nil
  end
  -- Pile/resource stay so the #575 covering_building guard still runs.
  if best.type == "item-entity" or best.type == "resource" then
    return best
  end
  -- If a building covers the aim and the nearest minable does not,
  -- use the same entity get_entity returns (#971).
  local near, _, covered =
    entity_inventory.scan_aim(surface, x, y, name_filter)
  if covered and not entity_inventory.covers(best, x, y) then
    local target = near.target
    if target and target.valid then
      local props = target.prototype
        and target.prototype.mineable_properties
      local minable = props and props.minable
      if minable or target.type == "resource" then
        return target
      end
    end
  end
  return best
end

-- Types that never "cover" a pile/resource for #575 (not accidental building pickup).
local COVER_SKIP_TYPES = {
  character = true,
  ["item-entity"] = true,
  resource = true,
  tree = true,
  corpse = true,
  ["entity-ghost"] = true,
  ["tile-ghost"] = true,
}

--- Player-force building whose collision contains a pile/resource target (#575).
--- Uses engine position filter (collision truth) — not hand-rolled relative boxes.
function mine.covering_building(surface, force, target)
  if not surface or not force or not target or not target.valid then
    return nil
  end
  local ttype = target.type
  if ttype ~= "item-entity" and ttype ~= "resource" then
    return nil
  end
  local ents = surface.find_entities_filtered({
    position = target.position,
    force = force,
  })
  for _, ent in pairs(ents) do
    if ent.valid and ent ~= target then
      local et = ent.type
      if type(et) == "string" and not COVER_SKIP_TYPES[et] then
        return ent
      end
    end
  end
  return nil
end

function mine.cover_reject_error(cover)
  local cname = cover and cover.name
  if type(cname) == "string" and cname ~= "" then
    return "blocked by entity (" .. cname .. ")"
  end
  return "blocked by entity"
end

--- Pin progressive mine to the resolved LuaEntity (#632).
--- Position-only neighbor pick is unsafe in dense stands.
function mine.select_mining_target(character, target)
  local pos = { x = target.position.x, y = target.position.y }
  character.selected = target
  character.mining_state = { mining = true, position = pos }
  return pos
end

function mine.start_mining_job(character, target, duration_ticks)
  local tname = target.name
  local tx = target.position.x
  local ty = target.position.y
  local pos = mine.select_mining_target(character, target)
  storage.agent_mine = {
    end_tick = game.tick + duration_ticks,
    duration_ticks = duration_ticks,
    name = tname,
    position = pos,
    unit_number = target.unit_number,
  }
  util.flog(
    "mine start name="
      .. tname
      .. " x="
      .. tostring(tx)
      .. " y="
      .. tostring(ty)
      .. " ticks="
      .. tostring(duration_ticks)
      .. " unit="
      .. tostring(character.unit_number)
  )
  return {
    status = "mining",
    name = tname,
    position = pos,
    duration_ticks = duration_ticks,
    remaining_ticks = duration_ticks,
    mining = agent.mining_snippet(character),
  }
end

function mine.try_start_pending_mine(character, surface)
  local pending = storage.agent_pending_mine
  if not pending then
    return
  end
  storage.agent_pending_mine = nil
  local target = mine.find_mine_target(surface, pending.x, pending.y, pending.name)
  if not target then
    storage.agent_last_error = "no resource"
    util.flog("mine after move: no resource")
    return
  end
  local cover = mine.covering_building(surface, character.force, target)
  if cover then
    local err = mine.cover_reject_error(cover)
    storage.agent_last_error = err
    util.flog("mine after move: " .. err)
    return
  end
  if not character.can_reach_entity(target) then
    storage.agent_last_error = "out of range"
    util.flog("mine after move: out of range")
    return
  end
  mine.start_mining_job(character, target, pending.duration_ticks)
end

function mine.run(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end
  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return util.err_result("bad arguments")
  end
  -- Prototype name only — type ids like "tree" throw in find_entities_filtered (#390).
  if name_filter and name_filter ~= "" and not prototypes.entity[name_filter] then
    return util.err_result("unknown entity (use prototype e.g. tree-07; see observe)")
  end

  local duration = args.duration
  if duration == nil then
    duration = util.MINE_DURATION_DEFAULT
  end
  if type(duration) ~= "number" then
    return util.err_result("bad arguments")
  end
  duration = math.min(math.max(duration, 0.05), util.MINE_DURATION_MAX)
  local duration_ticks = math.max(1, math.floor(duration * 60 + 0.5))

  local move_arg = args.move
  if move_arg ~= nil then
    if type(move_arg) ~= "table" or type(move_arg.x) ~= "number" or type(move_arg.y) ~= "number" then
      return util.err_result("bad arguments")
    end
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

  -- Nested walk goal: validate before cancel so a bad destination does not abort
  -- in-flight work (shared helper with factogent.move — #321).
  local walk_goal = nil
  if move_arg then
    walk_goal = { x = move_arg.x, y = move_arg.y }
    if not move.validate_goal(surface, walk_goal, character) then
      return util.err_result("invalid destination")
    end
  end

  -- Cancel prior walk/mine jobs for a fresh command (shared with factogent.move).
  move.cancel_jobs(character)

  local target = mine.find_mine_target(surface, x, y, name_filter)
  if not target then
    return util.err_result("no resource")
  end

  -- Cover reject (#575): pile/resource under a player-force building → sync error.
  -- Intentional building pickup (find target is the building) skips this path.
  local cover = mine.covering_building(surface, force, target)
  if cover then
    return util.err_result(mine.cover_reject_error(cover))
  end

  -- Tree-safe floor: explicit short duration still mid-fells into *-stump (#474).
  if target.type == "tree" and duration < util.MINE_DURATION_DEFAULT then
    duration = util.MINE_DURATION_DEFAULT
    duration_ticks = math.max(1, math.floor(duration * 60 + 0.5))
  end

  local tname = target.name
  local tpos = { x = target.position.x, y = target.position.y }

  if walk_goal and not move.is_already_there(character, walk_goal) then
    -- Nested mine.move is a compatibility shim over shared walk (durable UX: MCP move).
    -- Already-there (#389): skip fake path; fall through to in-range mine start.
    storage.agent_pending_mine = {
      x = x,
      y = y,
      name = name_filter,
      duration_ticks = duration_ticks,
    }
    move.begin_walk(character, surface, force, walk_goal)
    return util.ok_result({
      status = "moving",
      name = tname,
      position = tpos,
      move = walk_goal,
      duration = duration,
      duration_ticks = duration_ticks,
      moving = agent.moving_snippet(),
    })
  end

  if not character.can_reach_entity(target) then
    return util.err_result("out of range")
  end

  return util.ok_result(mine.start_mining_job(character, target, duration_ticks))
end

return mine
