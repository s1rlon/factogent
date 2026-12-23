-- Sparse prototype throughput / power / module stats for get_item rows (#728),
-- resource mining metadata for mined-resource rows / patch readouts (#802)
-- and fluid rows (#807), live effective character stats for
-- get_state.agent (#805), and recipe crafter lists for get_item recipe
-- rows (#842). Pure, read-only builders over Factorio 2.1
-- entity/item prototypes / character + force objects; every LuaObject read
-- is pcall-guarded (userdata __index raises on absent fields). Never spawns
-- the agent character; no world state (prototype data is global, not
-- FoW/charted).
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

-- Modifier reads default to 0 (absent / non-numeric); the numeric guard keeps
-- the effective-speed arithmetic inside safe bounds (#805).
local function modifier(value)
  if type(value) == "number" then
    return value
  end
  return 0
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

--- Sparse resource mining metadata for one entity prototype (#802). nil when
--- the prototype is not a mineable resource (type ~= "resource", no
--- mineable_properties, minable == false, or mining_time not positive).
--- Otherwise {entity, category?, mining_time, required_fluid?, fluid_amount?}
--- — mining_time is positive seconds at mining_speed = 1; required_fluid /
--- fluid_amount only when the resource needs mining fluid (fluid_amount
--- omitted unless required_fluid is set and positive). Every LuaObject
--- property read goes through read() — property reads only, never colon
--- calls (#891 dot-call discipline).
function prototype_stats.resource_mining_for_entity(eproto)
  if not eproto then
    return nil
  end
  local kind = read(function()
    return eproto.type
  end)
  if kind ~= "resource" then
    return nil
  end
  local mineable = read(function()
    return eproto.mineable_properties
  end)
  if type(mineable) ~= "table" then
    return nil
  end
  if mineable.minable == false then
    return nil
  end
  local mining_time = positive(mineable.mining_time)
  if mining_time == nil then
    return nil
  end
  local out = {
    entity = read(function()
      return eproto.name
    end),
    mining_time = mining_time,
  }
  local category = read(function()
    return eproto.resource_category
  end)
  if type(category) == "string" and category ~= "" then
    out.category = category
  end
  local required = mineable.required_fluid
  if type(required) == "string" and required ~= "" then
    out.required_fluid = required
    local amount = positive(mineable.fluid_amount)
    if amount then
      out.fluid_amount = amount
    end
  end
  return out
end

-- Lazy item/fluid name -> resource entity name fallback index for
-- resource_mining_for_item / resource_mining_for_fluid (#802 plan, #807
-- extension): built once per Lua VM load by scanning prototypes.entity for
-- resource prototypes whose mineable_properties.products carry
-- {type = "item" or "fluid", name = …} (the same product scan item.lua
-- uses for recipes). Prototypes are immutable during a running save, so
-- the module-local cache is safe; sorted entity names keep "first match"
-- deterministic (pairs order is not).
local resource_product_index = nil

local function build_resource_product_index()
  local index = {}
  local names = {}
  for ename in pairs(prototypes.entity) do
    names[#names + 1] = ename
  end
  table.sort(names)
  for _, ename in ipairs(names) do
    local eproto = prototypes.entity[ename]
    local kind = read(function()
      return eproto.type
    end)
    if kind == "resource" then
      local mineable = read(function()
        return eproto.mineable_properties
      end)
      if type(mineable) == "table" and type(mineable.products) == "table" then
        for _, prod in pairs(mineable.products) do
          if
            type(prod) == "table"
            and (prod.type == "item" or prod.type == "fluid")
            and type(prod.name) == "string"
            and index[prod.name] == nil
          then
            index[prod.name] = ename
          end
        end
      end
    end
  end
  return index
end

--- Sparse resource mining metadata for an item name (#802). Fast path (O(1)):
--- same-name resource entity (iron-ore, copper-ore, coal, stone, uranium-ore,
--- tungsten-ore, calcite, scrap, …). Fallback: cached product index for items
--- whose resource entity has a different name. nil for non-strings / empty /
--- non-mined items (iron-plate, stone-furnace, …).
function prototype_stats.resource_mining_for_item(item_name)
  if type(item_name) ~= "string" or item_name == "" then
    return nil
  end
  local eproto = prototypes.entity[item_name]
  if eproto then
    local kind = read(function()
      return eproto.type
    end)
    if kind == "resource" then
      return prototype_stats.resource_mining_for_entity(eproto)
    end
  end
  if resource_product_index == nil then
    resource_product_index = build_resource_product_index()
  end
  local ename = resource_product_index[item_name]
  if ename == nil then
    return nil
  end
  return prototype_stats.resource_mining_for_entity(prototypes.entity[ename])
end

--- Sparse resource mining metadata for a fluid name (#807). Same name-based
--- lookup as resource_mining_for_item: O(1) fast path when a same-name
--- resource entity exists (crude-oil), else the cached product index for
--- fluids whose resource entity has a different name. nil for non-mined
--- fluids (petroleum-gas, steam, …).
function prototype_stats.resource_mining_for_fluid(fluid_name)
  return prototype_stats.resource_mining_for_item(fluid_name)
end

-- Lazy crafting-category -> crafter entity-name index for
-- crafters_for_recipe (#842, Factoriopedia "Made in" parity): built once
-- per Lua VM load by scanning prototypes.entity (same immutable-prototype
-- precedent as build_resource_product_index). Skips characters (hand
-- crafting is already surfaced via hand_craftable) and hidden / unplaceable
-- internals: require not eproto.hidden AND a non-empty
-- items_to_place_this so internal / enemy prototypes never pollute
-- crafted_in. crafting_categories is dictionary[string → true] — the value
-- is meaningless and exists only for easy lookup (official 2.1.25
-- runtime-api). Entity-side reads stay pcall-guarded via read(); names are
-- appended in sorted ename order (pairs order is not deterministic).
local crafters_by_category = nil

local function build_crafters_by_category()
  local index = {}
  local names = {}
  for ename in pairs(prototypes.entity) do
    names[#names + 1] = ename
  end
  table.sort(names)
  for _, ename in ipairs(names) do
    local eproto = prototypes.entity[ename]
    local kind = read(function()
      return eproto.type
    end)
    if kind ~= "character" then
      local hidden = read(function()
        return eproto.hidden
      end)
      local placeables = read(function()
        return eproto.items_to_place_this
      end)
      local categories = read(function()
        return eproto.crafting_categories
      end)
      if
        not hidden
        and type(placeables) == "table"
        and #placeables > 0
        and type(categories) == "table"
      then
        for cat, enabled in pairs(categories) do
          if enabled == true then
            local bucket = index[cat]
            if bucket == nil then
              bucket = {}
              index[cat] = bucket
            end
            bucket[#bucket + 1] = ename
          end
        end
      end
    end
  end
  return index
end

--- Sorted entity prototype names that can craft the given recipe (#842).
--- nil when rproto is nil, has no categories, or no machine supports them.
--- Derivation reads the real 2.1 LuaRecipePrototype.categories
--- (array[string], already the full category list incl. Space Age
--- multi-category recipes) — never the removed 1.1 singular category nor
--- any invented additional-category field (not a 2.1 member; #806 trap: a
--- fabricated field read under pcall fails silently, so the recipe side
--- reads real fields with no fallback path; only the entity-side index
--- scan is pcall-guarded).
function prototype_stats.crafters_for_recipe(rproto)
  if not rproto then
    return nil
  end
  if crafters_by_category == nil then
    crafters_by_category = build_crafters_by_category()
  end
  local categories = rproto.categories
  if type(categories) ~= "table" then
    return nil
  end
  local seen = {}
  local crafters = {}
  for i = 1, #categories do
    local cat = categories[i]
    if type(cat) == "string" and cat ~= "" then
      local bucket = crafters_by_category[cat]
      if bucket then
        for _, ename in ipairs(bucket) do
          if not seen[ename] then
            seen[ename] = true
            crafters[#crafters + 1] = ename
          end
        end
      end
    end
  end
  if #crafters == 0 then
    return nil
  end
  table.sort(crafters)
  return crafters
end

--- Compact live effective character stats for the mod-owned agent character
--- (#805). nil when the character is absent / invalid or nothing could be
--- read. Sparse keys: mining_speed, crafting_speed,
--- running_speed_tiles_per_sec, reach_distance, resource_reach_distance.
--- Every LuaObject read goes through read() — dot property reads only, never
--- colon calls (#891 dot-call discipline). Composition: effective =
--- prototype base * (1 + character_modifier + force_modifier); the force side
--- is documented in runtime-api.json ("multiplied by 1 + modifier"), the
--- additive character side is live-gated with known modifiers in
--- factorio-mcp/live_tests/test_live_core.py (never from memory). Runtime
--- fields (LuaControl, inherited by LuaEntity) are preferred with prototype
--- fallbacks; reach_resource_distance is the prototype spelling of
--- resource_reach_distance (mcp_constants.py:12). running_speed is tiles/tick
--- -> * TICKS_PER_SECOND (no running_speed_tiles_per_sec in 2.1 prototypes).
function prototype_stats.character_stats(character, force)
  if not character then
    return nil
  end
  local valid = read(function()
    return character.valid
  end)
  if not valid then
    return nil
  end
  local stats = {}
  local emitted = 0

  -- Hand-mining speed: prototype base (vanilla character 0.5) times the
  -- character + force modifiers. No base fallback — skip when unreadable.
  local mining_base = positive(read(function()
    return character.prototype.mining_speed
  end))
  if mining_base then
    local char_mod = modifier(read(function()
      return character.character_mining_speed_modifier
    end))
    local force_mod = modifier(force and read(function()
      return force.manual_mining_speed_modifier
    end))
    local effective = mining_base * (1 + char_mod + force_mod)
    if effective > 0 then
      stats.mining_speed = effective
      emitted = emitted + 1
    end
  end

  -- Hand-crafting speed: prototype base when present and positive, else the
  -- vanilla 1.0 baseline (no LuaEntityPrototype.crafting_speed in 2.1 —
  -- the read fails and the fallback applies).
  local craft_base = positive(read(function()
    return character.prototype.crafting_speed
  end)) or 1.0
  do
    local char_mod = modifier(read(function()
      return character.character_crafting_speed_modifier
    end))
    local force_mod = modifier(force and read(function()
      return force.manual_crafting_speed_modifier
    end))
    local effective = craft_base * (1 + char_mod + force_mod)
    if effective > 0 then
      stats.crafting_speed = effective
      emitted = emitted + 1
    end
  end

  -- Running speed: live character value (tiles/tick; engine composes
  -- exoskeletons, current tile walking_speed_modifier, stickers) preferred,
  -- prototype running_speed fallback -> * 60 = tiles/sec.
  local running = positive(read(function()
    return character.character_running_speed
  end))
  if running == nil then
    running = positive(read(function()
      return character.prototype.running_speed
    end))
  end
  if running then
    stats.running_speed_tiles_per_sec = running * TICKS_PER_SECOND
    emitted = emitted + 1
  end

  -- Reach distances: live LuaControl values preferred (orphan sentinel watch:
  -- the live ≈10 / ≈2.7 expectations are the real gate — max-uint / max-double
  -- sentinels are positive and pass here, so test_live.py pins the values).
  -- Prototype fallbacks use the reach_resource_distance spelling.
  local reach = positive(read(function()
    return character.reach_distance
  end))
  if reach == nil then
    reach = positive(read(function()
      return character.prototype.reach_distance
    end))
  end
  if reach then
    stats.reach_distance = reach
    emitted = emitted + 1
  end
  local resource_reach = positive(read(function()
    return character.resource_reach_distance
  end))
  if resource_reach == nil then
    resource_reach = positive(read(function()
      return character.prototype.reach_resource_distance
    end))
  end
  if resource_reach then
    stats.resource_reach_distance = resource_reach
    emitted = emitted + 1
  end

  if emitted == 0 then
    return nil
  end
  return stats
end

return prototype_stats