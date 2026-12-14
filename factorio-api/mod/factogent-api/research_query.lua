-- Tech-tree query helpers for get_research (#781): the path_to topological
-- prerequisite planner, the search/unlocks/available_packs browse predicates,
-- and the locked-dump cap constants.
--
-- Prototype extraction stays owned by research.lua — plan_path reuses the
-- bound research module's prereqs_met / science_cost / research_trigger_row
-- (and the row predicates consume tech_row output, which already carries
-- research.extract_effects results); nothing here re-walks prototype effects.
-- Factorio forbids require outside the mod load phase, so research.lua binds
-- its module table via research_query.bind at load time (no lazy require).

local util = require("util")

local research_query = {}

research_query.LIMIT_MIN = 1
research_query.LIMIT_MAX = 200
research_query.LIMIT_DEFAULT = 50

local research_mod = nil

-- research.lua calls this once at load time with its own module table.
function research_query.bind(mod)
  research_mod = mod
end

local function has_substring(haystack, needle)
  if type(haystack) ~= "string" or type(needle) ~= "string" then
    return false
  end
  return string.find(
    string.lower(haystack), string.lower(needle), 1, true
  ) ~= nil
end

-- Names a browse row exposes for search/unlocks matching: unlocked recipe
-- names (row.unlocks_recipes) + unlocked space-location names
-- (row.other_effects[].space_location, carried from unlock-space-location
-- effects).
local function unlocked_row_names(row)
  local names = {}
  local recipes = row.unlocks_recipes
  if type(recipes) == "table" then
    for _, name in ipairs(recipes) do
      if type(name) == "string" and name ~= "" then
        names[#names + 1] = name
      end
    end
  end
  local effects = row.other_effects
  if type(effects) == "table" then
    for _, effect in ipairs(effects) do
      local space = nil
      if type(effect) == "table" then
        space = effect.space_location
      end
      if type(space) == "string" and space ~= "" then
        names[#names + 1] = space
      end
    end
  end
  return names
end

-- search: case-insensitive substring on the tech name, unlocked recipe
-- names, or unlocked space-location names.
function research_query.matches_search(row, needle)
  if has_substring(row.name, needle) then
    return true
  end
  for _, name in ipairs(unlocked_row_names(row)) do
    if has_substring(name, needle) then
      return true
    end
  end
  return false
end

-- unlocks: exact match on an unlocked recipe or space-location name.
function research_query.matches_unlocks(row, target)
  for _, name in ipairs(unlocked_row_names(row)) do
    if name == target then
      return true
    end
  end
  return false
end

-- available_packs: keep techs whose science_cost ingredients are all inside
-- the allowed pack set (trigger techs with empty ingredients pass).
function research_query.matches_packs(row, allowed)
  local cost = row.science_cost
  local ingredients = nil
  if type(cost) == "table" then
    ingredients = cost.ingredients
  end
  if type(ingredients) ~= "table" then
    return true
  end
  for _, ing in ipairs(ingredients) do
    if type(ing) == "table" and not allowed[ing.name] then
      return false
    end
  end
  return true
end

-- Cycle-safe post-order DFS over tech.prerequisites: all unresearched
-- ancestors (plus target when unresearched) in topological order — every
-- prerequisite is emitted before its dependent, so immediately-available
-- leaves come first. Prereq keys are sorted alphabetically before recursing
-- so the order is deterministic across Lua table iteration.
local function missing_order(force, target_name)
  local order = {}
  local visited = {}

  local function visit(name)
    if visited[name] then
      return
    end
    visited[name] = true
    local tech = force.technologies[name]
    if not tech or tech.researched then
      return
    end
    local prereqs = {}
    for pname, _ in pairs(tech.prerequisites) do
      prereqs[#prereqs + 1] = pname
    end
    table.sort(prereqs)
    for _, pname in ipairs(prereqs) do
      visit(pname)
    end
    order[#order + 1] = name
  end

  visit(target_name)
  return order
end

-- One-call path_to planner payload. research.get validates argument
-- exclusivity and resolves the force first; returns the util ok/err JSON.
function research_query.plan_path(
  force, target_name, current_name, queue_names
)
  local target = force.technologies[target_name]
  if not target then
    return util.err_result("unknown technology")
  end
  local mods = research_mod
  local order = missing_order(force, target_name)
  local rows = {}
  local totals = {}
  local triggers = {}
  for _, name in ipairs(order) do
    local tech = force.technologies[name]
    local available = mods.prereqs_met(tech)
    local cost = mods.science_cost(tech)
    rows[#rows + 1] = {
      name = name,
      available = available,
      science_cost = cost,
    }
    for _, ing in ipairs(cost.ingredients) do
      totals[ing.name] = (totals[ing.name] or 0)
        + ing.amount * cost.count
    end
    local trig = mods.research_trigger_row(tech)
    if trig then
      triggers[#triggers + 1] = {
        name = name,
        available = available,
        research_trigger = trig,
      }
    end
  end
  return util.ok_result({
    path_to = target_name,
    already_researched = target.researched == true,
    missing_count = #order,
    missing_prerequisites = rows,
    total_science_cost = totals,
    blocking_triggers = triggers,
    current_research = current_name,
    queue = queue_names,
  })
end

return research_query