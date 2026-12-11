-- Deterministic cannot-place classifier after engine reject (#506).
-- Engine can_place_entity is boolean-only; classify character / occupied / terrain.

local util = require("util")
local move = require("move")
local placeable_orientation = require("placeable_orientation")

local place_cannot_place = {}

local ERR_MAX = 120

-- Occupied exclusions: non-blockers for manual place / vacuum / ghosts / corpses /
-- ground resource patches (buildings may sit on ore; #655).
local OCCUPIED_SKIP_TYPES = {
  character = true,
  ["item-entity"] = true,
  ["entity-ghost"] = true,
  ["tile-ghost"] = true,
  corpse = true,
  resource = true,
}

local function tile_name_flags(name)
  local water = false
  local cliff = false
  if type(name) == "string" then
    if string.find(name, "water", 1, true) then
      water = true
    end
    if string.find(name, "cliff", 1, true) then
      cliff = true
    end
  end
  return water, cliff
end

local function boxes_overlap(a, b)
  if not a or not b then
    return false
  end
  local a_lt = a.left_top
  local a_rb = a.right_bottom
  local b_lt = b.left_top
  local b_rb = b.right_bottom
  if not a_lt or not a_rb or not b_lt or not b_rb then
    return false
  end
  return a_lt.x < b_rb.x and a_rb.x > b_lt.x and a_lt.y < b_rb.y and a_rb.y > b_lt.y
end

--- Predicted collision footprint at (x,y) + direction (cardinal rotate via placeable_orientation).
function place_cannot_place.predicted_area(ename, pos, direction_name)
  if type(ename) ~= "string" or not pos or type(pos.x) ~= "number" or type(pos.y) ~= "number" then
    return nil
  end
  local proto = prototypes.entity[ename]
  if not proto then
    return nil
  end
  local collision = placeable_orientation.entity_boxes(proto, direction_name)
  if collision and collision.left_top and collision.right_bottom then
    return {
      left_top = {
        x = pos.x + collision.left_top.x,
        y = pos.y + collision.left_top.y,
      },
      right_bottom = {
        x = pos.x + collision.right_bottom.x,
        y = pos.y + collision.right_bottom.y,
      },
    }
  end
  -- Fallback: prototype tile footprint centered on aim.
  local tw, th = util.prototype_tile_size(proto)
  if type(tw) == "number" and type(th) == "number" and tw > 0 and th > 0 then
    local hx = tw / 2
    local hy = th / 2
    return {
      left_top = { x = pos.x - hx, y = pos.y - hy },
      right_bottom = { x = pos.x + hx, y = pos.y + hy },
    }
  end
  -- Last resort: 1×1 around aim.
  return {
    left_top = { x = pos.x - 0.5, y = pos.y - 0.5 },
    right_bottom = { x = pos.x + 0.5, y = pos.y + 0.5 },
  }
end

local function clamp_err(msg)
  if type(msg) ~= "string" then
    return "cannot place"
  end
  if #msg <= ERR_MAX then
    return msg
  end
  return string.sub(msg, 1, ERR_MAX)
end

local function occupied_by_message(name)
  local prefix = "cannot place: occupied by "
  local room = ERR_MAX - #prefix
  if room < 1 then
    return "cannot place: occupied by ?"
  end
  if type(name) ~= "string" or name == "" then
    return "cannot place: occupied by ?"
  end
  if #name > room then
    name = string.sub(name, 1, room)
  end
  return prefix .. name
end

--- Reason suffix without "cannot place:" prefix (for place_preview.reason), or nil.
function place_cannot_place.reason(surface, ename, pos, direction_name, character)
  local area = place_cannot_place.predicted_area(ename, pos, direction_name)
  if not area or not surface then
    return nil
  end

  -- 1. Agent character collides with predicted footprint.
  if character and character.valid then
    local ok_box, cbox = pcall(function()
      return character.bounding_box
    end)
    if ok_box and boxes_overlap(cbox, area) then
      return "character on footprint"
    end
  end

  -- 2. Blocking entity overlap (nearest to aim).
  local ents = surface.find_entities_filtered({ area = area }) or {}
  local best = nil
  local best_d2 = nil
  for _, ent in pairs(ents) do
    if ent and ent.valid then
      local et = ent.type
      if type(et) == "string" and not OCCUPIED_SKIP_TYPES[et] then
        if not (character and character.valid and ent == character) then
          local d2 = util.dist2(ent.position, pos)
          if best_d2 == nil or d2 < best_d2 then
            best = ent
            best_d2 = d2
          end
        end
      end
    end
  end
  if best then
    local bname = best.name
    if type(bname) == "string" and bname ~= "" then
      return "occupied by " .. bname
    end
    return "occupied by ?"
  end

  -- 3. Terrain: prefer water / cliff name flags; else blocked land → terrain.
  local tiles = surface.find_tiles_filtered({ area = area }) or {}
  local saw_water = false
  local saw_cliff = false
  local saw_blocked = false
  for _, tile in pairs(tiles) do
    if tile and tile.valid then
      local is_water, is_cliff = tile_name_flags(tile.name)
      if is_water then
        saw_water = true
      end
      if is_cliff then
        saw_cliff = true
      end
      if move.tile_blocks_player(tile) then
        saw_blocked = true
      end
    end
  end
  if saw_water then
    return "water"
  end
  if saw_cliff then
    return "cliff"
  end
  if saw_blocked then
    return "terrain"
  end

  -- 4. Unclassified engine reject.
  return nil
end

--- Full place error string (≤120 chars).
function place_cannot_place.place_error(surface, ename, pos, direction_name, character)
  local reason = place_cannot_place.reason(surface, ename, pos, direction_name, character)
  if not reason then
    return "cannot place"
  end
  if string.sub(reason, 1, 12) == "occupied by " then
    return occupied_by_message(string.sub(reason, 13))
  end
  return clamp_err("cannot place: " .. reason)
end

return place_cannot_place
