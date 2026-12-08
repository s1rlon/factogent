-- Minimal remote interface for programmatic agent control over RCON.
-- Keep RCON payloads tiny: logic lives here; callers use remote.call.
-- Logs go to Factorio's log (factorio-current.log / console-log).

local PREFIX = "[factogent-api] "
local INV_CAP = 20
local QUEUE_CAP = 10
local MINE_RADIUS = 1
local CRAFT_COUNT_MAX = 50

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

local function mining_snippet(character)
  local state = character.mining_state
  if not state or not state.mining then
    return nil
  end
  local pos = state.position
  if pos then
    return { mining = true, position = { x = pos.x, y = pos.y } }
  end
  return { mining = true }
end

-- Recover existing mod-owned agent character (no spawn). Never touches connected players.
local function find_agent_character(surface, force)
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
local function ensure_agent_character(surface, force)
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

local function find_mine_target(surface, x, y, name_filter)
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

-- mine(args) -- player-like mine of one real entity via character.mine_entity.
-- No amount= loot knob. v0 teleports the agent near the target for reach.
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

  local target = find_mine_target(surface, x, y, name_filter)
  if not target then
    return err_result("no resource")
  end

  local tname = target.name
  local tx = target.position.x
  local ty = target.position.y

  -- v0 reach: teleport to the target tile (no pathfinding).
  character.teleport({ x = tx, y = ty }, surface)
  storage.agent_character_position = { x = character.position.x, y = character.position.y }
  storage.agent_character_surface = surface.name

  local mined = character.mine_entity(target)
  if not mined then
    return err_result("cannot mine")
  end

  flog(
    "mine name="
      .. tname
      .. " x="
      .. tostring(tx)
      .. " y="
      .. tostring(ty)
      .. " unit="
      .. tostring(character.unit_number)
  )
  return ok_result({
    name = tname,
    position = { x = tx, y = ty },
    inventory = inventory_summary(character),
    mining = mining_snippet(character),
  })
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
          payload.agent = {
            unit_number = character.unit_number,
            position = { x = character.position.x, y = character.position.y },
            inventory = inventory_summary(character),
            crafting_queue = craft_queue_snippet(character),
            mining = mining_snippet(character),
          }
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
