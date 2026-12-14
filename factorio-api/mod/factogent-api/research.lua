-- Research queue write (add_research) + filtered technology read.
-- No researched=true cheats on the play path. Query planning (path_to
-- topological DFS + search/unlocks/available_packs predicates) lives in
-- research_query.lua (#781).

local util = require("util")
-- research_query.bind(research) below hands it the shared extraction
-- helpers; Factorio forbids require outside the load phase, so no lazy
-- require in either direction (#781).
local research_query = require("research_query")

local research = {}

local FILTER_NAMES = {
  current = true,
  queued = true,
  locked = true,
  researched = true,
  available = true,
}

local DEFAULT_FILTERS = { "current", "queued", "available" }

local function prereqs_met(tech)
  for _, pre in pairs(tech.prerequisites) do
    if not pre.researched then
      return false
    end
  end
  return true
end

local function is_available(tech, force)
  if tech.researched or not force.research_enabled or not tech.enabled then
    return false
  end
  return prereqs_met(tech)
end

local function is_locked(tech, force)
  if tech.researched then
    return false
  end
  if not force.research_enabled or not tech.enabled then
    return true
  end
  return not prereqs_met(tech)
end

local function prereq_names(tech)
  local names = {}
  for name, _ in pairs(tech.prerequisites) do
    names[#names + 1] = name
  end
  table.sort(names)
  return names
end

-- Sorted forward graph edges (LuaTechnology.successors keys); nil when empty.
local function successor_names(tech)
  local names = {}
  local succ = tech.successors
  if type(succ) == "table" then
    for name, _ in pairs(succ) do
      if type(name) == "string" and name ~= "" then
        names[#names + 1] = name
      end
    end
  end
  if #names == 0 then
    return nil
  end
  table.sort(names)
  return names
end

local function science_cost(tech)
  local ingredients = {}
  local raw = tech.research_unit_ingredients
  if raw then
    for _, ing in pairs(raw) do
      local iname = ing.name
      local amount = ing.amount
      if type(iname) == "string" and type(amount) == "number" then
        ingredients[#ingredients + 1] = { name = iname, amount = amount }
      end
    end
  end
  table.sort(ingredients, function(a, b)
    return a.name < b.name
  end)
  return {
    count = tech.research_unit_count,
    energy = tech.research_unit_energy,
    ingredients = ingredients,
  }
end

-- JSON-safe name from string or ItemIDFilter / EntityIDFilter table.
local function id_filter_name(raw)
  if type(raw) == "string" and raw ~= "" then
    return raw
  end
  if type(raw) == "table" and type(raw.name) == "string" and raw.name ~= "" then
    return raw.name
  end
  return nil
end

-- Serialize LuaTechnologyPrototype.research_trigger (omit when absent).
local function research_trigger_row(tech)
  local proto = tech.prototype
  if not proto then
    return nil
  end
  local trig = proto.research_trigger
  if not trig or type(trig) ~= "table" then
    return nil
  end
  local t = trig.type
  if type(t) ~= "string" or t == "" then
    return nil
  end
  local out = { type = t }
  if t == "craft-item" or t == "send-item-to-orbit" then
    local item = id_filter_name(trig.item)
    if item then
      out.item = item
    end
    if type(trig.count) == "number" then
      out.count = trig.count
    end
  elseif t == "mine-entity" then
    local entity = id_filter_name(trig.entity)
    if entity then
      out.entity = entity
    end
    if type(trig.entities) == "table" then
      local names = {}
      for _, e in pairs(trig.entities) do
        local ename = id_filter_name(e)
        if ename then
          names[#names + 1] = ename
        end
      end
      table.sort(names)
      if #names > 0 then
        out.entities = names
      end
    end
  elseif t == "craft-fluid" then
    if type(trig.fluid) == "string" and trig.fluid ~= "" then
      out.fluid = trig.fluid
    end
    if type(trig.amount) == "number" then
      out.amount = trig.amount
    end
  elseif t == "capture-spawner" or t == "build-entity" then
    local entity = id_filter_name(trig.entity)
    if entity then
      out.entity = entity
    end
  end
  -- create-space-platform / scripted: type only (skip LocalisedString bodies).
  return out
end

-- Shared prototype-extraction helpers reused by research_query (#781): one
-- extractor, not a copy (docs/staging-get-research-effects.md). Bind hands
-- the module table to the query helpers at load time.
research.prereqs_met = prereqs_met
research.science_cost = science_cost
research.research_trigger_row = research_trigger_row
research_query.bind(research)

-- Compact non-unlock-recipe TechnologyModifier (#779). Deliberately drops
-- give-item (item/count) and change-recipe-productivity (change) payloads;
-- skips LocalisedString / effect_description / icons blobs.
local function effect_modifier_row(effect)
  local out = { type = effect.type }
  local modifier = effect.modifier
  if type(modifier) == "number" or type(modifier) == "boolean" then
    out.modifier = modifier
  end
  local space = id_filter_name(effect.space_location)
  if space then
    out.space_location = space
  end
  local quality = id_filter_name(effect.quality)
  if quality then
    out.quality = quality
  end
  local ammo = id_filter_name(effect.ammo_category)
  if ammo then
    out.ammo_category = ammo
  end
  local turret = id_filter_name(effect.turret_id)
  if turret then
    out.turret_id = turret
  end
  return out
end

-- Extract LuaTechnologyPrototype.effects into sparse row fields (#779).
-- Returns (unlocks_recipes|nil, other_effects|nil): sorted unlock-recipe
-- names and compact non-recipe modifiers; nil when the tech exposes none.
-- Kept on the research module so #781 (search/unlocks filters) reuses it.
function research.extract_effects(tech)
  local proto = tech.prototype
  if not proto then
    return nil, nil
  end
  local effects = proto.effects
  if type(effects) ~= "table" then
    return nil, nil
  end
  local unlocks = {}
  local others = {}
  for _, effect in pairs(effects) do
    if type(effect) == "table" then
      local etype = effect.type
      if type(etype) == "string" and etype ~= "" then
        if etype == "unlock-recipe" then
          local recipe = id_filter_name(effect.recipe)
          if recipe then
            unlocks[#unlocks + 1] = recipe
          end
        else
          others[#others + 1] = effect_modifier_row(effect)
        end
      end
    end
  end
  table.sort(unlocks)
  if #unlocks == 0 then
    unlocks = nil
  end
  if #others == 0 then
    others = nil
  end
  return unlocks, others
end

local function normalize_filters(raw)
  if raw == nil then
    local set = {}
    for _, name in ipairs(DEFAULT_FILTERS) do
      set[name] = true
    end
    return set, DEFAULT_FILTERS, nil
  end
  if type(raw) == "string" then
    if raw == "" or not FILTER_NAMES[raw] then
      return nil, nil, "bad arguments"
    end
    return { [raw] = true }, { raw }, nil
  end
  if type(raw) ~= "table" then
    return nil, nil, "bad arguments"
  end
  local set = {}
  local list = {}
  for _, item in pairs(raw) do
    if type(item) ~= "string" or item == "" or not FILTER_NAMES[item] then
      return nil, nil, "bad arguments"
    end
    if not set[item] then
      set[item] = true
      list[#list + 1] = item
    end
  end
  if #list == 0 then
    return nil, nil, "bad arguments"
  end
  table.sort(list)
  return set, list, nil
end

local function queue_snapshot(force)
  local queued_set = {}
  local queue_names = {}
  local q = force.research_queue
  if q then
    for _, tech in pairs(q) do
      local name = type(tech) == "string" and tech or (tech and tech.name)
      if type(name) == "string" and name ~= "" and not queued_set[name] then
        queued_set[name] = true
        queue_names[#queue_names + 1] = name
      end
    end
  end
  return queued_set, queue_names
end

local function tech_row(tech, force, queued_set, current_name)
  local name = tech.name
  local current = current_name == name
  local queued = queued_set[name] == true
  local researched = tech.researched == true
  local available = is_available(tech, force)
  local locked = is_locked(tech, force)
  local row = {
    name = name,
    prerequisites = prereq_names(tech),
    science_cost = science_cost(tech),
    researched = researched,
    enabled = tech.enabled == true,
    current = current,
    queued = queued,
    available = available,
    locked = locked,
  }
  local trigger = research_trigger_row(tech)
  if trigger then
    row.research_trigger = trigger
  end
  -- #779: sparse effects/unlocks, forward edges, multi-level metadata.
  local unlocks, others = research.extract_effects(tech)
  if unlocks then
    row.unlocks_recipes = unlocks
  end
  if others then
    row.other_effects = others
  end
  local successors = successor_names(tech)
  if successors then
    row.successors = successors
  end
  local proto = tech.prototype
  local max_level = proto and proto.max_level
  if type(max_level) == "number" and max_level > 1 then
    row.level = tech.level
    if max_level >= 4294967295 then
      row.infinite = true
    else
      row.max_level = max_level
    end
  end
  return row
end

local function matches_filters(row, filters)
  if filters.current and row.current then
    return true
  end
  if filters.queued and row.queued then
    return true
  end
  if filters.researched and row.researched then
    return true
  end
  if filters.available and row.available then
    return true
  end
  if filters.locked and row.locked then
    return true
  end
  return false
end

-- #781 browse predicates (AND-combined): search / unlocks / available_packs.
-- Row-based: consumes tech_row output (unlocks_recipes / other_effects /
-- science_cost), so extract_effects runs once per tech, not twice.
local function query_matches(row, search, unlocks, packs_allowed)
  if search and not research_query.matches_search(row, search) then
    return false
  end
  if unlocks and not research_query.matches_unlocks(row, unlocks) then
    return false
  end
  if packs_allowed
    and not research_query.matches_packs(row, packs_allowed) then
    return false
  end
  return true
end

function research.get(args)
  args = args or {}

  -- #781 argument validation (before any world read).
  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return util.err_result("bad arguments")
  end
  if name_filter == "" then
    return util.err_result("bad arguments")
  end

  local path_to = args.path_to
  if path_to ~= nil then
    if type(path_to) ~= "string" or path_to == "" then
      return util.err_result("bad arguments")
    end
    if name_filter ~= nil then
      return util.err_result("bad arguments")
    end
  end

  local search = args.search
  if search ~= nil and (type(search) ~= "string" or search == "") then
    return util.err_result("bad arguments")
  end
  local unlocks = args.unlocks
  if unlocks ~= nil and (type(unlocks) ~= "string" or unlocks == "") then
    return util.err_result("bad arguments")
  end

  local packs_allowed = nil
  if args.available_packs ~= nil then
    if type(args.available_packs) ~= "table" then
      return util.err_result("bad arguments")
    end
    packs_allowed = {}
    local pack_count = 0
    for _, item in pairs(args.available_packs) do
      if type(item) ~= "string" or item == "" then
        return util.err_result("bad arguments")
      end
      if not packs_allowed[item] then
        packs_allowed[item] = true
        pack_count = pack_count + 1
      end
    end
    if pack_count == 0 then
      return util.err_result("bad arguments")
    end
  end

  local limit = args.limit
  if limit ~= nil then
    if type(limit) ~= "number" or limit ~= math.floor(limit)
      or limit < research_query.LIMIT_MIN
      or limit > research_query.LIMIT_MAX then
      return util.err_result("bad arguments")
    end
  end

  -- search/unlocks without an explicit filter search all states, so a
  -- locked recipe/planet lookup works in one call (#781).
  local raw_filter = args.filter
  if raw_filter == nil and (search ~= nil or unlocks ~= nil) then
    raw_filter = {
      "current", "queued", "available", "locked", "researched",
    }
  end
  local filters, filter_list, ferr = normalize_filters(raw_filter)
  if ferr then
    return util.err_result(ferr)
  end

  local force, forcerr = util.resolve_force("player")
  if forcerr then
    return util.err_result(forcerr)
  end

  local queued_set, queue_names = queue_snapshot(force)
  local current = force.current_research
  local current_name = current and current.name or nil

  if path_to ~= nil then
    return research_query.plan_path(
      force, path_to, current_name, queue_names
    )
  end

  local technologies = {}
  if name_filter then
    local tech = force.technologies[name_filter]
    if not tech then
      return util.err_result("unknown technology")
    end
    local row = tech_row(tech, force, queued_set, current_name)
    if matches_filters(row, filters) then
      technologies[1] = row
    end
  else
    for _, tech in pairs(force.technologies) do
      if tech and tech.valid then
        local row = tech_row(tech, force, queued_set, current_name)
        if matches_filters(row, filters)
          and query_matches(row, search, unlocks, packs_allowed) then
          technologies[#technologies + 1] = row
        end
      end
    end
    table.sort(technologies, function(a, b)
      return a.name < b.name
    end)
  end

  -- #781 caps: an explicit limit caps the list; an omitted limit with
  -- locked included (no name/path_to) caps at LIMIT_DEFAULT and reports
  -- truncated + matched=total so Space Age locked dumps stay compact.
  local cap = limit
  local default_cap = false
  if cap == nil and filters.locked and name_filter == nil then
    cap = research_query.LIMIT_DEFAULT
    default_cap = true
  end
  local matched_total = #technologies
  local truncated = false
  if cap ~= nil and matched_total > cap then
    local kept = {}
    for i = 1, cap do
      kept[i] = technologies[i]
    end
    technologies = kept
    truncated = default_cap
  end
  local matched = truncated and matched_total or #technologies

  util.flog("get_research matched=" .. tostring(matched))
  local payload = {
    current_research = current_name,
    research_progress = force.research_progress,
    research_enabled = force.research_enabled == true,
    queue = queue_names,
    filter = filter_list,
    matched = matched,
    technologies = technologies,
  }
  if truncated then
    payload.truncated = true
  end
  return util.ok_result(payload)
end

function research.set(args)
  local name = args.name
  if type(name) ~= "string" or name == "" then
    return util.err_result("bad arguments")
  end

  local force, ferr = util.resolve_force("player")
  if ferr then
    return util.err_result(ferr)
  end

  local tech = force.technologies[name]
  if not tech then
    return util.err_result("unknown technology")
  end

  if tech.researched or not force.research_enabled then
    return util.err_result("cannot research")
  end

  local queued = force.add_research(name)
  if not queued then
    return util.err_result("cannot research")
  end

  util.flog("set_research name=" .. name)
  return util.ok_result({
    name = name,
    queued = true,
    current_research = force.current_research and force.current_research.name or nil,
    research_progress = force.research_progress,
  })
end

return research
