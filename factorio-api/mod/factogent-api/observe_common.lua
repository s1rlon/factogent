-- Shared area / filter / row helpers for observe and observe_counts.

local util = require("util")
local agent = require("agent")
local entity_runtime = require("entity_runtime")
local observe_entity_detail = require("observe_entity_detail")

local observe_common = {}

local MOVING_UNIT_TYPES = {
  ["unit"] = true,
  ["spider-unit"] = true,
  ["segmented-unit"] = true,
  ["segment"] = true,
}

observe_common.RADIUS_DEFAULT = 16
observe_common.RADIUS_MAX = 64
observe_common.LIMIT_DEFAULT = 50
observe_common.LIMIT_MAX = 100

local DETAIL_KEYS = {
  x = true,
  y = true,
  radius = true,
  surface = true,
  type = true,
  name = true,
  ghost_name = true,
  ghost = true,
  force = true,
  resource_name = true,
  status = true,
  offset = true,
  limit = true,
}

local COUNTS_KEYS = {
  x = true,
  y = true,
  radius = true,
  surface = true,
  type = true,
  name = true,
  ghost_name = true,
  ghost = true,
  force = true,
  resource_name = true,
  status = true,
}

-- Reverse map defines.entity_status id → stable snake name.
local STATUS_NAMES = {}
for name, id in pairs(defines.entity_status) do
  if type(name) == "string" and type(id) == "number" then
    STATUS_NAMES[id] = name
  end
end

observe_common.STATUS_NAMES = STATUS_NAMES

local function reject_unknown(args, allowed)
  for key, _ in pairs(args) do
    if type(key) == "string" and not allowed[key] then
      return false
    end
  end
  return true
end

