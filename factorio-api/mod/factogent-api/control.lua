-- Minimal remote interface for programmatic agent control over RCON.
-- Keep RCON payloads tiny: logic lives here; callers use remote.call.
-- Logs go to Factorio's log (factorio-current.log / console-log).

local PREFIX = "[factogent-api] "

local function flog(message)
  log(PREFIX .. message)
end

local function json_encode(value)
  return helpers.table_to_json(value)
end

-- Return {ok=false, error=msg} as JSON.
local function err_result(msg)
  return json_encode({ ok = false, error = msg })
end

-- Return {ok=true, ...extra} as JSON.
local function ok_result(extra)
  extra.ok = true
  return json_encode(extra)
end

-- Resolve a named surface (default: nauvis / game.surfaces[1]).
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

-- observe(args) -- bounded area scan.
-- args: x (required), y (required), radius (optional, default 16, max 64),
--       surface (optional, default nauvis).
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

  -- Build counts map and collect rows for top-N.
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

  -- Sort by count descending, keep top 25.
  table.sort(rows, function(a, b)
    return (counts[a.name] or 0) > (counts[b.name] or 0)
  end)
  local top = {}
  for i = 1, math.min(#rows, 25) do
    top[i] = rows[i]
  end

  -- Resource patches (read-only richness); top-N by amount; omit when empty.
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

-- place(args) -- create one entity.
-- args: name (required), x (required), y (required),
--       direction (optional, 0/2/4/6, default 0),
--       surface (optional, default nauvis),
--       force (optional, default "player").
-- v0: does not deduct items from any inventory (no actor/inventory model yet — #53).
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

  local force_name = args.force or "player"
  local force = game.forces[force_name]
  if not force then
    return err_result("unknown force")
  end

  -- Validate prototype.
  if not prototypes.entity[ename] then
    return err_result("unknown entity")
  end

  local pos = { x = x, y = y }

  -- Check placement validity.
  if not surface.can_place_entity({ name = ename, position = pos, direction = direction, force = force }) then
    return err_result("cannot place")
  end

  local entity = surface.create_entity({
    name = ename,
    position = pos,
    direction = direction,
    force = force,
  })
  if not entity then
    return err_result("cannot place")
  end

  flog("place name=" .. ename .. " x=" .. tostring(x) .. " y=" .. tostring(y))
  return ok_result({
    name = entity.name,
    position = { x = entity.position.x, y = entity.position.y },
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

    -- observe(args_table) -- bounded area scan; args decoded from JSON by caller.
    observe = function(args)
      local ok, result = pcall(observe, args or {})
      if not ok then
        flog("observe pcall error: " .. tostring(result))
        return err_result("bad arguments")
      end
      return result
    end,

    -- place(args_table) -- create one entity; args decoded from JSON by caller.
    -- v0: no inventory deduction (no actor yet -- #53).
    place = function(args)
      local ok, result = pcall(place, args or {})
      if not ok then
        flog("place pcall error: " .. tostring(result))
        return err_result("bad arguments")
      end
      return result
    end,
  })
  flog("remote interface 'factogent' registered")
end

script.on_init(function()
  flog("on_init")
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
