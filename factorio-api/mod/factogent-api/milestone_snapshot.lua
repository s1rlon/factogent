-- Read-only milestone snapshot for the Python quest DAG evaluator (#813).
-- Never spawns the agent character. No quest names hardcoded: the MCP side
-- derives {items, entities, surfaces} from factorio-mcp/mcp_milestones.py
-- (snapshot_request_args) so this helper stays in sync with the DAG.
--
-- Engine facts reused from production_stats.lua (#717/#721/#722 probes):
-- - Dot-calls only on LuaFlowStatistics (colon-calls fail: self not bound).
-- - Direction: category "input" = PRODUCED, "output" = CONSUMED (lab pack
--   burn increments OUTPUT). get_flow_count is items per MINUTE -> /60.
-- - Quality tables are QUALITY-FIRST and may be ABSENT (C++ userdata
--   __index raises for absent fields) -> pcall-guard; base-only saves fall
--   back to plain string flow ids.
-- - Ghost exclusion (#813 live-verified): ghosts carry name "entity-ghost",
--   so count_entities_filtered{name=<entity>} never counts ghosts.
-- - count_entities_filtered RAISES on unknown prototype names; the placed
--   loop guards with prototypes.entity[...] (base-only saves lack Space Age
--   prototypes; mirrors aggregate_item's prototypes.item guard).
-- - game.finished is read under pcall (never achievements).

local util = require("util")
local agent = require("agent")

local milestone_snapshot = {}

local ALLOWED_KEYS = {
  items = true,
  entities = true,
  surfaces = true,
}

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED_KEYS[key] then
      return false
    end
  end
  return true
end

-- String list -> sorted unique list (nil/absent -> empty; bad type -> nil).
local function normalize_string_list(raw)
  if raw == nil then
    return {}
  end
  if type(raw) ~= "table" then
    return nil
  end
  local seen = {}
  local list = {}
  for _, token in pairs(raw) do
    if type(token) ~= "string" or token == "" then
      return nil
    end
    if not seen[token] then
      seen[token] = true
      list[#list + 1] = token
    end
  end
  table.sort(list)
  return list
end

-- Quality-count tables may be absent; LuaFlowStatistics __index raises for
-- absent fields, so pcall-guard both reads (same as production_stats.lua).
local function quality_tables(stats)
  local tables = {}
  for _, key in ipairs({ "input_quality_counts", "output_quality_counts" }) do
    local ok, tbl = pcall(function()
      return stats[key]
    end)
    if ok and tbl ~= nil then
      tables[#tables + 1] = tbl
    end
  end
  return tables
end

-- Flow ids to sum for one item: normal + every non-zero quality (tables are
-- QUALITY-FIRST: tbl[quality][item] = count). nil when no quality tables
-- exist (base-only save -> caller uses the plain string id).
local function flow_ids_for_item(stats, item_name)
  local tables = quality_tables(stats)
  if #tables == 0 then
    return nil
  end
  local quals = { normal = true }
  for _, tbl in ipairs(tables) do
    for qname, per_item in pairs(tbl) do
      if type(qname) == "string" and qname ~= ""
        and type(per_item) == "table" then
        local count = per_item[item_name]
        if count ~= nil and (type(count) ~= "number" or count > 0) then
          quals[qname] = true
        end
      end
    end
  end
  local ids = {}
  for qname in pairs(quals) do
    ids[#ids + 1] = { name = item_name, quality = qname }
  end
  table.sort(ids, function(a, b)
    return a.quality < b.quality
  end)
  return ids
end

-- One item on one surface: produced/consumed totals + 1m rates (/60).
-- Dot-calls only; unknown item names are the caller's problem (Python
-- derives them from real prototypes); prototypes.item guard keeps a stray
-- name from throwing "Unknown item name".
local function aggregate_item(stats, item_name, precision_index)
  local row = {
    produced_total = 0,
    consumed_total = 0,
    produced_per_sec = 0,
    consumed_per_sec = 0,
  }
  if not prototypes.item[item_name] then
    return row
  end
  local ids = flow_ids_for_item(stats, item_name)
  if ids == nil then
    ids = { item_name }
  end
  for _, id in ipairs(ids) do
    row.produced_total = row.produced_total
      + (stats.get_input_count(id) or 0)
    row.consumed_total = row.consumed_total
      + (stats.get_output_count(id) or 0)
    local in_rate = stats.get_flow_count({
      category = "input",
      name = id,
      precision_index = precision_index,
    }) or 0
    local out_rate = stats.get_flow_count({
      category = "output",
      name = id,
      precision_index = precision_index,
    }) or 0
    row.produced_per_sec = row.produced_per_sec + in_rate / 60
    row.consumed_per_sec = row.consumed_per_sec + out_rate / 60
  end
  return row
end

-- #873 peak_1m latching: quest-agnostic high-water marks over the live 1m
-- flow rates. storage.milestone_peak_1m[surface][item] = {produced_per_sec,
-- consumed_per_sec} (plus a summed "all" surface); storage.milestone_watch
-- remembers the last {items, surfaces} request so tick.lua's 10-second
-- on_nth_tick(600) sampler keeps latching peaks between get_milestones
-- calls — a belt that backs up after a peak keeps the latched rate, while
-- hand-craft trickle or a lifetime total can never reach a scaled threshold.
-- Monotonic per save (fresh worlds start at 0); storage-only, never spawns
-- the agent character and never mutates world entities/inventories/research.
local function latch_peak(surface_key, item_name, produced_per_sec,
                          consumed_per_sec)
  local peaks = storage.milestone_peak_1m
  if peaks == nil then
    peaks = {}
    storage.milestone_peak_1m = peaks
  end
  local by_item = peaks[surface_key]
  if by_item == nil then
    by_item = {}
    peaks[surface_key] = by_item
  end
  local row = by_item[item_name]
  if row == nil then
    row = { produced_per_sec = 0, consumed_per_sec = 0 }
    by_item[item_name] = row
  end
  row.produced_per_sec = math.max(row.produced_per_sec, produced_per_sec)
  row.consumed_per_sec = math.max(row.consumed_per_sec, consumed_per_sec)
end

-- Sample the live 1m rates into the peak latch (both sampling points:
-- milestone_snapshot.get and tick.lua's on_nth_tick(600) sampler). Also
-- maintains storage.milestone_peak_1m["all"] as the running maximum of the
-- summed per-surface rates (cross-surface science/plate peaks latch too).
local function update_peaks(force, items, surfaces_arg)
  local precision_index = defines.flow_precision_index.one_minute
  local all_produced = {}
  local all_consumed = {}
  for _, surface_name in ipairs(surfaces_arg) do
    local surface = game.surfaces[surface_name]
    if surface then
      local stats = force.get_item_production_statistics(surface)
      if stats then
        for _, item_name in ipairs(items) do
          local row = aggregate_item(stats, item_name, precision_index)
          latch_peak(
            surface_name, item_name,
            row.produced_per_sec, row.consumed_per_sec
          )
          all_produced[item_name] =
            (all_produced[item_name] or 0) + row.produced_per_sec
          all_consumed[item_name] =
            (all_consumed[item_name] or 0) + row.consumed_per_sec
        end
      end
    end
  end
  for _, item_name in ipairs(items) do
    latch_peak(
      "all", item_name,
      all_produced[item_name] or 0, all_consumed[item_name] or 0
    )
  end
end

function milestone_snapshot.sample_peaks()
  local watch = storage.milestone_watch
  if watch == nil then
    return
  end
  local items = watch.items
  local surfaces_arg = watch.surfaces
  if type(items) ~= "table" or type(surfaces_arg) ~= "table" then
    return
  end
  if #items == 0 or #surfaces_arg == 0 then
    return
  end
  local force, forcerr = util.resolve_force("player")
  if forcerr then
    return
  end
  update_peaks(force, items, surfaces_arg)
end

function milestone_snapshot.get(args)
  args = args or {}
  if not reject_unknown(args) then
    return util.err_result("bad arguments")
  end
  local items = normalize_string_list(args.items)
  local entities = normalize_string_list(args.entities)
  local surfaces_arg = normalize_string_list(args.surfaces)
  if items == nil or entities == nil or surfaces_arg == nil then
    return util.err_result("bad arguments")
  end

  local force, forcerr = util.resolve_force("player")
  if forcerr then
    return util.err_result(forcerr)
  end

  -- agent_alive: find_agent_character is a storage+find read; never spawns.
  local agent_surface = game.surfaces["nauvis"] or game.surfaces[1]
  local agent_alive = false
  if agent_surface then
    local character = agent.find_agent_character(agent_surface, force)
    agent_alive = character ~= nil
  end

  -- surfaces: every existing surface name (sorted); the Python side maps
  -- quest surfaces onto these.
  local surface_names = {}
  for name, surface in pairs(game.surfaces) do
    if surface and name then
      surface_names[#surface_names + 1] = name
    end
  end
  table.sort(surface_names)

  local precision_index = defines.flow_precision_index.one_minute

  -- production: per requested surface (when it exists) + summed "all".
  local production = {}
  local all_rows = {}
  for _, surface_name in ipairs(surfaces_arg) do
    local surface = game.surfaces[surface_name]
    if surface then
      local stats = force.get_item_production_statistics(surface)
      if stats then
        local rows = {}
        for _, item_name in ipairs(items) do
          local row = aggregate_item(stats, item_name, precision_index)
          rows[item_name] = row
          local acc = all_rows[item_name]
          if acc == nil then
            acc = {
              produced_total = 0,
              consumed_total = 0,
              produced_per_sec = 0,
              consumed_per_sec = 0,
            }
            all_rows[item_name] = acc
          end
          acc.produced_total = acc.produced_total + row.produced_total
          acc.consumed_total = acc.consumed_total + row.consumed_total
          acc.produced_per_sec = acc.produced_per_sec + row.produced_per_sec
          acc.consumed_per_sec = acc.consumed_per_sec + row.consumed_per_sec
        end
        production[surface_name] = rows
      end
    end
  end
  production.all = all_rows

  -- #873 peak latch: record the watched set (tick.lua's 10s sampler keeps
  -- latching it between calls), latch the live 1m rates, and emit
  -- peak_produced_per_sec / peak_consumed_per_sec alongside the live rates
  -- on every production row (per-surface + summed "all").
  storage.milestone_watch = { items = items, surfaces = surfaces_arg }
  update_peaks(force, items, surfaces_arg)
  local peaks = storage.milestone_peak_1m or {}
  for surface_name, rows in pairs(production) do
    local surface_peaks = peaks[surface_name]
    for item_name, row in pairs(rows) do
      local peak_row = surface_peaks and surface_peaks[item_name]
      if peak_row then
        row.peak_produced_per_sec = peak_row.produced_per_sec
        row.peak_consumed_per_sec = peak_row.consumed_per_sec
      end
    end
  end

  -- placed: per requested surface (when it exists), player force, concrete
  -- entity names only — ghosts (name "entity-ghost") are never counted.
  local placed = {}
  for _, surface_name in ipairs(surfaces_arg) do
    local surface = game.surfaces[surface_name]
    if surface then
      local counts = {}
      for _, entity_name in ipairs(entities) do
        -- prototypes.entity guard: count_entities_filtered RAISES on unknown
        -- names, and base-only saves lack Space Age prototypes (big-mining-
        -- drill, foundry, biolab, ...). Mirror the aggregate_item
        -- prototypes.item guard so one missing prototype never fails the
        -- whole snapshot (#813 consultant review).
        if prototypes.entity[entity_name] then
          local n = surface.count_entities_filtered({
            force = force,
            name = entity_name,
          })
          counts[entity_name] = n or 0
        else
          counts[entity_name] = 0
        end
      end
      placed[surface_name] = counts
    end
  end

  -- victory: game.finished under pcall (never achievements).
  local victory = false
  local ok, finished = pcall(function()
    return game.finished
  end)
  if ok and finished == true then
    victory = true
  end

  util.flog(
    "milestone_snapshot items="
      .. tostring(#items)
      .. " entities="
      .. tostring(#entities)
      .. " surfaces="
      .. tostring(#surface_names)
      .. " agent_alive="
      .. tostring(agent_alive)
      .. " victory="
      .. tostring(victory)
  )
  return util.ok_result({
    agent_alive = agent_alive,
    surfaces = surface_names,
    production = production,
    placed = placed,
    victory = victory,
  })
end

return milestone_snapshot