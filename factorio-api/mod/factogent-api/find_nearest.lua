-- Charted-only nearest entity/resource/tile (#367 / #468 / #570).
-- Force player explored predicate (engine chart + orphan vision bookkeeping).

local util = require("util")
local agent = require("agent")

local find_nearest = {}

local DEFAULT_MAX_RADIUS = 256
local HARD_MAX_RADIUS = 1024
local CHUNK = 32

local ALLOWED = {
  x = true,
  y = true,
  max_radius = true,
  surface = true,
  name = true,
  type = true,
  resource_name = true,
  tile = true,
  water = true,
}

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED[key] then
      return false
    end
  end
  return true
end

local function normalize_string_filter(val)
  if val == nil then
    return nil, nil
  end
  if type(val) == "string" then
    if val == "" then
      return nil, "bad arguments"
    end
    return { [val] = true }, { val }
  end
  if type(val) ~= "table" then
    return nil, "bad arguments"
  end
  local set, list = {}, {}
  for _, item in pairs(val) do
    if type(item) ~= "string" or item == "" then
      return nil, "bad arguments"
    end
    if not set[item] then
      set[item] = true
      list[#list + 1] = item
    end
  end
  if #list == 0 then
    return nil, "bad arguments"
  end
  return set, list
end

local function clamp_max_radius(raw)
  if raw == nil then
    return DEFAULT_MAX_RADIUS
  end
  if type(raw) ~= "number" or raw ~= raw or raw < 0 then
    return nil
  end
  return math.min(math.floor(raw), HARD_MAX_RADIUS)
end

local function dist2(ax, ay, bx, by)
  local dx, dy = ax - bx, ay - by
  return dx * dx + dy * dy
end

local function chunk_min_dist2(ox, oy, cx, cy)
  local left, right = cx * CHUNK, (cx + 1) * CHUNK
  local top, bottom = cy * CHUNK, (cy + 1) * CHUNK
  local dx, dy = 0, 0
  if ox < left then
    dx = left - ox
  elseif ox > right then
    dx = ox - right
  end
  if oy < top then
    dy = top - oy
  elseif oy > bottom then
    dy = oy - bottom
  end
  return dx * dx + dy * dy
end

local function matches_set(set, value)
  return set == nil or set[value] == true
end

local function filter_list_to_query(list)
  if not list then
    return nil
  end
  if #list == 1 then
    return list[1]
  end
  return list
end

local function better_than(cand, best)
  if best == nil then
    return true
  end
  if cand._d2 ~= best._d2 then
    return cand._d2 < best._d2
  end
  local au, bu = cand._unit, best._unit
  if au ~= nil and bu ~= nil and au ~= bu then
    return au < bu
  end
  if cand.name ~= best.name then
    return cand.name < best.name
  end
  if cand.position.x ~= best.position.x then
    return cand.position.x < best.position.x
  end
  return cand.position.y < best.position.y
end

local function position_chunk_charted(force, surface, pos)
  -- Reject hits whose *position* chunk is unexplored (area queries can return
  -- collision-box overhangs from a neighboring unexplored chunk).
  local chunk = {
    x = math.floor(pos.x / CHUNK),
    y = math.floor(pos.y / CHUNK),
  }
  return agent.is_chunk_explored(force, surface, chunk)
end

local function consider_entity(ent, force, surface, ox, oy, max_r2, best)
  if not ent or not ent.valid then
    return best
  end
  local pos = ent.position
  if not position_chunk_charted(force, surface, pos) then
    return best
  end
  local d2 = dist2(ox, oy, pos.x, pos.y)
  if d2 > max_r2 then
    return best
  end
  local is_resource = ent.type == "resource"
  local cand = {
    kind = is_resource and "resource" or "entity",
    name = ent.name,
    type = ent.type,
    position = { x = pos.x, y = pos.y },
    distance = math.sqrt(d2),
    _d2 = d2,
    _unit = ent.unit_number,
  }
  if is_resource then
    -- Kept for the patch summary of the winning hit only (#863).
    cand._ent = ent
  end
  if ent.unit_number ~= nil then
    cand.unit_number = ent.unit_number
  end
  if better_than(cand, best) then
    return cand
  end
  return best
end

local function tile_matches(name, want_water, tile_set)
  if type(name) ~= "string" then
    return false
  end
  if want_water and string.find(name, "water", 1, true) then
    return true
  end
  if tile_set ~= nil and tile_set[name] == true then
    return true
  end
  return false
end

local function consider_tile(tile, force, surface, ox, oy, max_r2, best)
  if not tile then
    return best
  end
  local pos = tile.position
  if not pos then
    return best
  end
  -- Tile center for distance parity with entity positions.
  local cx, cy = pos.x + 0.5, pos.y + 0.5
  local center = { x = cx, y = cy }
  if not position_chunk_charted(force, surface, center) then
    return best
  end
  local d2 = dist2(ox, oy, cx, cy)
  if d2 > max_r2 then
    return best
  end
  local cand = {
    kind = "tile",
    name = tile.name,
    position = center,
    distance = math.sqrt(d2),
    _d2 = d2,
    _unit = nil,
  }
  if better_than(cand, best) then
    return cand
  end
  return best
end

local function seen_key(ent)
  local un = ent.unit_number
  if un ~= nil then
    return "u:" .. tostring(un)
  end
  local p = ent.position
  return "p:" .. ent.name .. ":" .. tostring(p.x) .. ":" .. tostring(p.y)
end

local function tile_seen_key(name, pos)
  return "t:" .. name .. ":" .. tostring(pos.x) .. ":" .. tostring(pos.y)
end

-- Patch summarizer hook (#863), wired by control.lua to
-- ore_patch_details.summarize_seed. Not required here: ore_patch_details
-- → find_patches → find_nearest would be a circular require.
local patch_summarizer = nil

function find_nearest.set_patch_summarizer(fn)
  patch_summarizer = fn
end

function find_nearest.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local x, y = args.x, args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end

  local max_radius = clamp_max_radius(args.max_radius)
  if max_radius == nil then
    return util.err_result("bad arguments")
  end

  local name_set, name_list_or_err = normalize_string_filter(args.name)
  if name_list_or_err == "bad arguments" then
    return util.err_result("bad arguments")
  end
  local name_list = name_list_or_err

  local type_set, type_list_or_err = normalize_string_filter(args.type)
  if type_list_or_err == "bad arguments" then
    return util.err_result("bad arguments")
  end
  local type_list = type_list_or_err

  local resource_name_set, resource_name_list_or_err = normalize_string_filter(args.resource_name)
  if resource_name_list_or_err == "bad arguments" then
    return util.err_result("bad arguments")
  end
  local resource_name_list = resource_name_list_or_err

  local tile_set, tile_list_or_err = normalize_string_filter(args.tile)
  if tile_list_or_err == "bad arguments" then
    return util.err_result("bad arguments")
  end
  local tile_list = tile_list_or_err

  local want_water = false
  if args.water ~= nil then
    if args.water ~= true then
      return util.err_result("bad arguments")
    end
    want_water = true
  end

  local search_entities = name_list ~= nil or type_list ~= nil
  local search_resources = resource_name_list ~= nil
  local search_tiles = want_water or tile_list ~= nil
  if not search_entities and not search_resources and not search_tiles then
    return util.err_result("bad arguments")
  end

  local surface, surf_err = util.resolve_surface(args.surface)
  if not surface then
    return util.err_result(surf_err or "unknown surface")
  end

  local force = game.forces["player"]
  if not force then
    return util.err_result("unknown force")
  end

  local max_r2 = max_radius * max_radius
  local ocx, ocy = math.floor(x / CHUNK), math.floor(y / CHUNK)
  local max_ring = math.ceil(max_radius / CHUNK) + 1
  local best, charted_chunks_searched, seen = nil, 0, {}

  local function scan_chunk(cx, cy)
    if not agent.is_chunk_explored(force, surface, { x = cx, y = cy }) then
      return
    end
    local cmin = chunk_min_dist2(x, y, cx, cy)
    if cmin > max_r2 or (best ~= nil and cmin > best._d2) then
      return
    end

    charted_chunks_searched = charted_chunks_searched + 1
    local area = {
      { x = cx * CHUNK, y = cy * CHUNK },
      { x = (cx + 1) * CHUNK, y = (cy + 1) * CHUNK },
    }

    if search_entities then
      local query = { area = area }
      query.name = filter_list_to_query(name_list)
      query.type = filter_list_to_query(type_list)
      for _, ent in pairs(surface.find_entities_filtered(query) or {}) do
        if ent.valid and matches_set(name_set, ent.name) and matches_set(type_set, ent.type) then
          local key = seen_key(ent)
          if not seen[key] then
            seen[key] = true
            best = consider_entity(ent, force, surface, x, y, max_r2, best)
          end
        end
      end
    end

    if search_resources then
      local query = {
        area = area,
        type = "resource",
        name = filter_list_to_query(resource_name_list),
      }
      for _, ent in pairs(surface.find_entities_filtered(query) or {}) do
        if ent.valid and matches_set(resource_name_set, ent.name) then
          local key = seen_key(ent)
          if not seen[key] then
            seen[key] = true
            best = consider_entity(ent, force, surface, x, y, max_r2, best)
          end
        end
      end
    end

    if search_tiles then
      -- Prefer engine name filter when exact tile= only (no water substring path).
      local tile_query = { area = area }
      if tile_list ~= nil and not want_water then
        tile_query.name = filter_list_to_query(tile_list)
      end
      for _, tile in pairs(surface.find_tiles_filtered(tile_query) or {}) do
        local tname = tile.name
        if tile_matches(tname, want_water, tile_set) then
          local tpos = tile.position
          local key = tile_seen_key(tname, tpos)
          if not seen[key] then
            seen[key] = true
            best = consider_tile(tile, force, surface, x, y, max_r2, best)
          end
        end
      end
    end
  end

  for ring = 0, max_ring do
    if best ~= nil and ring > 0 then
      local lower = (ring - 1) * CHUNK
      if lower * lower > best._d2 then
        break
      end
    end
    if ring == 0 then
      scan_chunk(ocx, ocy)
    else
      for dx = -ring, ring do
        scan_chunk(ocx + dx, ocy - ring)
        scan_chunk(ocx + dx, ocy + ring)
      end
      for dy = -ring + 1, ring - 1 do
        scan_chunk(ocx - ring, ocy + dy)
        scan_chunk(ocx + ring, ocy + dy)
      end
    end
  end

  local payload = {
    origin = { x = x, y = y },
    max_radius = max_radius,
    charted_chunks_searched = charted_chunks_searched,
  }
  if best ~= nil then
    payload.hit = {
      kind = best.kind,
      name = best.name,
      position = best.position,
      distance = best.distance,
    }
    -- Tile hits omit type / unit_number / amount / tile_count (stable omit).
    if best.type ~= nil then
      payload.hit.type = best.type
    end
    -- Resource hits report the charted patch total, like the Map UI (#863).
    -- Without a summary these fields stay omitted; never a single tile.
    if
      best.kind == "resource"
      and best._ent
      and best._ent.valid
      and patch_summarizer ~= nil
    then
      local summary = patch_summarizer(surface, force, best._ent)
      if summary ~= nil then
        payload.hit.amount = summary.total_amount
        payload.hit.tile_count = summary.tile_count
        if summary.touches_fog then
          payload.hit.touches_fog = true
        end
        if summary.truncated then
          payload.hit.truncated = true
        end
      end
    end
    if best.unit_number ~= nil then
      payload.hit.unit_number = best.unit_number
    end
  end
  -- Miss: omit hit (stable empty / none) — still ok, not an error.

  util.flog(
    "find_nearest x="
      .. tostring(x)
      .. " y="
      .. tostring(y)
      .. " r="
      .. tostring(max_radius)
      .. " charted="
      .. tostring(charted_chunks_searched)
      .. " hit="
      .. tostring(best and best.name or "none")
  )
  return util.ok_result(payload)
end

-- Shared charted-scan helpers reused by find_patches (#735) — no forks.
find_nearest.normalize_string_filter = normalize_string_filter
find_nearest.filter_list_to_query = filter_list_to_query
find_nearest.chunk_min_dist2 = chunk_min_dist2
find_nearest.matches_set = matches_set
find_nearest.tile_matches = tile_matches

return find_nearest
