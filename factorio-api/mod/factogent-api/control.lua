-- Minimal remote interface for programmatic agent control over RCON.
-- Keep RCON payloads tiny: logic lives here; callers use remote.call.
-- Logs go to Factorio's log (factorio-current.log / console-log).

local PREFIX = "[factogent-api] "
local INV_CAP = 20
local QUEUE_CAP = 10
local MINE_RADIUS = 1
local CRAFT_COUNT_MAX = 50
local MINE_DURATION_DEFAULT = 1
local MINE_DURATION_MAX = 30
local WALK_WAYPOINT_EPS = 0.55
-- Direction octants: Factorio north = -y.
local DIR_OCTANTS = {
  defines.direction.north,
  defines.direction.northeast,
  defines.direction.east,
  defines.direction.southeast,
  defines.direction.south,
  defines.direction.southwest,
  defines.direction.west,
  defines.direction.northwest,
}

-- Forward decls for cross-calling locals.
local find_mine_target
local find_agent_character
local ensure_agent_character

local function flog(message)
  log(PREFIX .. message)
end

local function json_encode(value)
  return helpers.table_to_json(value)
end

local function err_result(msg)
  return json_encode({ ok = false, error = msg })
end

local function ok_result(extra)
  extra.ok = true
  return json_encode(extra)
end

local function resolve_surface(name)
  if name and name ~= "" then
    local s = game.surfaces[name]
    if not s then
      return nil, "unknown surface"
    end
    return s, nil
  end
  return game.surfaces["nauvis"] or game.surfaces[1], nil
end

local function resolve_force(name)
  local force_name = name or "player"
  local force = game.forces[force_name]
  if not force then
    return nil, "unknown force"
  end
  return force, nil
end