--- Normalize string or array-of-strings into a set + ordered list. nil → nil,nil.
local function normalize_string_filter(val)
  if val == nil then
    return nil, nil
  end
  if type(val) == "string" then
    if val == "" then
      return nil, "bad arguments"
    end
    return { [val] = true }, { val }
  end
  if type(val) ~= "table" then
    return nil, "bad arguments"
  end
  local set = {}
  local list = {}
  for _, item in pairs(val) do
    if type(item) ~= "string" or item == "" then
      return nil, "bad arguments"
    end
    if not set[item] then
      set[item] = true
      list[#list + 1] = item
    end
  end
  if #list == 0 then
    return nil, "bad arguments"
  end
  return set, list
end

function observe_common.is_ghost(ent)
  local name = ent.name
  return name == "entity-ghost" or name == "tile-ghost"
end

function observe_common.status_name(ent)
  local status = ent.status
  if status == nil then
    return nil
  end
  return STATUS_NAMES[status]
end

function observe_common.parse_area_args(args, allowed)
  if type(args) ~= "table" then
    return nil, "bad arguments"
  end
  if not reject_unknown(args, allowed) then
    return nil, "bad arguments"
  end

  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return nil, "bad arguments"
  end

  local radius = args.radius
  if radius == nil then
    radius = observe_common.RADIUS_DEFAULT
  end
  if type(radius) ~= "number" then
    return nil, "bad arguments"
  end
  radius = math.min(math.max(radius, 1), observe_common.RADIUS_MAX)

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return nil, serr
  end

  local type_set, type_list_or_err = normalize_string_filter(args.type)
  if type_list_or_err == "bad arguments" then
    return nil, "bad arguments"
  end
  local type_list = type_list_or_err

  local name_set, name_list_or_err = normalize_string_filter(args.name)
  if name_list_or_err == "bad arguments" then
    return nil, "bad arguments"
  end
  local name_list = name_list_or_err

  local ghost_name_set, ghost_name_list_or_err = normalize_string_filter(args.ghost_name)
  if ghost_name_list_or_err == "bad arguments" then
    return nil, "bad arguments"
  end
  local ghost_name_list = ghost_name_list_or_err

  local resource_name_set, resource_name_list_or_err = normalize_string_filter(args.resource_name)
  if resource_name_list_or_err == "bad arguments" then
    return nil, "bad arguments"
  end
  local resource_name_list = resource_name_list_or_err

  local status_set, status_list_or_err = normalize_string_filter(args.status)
  if status_list_or_err == "bad arguments" then
    return nil, "bad arguments"
  end
  local status_list = status_list_or_err

  local ghost = args.ghost
  if ghost ~= nil and type(ghost) ~= "boolean" then
    return nil, "bad arguments"
  end

  local force = args.force
  if force ~= nil then
    if type(force) ~= "string" or force == "" then
      return nil, "bad arguments"
    end
    if not game.forces[force] then
      return nil, "unknown force"
    end
  end

  local chart_force = game.forces["player"]
  if not chart_force then
    return nil, "unknown force"
  end

  local agent_character = agent.find_agent_character(surface, chart_force)
  if not agent_character then
    agent_character = false
  end

  return {
    x = x,
    y = y,
    radius = radius,
    surface = surface,
    chart_force = chart_force,
    agent_character = agent_character,
    chunk_vis_cache = {},
    area = {
      { x - radius, y - radius },
      { x + radius, y + radius },
    },
    type_set = type_set,
    type_list = type_list,
    name_set = name_set,
    name_list = name_list,
    ghost_name_set = ghost_name_set,
    ghost_name_list = ghost_name_list,
    resource_name_set = resource_name_set,
    resource_name_list = resource_name_list,
    resource_name_requested = args.resource_name ~= nil,
    status_set = status_set,
    status_list = status_list,
    ghost = ghost,
    force = force,
  }, nil
end

function observe_common.parse_counts_args(args)
  return observe_common.parse_area_args(args, COUNTS_KEYS)
end

function observe_common.parse_detail_args(args)
  local parsed, err = observe_common.parse_area_args(args, DETAIL_KEYS)
  if err then
    return nil, err
  end

  local offset = args.offset
  if offset == nil then
    offset = 0
  end
  if type(offset) ~= "number" or offset < 0 or offset ~= math.floor(offset) then
    return nil, "bad arguments"
  end

  local limit = args.limit
  if limit == nil then
    limit = observe_common.LIMIT_DEFAULT
  end
  if type(limit) ~= "number" or limit < 1 or limit ~= math.floor(limit) then
    return nil, "bad arguments"
  end
  limit = math.min(limit, observe_common.LIMIT_MAX)

  parsed.offset = offset
  parsed.limit = limit
  return parsed, nil
end

local function matches_set(set, value)
  if set == nil then
    return true
  end
  return set[value] == true
end

local function chunk_visibility_at(filters, pos)
  local cx = math.floor(pos.x / 32)
  local cy = math.floor(pos.y / 32)
  local key = cx .. "," .. cy
  local cache = filters.chunk_vis_cache
  local vis = cache[key]
  if vis == nil then
    vis = agent.chunk_visibility(
      filters.chart_force,
      filters.surface,
      { x = cx, y = cy },
      filters.agent_character
    )
    cache[key] = vis
  end
  return vis
end

function observe_common.entity_visibility(ent, filters)
  return chunk_visibility_at(filters, ent.position)
end

--- Moving non-player units + ground piles are hidden under charted fog
--- (observe collect + get_entity #771 share this one rule).
function observe_common.is_hidden_under_fog(ent)
  local etype = ent.type
  if etype == "item-entity" then
    return true
  end
  if MOVING_UNIT_TYPES[etype] then
    local eforce = ent.force
    if not eforce or eforce.name ~= "player" then
      return true
    end
  end
  return false
end

function observe_common.entity_matches(ent, filters, vis)
  if not matches_set(filters.name_set, ent.name) then
    return false
  end
  if not matches_set(filters.type_set, ent.type) then
    return false
  end

  local ghost = observe_common.is_ghost(ent)
  if filters.ghost == true and not ghost then
    return false
  end
  if filters.ghost == false and ghost then
    return false
  end

  if filters.ghost_name_set then
    if not ghost then
      return false
    end
    if not matches_set(filters.ghost_name_set, ent.ghost_name) then
      return false
    end
  end

  if filters.force and ent.force and ent.force.name ~= filters.force then
    return false
  end

  if filters.status_set then
    if vis ~= nil and vis ~= "visible" then
      return false
    end
    local st = observe_common.status_name(ent)
    if st == nil or not matches_set(filters.status_set, st) then
      return false
    end
  end

  return true
end

function observe_common.collect_entities(filters)
  local query = { area = filters.area }
  if filters.force then
    query.force = filters.force
  end
  -- Push simple name/type into the engine filter when present.
  if filters.name_list then
    if #filters.name_list == 1 then
      query.name = filters.name_list[1]
    else
      query.name = filters.name_list
    end
  end
  if filters.type_list then
    if #filters.type_list == 1 then
      query.type = filters.type_list[1]
    else
      query.type = filters.type_list
    end
  elseif filters.ghost == true then
    query.type = { "entity-ghost", "tile-ghost" }
  end

  local ents = filters.surface.find_entities_filtered(query)
  local matched = {}
  for _, ent in pairs(ents) do
    if ent.valid then
      local vis = observe_common.entity_visibility(ent, filters)
      local visible_ok = vis == "visible"
        or (vis == "charted" and not observe_common.is_hidden_under_fog(ent))
      if visible_ok and observe_common.entity_matches(ent, filters, vis) then
        matched[#matched + 1] = ent
      end
    end
  end
  return matched
end

function observe_common.collect_resources(filters)
  local query = { area = filters.area, type = "resource" }
  if filters.resource_name_list then
    if #filters.resource_name_list == 1 then
      query.name = filters.resource_name_list[1]
    else
      query.name = filters.resource_name_list
    end
  end
  local ents = filters.surface.find_entities_filtered(query)
  local matched = {}
  for _, ent in pairs(ents) do
    if ent.valid then
      local vis = observe_common.entity_visibility(ent, filters)
      if vis ~= "uncharted" then
        if
          filters.resource_name_set == nil
          or filters.resource_name_set[ent.name]
        then
          matched[#matched + 1] = ent
        end
      end
    end
  end
  return matched
end

function observe_common.entity_row(ent, visibility)
  local vis = visibility or "visible"
  local ghost = observe_common.is_ghost(ent)
  local row = {
    name = ent.name,
    type = ent.type,
    position = { x = ent.position.x, y = ent.position.y },
    ghost = ghost,
  }
  if ghost then
    row.ghost_name = ent.ghost_name
  end
  if ent.force then
    row.force = ent.force.name
  end
  -- Entity identity (#505): cross-references drop_target / pickup_target /
  -- belt_neighbours / place / observe_map legend rows. Both tiers; nil on
  -- trees/rocks/resources → omit (sparse payload convention).
  if type(ent.unit_number) == "number" then
    row.unit_number = ent.unit_number
  end
  if vis == "charted" then
    row.visibility = "charted"
    -- Recipe under fog (#505): player-force crafting machines / ghosts only
    -- (vanilla Alt-mode map-view spirit — own factory's configured recipes
    -- are static layout info); omit on non-player forces.
    local recipe = entity_runtime.recipe_name(ent)
    if recipe ~= nil then
      local eforce = ent.force
      if eforce and eforce.name == "player" then
        row.recipe = recipe
      end
    end
  else
    local hr = ent.get_health_ratio and ent.get_health_ratio() or nil
    if hr ~= nil then
      row.health_ratio = hr
    end
    local st = observe_common.status_name(ent)
    if st ~= nil then
      row.status = st
    end
    -- Current recipe of crafting machines (#505); omit when unset /
    -- non-crafter.
    local recipe = entity_runtime.recipe_name(ent)
    if recipe ~= nil then
      row.recipe = recipe
    end
  end
  observe_entity_detail.enrich(row, ent, ghost, vis)
  return row
end

function observe_common.resource_row(ent)
  return {
    name = ent.name,
    position = { x = ent.position.x, y = ent.position.y },
    amount = ent.amount,
  }
end

function observe_common.sort_named_rows(rows)
  table.sort(rows, function(a, b)
    if a.name ~= b.name then
      return a.name < b.name
    end
    if a.position.x ~= b.position.x then
      return a.position.x < b.position.x
    end
    return a.position.y < b.position.y
  end)
end

--- Slice sorted rows with shared offset/limit. Returns page, matched, returned, has_more, next_offset|nil.
function observe_common.page_rows(rows, offset, limit)
  local matched = #rows
  local page = {}
  local returned = 0
  local start_i = offset + 1
  local end_i = math.min(matched, offset + limit)
  if start_i <= end_i then
    for i = start_i, end_i do
      returned = returned + 1
      page[returned] = rows[i]
    end
  end
  local has_more = offset + returned < matched
  local next_offset = nil
  if has_more then
    next_offset = offset + returned
  end
  return page, matched, returned, has_more, next_offset
end

return observe_common
