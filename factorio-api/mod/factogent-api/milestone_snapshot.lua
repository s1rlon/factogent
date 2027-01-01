-- Read-only milestone snapshot for the Python quest DAG evaluator (#813).
-- Never spawns the agent character. No quest names hardcoded: the MCP side
-- derives {items, entities, fluids, connected_entities, armed_turrets,
-- belt_fed_entities, belt_inserter_fed_entities, surfaces} from
-- factorio-mcp/mcp_milestones.py (snapshot_request_args) so this helper
-- stays in sync with the DAG.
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
--
-- #882 working-setup primitives (fluids / connected_entities / armed_turrets):
-- - Fluid stats: force.get_fluid_production_statistics(surface) -> the same
--   LuaFlowStatistics dot-call family; fluids have NO quality (plain string
--   ids). prototypes.fluid[...] guard keeps base-only saves from raising on
--   Space Age fluids (molten-iron, molten-copper, ammonia, fusion-plasma).
--   No peak_1m latching: every fluid check in this slice is a total-only
--   bootstrap/working proof, so storage.milestone_peak_1m stays item-only.
-- - Fluid turrets (#882 audit blocker 1): Factorio 2.0 REMOVED
--   LuaEntity.fluidbox / LuaFluidBox — fluidbox[i].amount does NOT exist in
--   2.1 (LuaFluidBox.html 404s). Read ent.get_fluid_contents() (fluid ->
--   amount map) under pcall; a pcall around the removed 2.0 shape would
--   silently report every flamethrower turret unarmed (defense-gate
--   false-negative), so the live test pins the real 2.1 shape.

local util = require("util")
local agent = require("agent")

local milestone_snapshot = {}

local ALLOWED_KEYS = {
  items = true,
  entities = true,
  surfaces = true,
  fluids = true,
  connected_entities = true,
  armed_turrets = true,
  belt_fed_entities = true,
  belt_inserter_fed_entities = true,
}

local BELT_ENTITY_TYPES = {
  "transport-belt",
  "underground-belt",
  "splitter",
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

-- One fluid on one surface: produced/consumed totals + 1m rates (/60).
-- Fluids have NO quality: plain string flow ids (no quality tables to sum).
-- Dot-calls only; the prototypes.fluid guard keeps base-only saves from
-- raising on Space Age fluids (aggregate_item's prototypes.item mirror).
local function aggregate_fluid(stats, fluid_name, precision_index)
  local row = {
    produced_total = 0,
    consumed_total = 0,
    produced_per_sec = 0,
    consumed_per_sec = 0,
  }
  if not prototypes.fluid[fluid_name] then
    return row
  end
  row.produced_total = stats.get_input_count(fluid_name) or 0
  row.consumed_total = stats.get_output_count(fluid_name) or 0
  local in_rate = stats.get_flow_count({
    category = "input",
    name = fluid_name,
    precision_index = precision_index,
  }) or 0
  local out_rate = stats.get_flow_count({
    category = "output",
    name = fluid_name,
    precision_index = precision_index,
  }) or 0
  row.produced_per_sec = in_rate / 60
  row.consumed_per_sec = out_rate / 60
  return row
end

-- #882 placed_connected: concrete player-force entities of one name that
-- are wired into an electric network. is_connected_to_electric_network is
-- read under pcall (strict userdata: an entity type without an electric
-- connection raises on the member read).
local function count_connected(surface, force, entity_name)
  local n = 0
  for _, ent in pairs(surface.find_entities_filtered({
    force = force,
    name = entity_name,
  })) do
    local ok, connected = pcall(function()
      return ent.is_connected_to_electric_network()
    end)
    if ok and connected == true then
      n = n + 1
    end
  end
  return n
end

-- #882 placed_armed: live/armed turret counts, all reads under pcall.
-- Type dispatch on the 2.1 entity types:
-- - ammo-turret (gun-turret): turret_ammo inventory non-empty.
-- - electric-turret (laser-turret): connected to an electric network AND
--   holding buffer energy (a wired-but-unpowered turret is not armed).
-- - fluid-turret (flamethrower-turret): get_fluid_contents() (fluid ->
--   amount map) non-empty with any amount > 0; get_fluid_count() > 0 is
--   the equivalent fallback. NEVER ent.fluidbox[i].amount — the 2.0 shape
--   was removed in 2.0 and a pcall around it would silently report every
--   flamethrower turret unarmed (defense-gate false-negative; #882 audit).
local function turret_is_armed(ent)
  local ok, armed = pcall(function()
    if ent.type == "ammo-turret" then
      local inv = ent.get_inventory(defines.inventory.turret_ammo)
      return inv ~= nil and not inv.is_empty()
    elseif ent.type == "electric-turret" then
      local energy = ent.energy
      return ent.is_connected_to_electric_network() == true
        and type(energy) == "number" and energy > 0
    elseif ent.type == "fluid-turret" then
      local contents = ent.get_fluid_contents()
      if type(contents) == "table" then
        for _, amount in pairs(contents) do
          if type(amount) == "number" and amount > 0 then
            return true
          end
        end
        return false
      end
      local count = ent.get_fluid_count()
      return type(count) == "number" and count > 0
    end
    return false
  end)
  return ok and armed == true
end

-- #882 placed_armed: count armed entities of one name on one surface.
local function count_armed(surface, force, entity_name)
  local n = 0
  for _, ent in pairs(surface.find_entities_filtered({
    force = force,
    name = entity_name,
  })) do
    if turret_is_armed(ent) then
      n = n + 1
    end
  end
  return n
end

-- #866 placed_to_belt: count powered player-force entities (e.g. electric /
-- big mining drills) whose drop_position lands on a concrete player-force
-- belt. Never uses drop_target (#732: idle drills can leave it nil).
local function count_belt_fed(surface, force, entity_name)
  local n = 0
  for _, ent in pairs(surface.find_entities_filtered({
    force = force,
    name = entity_name,
  })) do
    local ok_conn, connected = pcall(function()
      return ent.is_connected_to_electric_network()
    end)
    local ok_en, energy = pcall(function()
      return ent.energy
    end)
    local powered = ok_conn and connected == true
      and ok_en and type(energy) == "number" and energy > 0
    if powered then
      local ok_dp, dp = pcall(function()
        return ent.drop_position
      end)
      if ok_dp and dp ~= nil
        and type(dp.x) == "number" and type(dp.y) == "number" then
        local belts = surface.count_entities_filtered({
          force = force,
          position = dp,
          type = BELT_ENTITY_TYPES,
        })
        if (belts or 0) > 0 then
          n = n + 1
        end
      end
    end
  end
  return n
end

-- #870 placed_from_belt_inserter: true when at least one concrete
-- player-force inserter (burner or electric) drops inside ent.bounding_box
-- and picks up from a concrete player-force belt. Never uses drop_target /
-- pickup_target (#732: idle entities can leave target refs nil).
local function is_belt_inserter_fed(surface, force, ent)
  local ok_bb, bb = pcall(function()
    return ent.bounding_box
  end)
  if not ok_bb or type(bb) ~= "table"
    or type(bb.left_top) ~= "table"
    or type(bb.right_bottom) ~= "table" then
    return false
  end
  local lt = bb.left_top
  local rb = bb.right_bottom
  local search_area = {
    { lt.x - 3.5, lt.y - 3.5 },
    { rb.x + 3.5, rb.y + 3.5 },
  }
  local inserters = surface.find_entities_filtered({
    force = force,
    area = search_area,
    type = "inserter",
  })
  for _, ins in pairs(inserters) do
    local ok_dp, dp = pcall(function()
      return ins.drop_position
    end)
    local ok_pp, pp = pcall(function()
      return ins.pickup_position
    end)
    if ok_dp and dp ~= nil
      and type(dp.x) == "number" and type(dp.y) == "number"
      and ok_pp and pp ~= nil
      and type(pp.x) == "number" and type(pp.y) == "number" then
      local drops_in = dp.x >= lt.x and dp.x <= rb.x
        and dp.y >= lt.y and dp.y <= rb.y
      if drops_in then
        local belts = surface.count_entities_filtered({
          force = force,
          position = pp,
          type = BELT_ENTITY_TYPES,
        })
        if (belts or 0) > 0 then
          return true
        end
      end
    end
  end
  return false
end

local function count_belt_inserter_fed(surface, force, entity_name)
  local n = 0
  for _, ent in pairs(surface.find_entities_filtered({
    force = force,
    name = entity_name,
  })) do
    if is_belt_inserter_fed(surface, force, ent) then
      n = n + 1
    end
  end
  return n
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
  local fluids = normalize_string_list(args.fluids)
  local connected_entities = normalize_string_list(args.connected_entities)
  local armed_turrets = normalize_string_list(args.armed_turrets)
  local belt_fed_entities = normalize_string_list(args.belt_fed_entities)
  local belt_inserter_fed_entities =
    normalize_string_list(args.belt_inserter_fed_entities)
  if items == nil or entities == nil or surfaces_arg == nil
    or fluids == nil or connected_entities == nil or armed_turrets == nil
    or belt_fed_entities == nil or belt_inserter_fed_entities == nil then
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

  -- #882 fluid_production: per requested surface (when it exists) + summed
  -- "all". Fluids have no quality and no peak latch (total-only checks).
  local fluid_production = {}
  local all_fluid_rows = {}
  for _, surface_name in ipairs(surfaces_arg) do
    local surface = game.surfaces[surface_name]
    if surface then
      local stats = force.get_fluid_production_statistics(surface)
      if stats then
        local rows = {}
        for _, fluid_name in ipairs(fluids) do
          local row = aggregate_fluid(stats, fluid_name, precision_index)
          rows[fluid_name] = row
          local acc = all_fluid_rows[fluid_name]
          if acc == nil then
            acc = {
              produced_total = 0,
              consumed_total = 0,
              produced_per_sec = 0,
              consumed_per_sec = 0,
            }
            all_fluid_rows[fluid_name] = acc
          end
          acc.produced_total = acc.produced_total + row.produced_total
          acc.consumed_total = acc.consumed_total + row.consumed_total
          acc.produced_per_sec = acc.produced_per_sec + row.produced_per_sec
          acc.consumed_per_sec = acc.consumed_per_sec + row.consumed_per_sec
        end
        fluid_production[surface_name] = rows
      end
    end
  end
  fluid_production.all = all_fluid_rows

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

  -- #882 placed_connected / placed_armed: same per-surface + guard shape
  -- as placed; the counters themselves read under pcall (see helpers).
  local placed_connected = {}
  local placed_armed = {}
  local placed_to_belt = {}
  local placed_from_belt_inserter = {}
  for _, surface_name in ipairs(surfaces_arg) do
    local surface = game.surfaces[surface_name]
    if surface then
      local connected_counts = {}
      local armed_counts = {}
      local belt_counts = {}
      local belt_ins_counts = {}
      for _, entity_name in ipairs(connected_entities) do
        if prototypes.entity[entity_name] then
          connected_counts[entity_name] =
            count_connected(surface, force, entity_name)
        else
          connected_counts[entity_name] = 0
        end
      end
      for _, entity_name in ipairs(armed_turrets) do
        if prototypes.entity[entity_name] then
          armed_counts[entity_name] = count_armed(surface, force, entity_name)
        else
          armed_counts[entity_name] = 0
        end
      end
      for _, entity_name in ipairs(belt_fed_entities) do
        if prototypes.entity[entity_name] then
          belt_counts[entity_name] =
            count_belt_fed(surface, force, entity_name)
        else
          belt_counts[entity_name] = 0
        end
      end
      for _, entity_name in ipairs(belt_inserter_fed_entities) do
        if prototypes.entity[entity_name] then
          belt_ins_counts[entity_name] =
            count_belt_inserter_fed(surface, force, entity_name)
        else
          belt_ins_counts[entity_name] = 0
        end
      end
      placed_connected[surface_name] = connected_counts
      placed_armed[surface_name] = armed_counts
      placed_to_belt[surface_name] = belt_counts
      placed_from_belt_inserter[surface_name] = belt_ins_counts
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
      .. " fluids="
      .. tostring(#fluids)
      .. " connected="
      .. tostring(#connected_entities)
      .. " armed="
      .. tostring(#armed_turrets)
      .. " belt_fed="
      .. tostring(#belt_fed_entities)
      .. " belt_ins_fed="
      .. tostring(#belt_inserter_fed_entities)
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
    fluid_production = fluid_production,
    placed_connected = placed_connected,
    placed_armed = placed_armed,
    placed_to_belt = placed_to_belt,
    placed_from_belt_inserter = placed_from_belt_inserter,
    victory = victory,
  })
end

return milestone_snapshot