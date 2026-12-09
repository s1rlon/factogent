-- AAI-style path + walking_state (no teleport). Shared by factogent.move and mine.

local util = require("util")
local agent = require("agent")

local move = {}

function move.stop_walking(character)
  if character and character.valid then
    character.walking_state = { walking = false, direction = defines.direction.north }
  end
end

-- Cancel walk and mine jobs so a fresh command owns the character.
-- Clears mine storage inline to avoid a circular require with mine.lua.
function move.cancel_jobs(character)
  move.stop_walking(character)
  if character and character.valid then
    character.mining_state = { mining = false }
  end
  storage.agent_mine = nil
  storage.agent_walk = nil
  storage.agent_path_request_id = nil
  storage.agent_pending_mine = nil
  storage.agent_pending_move = nil
  storage.agent_path_try_again = 0
  storage.agent_last_error = nil
end

-- Factorio 2.1 request_path needs an origin-centered box table + entity_to_ignore.
function move.request_walk(character, surface, force, goal)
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

-- Start pathing toward goal. Caller owns pending_mine / cancel policy.
function move.begin_walk(character, surface, force, goal)
  storage.agent_pending_move = goal
  local req_id = move.request_walk(character, surface, force, goal)
  storage.agent_path_request_id = req_id
  util.flog(
    "move requested id="
      .. tostring(req_id)
      .. " goal="
      .. tostring(goal.x)
      .. ","
      .. tostring(goal.y)
  )
  return req_id
end

function move.run(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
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

  -- Fresh move cancels in-flight walk/mine (same policy as mine).
  move.cancel_jobs(character)

  local goal = { x = x, y = y }
  move.begin_walk(character, surface, force, goal)
  return util.ok_result({
    status = "moving",
    move = goal,
    inventory = agent.inventory_summary(character),
    moving = agent.moving_snippet(),
  })
end

return move
