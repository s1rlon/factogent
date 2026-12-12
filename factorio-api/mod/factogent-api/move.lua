-- AAI-style path + walking_state. Shared by factogent.move and mine.
-- Travel is walk-only; ≤2-tile micro-teleport is cancel path-start recovery only (#626).

local util = require("util")
local agent = require("agent")

local move = {}

-- Path arrival / request_path radius only (#321 / #508 / #633) — not sync validate.
-- Must stay strictly < 1.0 so a 1.0-tile goal cannot be "already within radius".
move.PATH_GOAL_RADIUS = 0.5
-- Sync standable probe (#387 / #389) — near WALK_WAYPOINT_EPS / PATH_GOAL_RADIUS.
move.VALIDATE_STAND_RADIUS = 0.5
-- Sync already-there short-circuit (#389 / #508): strict < 1.0 (exactly 1.0 must path).
move.ALREADY_THERE_RADIUS = 1.0
-- Mid-walk cancel recovery (#626): nearest stand within this radius (not travel).
move.PATH_START_UNSTICK_RADIUS = 2.0
move.PATH_START_UNSTICK_PRECISION = 0.25
-- Start→goal corridor lateral radius in chunks before request_path (#627).
-- Binding 0–1; 1 lets the pathfinder meander around local obstacles.
move.CORRIDOR_LATERAL_CHUNK_RADIUS = 1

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
  -- Strict < so distance == ALREADY_THERE_RADIUS (1.0) still paths (#508).
  return (dx * dx + dy * dy) < (move.ALREADY_THERE_RADIUS * move.ALREADY_THERE_RADIUS)
end

function move.finish_arrived(character, goal)
  local distance = nil
  if character and character.valid and type(goal) == "table"
    and type(goal.x) == "number" and type(goal.y) == "number" then
    local dx = character.position.x - goal.x
    local dy = character.position.y - goal.y
    distance = math.sqrt(dx * dx + dy * dy)
  end
  return util.ok_result({
    status = "arrived",
    reason = "already_there",
    distance = distance,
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

-- True when the live position is a usable path origin (tile + non-self collisions).
function move.path_start_is_clear(character, surface)
  if not character or not character.valid or not surface or not surface.valid then
    return false
  end
  local pos = character.position
  local tile = surface.get_tile(pos.x, pos.y)
  if move.tile_blocks_player(tile) then
    return false
  end
  local ok_box, area = pcall(function()
    return character.bounding_box
  end)
  if not ok_box or not area then
    return false
  end
  local ents = surface.find_entities_filtered({ area = area }) or {}
  for _, ent in pairs(ents) do
    if ent and ent.valid and ent ~= character then
      local mask = ent.prototype and ent.prototype.collision_mask
      local layers = mask and mask.layers
      if layers and (layers.player or layers.train or layers.is_object) then
        return false
      end
    end
  end
  return true
end

-- Ensure pathfinder start is standable before request_path (#626).
-- Micro teleport ≤ PATH_START_UNSTICK_RADIUS only — never travel / goal warp.
-- Idempotent no-op when already clear. Returns false when no stand in radius.
function move.ensure_pathable_start(character, surface)
  if not character or not character.valid or not surface or not surface.valid then
    return false
  end
  if move.path_start_is_clear(character, surface) then
    return true
  end
  local origin = { x = character.position.x, y = character.position.y }
  local stand = surface.find_non_colliding_position(
    "character",
    origin,
    move.PATH_START_UNSTICK_RADIUS,
    move.PATH_START_UNSTICK_PRECISION
  )
  if not stand then
    util.flog(
      "path-start unstick: no stand within "
        .. tostring(move.PATH_START_UNSTICK_RADIUS)
        .. " at "
        .. tostring(origin.x)
        .. ","
        .. tostring(origin.y)
    )
    return false
  end
  local dx = stand.x - origin.x
  local dy = stand.y - origin.y
  local r = move.PATH_START_UNSTICK_RADIUS
  if (dx * dx + dy * dy) > (r * r) + 0.01 then
    return false
  end
  if not character.teleport(stand) then
    util.flog("path-start unstick: teleport failed")
    return false
  end
  storage.agent_character_position = { x = character.position.x, y = character.position.y }
  util.flog(
    "path-start unstick teleported to "
      .. tostring(character.position.x)
      .. ","
      .. tostring(character.position.y)
  )
  return true
end

-- Factorio 2.1 request_path needs an origin-centered box table + entity_to_ignore.
function move.request_walk(character, surface, force, goal)
  -- Shared pre-request_path ensure: begin_walk + PATH_TRY_AGAIN + mine.move (#626).
  move.ensure_pathable_start(character, surface)
  -- Long-fog corridor generate before path (#627) — soft-fail; no chart/explore.
  -- Covers standalone move, nested mine.move, and PATH_TRY_AGAIN.
  agent.ensure_corridor_generated(
    surface,
    character.position,
    goal,
    move.CORRIDOR_LATERAL_CHUNK_RADIUS
  )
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
