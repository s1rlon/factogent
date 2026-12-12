-- Read-only item production/consumption statistics (#717): live
-- science/sec and item throughput from Factorio 2.1 LuaFlowStatistics.
-- Never spawns the agent character.
--
-- Engine facts (probed in #687; Factorio 2.1.25+):
-- - force.get_item_production_statistics(surface) returns LuaFlowStatistics
--   for force player on that surface.
-- - Dot-calls only: stats.get_flow_count{...}, stats.get_input_count(id),
--   stats.get_output_count(id). Colon-calls fail (self is NOT auto-bound).
-- - Direction semantics: category "input" = PRODUCED (crafted/mined/
--   credited); category "output" = CONSUMED (lab science-pack burn
--   increments the OUTPUT counter). Do not swap these labels.
-- - get_flow_count returns items per MINUTE -> divide by 60 for per-second.
-- - window "5s"/"1m"/"10m"/"1h" maps to defines.flow_precision_index
--   five_seconds/one_minute/ten_minutes/one_hour. NEVER one_second
--   (removed in Factorio 2.1.25).
-- - Quality-aware (Space Age): when stats.input_quality_counts /
--   output_quality_counts exist, sum normal + every non-zero quality via
--   {name=..., quality=...} flow ids; fall back to plain string ids when
--   both are nil (base-only save without the quality mod). The quality
--   tables are QUALITY-FIRST (engine probe #717):
--   input_quality_counts[quality][item] = count. get_flow_count takes
--   quality as its OWN param field, never nested under name.

local util = require("util")

local production_stats = {}

-- window -> defines.flow_precision_index name (never one_second, #717).
local WINDOWS = {
  ["5s"] = "five_seconds",
  ["1m"] = "one_minute",
  ["10m"] = "ten_minutes",
  ["1h"] = "one_hour",
}

local LIMIT_DEFAULT = 50
local LIMIT_MAX = 100

local ALLOWED_KEYS = {
  name = true,
  type = true,
  prefix = true,
  window = true,
  surface = true,
  include_zero = true,
  offset = true,
  limit = true,
}

-- Pinned #717 auditor decision (EXPLICIT_NAME_INCLUDES_ZERO): an explicit
-- `name` list ALWAYS returns the requested items even when every counter is
-- zero; include_zero is ignored for explicit names. The offline contract
-- test greps this marker.
local EXPLICIT_NAME_INCLUDES_ZERO = true

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED_KEYS[key] then
      return false
    end
  end
  return true
end

local function normalize_string_list(raw)
  if raw == nil then
    return nil, nil, nil
  end
  if type(raw) == "string" then
    if raw == "" then
      return nil, nil, "bad arguments"
    end
    return { [raw] = true }, { raw }, nil
  end
  if type(raw) ~= "table" then
    return nil, nil, "bad arguments"
  end
  local set = {}
  local list = {}
  for _, token in pairs(raw) do
    if type(token) ~= "string" or token == "" then
      return nil, nil, "bad arguments"
    end
    if not set[token] then
      set[token] = true
      list[#list + 1] = token
    end
  end
  if #list == 0 then
    return nil, nil, "bad arguments"
  end
  table.sort(list)
  return set, list, nil
end

-- Quality-count tables present on a stats object (may be empty list).
-- LuaFlowStatistics is a C++ LuaObject userdata whose __index RAISES for
-- absent fields (it does not return nil), so pcall-guard both reads (#721).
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

--- Flow ids to sum for one item on one surface: normal + every non-zero
--- quality present in the quality-count tables. nil when the stats object
--- carries no quality tables (base-only fallback -> caller uses string id).
--- Quality tables are QUALITY-FIRST (engine probe #717):
--- tbl[quality][item] = count.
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
        -- Only non-nil counts: a missing item entry under this quality
        -- means "no flow", not "include every quality".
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

--- Candidate item names with flow history: union of the per-quality item
--- keys (quality-first tables: tbl[quality][item]) across surfaces.
--- any_tables=false when no surface carries quality tables (base-only save):
--- the caller then falls back to a prototype-filtered scan.
local function history_candidates(stats_entries)
  local seen = {}
  local names = {}
  local any_tables = false
  for _, entry in ipairs(stats_entries) do
    for _, tbl in ipairs(quality_tables(entry.stats)) do
      any_tables = true
      for _, per_quality in pairs(tbl) do
        if type(per_quality) == "table" then
          for item_name in pairs(per_quality) do
            if type(item_name) == "string" and not seen[item_name] then
              seen[item_name] = true
              names[#names + 1] = item_name
            end
          end
        end
      end
    end
  end
  return any_tables, names
end

--- All item prototype names: base scan for include_zero=true and for the
--- no-quality-tables fallback (base-only saves without quality tracking).
local function prototype_candidates()
  local names = {}
  for item_name, iproto in pairs(prototypes.item) do
    if type(item_name) == "string" and iproto then
      names[#names + 1] = item_name
    end
  end
  return names
end

--- Sum one item across the selected surfaces. Dot-calls only (#687):
--- input = produced, output = consumed (lab burn is OUTPUT).
local function aggregate_item(stats_entries, item_name, precision_index)
  local proto = prototypes.item[item_name]
  local row = {
    name = item_name,
    type = proto and proto.type or nil,
    produced_per_sec = 0,
    consumed_per_sec = 0,
    produced_total = 0,
    consumed_total = 0,
  }
  for _, entry in ipairs(stats_entries) do
    local stats = entry.stats
    local ids = flow_ids_for_item(stats, item_name)
    if ids == nil then
      -- Base-only save: no quality tables; plain string flow id.
      ids = { item_name }
    end
    for _, id in ipairs(ids) do
      row.produced_total = row.produced_total
        + (stats.get_input_count(id) or 0)
      row.consumed_total = row.consumed_total
        + (stats.get_output_count(id) or 0)
      -- #717: get_flow_count takes quality as its OWN field (engine
      -- probe): a quality table id {name, quality} must be expanded into
      -- name + quality, never nested as `name`. String ids keep quality
      -- ABSENT.
      local in_args
      local out_args
      if type(id) == "table" then
        in_args = {
          category = "input",
          name = id.name,
          quality = id.quality,
          precision_index = precision_index,
        }
        out_args = {
          category = "output",
          name = id.name,
          quality = id.quality,
          precision_index = precision_index,
        }
      else
        in_args = {
          category = "input",
          name = id,
          precision_index = precision_index,
        }
        out_args = {
          category = "output",
          name = id,
          precision_index = precision_index,
        }
      end
      local in_rate = stats.get_flow_count(in_args) or 0
      local out_rate = stats.get_flow_count(out_args) or 0
      -- get_flow_count is items per minute -> per-second.
      row.produced_per_sec = row.produced_per_sec + in_rate / 60
      row.consumed_per_sec = row.consumed_per_sec + out_rate / 60
    end
  end
  return row
end

local function is_zero_row(row)
  return row.produced_per_sec == 0
    and row.consumed_per_sec == 0
    and row.produced_total == 0
    and row.consumed_total == 0
end

local function page_rows(rows, offset, limit)
  local matched = #rows
  local start_i = offset + 1
  local end_i = math.min(matched, offset + limit)
  local page = {}
  if start_i <= end_i then
    for i = start_i, end_i do
      page[#page + 1] = rows[i]
    end
  end
  local returned = #page
  local has_more = offset + returned < matched
  local next_offset = nil
  if has_more then
    next_offset = offset + returned
  end
  return page, matched, returned, has_more, next_offset
end

function production_stats.get(args)
  args = args or {}
  if not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local window_name = args.window
  if window_name == nil then
    window_name = "1m"
  end
  local precision_name = nil
  if type(window_name) == "string" then
    precision_name = WINDOWS[window_name]
  end
  if precision_name == nil then
    return util.err_result("bad arguments")
  end
  local precision_index = defines.flow_precision_index[precision_name]
  if precision_index == nil then
    return util.err_result("bad arguments")
  end

  local surface_arg = args.surface
  if surface_arg == nil then
    surface_arg = "all"
  end
  if type(surface_arg) ~= "string" or surface_arg == "" then
    return util.err_result("bad arguments")
  end

  local name_set, name_list, nerr = normalize_string_list(args.name)
  if nerr then
    return util.err_result(nerr)
  end
  local type_set, _type_list, terr = normalize_string_list(args.type)
  if terr then
    return util.err_result(terr)
  end

  local prefix = args.prefix
  if prefix ~= nil then
    if type(prefix) ~= "string" or prefix == "" then
      return util.err_result("bad arguments")
    end
  end

  local include_zero = args.include_zero
  if include_zero == nil then
    include_zero = false
  end
  if type(include_zero) ~= "boolean" then
    return util.err_result("bad arguments")
  end

  local offset = args.offset
  if offset == nil then
    offset = 0
  end
  if type(offset) ~= "number" or offset < 0 or offset ~= math.floor(offset) then
    return util.err_result("bad arguments")
  end

  local limit = args.limit
  if limit == nil then
    limit = LIMIT_DEFAULT
  end
  if type(limit) ~= "number" or limit < 1 or limit ~= math.floor(limit) then
    return util.err_result("bad arguments")
  end
  limit = math.min(limit, LIMIT_MAX)

  if include_zero and name_set == nil and type_set == nil and prefix == nil then
    -- No unbounded full-catalog zero dump.
    return util.err_result("bad arguments")
  end

  -- Validate explicit names against prototypes.item BEFORE any stats call
  -- (an unknown item name throws Lua "Unknown item name").
  if name_list then
    for _, item_name in ipairs(name_list) do
      if not prototypes.item[item_name] then
        return util.err_result("unknown item")
      end
    end
  end

  local force, forcerr = util.resolve_force("player")
  if forcerr then
    return util.err_result(forcerr)
  end

  -- Surface selection: "all" sums every surface; a named surface reads only
  -- that one ("unknown surface" when absent).
  local surfaces_to_read = {}
  if surface_arg == "all" then
    for _, surface in pairs(game.surfaces) do
      if surface and surface.name then
        surfaces_to_read[#surfaces_to_read + 1] = surface
      end
    end
  else
    local surface = game.surfaces[surface_arg]
    if not surface then
      return util.err_result("unknown surface")
    end
    surfaces_to_read[1] = surface
  end
  table.sort(surfaces_to_read, function(a, b)
    return a.name < b.name
  end)

  local stats_entries = {}
  local surface_names = {}
  for _, surface in ipairs(surfaces_to_read) do
    local stats = force.get_item_production_statistics(surface)
    if stats then
      stats_entries[#stats_entries + 1] = {
        name = surface.name,
        stats = stats,
      }
      surface_names[#surface_names + 1] = surface.name
    end
  end

  -- Candidate items (#721 review): explicit names win; include_zero=true
  -- scans prototypes so zero-flow items are returned under type/prefix
  -- filters; otherwise use flow history (quality tables) with a prototype
  -- scan fallback on base-only saves.
  local candidates
  if name_list then
    candidates = name_list
  elseif include_zero then
    candidates = prototype_candidates()
  else
    local any_tables, names = history_candidates(stats_entries)
    if any_tables then
      candidates = names
    else
      candidates = prototype_candidates()
    end
  end
  -- type/prefix filter applies to EVERY candidate path (AND across keys,
  -- including explicit name — matches the documented filter semantics).
  if type_set or prefix then
    local filtered = {}
    for _, item_name in ipairs(candidates) do
      local iproto = prototypes.item[item_name]
      local ok_type = type_set == nil or (iproto and type_set[iproto.type])
      local ok_prefix = prefix == nil
        or string.sub(item_name, 1, #prefix) == prefix
      if ok_type and ok_prefix then
        filtered[#filtered + 1] = item_name
      end
    end
    candidates = filtered
  end

  local explicit_names = name_list ~= nil
  local rows = {}
  for _, item_name in ipairs(candidates) do
    local row = aggregate_item(stats_entries, item_name, precision_index)
    -- Pinned decision: explicit names keep zero rows (include_zero ignored);
    -- otherwise include_zero=false omits all-zero rows.
    if explicit_names or include_zero or not is_zero_row(row) then
      rows[#rows + 1] = row
    end
  end
  table.sort(rows, function(a, b)
    return a.name < b.name
  end)

  local page, matched, returned, has_more, next_offset =
    page_rows(rows, offset, limit)
  util.flog(
    "get_production_stats window=" .. tostring(window_name)
      .. " surface=" .. tostring(surface_arg)
      .. " matched=" .. tostring(matched)
      .. " returned=" .. tostring(returned)
  )
  return util.ok_result({
    window = window_name,
    surface = surface_arg,
    surfaces = surface_names,
    matched = matched,
    offset = offset,
    returned = returned,
    has_more = has_more,
    next_offset = next_offset,
    items = page,
  })
end

return production_stats
