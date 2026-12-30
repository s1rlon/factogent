-- Shared runtime entity helpers (#505). recipe_name(ent) is the single
-- recipe extraction used by observe; live_state(ent) (#771) adds the
-- sparse live machine runtime read composed by get_entity.

local electric_network = require("electric_network")

local entity_runtime = {}

-- LuaObject reads raise on absent fields — always pcall (#728 convention).
local function pcall_read(fn)
  local ok, value = pcall(fn)
  if ok then
    return value
  end
  return nil
end

--- Current recipe name of a crafting machine (assembling machine, furnace,
--- rocket silo, chem plant, foundry, …) or a crafting-machine ghost, else
--- nil. Dot-call get_recipe() inside pcall: unsupported entity types and
--- engine errors surface as nil, never as a scan failure (#505).
function entity_runtime.recipe_name(ent)
  if not ent or not ent.valid then
    return nil
  end
  local ok_get, recipe = pcall(function()
    return ent.get_recipe()
  end)
  if not ok_get or recipe == nil then
    return nil
  end
  local ok_name, name = pcall(function()
    return recipe.name
  end)
  if not ok_name or type(name) ~= "string" then
    return nil
  end
  return name
end

--- Round to 4 decimals — exact for standard Factorio rates (0.3125,
--- 0.625, 1.5, 3.75) while avoiding IEEE-754 tails (#844).
local function round4(v)
  return math.floor(v * 10000 + 0.5) / 10000
end

--- Name string from an ItemID/RecipeID-style union: plain string, or a
--- prototype table carrying .name (dual-shape discipline, pcall per hop).
local function union_name(value)
  if type(value) == "string" then
    return value
  end
  if value == nil then
    return nil
  end
  local nested = pcall_read(function()
    return value.name
  end)
  if type(nested) == "string" then
    return nested
  end
  return nil
end

--- Effective per-second recipe rates for get_entity (#844): mirrors the
--- 2.1 crafting-machine hover tooltip — input consumption / output
--- production per second from the ACTIVE recipe, factoring in effective
--- crafting_speed (force+beacon+module), recipe energy (craft seconds at
--- speed 1), and productivity (catalyst-aware). Attached via live_state,
--- which get_entity composes on the visible tier only. Sparse: nil when
--- no active recipe or both lists empty; empty sub-lists omitted.
---
--- Type discipline (audited): ent.get_recipe() returns a force-scoped
--- LuaRecipe (energy/ingredients/products/prototype → LuaRecipePrototype,
--- not a LuaRecipePrototype itself). Its force-level productivity_bonus
--- is NEVER added on top of ent.productivity_bonus — the entity value
--- already includes force+beacon+module bonuses (double-count trap).
--- Furnaces auto-pick the smelting recipe from solid input, so
--- get_recipe() is non-nil whenever input is valid; when input runs out
--- the previous_recipe fallback (RecipeIDAndQualityIDPair, RecipeID =
--- LuaRecipePrototype | LuaRecipe | string) keeps the expected rates.
--- The maximum_productivity clamp reads the prototype side (LuaRecipe
--- lacks the attribute; LuaRecipePrototype has it).
local function compute_recipe_rates(ent, speed, prod_bonus)
  if type(speed) ~= "number" or speed <= 0 then
    return nil
  end
  -- Resolve to a LuaRecipePrototype so field reads are uniform.
  local rproto
  local rec = pcall_read(function()
    return ent.get_recipe()
  end)
  if rec ~= nil then
    rproto = pcall_read(function()
      return rec.prototype
    end)
  else
    local prev = pcall_read(function()
      return ent.previous_recipe
    end)
    local rname = nil
    if prev ~= nil then
      rname = pcall_read(function()
        return prev.name
      end)
    end
    if type(rname) == "string" then
      rproto = prototypes.recipe[rname]
    elseif rname ~= nil then
      -- RecipeID union: a LuaRecipe carries .prototype; a bare
      -- LuaRecipePrototype has no such attribute — strict userdata
      -- raises on the absent field, and pcall_read normalizes the
      -- raise to nil, so `nested or rname` resolves both shapes.
      -- (LuaObjects are userdata — never type-check them as tables;
      -- trace_network.lua discipline.)
      local nested = pcall_read(function()
        return rname.prototype
      end)
      rproto = nested or rname
    end
  end
  -- rproto is a LuaRecipePrototype — a Factorio 2.x LuaObject
  -- (userdata), never a plain table: gate on nil, not type()
  -- (pcall_read already normalizes raises to nil).
  if rproto == nil then
    return nil
  end
  local energy = pcall_read(function()
    return rproto.energy
  end)
  if type(energy) ~= "number" or energy <= 0 then
    return nil
  end
  -- Recipe energy = craft seconds at speed 1 → cycles per second.
  local cycles_per_sec = speed / energy
  -- prod_bonus comes from ent.productivity_bonus (already effective);
  -- clamp at the recipe maximum (prototype side).
  prod_bonus = math.max(0, prod_bonus or 0)
  local max_prod = pcall_read(function()
    return rproto.maximum_productivity
  end)
  if type(max_prod) == "number" then
    prod_bonus = math.min(prod_bonus, max_prod)
  end

  local inputs = {}
  local ings = pcall_read(function()
    return rproto.ingredients
  end)
  if type(ings) == "table" then
    for _, ing in ipairs(ings) do
      local iname = union_name(
        pcall_read(function()
          return ing.name
        end)
      )
      local iamount = pcall_read(function()
        return ing.amount
      end)
      -- Inputs are unaffected by productivity.
      if
        type(iname) == "string"
        and iname ~= ""
        and type(iamount) == "number"
        and iamount > 0
      then
        table.insert(inputs, {
          name = iname,
          per_sec = round4(iamount * cycles_per_sec),
        })
      end
    end
  end

  local outputs = {}
  local prods = pcall_read(function()
    return rproto.products
  end)
  if type(prods) == "table" then
    for _, prod in ipairs(prods) do
      local pname = union_name(
        pcall_read(function()
          return prod.name
        end)
      )
      -- Base amount per cycle: numeric amount, else (min+max)/2 midpoint.
      local base = pcall_read(function()
        return prod.amount
      end)
      if type(base) ~= "number" then
        local amin = pcall_read(function()
          return prod.amount_min
        end)
        local amax = pcall_read(function()
          return prod.amount_max
        end)
        if type(amin) == "number" and type(amax) == "number" then
          base = (amin + amax) / 2
        end
      end
      if
        type(pname) == "string"
        and pname ~= ""
        and type(base) == "number"
        and base > 0
      then
        -- independent_probability (required, [0,1]; vanilla 1.0): a
        -- non-numeric read means the field is absent → exclude honestly
        -- (never default a missing read to 1.0 — #806 trap).
        local indep = pcall_read(function()
          return prod.independent_probability
        end)
        local emit = type(indep) == "number"
        -- shared_probability {min,max}: a per-craft shared roll range.
        -- Trivial {0,1} always passes; a non-trivial (or unreadable)
        -- range cannot be approximated without inventing a roll
        -- distribution → EXCLUDE the product (disclosed gap in
        -- docs/factorio-api.md + the staging page).
        if emit then
          local shared = pcall_read(function()
            return prod.shared_probability
          end)
          if type(shared) == "table" then
            local smin = pcall_read(function()
              return shared.min
            end)
            local smax = pcall_read(function()
              return shared.max
            end)
            emit = type(smin) == "number"
              and smin <= 0
              and type(smax) == "number"
              and smax >= 1
          else
            -- nil/unreadable shared_probability: EXCLUDE — matches the
            -- comment above strictly ("non-trivial (or unreadable) →
            -- EXCLUDE"). 2.1.28 requires the table on both ItemProduct
            -- and FluidProduct, so this never fires for real products;
            -- a comment/code mismatch would be #806-class drift.
            emit = false
          end
        end
        if emit then
          -- Catalyst-aware productivity: the ignored_by_productivity
          -- amount is excluded from the bonus.
          local ign = pcall_read(function()
            return prod.ignored_by_productivity
          end)
          if type(ign) ~= "number" or ign < 0 then
            ign = 0
          end
          local catalyst = math.min(base, math.max(0, ign))
          local effective =
            catalyst + (base - catalyst) * (1 + prod_bonus)
          table.insert(outputs, {
            name = pname,
            per_sec = round4(effective * cycles_per_sec * indep),
          })
        end
      end
    end
  end

  table.sort(inputs, function(a, b)
    return a.name < b.name
  end)
  table.sort(outputs, function(a, b)
    return a.name < b.name
  end)
  if #inputs == 0 and #outputs == 0 then
    return nil
  end
  -- Sparse convention: omit empty sub-lists (a recipe with one empty
  -- list must not ship []).
  local rates = {}
  if #inputs > 0 then
    rates.inputs = inputs
  end
  if #outputs > 0 then
    rates.outputs = outputs
  end
  return rates
end

--- Sparse live machine runtime for get_entity (#771). Every field omitted
--- when N/A (unsupported entity types raise inside pcall → nil). Covers:
--- crafting_progress / crafting_speed / effects (combined module+beacon
--- bonuses; whole table omitted when nil-or-all-zero) / quality (the
--- entity's OWN tier, #906 — emitted only when non-normal) /
--- mining_progress / mining_target {name, amount?, position?} / burner
--- {currently_burning?, remaining_burning_fuel?} / energy /
--- electric_buffer_size / connected_to_electric_network /
--- electric_network_id / electric_network (#984) / recipe_rates
--- {inputs?, outputs?} (#844 — effective per-second rates, see
--- compute_recipe_rates). Static
--- module_slots stays in get_entity (prototype-sourced, needed under
--- charted fog too). Returns nil when nothing applies. Never spawns;
--- read-only.
function entity_runtime.live_state(ent)
  if not ent or not ent.valid then
    return nil
  end
  local state = {}
  local emitted = 0

  local progress = pcall_read(function()
    return ent.crafting_progress
  end)
  if type(progress) == "number" then
    state.crafting_progress = progress
    emitted = emitted + 1
  end

  local speed = pcall_read(function()
    return ent.crafting_speed
  end)
  if type(speed) == "number" then
    state.crafting_speed = speed
    emitted = emitted + 1
  end

  -- Combined module + beacon bonuses: drop nil/zero entries; omit the
  -- whole effects table when empty (sparse payload convention). No
  -- quality entry: 2.1 LuaEntity has no quality-bonus attribute (the
  -- fabricated read was dead — #906); machine quality chance is
  -- module-aggregated, tracked in #930.
  local effects = {}
  local effect_keys = {
    { "speed", "speed_bonus" },
    { "productivity", "productivity_bonus" },
    { "consumption", "consumption_bonus" },
  }
  for _, pair in ipairs(effect_keys) do
    local out_key, prop = pair[1], pair[2]
    local value = pcall_read(function()
      return ent[prop]
    end)
    if type(value) == "number" and value ~= 0 then
      effects[out_key] = value
    end
  end
  if next(effects) ~= nil then
    state.effects = effects
    emitted = emitted + 1
  end

  -- The entity's OWN quality tier (#906): LuaEntity.quality is a
  -- LuaQualityPrototype ("not all entities support quality and will give
  -- the normal quality back" — 2.1 runtime API; .name inherited from
  -- LuaPrototypeBase). Absent on non-quality entities → pcall nil →
  -- omitted. Sparse item-row precedent (util.inventory_contents):
  -- "normal" is noise — emit the tier name only when non-normal. The
  -- machine's quality CHANCE (module-aggregated odds) is a different
  -- fact, tracked in #930 — not an entity attribute.
  local quality = pcall_read(function()
    return ent.quality
  end)
  if quality ~= nil then
    local qname = pcall_read(function()
      return quality.name
    end)
    if
      type(qname) == "string"
      and qname ~= ""
      and qname ~= "normal"
    then
      state.quality = qname
      emitted = emitted + 1
    end
  end

  local mining_progress = pcall_read(function()
    return ent.mining_progress
  end)
  if type(mining_progress) == "number" then
    state.mining_progress = mining_progress
    emitted = emitted + 1
  end

  local target = pcall_read(function()
    return ent.mining_target
  end)
  if target then
    local tname = pcall_read(function()
      return target.name
    end)
    if type(tname) == "string" and tname ~= "" then
      local ref = { name = tname }
      local tamount = pcall_read(function()
        return target.amount
      end)
      if type(tamount) == "number" then
        ref.amount = tamount
      end
      local tpos = pcall_read(function()
        return target.position
      end)
      if
        type(tpos) == "table"
        and type(tpos.x) == "number"
        and type(tpos.y) == "number"
      then
        ref.position = { x = tpos.x, y = tpos.y }
      end
      state.mining_target = ref
      emitted = emitted + 1
    end
  end

  local burner = pcall_read(function()
    return ent.burner
  end)
  if burner then
    local bstate = {}
    local cur = pcall_read(function()
      return burner.currently_burning
    end)
    if cur then
      -- 2.1 read_type ItemIDAndQualityIDPair: {name=LuaItemPrototype,
      -- quality=LuaQualityPrototype} — the string is cur.name.name; older
      -- shapes / direct strings stay tolerated (pcall each hop).
      local raw_name = pcall_read(function()
        return cur.name
      end)
      local cname
      if type(raw_name) == "string" then
        cname = raw_name
      elseif raw_name ~= nil then
        cname = pcall_read(function()
          return raw_name.name
        end)
      end
      if type(cname) == "string" and cname ~= "" then
        bstate.currently_burning = cname
      end
    end
    local remain = pcall_read(function()
      return burner.remaining_burning_fuel
    end)
    if type(remain) == "number" then
      bstate.remaining_burning_fuel = remain
    end
    if next(bstate) ~= nil then
      state.burner = bstate
      emitted = emitted + 1
    end
  end

  local energy = pcall_read(function()
    return ent.energy
  end)
  if type(energy) == "number" then
    state.energy = energy
    emitted = emitted + 1
  end

  local buffer = pcall_read(function()
    return ent.electric_buffer_size
  end)
  if type(buffer) == "number" then
    state.electric_buffer_size = buffer
    emitted = emitted + 1
  end

  local connected = pcall_read(function()
    return ent.is_connected_to_electric_network()
  end)
  if type(connected) == "boolean" then
    state.connected_to_electric_network = connected
    emitted = emitted + 1
  end

  -- Copper-wire sub-network id (#984): poles, generators, consumers.
  -- Omitted when the entity is not on an electric network.
  local net_id = electric_network.read_id(ent)
  if type(net_id) == "number" then
    state.electric_network_id = net_id
    emitted = emitted + 1
  end

  local etype = pcall_read(function()
    return ent.type
  end)
  if etype == "electric-pole" then
    local summary = electric_network.read_pole_summary(ent)
    if summary ~= nil then
      state.electric_network = summary
      emitted = emitted + 1
    end
  end

  -- Effective per-second recipe rates (#844): visible tier only (the
  -- charted branch of get_entity returns before live_state is composed).
  -- Sparse: omitted when no active recipe / both lists empty.
  local rates = compute_recipe_rates(ent, speed, effects.productivity)
  if rates then
    state.recipe_rates = rates
    emitted = emitted + 1
  end

  if emitted == 0 then
    return nil
  end
  return state
end

return entity_runtime