-- Sparse prototype throughput / power / module stats for get_item rows (#728).
-- Pure, read-only builders over Factorio 2.1 entity/item prototypes; every
-- LuaObject read is pcall-guarded (userdata __index raises on absent
-- fields). Never spawns the agent character; no world state (prototype data
-- is global, not FoW/charted).
--
-- Unit conversions (live-gated with concrete expected values in
-- factorio-mcp/test_live.py):
-- - get_max_energy_usage() / get_max_energy_production(): internal energy
--   per tick -> * 60 = watts (assembling-machine-1 75,000 W; boiler
--   1,800,000 W; steam-engine 900,000 W production).
-- - belt_speed: tiles per tick -> belt items/sec = belt_speed * 480
--   (yellow 0.03125 * 480 = 15/s; red 30/s; blue 45/s; green 60/s).
-- - pumping_speed: fluid per tick -> * 60 = fluid/s.
-- - LuaRecipePrototype.energy is already seconds at speed 1 (item.lua).

local prototype_stats = {}

local TICKS_PER_SECOND = 60
local BELT_ITEMS_PER_SEC_FACTOR = 480

-- LuaObject reads raise on absent fields — always pcall.
local function read(fn)
  local ok, value = pcall(fn)
  if ok then
    return value
  end
  return nil
end

local function positive(value)
  if type(value) == "number" and value > 0 then
    return value
  end
  return nil
end

-- Sorted names from a dictionary[string → true] (crafting/resource categories).
local function sorted_dict_keys(dict)
  if type(dict) ~= "table" then
    return nil
  end
  local names = {}
  for key, enabled in pairs(dict) do
    if type(key) == "string" and key ~= "" and enabled then
      names[#names + 1] = key
    end
  end
  if #names == 0 then
    return nil
  end
  table.sort(names)
  return names
end

--- Sparse machine stats for one entity prototype (#728). nil when none of
--- the sections apply (chests, walls, trees, …). Flat/compact keys:
--- crafting_speed, crafting_categories, mining_speed, mining_drill_radius,
--- resource_categories, belt_speed, belt_items_per_sec,
--- max_underground_distance, pumping_speed_per_sec, max_energy_usage_w,
--- max_energy_production_w, module_slots.
function prototype_stats.machine_stats(eproto)
  if not eproto then
    return nil
  end
  local stats = {}
  local emitted = 0

  -- Crafting machines (furnaces / assemblers / biochambers …). Labs expose
  -- get_researching_speed() instead (no get_crafting_speed in 2.1 docs), but
  -- still pick up max_energy_usage_w / module_slots from the sections below.
  local crafting_speed = positive(read(function()
    return eproto.get_crafting_speed()
  end))
  if crafting_speed then
    stats.crafting_speed = crafting_speed
    emitted = emitted + 1
    local categories = sorted_dict_keys(read(function()
      return eproto.crafting_categories
    end))
    if categories then
      stats.crafting_categories = categories
      emitted = emitted + 1
    end
  end

  -- Mining drills.
  local mining_speed = positive(read(function()
    return eproto.mining_speed
  end))
  if mining_speed then
    stats.mining_speed = mining_speed
    emitted = emitted + 1
    local radius = positive(read(function()
      return eproto.get_mining_drill_radius()
    end))
    if radius then
      stats.mining_drill_radius = radius
      emitted = emitted + 1
    end
    local resources = sorted_dict_keys(read(function()
      return eproto.resource_categories
    end))
    if resources then
      stats.resource_categories = resources
      emitted = emitted + 1
    end
  end

  -- Belts / splitters / underground belts.
  local belt_speed = positive(read(function()
    return eproto.belt_speed
  end))
  if belt_speed then
    stats.belt_speed = belt_speed
    stats.belt_items_per_sec = belt_speed * BELT_ITEMS_PER_SEC_FACTOR
    emitted = emitted + 2
  end

  -- Underground reach: underground belts AND pipe-to-ground (which has no
  -- belt_speed — independent section so machine_stats never skips it).
  local underground = read(function()
    return eproto.max_underground_distance
  end)
  if type(underground) == "number" and underground > 0 then
    stats.max_underground_distance = underground
    emitted = emitted + 1
  end

  -- Pumps / offshore pumps: fluid per tick -> per second. No pumping_speed
  -- property in 2.1 (runtime-api.json verified) — get_pumping_speed() only.
  local pumping = positive(read(function()
    return eproto.get_pumping_speed()
  end))
  if pumping then
    stats.pumping_speed_per_sec = pumping * TICKS_PER_SECOND
    emitted = emitted + 1
  end

  -- Electricity: watts (internal energy/tick * 60); omit nil/zero.
  local usage = positive(read(function()
    return eproto.get_max_energy_usage()
  end))
  if usage then
    stats.max_energy_usage_w = usage * TICKS_PER_SECOND
    emitted = emitted + 1
  end
  local production = positive(read(function()
    return eproto.get_max_energy_production()
  end))
  if production then
    stats.max_energy_production_w = production * TICKS_PER_SECOND
    emitted = emitted + 1
  end

  -- Module slots (omit nil / zero).
  local slots = read(function()
    return eproto.module_inventory_size
  end)
  if type(slots) == "number" and slots > 0 then
    stats.module_slots = slots
    emitted = emitted + 1
  end

  if emitted == 0 then
    return nil
  end
  return stats
end

local MODULE_EFFECT_KEYS = {
  "speed",
  "productivity",
  "consumption",
  "pollution",
  "quality",
}

--- Module-item specs (#728): nil unless iproto.type == "module"; then
--- {category?, effects} where effects keeps only the non-nil numeric keys
--- from LuaItemPrototype.module_effects.
function prototype_stats.module_stats(iproto)
  if not iproto then
    return nil
  end
  local kind = read(function()
    return iproto.type
  end)
  if kind ~= "module" then
    return nil
  end
  local out = {}
  local emitted = 0
  local category = read(function()
    return iproto.category
  end)
  if type(category) == "string" and category ~= "" then
    out.category = category
    emitted = emitted + 1
  end
  local effects_in = read(function()
    return iproto.module_effects
  end)
  if type(effects_in) == "table" then
    local effects = {}
    for _, key in ipairs(MODULE_EFFECT_KEYS) do
      local value = effects_in[key]
      if type(value) == "number" then
        effects[key] = value
      end
    end
    if next(effects) ~= nil then
      out.effects = effects
      emitted = emitted + 1
    end
  end
  if emitted == 0 then
    return nil
  end
  return out
end

return prototype_stats