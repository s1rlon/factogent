-- Deterministic cannot-place classifier after engine reject (#506 / #769).
-- Engine can_place_entity is boolean-only; classify character / occupied /
-- terrain / drill mining-area resource.

local util = require("util")
local move = require("move")
local agent = require("agent")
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

local function is_mining_drill(proto)
  local ok, etype = pcall(function()
    return proto.type
  end)
  return ok and etype == "mining-drill"
end

-- Axis-aligned mining-area square [x±r, y±r] (#733 / #769).
local function mining_area_box(cx, cy, radius)
  return {
    { cx - radius, cy - radius },
    { cx + radius, cy + radius },
  }
end

-- Charted preview: omit class 4 if any overlapping chunk is uncharted.
local function mining_area_chunks_charted(
  chart_force, surface, cx, cy, radius
)
  if not chart_force then
    return true
  end
  local x0 = math.floor((cx - radius) / 32)
  local x1 = math.floor((cx + radius) / 32)
  local y0 = math.floor((cy - radius) / 32)
  local y1 = math.floor((cy + radius) / 32)
  for chunk_x = x0, x1 do
    for chunk_y = y0, y1 do
      if
        not agent.is_chunk_explored(
          chart_force, surface, { x = chunk_x, y = chunk_y }
        )
      then
        return false
      end
    end
  end
  return true
end

-- true = matching minable resource; false = not; nil = uncertain (under-claim).
local function resource_matches_drill(ent, cats, chart_force, surface)
  if not ent then
    return false
  end
  local ok_v, valid = pcall(function()
    return ent.valid
  end)
  if not ok_v or not valid then
    return false
  end
  if chart_force then
    local ok_p, rpos = pcall(function()
      return ent.position
    end)
    if not ok_p or not rpos then
      return nil
    end
    local chunk = {
      x = math.floor(rpos.x / 32),
      y = math.floor(rpos.y / 32),
    }
    if not agent.is_chunk_explored(chart_force, surface, chunk) then
      return false
    end
  end
  local ok_a, amount = pcall(function()
    return ent.amount
  end)
  if ok_a and type(amount) == "number" and amount <= 0 then
    return false
  end
  local ok_pr, rproto = pcall(function()
    return ent.prototype
  end)
  if not ok_pr or not rproto then
    return nil
  end
  local ok_c, cat = pcall(function()
    return rproto.resource_category
  end)
  if not ok_c or type(cat) ~= "string" or cat == "" then
    return nil
  end
  return cats[cat] == true
end

--- Class 4 (#769): true when a mining-drill with
--- require_resources_to_place has no matching resource in the snapped
--- mining area. false = skip (under-claim / N/A / ore present).
local function drill_missing_mining_resource(
  surface, ename, pos, direction_name, chart_force
)
  local proto = prototypes.entity[ename]
  if not proto or not is_mining_drill(proto) then
    return false
  end
  local ok_req, req = pcall(function()
    return proto.require_resources_to_place
  end)
  if not ok_req or req ~= true then
    return false
  end
  local ok_r, radius = pcall(function()
    return proto.get_mining_drill_radius()
  end)
  if not ok_r or type(radius) ~= "number" or radius <= 0 then
    return false
  end
  local snapped = placeable_orientation.snap_position(
    proto, pos.x, pos.y, direction_name
  )
  if not snapped or type(snapped.x) ~= "number" then
    return false
  end
  if
    not mining_area_chunks_charted(
      chart_force, surface, snapped.x, snapped.y, radius
    )
  then
    return false
  end
  local ok_cats, cats = pcall(function()
    return proto.resource_categories
  end)
  if not ok_cats or type(cats) ~= "table" then
    return false
  end
  local hits = surface.find_entities_filtered({
    area = mining_area_box(snapped.x, snapped.y, radius),
    type = "resource",
  }) or {}
  for _, ent in pairs(hits) do
    local matched = resource_matches_drill(
      ent, cats, chart_force, surface
    )
    if matched == nil or matched == true then
      -- Matching ore present, or uncertain → under-claim (#506 spirit).
      return false
    end
  end
  return true
end

--- Reason suffix without "cannot place:" prefix (preview), or nil.
--- Optional chart_force (#769): preview FoW under-claim for class 4.
function place_cannot_place.reason(
  surface, ename, pos, direction_name, character, chart_force
)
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

  -- 4. Mining drill off-ore (#769). After character / occupied / terrain.
  if
    drill_missing_mining_resource(
      surface, ename, pos, direction_name, chart_force
    )
  then
    return "no resource in mining area"
  end

  -- 5. Unclassified engine reject.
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
