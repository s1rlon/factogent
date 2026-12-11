-- Sparse move-speed modifiers for get_item / observe placeable display (FAC-301).
-- Tiles: walking_speed_modifier (multiplier; 1 = baseline).
-- Movement-bonus equipment: movement_bonus (additive fraction of base; exo 0.3).
-- Omit the whole object when nothing applies.

local move_speed_modifiers = {}

local function tile_name_of(value)
  if type(value) == "string" and value ~= "" then
    return value
  end
  if value ~= nil then
    local ok, name = pcall(function()
      return value.name
    end)
    if ok and type(name) == "string" and name ~= "" then
      return name
    end
  end
  return nil
end

local function read_walking_speed_modifier(tproto)
  if not tproto then
    return nil
  end
  local ok, mod = pcall(function()
    return tproto.walking_speed_modifier
  end)
  if ok and type(mod) == "number" then
    return mod
  end
  return nil
end

local function read_movement_bonus(eproto)
  if not eproto then
    return nil
  end
  -- Factorio 2.1: MovementBonusEquipment → get_movement_bonus(); others nil/error.
  local ok, bonus = pcall(function()
    return eproto.get_movement_bonus()
  end)
  if ok and type(bonus) == "number" then
    return bonus
  end
  return nil
end

--- Build sparse move_speed from a tile prototype (+ optional name override).
function move_speed_modifiers.from_tile_prototype(tproto, tile_name)
  local mod = read_walking_speed_modifier(tproto)
  if mod == nil then
    return nil
  end
  local name = tile_name or tile_name_of(tproto)
  local out = { walking_speed_modifier = mod }
  if name then
    out.tile = name
  end
  return out
end

--- Build sparse move_speed from an equipment prototype (+ optional name).
function move_speed_modifiers.from_equipment_prototype(eproto, equipment_name)
  local bonus = read_movement_bonus(eproto)
  if bonus == nil then
    return nil
  end
  local name = equipment_name or tile_name_of(eproto)
  local out = { movement_bonus = bonus }
  if name then
    out.equipment = name
  end
  return out
end

--- Merge tile + equipment sections; nil when both empty.
local function merge(tile_part, equip_part)
  if tile_part == nil and equip_part == nil then
    return nil
  end
  local out = {}
  if tile_part then
    out.walking_speed_modifier = tile_part.walking_speed_modifier
    out.tile = tile_part.tile
  end
  if equip_part then
    out.movement_bonus = equip_part.movement_bonus
    out.equipment = equip_part.equipment
  end
  return out
end

--- Item catalog: place_as_tile_result and/or place_as_equipment_result.
function move_speed_modifiers.from_item_prototype(iproto)
  if not iproto then
    return nil
  end

  local tile_part = nil
  local ok_tile, place_tile = pcall(function()
    return iproto.place_as_tile_result
  end)
  if ok_tile and place_tile then
    local tproto = place_tile.result
    tile_part = move_speed_modifiers.from_tile_prototype(tproto, tile_name_of(tproto))
  end

  local equip_part = nil
  local ok_eq, eproto = pcall(function()
    return iproto.place_as_equipment_result
  end)
  if ok_eq and eproto then
    equip_part = move_speed_modifiers.from_equipment_prototype(eproto, tile_name_of(eproto))
  end

  return merge(tile_part, equip_part)
end

--- Observe placeable display: tile-ghost (or any row whose proto is a tile).
--- `proto` may be LuaTilePrototype (tile-ghost) or LuaEntityPrototype (ignore).
function move_speed_modifiers.from_observe(ent, proto, ghost)
  if not ent then
    return nil
  end

  -- Prefer explicit tile-ghost path (ghost_name is the tile id).
  local ename = ent.name
  if ghost and ename == "tile-ghost" then
    local gname = ent.ghost_name
    local tproto = proto
    if not tproto and type(gname) == "string" and gname ~= "" then
      tproto = prototypes.tile[gname]
    end
    -- ghost_prototype on tile-ghost is a tile; entity lookup above may miss.
    if not tproto then
      local ok_gp, gp = pcall(function()
        return ent.ghost_prototype
      end)
      if ok_gp and gp then
        tproto = gp
      end
    end
    if not tproto and type(gname) == "string" and gname ~= "" then
      tproto = prototypes.tile[gname]
    end
    return move_speed_modifiers.from_tile_prototype(tproto, gname)
  end

  -- If resolve handed us a tile prototype (walking_speed_modifier readable), emit it.
  if proto then
    local mod = read_walking_speed_modifier(proto)
    if mod ~= nil then
      -- Entity prototypes do not expose walking_speed_modifier; only tiles do.
      return move_speed_modifiers.from_tile_prototype(proto, tile_name_of(proto))
    end
  end

  return nil
end

return move_speed_modifiers
