-- Whole-surface functional zone overview (#822): cluster force-player
-- non-ghost functional buildings into spatial zones with bbox/center/
-- machines + sparse recipes/problems/nearby chart tags. Strictly
-- read-only, never spawns. FoW rationale: the whole-surface force="player"
-- scan is self-knowledge (player-built entities only; no terrain/resource/
-- enemy reads) → zero FoW leak by construction, no per-chunk gating needed
-- (unlike find_patches). Complementary, not duplicative: find_patches
-- (kind=factory) = charted coarse geographic survey; this = whole-surface
-- functional overview with recipe/entity/status filters.

local util = require("util")
local entity_runtime = require("entity_runtime")
local observe_common = require("observe_common")

local factory_overview = {}

-- Engine-side scan cap (EntitySearchFilters.limit, verified 2.1.28): never
-- fetch-then-slice. Cap reached → truncated.
local ENTITY_SCAN_CAP = 5000
-- Returned zone cap (machine-count-desc sort) + totals key cap (#772
-- observe_map tile_counts top-24 precedent).
local ZONES_CAP = 40
local TOTALS_CAP = 24
-- Grid-cell / merge radius (tiles), clamped [8, 128].
local CLUSTER_RADIUS_DEFAULT = 28
local CLUSTER_RADIUS_MIN = 8
local CLUSTER_RADIUS_MAX = 128

-- Canonical 2.1 functional entity types (plan #822). Linear connectors
-- (belts/pipes/poles/rails/walls/gates/inserters) are deliberately absent:
-- a single power-pole line or main bus must never collapse the surface into
-- one giant zone.
local CLUSTER_TYPES = {
  "assembling-machine",
  "furnace",
  "mining-drill",
  "lab",
  "boiler",
  "generator",
  "solar-panel",
  "accumulator",
  "reactor",
  "fusion-reactor",
  "fusion-generator",
  "offshore-pump",
  "pump",
  "storage-tank",
  "roboport",
  "rocket-silo",
  "cargo-landing-pad",
  "space-platform-hub",
  "ammo-turret",
  "electric-turret",
  "fluid-turret",
  "artillery-turret",
  "radar",
  "beacon",
  "agricultural-tower",
  "container",
  "logistic-container",
  "train-stop",
}

-- Non-healthy defines.entity_status names counted in zone `problems`
-- (all 12 verified vs official 2.1.28; "normal" and anything else is not
-- a problem). Mapped names come from observe_common.STATUS_NAMES so they
-- match observe/get_entity exactly.
local PROBLEM_STATUSES = {
  no_power = true,
  low_power = true,
  no_fuel = true,
  no_ingredients = true,
  full_output = true,
  no_recipe = true,
  no_minable_resources = true,
  fluid_ingredient_shortage = true,
  item_ingredient_shortage = true,
  disabled_by_control_behavior = true,
  frozen = true,
  not_plugged_in_electric_network = true,
}

local ALLOWED_KEYS = {
  surface = true,
  recipe = true,
  entity = true,
  status = true,
  cluster_radius = true,
}

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED_KEYS[key] then
      return false
    end
  end
  return true
end

local function round1(v)
  return math.floor(v * 10 + 0.5) / 10
end

local function is_ghost_name(name)
  return name == "entity-ghost" or name == "tile-ghost"
end

-- Player chart tags on the surface, excluding the agent's own blip
-- (storage.agent_chart_tag_number). Rows: {tag_number, position, text,
-- icon?}; icon is a compact SignalID copy {type?, name?, quality?} —
-- official 2.1.28 runtime-api.json: LuaCustomChartTag.icon read_type is
-- SignalID (a table) or nil, never a number. Omitted when unreadable
-- (sparse convention). Invalid/unreadable tags are skipped, never fatal.
local function player_chart_tags(force, surface)
  local agent_tag = storage.agent_chart_tag_number
  local rows = {}
  local ok, tags = pcall(function()
    return force.find_chart_tags(surface)
  end)
  if not ok or tags == nil then
    return rows
  end
  for _, tag in pairs(tags) do
    local valid_ok, valid = pcall(function()
      return tag.valid
    end)
    if valid_ok and valid then
      local number_ok, tag_number = pcall(function()
        return tag.tag_number
      end)
      local position_ok, position = pcall(function()
        return tag.position
      end)
      local text_ok, text = pcall(function()
        return tag.text
      end)
      if
        number_ok
        and position_ok
        and text_ok
        and tag_number ~= agent_tag
        and type(text) == "string"
      then
        local row = {
          tag_number = tag_number,
          position = { x = position.x, y = position.y },
          text = text,
        }
        -- SignalID table {type?, name?, quality?} (all optional; `type`
        -- reads nil for item signals) — copy the present fields only.
        local icon_ok, icon = pcall(function()
          return tag.icon
        end)
        if icon_ok and type(icon) == "table" then
          local icon_row = {}
          local itype_ok, icon_type = pcall(function()
            return icon.type
          end)
          if itype_ok and icon_type ~= nil then
            icon_row.type = icon_type
          end
          local iname_ok, icon_name = pcall(function()
            return icon.name
          end)
          if iname_ok and type(icon_name) == "string" then
            icon_row.name = icon_name
          end
          local iquality_ok, icon_quality = pcall(function()
            return icon.quality
          end)
          if iquality_ok and icon_quality ~= nil then
            icon_row.quality = icon_quality
          end
          if next(icon_row) ~= nil then
            row.icon = icon_row
          end
        end
        rows[#rows + 1] = row
      end
    end
  end
  return rows
end

-- Union-find over grid cells of size `radius`: entities in the same or
-- 8-neighboring cells within Euclidean distance <= radius merge (plan
-- #822 §2). Each pair is checked once (j > i); O(N) average over cell
-- buckets. Returns groups: root index → member entity list.
local function cluster_entities(entities, radius)
  local n = #entities
  local parent = {}
  for i = 1, n do
    parent[i] = i
  end
  local function find(i)
    local root = i
    while parent[root] ~= root do
      root = parent[root]
    end
    while parent[i] ~= root do
      local next_i = parent[i]
      parent[i] = root
      i = next_i
    end
    return root
  end

  local cells = {}
  local cell_of = {}
  for i = 1, n do
    local pos = entities[i].position
    local cx = math.floor(pos.x / radius)
    local cy = math.floor(pos.y / radius)
    local key = cx .. "," .. cy
    cell_of[i] = { cx = cx, cy = cy }
    local bucket = cells[key]
    if not bucket then
      bucket = {}
      cells[key] = bucket
    end
    bucket[#bucket + 1] = i
  end

  local r2 = radius * radius
  for i = 1, n do
    local pos = entities[i].position
    local cell = cell_of[i]
    for dx = -1, 1 do
      for dy = -1, 1 do
        local bucket = cells[(cell.cx + dx) .. "," .. (cell.cy + dy)]
        if bucket then
          for _, j in ipairs(bucket) do
            if j > i then
              local other = entities[j].position
              local ddx = pos.x - other.x
              local ddy = pos.y - other.y
              if ddx * ddx + ddy * ddy <= r2 then
                local ri, rj = find(i), find(j)
                if ri ~= rj then
                  parent[rj] = ri
                end
              end
            end
          end
        end
      end
    end
  end

  local groups = {}
  for i = 1, n do
    local root = find(i)
    local group = groups[root]
    if not group then
      group = {}
      groups[root] = group
    end
    group[#group + 1] = entities[i]
  end
  return groups
end

-- Top TOTALS_CAP keys by count desc (tie-break name asc) — the #772
-- observe_map tile_counts shape: {name = count} object.
local function cap_totals(name_counts)
  local rows = {}
  for name, count in pairs(name_counts) do
    rows[#rows + 1] = { name = name, count = count }
  end
  table.sort(rows, function(a, b)
    if a.count ~= b.count then
      return a.count > b.count
    end
    return a.name < b.name
  end)
  local out = {}
  local total_keys = #rows
  for i = 1, math.min(total_keys, TOTALS_CAP) do
    out[rows[i].name] = rows[i].count
  end
  return out, total_keys > TOTALS_CAP
end

function factory_overview.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local surface, surf_err = util.resolve_surface(args.surface)
  if not surface then
    return util.err_result(surf_err or "unknown surface")
  end
  local force = game.forces["player"]
  if not force then
    return util.err_result("unknown force")
  end

  local recipe_filter = args.recipe
  if recipe_filter ~= nil then
    if type(recipe_filter) ~= "string" or recipe_filter == "" then
      return util.err_result("bad arguments")
    end
  end
  local entity_filter = args.entity
  if entity_filter ~= nil then
    if type(entity_filter) ~= "string" or entity_filter == "" then
      return util.err_result("bad arguments")
    end
  end
  local status_filter = args.status
  if status_filter ~= nil then
    if type(status_filter) ~= "string" or status_filter == "" then
      return util.err_result("bad arguments")
    end
  end

  local radius = CLUSTER_RADIUS_DEFAULT
  if args.cluster_radius ~= nil then
    if
      type(args.cluster_radius) ~= "number"
      or args.cluster_radius ~= args.cluster_radius
    then
      return util.err_result("bad arguments")
    end
    radius =
      math.min(
        math.max(args.cluster_radius, CLUSTER_RADIUS_MIN),
        CLUSTER_RADIUS_MAX
      )
  end

  -- Engine-side limit on both find_entities_filtered shapes (plan #822
  -- §2): explicit entity name queries that exact name; otherwise the
  -- functional CLUSTER_TYPES whitelist.
  local query = { force = "player", limit = ENTITY_SCAN_CAP }
  if entity_filter then
    query.name = entity_filter
  else
    query.type = CLUSTER_TYPES
  end
  local scanned = surface.find_entities_filtered(query) or {}
  local truncated = #scanned >= ENTITY_SCAN_CAP

  local entities = {}
  for _, ent in pairs(scanned) do
    if ent.valid and not is_ghost_name(ent.name) then
      local keep = true
      if recipe_filter then
        keep = entity_runtime.recipe_name(ent) == recipe_filter
      end
      if keep and status_filter then
        keep = observe_common.status_name(ent) == status_filter
      end
      if keep then
        entities[#entities + 1] = ent
      end
    end
  end

  local tag_rows = player_chart_tags(force, surface)

  -- Cluster → zone rows. Sort: machine count desc, tie-break center.x,
  -- center.y (deterministic); cap ZONES_CAP.
  local groups = cluster_entities(entities, radius)
  local zones = {}
  for _, members in pairs(groups) do
    local min_x, min_y = math.huge, math.huge
    local max_x, max_y = -math.huge, -math.huge
    local sum_x, sum_y = 0, 0
    local machines = {}
    local recipes = {}
    local problems = {}
    local recipe_count, problem_count = 0, 0
    for _, ent in ipairs(members) do
      local pos = ent.position
      local fx, fy = math.floor(pos.x), math.floor(pos.y)
      min_x = math.min(min_x, fx)
      max_x = math.max(max_x, fx)
      min_y = math.min(min_y, fy)
      max_y = math.max(max_y, fy)
      sum_x = sum_x + pos.x
      sum_y = sum_y + pos.y
      machines[ent.name] = (machines[ent.name] or 0) + 1
      local recipe = entity_runtime.recipe_name(ent)
      if recipe then
        recipes[recipe] = (recipes[recipe] or 0) + 1
        recipe_count = recipe_count + 1
      end
      local status = observe_common.status_name(ent)
      if status and PROBLEM_STATUSES[status] then
        problems[status] = (problems[status] or 0) + 1
        problem_count = problem_count + 1
      end
    end
    local count = #members
    local zone = {
      bbox = {
        min_x = min_x,
        min_y = min_y,
        max_x = max_x,
        max_y = max_y,
      },
      center = {
        x = round1(sum_x / count),
        y = round1(sum_y / count),
      },
      entity_count = count,
      machines = machines,
    }
    -- Nearby player chart tags: position inside bbox expanded by radius.
    if #tag_rows > 0 then
      local zone_tags = {}
      for _, tag in ipairs(tag_rows) do
        local tx, ty = tag.position.x, tag.position.y
        if
          tx >= min_x - radius
          and tx <= max_x + radius
          and ty >= min_y - radius
          and ty <= max_y + radius
        then
          local label = tag.text
          if label == "" then
            -- Icon-only tag: fall back to the signal name.
            local icon = tag.icon
            if type(icon) == "table" and type(icon.name) == "string" then
              label = icon.name
            end
          end
          if label ~= "" then
            zone_tags[#zone_tags + 1] = label
          end
        end
      end
      if #zone_tags > 0 then
        zone.tags = zone_tags
      end
    end
    if recipe_count > 0 then
      zone.recipes = recipes
    end
    if problem_count > 0 then
      zone.problems = problems
    end
    zones[#zones + 1] = zone
  end

  table.sort(zones, function(a, b)
    if a.entity_count ~= b.entity_count then
      return a.entity_count > b.entity_count
    end
    if a.center.x ~= b.center.x then
      return a.center.x < b.center.x
    end
    return a.center.y < b.center.y
  end)
  local zone_count = #zones
  local zones_truncated = zone_count > ZONES_CAP
  local out_zones = {}
  for i = 1, math.min(zone_count, ZONES_CAP) do
    out_zones[i] = zones[i]
  end

  local name_counts = {}
  for _, ent in ipairs(entities) do
    name_counts[ent.name] = (name_counts[ent.name] or 0) + 1
  end
  local totals, totals_truncated = cap_totals(name_counts)

  local payload = {
    surface = surface.name,
    entity_count = #entities,
    zone_count = zone_count,
    totals = totals,
    zones = out_zones,
  }
  if truncated then
    payload.truncated = true
  end
  if zones_truncated then
    payload.zones_truncated = true
  end
  if totals_truncated then
    payload.totals_truncated = true
  end
  if #tag_rows > 0 then
    payload.tags = tag_rows
  end

  util.flog(
    "get_factory_overview surface="
      .. tostring(surface.name)
      .. " entities="
      .. tostring(#entities)
      .. " zones="
      .. tostring(zone_count)
      .. " truncated="
      .. tostring(truncated)
      .. " zones_truncated="
      .. tostring(zones_truncated)
  )
  return util.ok_result(payload)
end

return factory_overview