-- Capped main-inventory summary for tool payloads.
local function inventory_summary(character)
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
  for i = 1, math.min(#rows, INV_CAP) do
    out[i] = rows[i]
  end
  return out
end

-- Capped crafting-queue snippet for get_state / craft results.
local function craft_queue_snippet(character)
  local items = {}
  local queue = character.crafting_queue
  if queue then
    for i = 1, math.min(#queue, QUEUE_CAP) do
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

local function direction_toward(from, to)
  local dx = to.x - from.x
  local dy = to.y - from.y
  if math.abs(dx) < 1e-6 and math.abs(dy) < 1e-6 then
    return defines.direction.north
  end
  -- atan2(dx, -dy): 0 = north in Factorio map coords.
  local angle = math.atan2(dx, -dy)
  local octant = math.floor((angle / (math.pi / 4)) + 0.5) % 8
  return DIR_OCTANTS[octant + 1]
end

local function dist2(a, b)
  local dx = a.x - b.x
  local dy = a.y - b.y
  return dx * dx + dy * dy
end

local function mining_snippet(character)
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

local function moving_snippet()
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

local function stop_walking(character)
  if character and character.valid then
    character.walking_state = { walking = false, direction = defines.direction.north }
  end
end

local function stop_mining(character)
  if character and character.valid then
    character.mining_state = { mining = false }
  end
  storage.agent_mine = nil
end

local function start_mining_job(character, target, duration_ticks)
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
  flog(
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
    inventory = inventory_summary(character),
    mining = mining_snippet(character),
  }
end

local function try_start_pending_mine(character, surface)
  local pending = storage.agent_pending_mine
  if not pending then
    return
  end
  storage.agent_pending_mine = nil
  local target = find_mine_target(surface, pending.x, pending.y, pending.name)
  if not target then
    storage.agent_last_error = "no resource"
    flog("mine after move: no resource")
    return
  end
  if not character.can_reach_entity(target) then
    storage.agent_last_error = "out of range"
    flog("mine after move: out of range")
    return
  end
  start_mining_job(character, target, pending.duration_ticks)
end

-- Recover existing mod-owned agent character (no spawn). Never touches connected players.
find_agent_character = function(surface, force)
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
  flog("agent character missing unit=" .. tostring(unit) .. " tick=" .. tostring(game.tick))
  return nil
end

-- Create-if-missing mod-owned agent character. Never touches connected players.
ensure_agent_character = function(surface, force)
  local existing = find_agent_character(surface, force)
  if existing then
    return existing
  end

  local pos = storage.agent_character_position or { x = 0, y = 0 }
  local spawn_surface = surface
  if storage.agent_character_surface and game.surfaces[storage.agent_character_surface] then
    spawn_surface = game.surfaces[storage.agent_character_surface]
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
  flog(
    "agent character created tick="
      .. tostring(game.tick)
      .. " unit="
      .. tostring(character.unit_number)
  )
  return character
end

find_mine_target = function(surface, x, y, name_filter)
  local area = {
    { x - MINE_RADIUS, y - MINE_RADIUS },
    { x + MINE_RADIUS, y + MINE_RADIUS },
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

-- Item name used to place an entity (first items_to_place_this entry).
local function place_item_for_entity(ename)
  local proto = prototypes.entity[ename]
  if not proto then
    return nil
  end
  local items = proto.items_to_place_this
  if items and #items > 0 and items[1].name then
    return items[1].name, items[1].count or 1
  end
  -- Fallback: many entities share the item name.
  if prototypes.item[ename] then
    return ename, 1
  end
  return nil
end

-- observe(args) -- bounded area scan.
local function observe(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return err_result("bad arguments")
  end
  local radius = args.radius or 16
  if type(radius) ~= "number" then
    return err_result("bad arguments")
  end
  radius = math.min(math.max(radius, 1), 64)

  local surface, serr = resolve_surface(args.surface)
  if serr then
    return err_result(serr)
  end

  local area = {
    { x - radius, y - radius },
    { x + radius, y + radius },
  }

  local entities = surface.find_entities(area)
  local counts = {}
  local rows = {}
  for _, ent in pairs(entities) do
    local name = ent.name
    counts[name] = (counts[name] or 0) + 1
    rows[#rows + 1] = {
      name = name,
      position = { x = ent.position.x, y = ent.position.y },
    }
  end

  table.sort(rows, function(a, b)
    return (counts[a.name] or 0) > (counts[b.name] or 0)
  end)
  local top = {}
  for i = 1, math.min(#rows, 25) do
    top[i] = rows[i]
  end

  local resource_ents = surface.find_entities_filtered({ area = area, type = "resource" })
  local resource_rows = {}
  for _, ent in pairs(resource_ents) do
    resource_rows[#resource_rows + 1] = {
      name = ent.name,
      position = { x = ent.position.x, y = ent.position.y },
      amount = ent.amount,
    }
  end
  table.sort(resource_rows, function(a, b)
    return (a.amount or 0) > (b.amount or 0)
  end)
  local resources = {}
  for i = 1, math.min(#resource_rows, 25) do
    resources[i] = resource_rows[i]
  end

  local total = #entities
  local resource_count = #resources
  flog(
    "observe x="
      .. tostring(x)
      .. " y="
      .. tostring(y)
      .. " r="
      .. tostring(radius)
      .. " entities="
      .. tostring(total)
      .. " resources="
      .. tostring(resource_count)
  )
  local result = {
    center = { x = x, y = y },
    radius = radius,
    entity_count = total,
    counts = counts,
    entities = top,
  }
  if resource_count > 0 then
    result.resources = resources
  end
  return ok_result(result)
end

-- place(args) -- create one entity; spends agent character inventory.
local function place(args)
  local ename = args.name
  local x = args.x
  local y = args.y
  if type(ename) ~= "string" or ename == "" or type(x) ~= "number" or type(y) ~= "number" then
    return err_result("bad arguments")
  end

  local direction = args.direction or 0
  if type(direction) ~= "number" then
    return err_result("bad arguments")
  end

  local surface, serr = resolve_surface(args.surface)
  if serr then
    return err_result(serr)
  end

  -- Entity ownership force (placement only). Agent character is always force "player".
  local place_force, ferr = resolve_force(args.force)
  if ferr then
    return err_result(ferr)
  end
  local agent_force, aferr = resolve_force("player")
  if aferr then
    return err_result(aferr)
  end

  if not prototypes.entity[ename] then
    return err_result("unknown entity")
  end

  local character, cerr = ensure_agent_character(surface, agent_force)
  if cerr then
    return err_result(cerr)
  end

  local item_name, item_count = place_item_for_entity(ename)
  if not item_name then
    return err_result("unknown entity")
  end

  local inv = character.get_main_inventory()
  if not inv or inv.get_item_count(item_name) < item_count then
    return err_result("missing items")
  end

  local pos = { x = x, y = y }
  if not surface.can_place_entity({
    name = ename,
    position = pos,
    direction = direction,
    force = place_force,
  }) then
    return err_result("cannot place")
  end

  local removed = inv.remove({ name = item_name, count = item_count })
  if removed < item_count then
    if removed > 0 then
      inv.insert({ name = item_name, count = removed })
    end
    return err_result("missing items")
  end

  local entity = surface.create_entity({
    name = ename,
    position = pos,
    direction = direction,
    force = place_force,
  })
  if not entity then
    inv.insert({ name = item_name, count = item_count })
    return err_result("cannot place")
  end

  storage.agent_character_position = { x = character.position.x, y = character.position.y }
  flog("place name=" .. ename .. " x=" .. tostring(x) .. " y=" .. tostring(y))
  return ok_result({
    name = entity.name,
    position = { x = entity.position.x, y = entity.position.y },
    inventory = inventory_summary(character),
  })
end

-- mine(args) -- time-gated mining_state; optional AAI-style move; never teleports.
-- Duration unit: seconds (default 1, max 30). No amount= loot knob.
local function mine(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return err_result("bad arguments")
  end
  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return err_result("bad arguments")
  end

  local duration = args.duration
  if duration == nil then
    duration = MINE_DURATION_DEFAULT
  end
  if type(duration) ~= "number" then
    return err_result("bad arguments")
  end
  duration = math.min(math.max(duration, 0.05), MINE_DURATION_MAX)
  local duration_ticks = math.max(1, math.floor(duration * 60 + 0.5))

  local move = args.move
  if move ~= nil then
    if type(move) ~= "table" or type(move.x) ~= "number" or type(move.y) ~= "number" then
      return err_result("bad arguments")
    end
  end

  local surface, serr = resolve_surface(args.surface)
  if serr then
    return err_result(serr)
  end
  local force, ferr = resolve_force("player")
  if ferr then
    return err_result(ferr)
  end

  local character, cerr = ensure_agent_character(surface, force)
  if cerr then
    return err_result(cerr)
  end

  -- Cancel prior walk/mine jobs for a fresh command.
  stop_walking(character)
  stop_mining(character)
  storage.agent_walk = nil
  storage.agent_path_request_id = nil
  storage.agent_pending_mine = nil
  storage.agent_pending_move = nil
  storage.agent_last_error = nil

  local target = find_mine_target(surface, x, y, name_filter)
  if not target then
    return err_result("no resource")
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
    local req_id = surface.request_path({
      bounding_box = character.prototype.collision_box,
      collision_mask = character.prototype.collision_mask,
      start = character.position,
      goal = goal,
      force = force,
      radius = 1.5,
    })
    storage.agent_path_request_id = req_id
    flog(
      "mine move requested id="
        .. tostring(req_id)
        .. " goal="
        .. tostring(goal.x)
        .. ","
        .. tostring(goal.y)
    )
    return ok_result({
      status = "moving",
      name = tname,
      position = tpos,
      move = goal,
      duration = duration,
      duration_ticks = duration_ticks,
      inventory = inventory_summary(character),
      moving = moving_snippet(),
    })
  end

  if not character.can_reach_entity(target) then
    return err_result("out of range")
  end

  return ok_result(start_mining_job(character, target, duration_ticks))
end

-- craft(args) -- queue real crafts via begin_crafting (game time / ingredients).
local function craft(args)
  local recipe = args.recipe
  if type(recipe) ~= "string" or recipe == "" then
    return err_result("bad arguments")
  end
  local count = args.count or 1
  if type(count) ~= "number" then
    return err_result("bad arguments")
  end
  count = math.floor(count)
  count = math.min(math.max(count, 1), CRAFT_COUNT_MAX)

  if not prototypes.recipe[recipe] then
    return err_result("unknown recipe")
  end

  local surface, serr = resolve_surface(args.surface)
  if serr then
    return err_result(serr)
  end
  local force, ferr = resolve_force(nil)
  if ferr then
    return err_result(ferr)
  end

  local character, cerr = ensure_agent_character(surface, force)
  if cerr then
    return err_result(cerr)
  end

  local can = character.get_craftable_count(recipe)
  if can < 1 then
    return err_result("missing ingredients")
  end

  local queued = character.begin_crafting({ recipe = recipe, count = count, silent = true })
  if not queued or queued < 1 then
    return err_result("missing ingredients")
  end

  flog(
    "craft recipe="
      .. recipe
      .. " queued="
      .. tostring(queued)
      .. " unit="
      .. tostring(character.unit_number)
  )
  return ok_result({
    recipe = recipe,
    queued = queued,
    inventory = inventory_summary(character),
    crafting_queue = craft_queue_snippet(character),
  })
end

local function register_interface()
  remote.add_interface("factogent", {
    ping = function()
      flog("ping tick=" .. tostring(game.tick))
      return "pong"
    end,

    ---@return string JSON snapshot safe with zero connected players
    get_state = function()
      flog("get_state begin tick=" .. tostring(game.tick))
      local forces = {}
      for _, force in pairs(game.forces) do
        forces[#forces + 1] = {
          name = force.name,
          research_progress = force.research_progress,
          current_research = force.current_research and force.current_research.name or nil,
        }
      end

      local surface_count = 0
      for _ in pairs(game.surfaces) do
        surface_count = surface_count + 1
      end

      local payload = {
        tick = game.tick,
        speed = game.speed,
        surface_count = surface_count,
        player_count = #game.connected_players,
        forces = forces,
      }

      -- Optional agent status when character already exists (get_state does not spawn).
      local surface = game.surfaces["nauvis"] or game.surfaces[1]
      local force = game.forces["player"]
      if surface and force then
        local character = find_agent_character(surface, force)
        if character and character.valid then
          local agent = {
            unit_number = character.unit_number,
            position = { x = character.position.x, y = character.position.y },
            inventory = inventory_summary(character),
            crafting_queue = craft_queue_snippet(character),
            mining = mining_snippet(character),
            moving = moving_snippet(),
          }
          if storage.agent_last_error then
            agent.last_error = storage.agent_last_error
          end
          payload.agent = agent
        end
      end

      local encoded = json_encode(payload)
      flog(
        "get_state ok surfaces="
          .. tostring(surface_count)
          .. " players="
          .. tostring(payload.player_count)
          .. " bytes="
          .. tostring(#encoded)
      )
      return encoded
    end,

    observe = function(args)
      local ok, result = pcall(observe, args or {})
      if not ok then
        flog("observe pcall error: " .. tostring(result))
        return err_result("bad arguments")
      end
      return result
    end,

    place = function(args)
      local ok, result = pcall(place, args or {})
      if not ok then
        flog("place pcall error: " .. tostring(result))
        return err_result("bad arguments")
      end
      return result
    end,

    mine = function(args)
      local ok, result = pcall(mine, args or {})
      if not ok then
        flog("mine pcall error: " .. tostring(result))
        return err_result("bad arguments")
      end
      return result
    end,

    craft = function(args)
      local ok, result = pcall(craft, args or {})
      if not ok then
        flog("craft pcall error: " .. tostring(result))
        return err_result("bad arguments")
      end
      return result
    end,
  })
  flog("remote interface 'factogent' registered")
end

script.on_init(function()
  flog("on_init")
  storage.agent_character_unit_number = storage.agent_character_unit_number or nil
  register_interface()
end)

script.on_load(function()
  -- remote interfaces must be re-registered on load
  flog("on_load")
  register_interface()
end)

script.on_configuration_changed(function(event)
  flog("on_configuration_changed")
  if event.mod_changes and event.mod_changes["factogent-api"] then
    local change = event.mod_changes["factogent-api"]
    flog(
      "mod change old="
        .. tostring(change.old_version)
        .. " new="
        .. tostring(change.new_version)
    )
  end
end)

-- AAI-style walk: request_path + walking_state (no teleport; no AAI mod dependency).
local function agent_surface()
  local name = storage.agent_character_surface
  if name then
    local s = game.surfaces[name]
    if s then
      return s
    end
  end
  return game.surfaces["nauvis"] or game.surfaces[1]
end

script.on_event(defines.events.on_script_path_request_finished, function(event)
  if storage.agent_path_request_id == nil or event.id ~= storage.agent_path_request_id then
    return
  end
  storage.agent_path_request_id = nil
  local surface = agent_surface()
  local force = game.forces["player"]
  local character = surface and force and find_agent_character(surface, force)
  if not event.path then
    storage.agent_pending_mine = nil
    storage.agent_pending_move = nil
    storage.agent_last_error = "unreachable"
    flog("path request failed id=" .. tostring(event.id))
    return
  end
  local goal = storage.agent_pending_move or { x = 0, y = 0 }
  storage.agent_pending_move = nil
  storage.agent_walk = {
    path = event.path,
    index = 1,
    goal = goal,
  }
  flog("path ok waypoints=" .. tostring(#event.path))
  if character and character.valid and #event.path == 0 then
    storage.agent_walk = nil
    try_start_pending_mine(character, surface)
  end
end)

script.on_event(defines.events.on_tick, function()
  -- Early out when no agent jobs (avoid work every tick before character exists).
  if not storage.agent_walk and not storage.agent_mine and not storage.agent_path_request_id then
    return
  end
  local surface = agent_surface()
  local force = game.forces["player"]
  if not surface or not force then
    return
  end
  local character = find_agent_character(surface, force)
  if not character or not character.valid then
    return
  end

  -- Walk along path (unattached character keeps walking_state until cleared).
  local walk = storage.agent_walk
  if walk and walk.path then
    local idx = walk.index or 1
    if idx > #walk.path then
      stop_walking(character)
      storage.agent_walk = nil
      storage.agent_character_position = { x = character.position.x, y = character.position.y }
      try_start_pending_mine(character, surface)
    else
      local wp = walk.path[idx].position
      if dist2(character.position, wp) <= (WALK_WAYPOINT_EPS * WALK_WAYPOINT_EPS) then
        walk.index = idx + 1
      else
        character.walking_state = {
          walking = true,
          direction = direction_toward(character.position, wp),
        }
      end
    end
  end

  -- Drive progressive mining_state until duration elapses.
  local job = storage.agent_mine
  if job then
    if game.tick >= job.end_tick then
      stop_mining(character)
      storage.agent_character_position = { x = character.position.x, y = character.position.y }
      flog("mine duration complete tick=" .. tostring(game.tick))
    else
      character.update_selected_entity(job.position)
      character.mining_state = { mining = true, position = job.position }
    end
  end
end)
