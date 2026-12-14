-- Shared runtime entity helpers (#505). recipe_name(ent) is the single
-- recipe extraction used by observe; live_state(ent) (#771) adds the
-- sparse live machine runtime read composed by get_entity.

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

--- Sparse live machine runtime for get_entity (#771). Every field omitted
--- when N/A (unsupported entity types raise inside pcall → nil). Covers:
--- crafting_progress / crafting_speed / effects (combined module+beacon
--- bonuses; whole table omitted when nil-or-all-zero) / mining_progress /
--- mining_target {name, amount?, position?} / burner {currently_burning?,
--- remaining_burning_fuel?} / energy / electric_buffer_size /
--- connected_to_electric_network. Static module_slots stays in get_entity
--- (prototype-sourced, needed under charted fog too). Returns nil when
--- nothing applies. Never spawns; read-only.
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
  -- whole effects table when empty (sparse payload convention).
  local effects = {}
  local effect_keys = {
    { "speed", "speed_bonus" },
    { "productivity", "productivity_bonus" },
    { "consumption", "consumption_bonus" },
    { "quality", "quality_bonus" },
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

  if emitted == 0 then
    return nil
  end
  return state
end

return entity_runtime