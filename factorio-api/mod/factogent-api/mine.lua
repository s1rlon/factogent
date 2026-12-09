-- Time-gated mining_state; optional AAI-style move; never teleports.
-- Duration unit: seconds (default 1, max 30). No amount= loot knob.

local util = require("util")
local agent = require("agent")

local mine = {}

function mine.stop_walking(character)
  if character and character.valid then
    character.walking_state = { walking = false, direction = defines.direction.north }
  end
end

function mine.stop_mining(character)
  if character and character.valid then
    character.mining_state = { mining = false }
  end
  storage.agent_mine = nil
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
  return best
end

function mine.start_mining_job(character, target, duration_ticks)
  local tname = target.name
  local tx = target.position.x
  local ty = target.position.y
  local pos = { x = tx, y = ty }
  character.update_selected_entity(pos)
  character.mining_state = { mining = true, position = pos }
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
    inventory = agent.inventory_summary(character),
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
  if not character.can_reach_entity(target) then
    storage.agent_last_error = "out of range"
    util.flog("mine after move: out of range")
    return
  end
  mine.start_mining_job(character, target, pending.duration_ticks)
end

-- Factorio 2.1 request_path needs an origin-centered box table + entity_to_ignore.
function mine.request_walk(character, surface, force, goal)
  local box = character.prototype.collision_box
  return surface.request_path({
    bounding_box = {
      left_top = { x = box.left_top.x, y = box.left_top.y },
      right_bottom = { x = box.right_bottom.x, y = box.right_bottom.y },
    },
    collision_mask = {
      layers = { player = true, train = true, is_object = true },
      consider_tile_transitions = true,
    },
    start = { x = character.position.x, y = character.position.y },
    goal = goal,
    force = force,
    radius = 1.5,
    entity_to_ignore = character,
  })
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

  local duration = args.duration
  if duration == nil then
    duration = util.MINE_DURATION_DEFAULT
  end
  if type(duration) ~= "number" then
    return util.err_result("bad arguments")
  end
  duration = math.min(math.max(duration, 0.05), util.MINE_DURATION_MAX)
  local duration_ticks = math.max(1, math.floor(duration * 60 + 0.5))

  local move = args.move
  if move ~= nil then
    if type(move) ~= "table" or type(move.x) ~= "number" or type(move.y) ~= "number" then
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

  -- Cancel prior walk/mine jobs for a fresh command.
  mine.stop_walking(character)
  mine.stop_mining(character)
  storage.agent_walk = nil
  storage.agent_path_request_id = nil
  storage.agent_pending_mine = nil
  storage.agent_pending_move = nil
  storage.agent_path_try_again = 0
  storage.agent_last_error = nil

  local target = mine.find_mine_target(surface, x, y, name_filter)
  if not target then
    return util.err_result("no resource")
  end

  local tname = target.name
  local tpos = { x = target.position.x, y = target.position.y }

  if move then
    local goal = { x = move.x, y = move.y }
    storage.agent_pending_mine = {
      x = x,
      y = y,
      name = name_filter,
      duration_ticks = duration_ticks,
    }
    storage.agent_pending_move = goal
    local req_id = mine.request_walk(character, surface, force, goal)
    storage.agent_path_request_id = req_id
    util.flog(
      "mine move requested id="
        .. tostring(req_id)
        .. " goal="
        .. tostring(goal.x)
        .. ","
        .. tostring(goal.y)
    )
    return util.ok_result({
      status = "moving",
      name = tname,
      position = tpos,
      move = goal,
      duration = duration,
      duration_ticks = duration_ticks,
      inventory = agent.inventory_summary(character),
      moving = agent.moving_snippet(),
    })
  end

  if not character.can_reach_entity(target) then
    return util.err_result("out of range")
  end

  return util.ok_result(mine.start_mining_job(character, target, duration_ticks))
end

return mine
