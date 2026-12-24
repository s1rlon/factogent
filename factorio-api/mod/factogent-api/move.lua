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
-- Cliff-pocket path fail (#630 escape): nearby cliffs → named unreachable + one walk escape.
move.CLIFF_NEAR_RADIUS = 16
move.CLIFF_ESCAPE_RADIUS = 24
move.CLIFF_ESCAPE_CANDIDATE_CAP = 16
-- Stable async last_error when cliffs enclose the start (#630).
move.UNREACHABLE_CLIFFS = "unreachable (cliffs)"
-- Stuck-gate nearby blocker naming (#642). Distinct from path-fail UNREACHABLE_CLIFFS.
move.STUCK_NEAR_RADIUS = 2
move.STUCK_NEAR_ENTITY_CAP = 16
move.STUCK_ERROR_MAX = 120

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
  storage.agent_cliff_escape_attempted = nil
  storage.agent_wedged_unstick_attempted = nil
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

-- Cliff entities within radius of position (type=cliff; may be empty).
function move.find_cliffs_near(surface, position, radius)
  if not surface or not surface.valid or type(position) ~= "table" then
    return {}
  end
  if type(position.x) ~= "number" or type(position.y) ~= "number" then
    return {}
  end
  local r = radius
  if type(r) ~= "number" or r < 0 then
    r = move.CLIFF_NEAR_RADIUS
  end
  return surface.find_entities_filtered({
    position = { x = position.x, y = position.y },
    radius = r,
    type = "cliff",
  }) or {}
end

function move.has_nearby_cliffs(character, surface)
  if not character or not character.valid or not surface or not surface.valid then
    return false
  end
  local cliffs = move.find_cliffs_near(surface, character.position, move.CLIFF_NEAR_RADIUS)
  for _, ent in pairs(cliffs) do
    if ent and ent.valid then
      return true
    end
  end
  return false
end

-- Rock-like name for simple-entity rocks (#642): exact / rock-* / *-rock / *-rock-*.
-- Hyphen-bounded "rock" only — never bare substring (rejects rocket-silo / rocket-turret).
function move.is_rock_like_name(name)
  if type(name) ~= "string" or name == "" then
    return false
  end
  if name == "huge-rock" or name == "big-rock" or name == "rock" then
    return true
  end
  if string.sub(name, 1, 5) == "rock-" then
    return true
  end
  if string.sub(name, -5) == "-rock" then
    return true
  end
  -- Mid-token (e.g. sand-rock-big); %-rock%- is not a substring of "rocket".
  if string.find(name, "%-rock%-") then
    return true
  end
  return false
end

-- Skip non-blockers for stuck naming (character, piles, ghosts, corpses/stumps, resources).
function move.stuck_skip_entity(ent, character)
  if not ent or not ent.valid then
    return true
  end
  if character and ent == character then
    return true
  end
  local t = ent.type
  if t == "item-entity" or t == "resource" or t == "corpse" then
    return true
  end
  if t == "entity-ghost" or t == "tile-ghost" then
    return true
  end
  local name = ent.name or ""
  if string.find(name, "-stump", 1, true) then
    return true
  end
  local mask = ent.prototype and ent.prototype.collision_mask
  local layers = mask and mask.layers
  if not layers or not (layers.player or layers.train or layers.is_object) then
    return true
  end
  return false
end

-- Class priority for stuck naming: tree > rock > cliff > other (#642).
-- Returns class_key ("tree"|"rock"|"cliff"|"other") or nil when skipped.
function move.stuck_entity_class(ent)
  if not ent or not ent.valid then
    return nil
  end
  local t = ent.type
  if t == "tree" then
    return "tree"
  end
  if t == "cliff" then
    return "cliff"
  end
  -- Rock class only on simple-entity(+owner/force) + rock-like name — not any
  -- colliding entity whose name contains "rock" (would catch rocket-*).
  if (
    t == "simple-entity"
    or t == "simple-entity-with-owner"
    or t == "simple-entity-with-force"
  ) and move.is_rock_like_name(ent.name) then
    return "rock"
  end
  return "other"
end

local STUCK_CLASS_PRIORITY = {
  tree = 1,
  rock = 2,
  cliff = 3,
  other = 4,
}

function move.format_stuck_error(class_key, prototype)
  if class_key == "cliff" then
    return "stuck (cliffs)"
  end
  if class_key == "tree" or class_key == "rock" then
    local base = "stuck (" .. class_key .. ")"
    if type(prototype) == "string" and prototype ~= "" then
      local with = "stuck (" .. class_key .. " " .. prototype .. ")"
      if #with <= move.STUCK_ERROR_MAX then
        return with
      end
    end
    return base
  end
  local name = prototype
  if type(name) ~= "string" or name == "" then
    name = "entity"
  end
  local msg = "stuck (" .. name .. ")"
  if #msg > move.STUCK_ERROR_MAX then
    return string.sub(msg, 1, move.STUCK_ERROR_MAX)
  end
  return msg
end

-- Nearby colliding blocker → named stuck last_error; bare "stuck" when none (#642).
-- Type priority over nearest; within class pick nearest. Cap ≤ STUCK_NEAR_ENTITY_CAP.
-- Does not call find_cliff_escape_stand / path-fail escape.
function move.stuck_last_error(character, surface)
  if not character or not character.valid or not surface or not surface.valid then
    return "stuck"
  end
  local origin = character.position
  local ents = surface.find_entities_filtered({
    position = { x = origin.x, y = origin.y },
    radius = move.STUCK_NEAR_RADIUS,
  }) or {}
  local best = nil
  local best_prio = math.huge
  local best_d2 = math.huge
  local considered = 0
  -- Nearest-first collection into the cap set, then classify by type priority.
  local ranked = {}
  for _, ent in pairs(ents) do
    if not move.stuck_skip_entity(ent, character) then
      local dx = ent.position.x - origin.x
      local dy = ent.position.y - origin.y
      local d2 = dx * dx + dy * dy
      ranked[#ranked + 1] = { ent = ent, d2 = d2 }
    end
  end
  table.sort(ranked, function(a, b)
    return a.d2 < b.d2
  end)
  for i = 1, #ranked do
    if considered >= move.STUCK_NEAR_ENTITY_CAP then
      break
    end
    considered = considered + 1
    local ent = ranked[i].ent
    local d2 = ranked[i].d2
    local class_key = move.stuck_entity_class(ent)
    if class_key then
      local prio = STUCK_CLASS_PRIORITY[class_key] or 99
      if prio < best_prio or (prio == best_prio and d2 < best_d2) then
        best_prio = prio
        best_d2 = d2
        best = { class_key = class_key, name = ent.name }
      end
    end
  end
  if not best then
    -- Cliff class may also come from typed find at stuck radius (reuse helper).
    local cliffs = move.find_cliffs_near(surface, origin, move.STUCK_NEAR_RADIUS)
    for _, ent in pairs(cliffs) do
      if ent and ent.valid and not move.stuck_skip_entity(ent, character) then
        return move.format_stuck_error("cliff", ent.name)
      end
    end
    return "stuck"
  end
  return move.format_stuck_error(best.class_key, best.name)
end

-- One bounded walk-escape stand outside the local cliff cluster (#630).
-- Prefer nearest stand farther from cliff centroid / outside cliff bbox than char.
-- Cap ≤ CLIFF_ESCAPE_CANDIDATE_CAP samples in CLIFF_ESCAPE_RADIUS. No teleport.
function move.find_cliff_escape_stand(character, surface)
  if not character or not character.valid or not surface or not surface.valid then
    return nil
  end
  local origin = { x = character.position.x, y = character.position.y }
  local cliffs = move.find_cliffs_near(surface, origin, move.CLIFF_ESCAPE_RADIUS)
  local cx, cy = 0, 0
  local minx, miny = math.huge, math.huge
  local maxx, maxy = -math.huge, -math.huge
  local n = 0
  for _, ent in pairs(cliffs) do
    if ent and ent.valid then
      local p = ent.position
      cx = cx + p.x
      cy = cy + p.y
      if p.x < minx then
        minx = p.x
      end
      if p.y < miny then
        miny = p.y
      end
      if p.x > maxx then
        maxx = p.x
      end
      if p.y > maxy then
        maxy = p.y
      end
      n = n + 1
    end
  end
  if n == 0 then
    return nil
  end
  cx = cx / n
  cy = cy / n
  local char_dx = origin.x - cx
  local char_dy = origin.y - cy
  local char_cent2 = char_dx * char_dx + char_dy * char_dy
  local char_outside = (
    origin.x < minx or origin.x > maxx or origin.y < miny or origin.y > maxy
  )

  local best = nil
  local best_d2 = math.huge
  local samples = 0
  -- 8 bearings × up to 2 radii (12 + 24) = 16 candidates (binding cap).
  local radii = { move.CLIFF_ESCAPE_RADIUS * 0.5, move.CLIFF_ESCAPE_RADIUS }
  for _, rad in ipairs(radii) do
    for i = 0, 7 do
      if samples >= move.CLIFF_ESCAPE_CANDIDATE_CAP then
        break
      end
      samples = samples + 1
      local angle = (i / 8) * (2 * math.pi)
      local cand = {
        x = origin.x + rad * math.cos(angle),
        y = origin.y + rad * math.sin(angle),
      }
      -- Soft-ensure neighborhood; do not god-chart.
      agent.ensure_chunks_generated(surface, cand, move.VALIDATE_GENERATE_CHUNK_RADIUS)
      if move.validate_goal(surface, cand, character) then
        local dx = cand.x - cx
        local dy = cand.y - cy
        local cent2 = dx * dx + dy * dy
        local outside = (
          cand.x < minx or cand.x > maxx or cand.y < miny or cand.y > maxy
        )
        local better = (cent2 > char_cent2) or (outside and not char_outside)
        if better then
          local odx = cand.x - origin.x
          local ody = cand.y - origin.y
          local d2 = odx * odx + ody * ody
          if d2 < best_d2 then
            best_d2 = d2
            best = cand
          end
        end
      end
    end
    if samples >= move.CLIFF_ESCAPE_CANDIDATE_CAP then
      break
    end
  end
  return best
end

-- Ensure pathfinder start is standable before request_path (#626), or nudge
-- out of a narrow gap between nearby blockers after unreachable (#949).
-- Micro teleport ≤ PATH_START_UNSTICK_RADIUS only — never travel / goal warp.
-- Idempotent no-op when already clear and force_unstick is false.
function move.ensure_pathable_start(character, surface, force_unstick)
  if not character or not character.valid or not surface or not surface.valid then
    return false
  end
  if not force_unstick and move.path_start_is_clear(character, surface) then
    return true
  end
  local origin = { x = character.position.x, y = character.position.y }
  local stand = nil
  if force_unstick then
    stand = move.find_wedged_unstick_stand(character, surface)
  else
    stand = surface.find_non_colliding_position(
      "character",
      origin,
      move.PATH_START_UNSTICK_RADIUS,
      move.PATH_START_UNSTICK_PRECISION
    )
  end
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

-- Nearest non-cliff colliding entity within STUCK_NEAR_RADIUS (#949).
function move.find_nearby_blocker(character, surface, pos)
  if not character or not character.valid or not surface or not surface.valid then
    return nil
  end
  local origin = pos or character.position
  local ents = surface.find_entities_filtered({
    position = { x = origin.x, y = origin.y },
    radius = move.STUCK_NEAR_RADIUS,
  }) or {}
  local best = nil
  local best_d2 = math.huge
  local considered = 0
  for _, ent in pairs(ents) do
    if considered >= move.STUCK_NEAR_ENTITY_CAP then
      break
    end
    if not move.stuck_skip_entity(ent, character) then
      local class_key = move.stuck_entity_class(ent)
      if class_key and class_key ~= "cliff" then
        considered = considered + 1
        local dx = ent.position.x - origin.x
        local dy = ent.position.y - origin.y
        local d2 = dx * dx + dy * dy
        if d2 < best_d2 then
          best_d2 = d2
          best = { name = ent.name, class_key = class_key, d2 = d2 }
        end
      end
    end
  end
  return best
end

-- Actionable unreachable last_error when wedged next to a local blocker (#949).
function move.wedged_unreachable_error(character, surface)
  local blocker = move.find_nearby_blocker(character, surface)
  if not blocker or type(blocker.name) ~= "string" or blocker.name == "" then
    return nil
  end
  local msg = "unreachable (wedged near " .. blocker.name .. ")"
  if #msg > move.STUCK_ERROR_MAX then
    msg = string.sub(msg, 1, move.STUCK_ERROR_MAX)
  end
  return msg
end

-- Find a clearer stand within PATH_START_UNSTICK_RADIUS (≤2 tiles) when the
-- character is wedged in a narrow gap between buildings/blockers (#949).
-- Returns nil when no local blocker is present or no clearer stand exists.
function move.find_wedged_unstick_stand(character, surface)
  if not character or not character.valid or not surface or not surface.valid then
    return nil
  end
  if not move.find_nearby_blocker(character, surface) then
    return nil
  end
  local origin = { x = character.position.x, y = character.position.y }
  local max_r = move.PATH_START_UNSTICK_RADIUS
  local max_r2 = (max_r * max_r) + 0.01
  local min_move2 = 0.36 -- >= 0.6 tiles away from the wedged spot
  local best = nil
  local best_clearance2 = -1
  local best_move2 = math.huge
  local radii = { 1.25, max_r }
  for _, rad in ipairs(radii) do
    for i = 0, 7 do
      local angle = (i / 8) * (2 * math.pi)
      local probe = {
        x = origin.x + rad * math.cos(angle),
        y = origin.y + rad * math.sin(angle),
      }
      if not move.tile_blocks_player(surface.get_tile(probe.x, probe.y)) then
        local stand = surface.find_non_colliding_position(
          "character",
          probe,
          0.5,
          move.PATH_START_UNSTICK_PRECISION
        )
        if stand then
          local dx = stand.x - origin.x
          local dy = stand.y - origin.y
          local move2 = dx * dx + dy * dy
          local mid_x = (origin.x + stand.x) * 0.5
          local mid_y = (origin.y + stand.y) * 0.5
          if (
            move2 >= min_move2
            and move2 <= max_r2
            and not move.tile_blocks_player(surface.get_tile(stand.x, stand.y))
            and not move.tile_blocks_player(surface.get_tile(mid_x, mid_y))
          ) then
            local near = move.find_nearby_blocker(character, surface, stand)
            local clearance2 = near and near.d2 or 999
            if (
              clearance2 > best_clearance2
              or (clearance2 == best_clearance2 and move2 < best_move2)
            ) then
              best_clearance2 = clearance2
              best_move2 = move2
              best = stand
            end
          end
        end
      end
    end
  end
  return best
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
    moving = agent.moving_snippet(),
  })
end

return move
