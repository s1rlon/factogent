-- AAI-style path + walking_state (no teleport). Shared by factogent.move and mine.

local util = require("util")
local agent = require("agent")

local move = {}

-- Path arrival / request_path radius only (#321 / #387) — not sync validate.
move.PATH_GOAL_RADIUS = 1.5
-- Sync standable probe (#387 / #389) — ≪ PATH_GOAL_RADIUS; near WALK_WAYPOINT_EPS.
move.VALIDATE_STAND_RADIUS = 0.5
-- Sync already-there short-circuit (#389) — ≤1.0 QA silent no-ops; not full path radius.
move.ALREADY_THERE_RADIUS = 1.0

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

-- Tile blocks player walk when collision_mask.layers.player is set (#321 / #358).
function move.tile_blocks_player(tile)
  if not tile or not tile.valid then
    return true
  end
  local mask = tile.prototype and tile.prototype.collision_mask
  local layers = mask and mask.layers
  return layers ~= nil and layers.player == true
end

function move.is_already_there(character, goal)
  if not character or not character.valid then
    return false
  end
  if type(goal) ~= "table" or type(goal.x) ~= "number" or type(goal.y) ~= "number" then
    return false
  end
  local dx = character.position.x - goal.x
  local dy = character.position.y - goal.y
  return (dx * dx + dy * dy) <= (move.ALREADY_THERE_RADIUS * move.ALREADY_THERE_RADIUS)
end

function move.finish_arrived(character, goal)
  return util.ok_result({
    status = "arrived",
    move = goal,
    inventory = agent.inventory_summary(character),
    moving = agent.moving_snippet(),
  })
end

-- Goal-neighborhood generate radius (chunks) before stand probes (#604).
-- Binding 0–1; 0 = goal chunk only (stand radius ≪ one chunk).
move.VALIDATE_GENERATE_CHUNK_RADIUS = 0

-- Sync standable check before pathing (#321 / #387 / #389 / #604). Fail closed
-- on exact tiles that block the player (water/cliff/void), goals with no
-- character footprint within VALIDATE_STAND_RADIUS (entity-blocked), and rare
-- post-ensure generation failure. FoW-driven generate replaces the old
-- hard prison on pre-ensure is_chunk_generated. character may be nil; when
-- present, already-within tight radius covers self-collision.
function move.validate_goal(surface, goal, character)
  if type(goal) ~= "table" or type(goal.x) ~= "number" or type(goal.y) ~= "number" then
    return false
  end
  if not surface or not surface.valid then
    return false
  end

  local chunk = { x = math.floor(goal.x / 32), y = math.floor(goal.y / 32) }
  if not surface.is_chunk_generated(chunk) then
    agent.ensure_chunks_generated(surface, goal, move.VALIDATE_GENERATE_CHUNK_RADIUS)
    if not surface.is_chunk_generated(chunk) then
      return false
    end
  end

  local tile = surface.get_tile(goal.x, goal.y)
  if move.tile_blocks_player(tile) then
    return false
  end

  local stand = surface.find_non_colliding_position(
    "character",
    { x = goal.x, y = goal.y },
    move.VALIDATE_STAND_RADIUS,
    0.5
  )
  if stand then
    return true
  end

  -- Character already within tight radius can occupy the only standable spot
  -- (find_non_colliding_position collides with self). Exact tile already gated.
  if character and character.valid then
    local dx = character.position.x - goal.x
    local dy = character.position.y - goal.y
    if (dx * dx + dy * dy) <= (move.VALIDATE_STAND_RADIUS * move.VALIDATE_STAND_RADIUS) then
      return true
    end
  end

  return false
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
    radius = move.PATH_GOAL_RADIUS,
    entity_to_ignore = character,
  })
end

-- Start pathing toward goal. Caller owns pending_mine / cancel policy / validate_goal.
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

  local goal = { x = x, y = y }
  -- Validate before cancel so a bad goal does not abort an in-flight walk/mine (#321 / #323).
  if not move.validate_goal(surface, goal, character) then
    return util.err_result("invalid destination")
  end

  -- Fresh move cancels in-flight walk/mine (same policy as mine), including already-there.
  move.cancel_jobs(character)

  if move.is_already_there(character, goal) then
    return move.finish_arrived(character, goal)
  end

  move.begin_walk(character, surface, force, goal)
  return util.ok_result({
    status = "moving",
    move = goal,
    inventory = agent.inventory_summary(character),
    moving = agent.moving_snippet(),
  })
end

return move
