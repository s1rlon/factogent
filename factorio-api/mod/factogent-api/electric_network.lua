-- Electric-network identity and pole summary (#984).
-- Factorio 2.1.28 path: LuaEntity.electric_network is
-- LuaElectricSubNetwork (copper-wire id + parent_network).
-- flow_last_tick and statistics live on LuaElectricNetwork only.
-- LuaFlowStatistics is never treated as a network object.
-- Read-only; never spawns. Composed from entity_runtime.live_state
-- on the visible get_entity tier.

local electric_network = {}

electric_network.ELECTRIC_TOP_CAP = 16

-- LuaObject reads raise on absent fields — always pcall (#728).
local function pcall_read(fn)
  local ok, value = pcall(fn)
  if ok then
    return value
  end
  return nil
end

local function round_w(joules_per_tick)
  return math.floor(joules_per_tick * 60 + 0.5)
end

local function round3(v)
  return math.floor(v * 1000 + 0.5) / 1000
end

local function object_valid(obj)
  if obj == nil then
    return false
  end
  return pcall_read(function()
    return obj.valid
  end) == true
end

--- Copper-wire sub-network id, or nil when absent / non-electric.
function electric_network.read_id(ent)
  if not ent or not ent.valid then
    return nil
  end
  local net_id = pcall_read(function()
    return ent.electric_network_id
  end)
  if type(net_id) == "number" then
    return net_id
  end
  return nil
end

local function five_seconds_index()
  return pcall_read(function()
    return defines.flow_precision_index.five_seconds
  end)
end

-- Quality-first tables: dictionary[quality][proto] = count (#717).
local function quality_table(stats, key)
  local tbl = pcall_read(function()
    return stats[key]
  end)
  if type(tbl) == "table" then
    return tbl
  end
  return nil
end

local function add_name(seen, names, name)
  if type(name) == "string" and name ~= "" and not seen[name] then
    seen[name] = true
    names[#names + 1] = name
  end
end

local function proto_names(stats, category)
  local names = {}
  local seen = {}
  local qkey = "input_quality_counts"
  local ckey = "input_counts"
  if category == "output" then
    qkey = "output_quality_counts"
    ckey = "output_counts"
  end
  local qtbl = quality_table(stats, qkey)
  if qtbl ~= nil then
    for _, per in pairs(qtbl) do
      if type(per) == "table" then
        for name, _ in pairs(per) do
          add_name(seen, names, name)
        end
      end
    end
    return names, true
  end
  local ctbl = quality_table(stats, ckey)
  if ctbl ~= nil then
    for name, _ in pairs(ctbl) do
      add_name(seen, names, name)
    end
  end
  return names, false
end

local function qualities_for(qtbl, proto)
  local quals = { normal = true }
  if qtbl == nil then
    return quals
  end
  for qname, per in pairs(qtbl) do
    if type(qname) == "string" and qname ~= ""
      and type(per) == "table" then
      local count = per[proto]
      if count ~= nil then
        quals[qname] = true
      end
    end
  end
  return quals
end

--- 5s average joules/tick for one prototype, quality-safe.
local function flow_j_per_tick(stats, proto, category, use_quality)
  local precision = five_seconds_index()
  if precision == nil then
    return 0
  end
  local total = 0
  if use_quality then
    local qkey = "input_quality_counts"
    if category == "output" then
      qkey = "output_quality_counts"
    end
    local qtbl = quality_table(stats, qkey)
    for qname, _ in pairs(qualities_for(qtbl, proto)) do
      local ok, v = pcall(function()
        return stats.get_flow_count({
          name = { name = proto, quality = qname },
          category = category,
          precision_index = precision,
        })
      end)
      if ok and type(v) == "number" then
        total = total + v
      end
    end
  else
    local ok, v = pcall(function()
      return stats.get_flow_count({
        name = proto,
        category = category,
        precision_index = precision,
      })
    end)
    if ok and type(v) == "number" then
      total = v
    end
  end
  return total
end

local function ranked_rows(stats, category)
  local names, use_quality = proto_names(stats, category)
  local rows = {}
  local sum_w = 0
  for _, proto in ipairs(names) do
    local watts = round_w(
      flow_j_per_tick(stats, proto, category, use_quality)
    )
    if watts > 0 then
      sum_w = sum_w + watts
      rows[#rows + 1] = { name = proto, watts = watts }
    end
  end
  table.sort(rows, function(a, b)
    if a.watts ~= b.watts then
      return a.watts > b.watts
    end
    return a.name < b.name
  end)
  local cap = electric_network.ELECTRIC_TOP_CAP
  if #rows > cap then
    local trimmed = {}
    for i = 1, cap do
      trimmed[i] = rows[i]
    end
    rows = trimmed
  end
  return rows, sum_w
end

local function attach_flow(summary, flow)
  -- pcall_read can return nil; require a table before keys.
  if type(flow) ~= "table" then
    return false
  end
  local max_prod = flow.maximum_production
  local max_cons = flow.maximum_consumption
  local transfer = flow.total_transfer
  local sat = flow.consumption_satisfaction
  local load = flow.production_satisfaction
  if type(max_prod) ~= "number" or type(max_cons) ~= "number" then
    return false
  end
  if type(transfer) ~= "number" then
    return false
  end
  if type(sat) ~= "number" or type(load) ~= "number" then
    return false
  end
  -- maximum_production = available production plus
  -- tertiary/accumulator contribution (2.1.28 docs).
  summary.max_production_w = round_w(max_prod)
  summary.max_consumption_w = round_w(max_cons)
  summary.transfer_w = round_w(transfer)
  summary.satisfaction = round3(sat)
  summary.production_load = round3(load)
  local cap = flow.accumulator_capacity
  local energy = flow.accumulator_energy
  if type(cap) == "number" and cap > 0 then
    summary.accumulator_capacity_j = cap
    if type(energy) == "number" then
      summary.accumulator_energy_j = energy
    end
  end
  return true
end

local function attach_stats(summary, stats)
  if not object_valid(stats) then
    return false
  end
  summary.window = "5s"
  local producers, prod_w = ranked_rows(stats, "output")
  local consumers, cons_w = ranked_rows(stats, "input")
  summary.production_w = prod_w
  summary.consumption_w = cons_w
  -- Omit empty lists so Lua {} never leaks as an object.
  if #producers > 0 then
    summary.producers = producers
  end
  if #consumers > 0 then
    summary.consumers = consumers
  end
  return true
end

--- Visible-tier electric-pole summary. Happy path reads
--- ent.electric_network (LuaElectricSubNetwork) then
--- parent_network (LuaElectricNetwork) then flow_last_tick
--- and statistics. Fallback is pole-only
--- electric_network_statistics (LuaFlowStatistics): 5s fields
--- only, never flow_last_tick.
function electric_network.read_pole_summary(ent)
  if not ent or not ent.valid then
    return nil
  end
  local net_id = electric_network.read_id(ent)
  local sub = pcall_read(function()
    return ent.electric_network
  end)
  local parent = nil
  if object_valid(sub) then
    parent = pcall_read(function()
      return sub.parent_network
    end)
  end

  local flow = nil
  local stats = nil
  if object_valid(parent) then
    flow = pcall_read(function()
      return parent.flow_last_tick
    end)
    stats = pcall_read(function()
      return parent.statistics
    end)
  else
    stats = pcall_read(function()
      return ent.electric_network_statistics
    end)
  end

  local summary = {}
  local have_flow = attach_flow(summary, flow)
  local have_stats = attach_stats(summary, stats)
  if not have_flow and not have_stats then
    return nil
  end
  if type(net_id) == "number" then
    summary.id = net_id
  end
  return summary
end

return electric_network
