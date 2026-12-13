-- Charted macro region/patch finder (#735): ore patches, water bodies, and
-- player factory clusters across force-player explored chunks. Strictly
-- read-only: never force link wiring / no entity writes (place.lua guard
-- pattern, #732). FoW gate: agent.is_chunk_explored before EVERY engine
-- query, per chunk; uncharted strictly hidden (shared find_nearest scan
-- helpers, no forks).

local util = require("util")
local agent = require("agent")
local find_nearest = require("find_nearest")

local find_patches = {}

local DEFAULT_MAX_RADIUS = 256
local HARD_MAX_RADIUS = 512
local DEFAULT_LIMIT = 20
local MAX_LIMIT = 30
-- Nearest-first explored-chunk scan cap (plan #735 risk note).
local CHUNK_SCAN_CAP = 400
-- Water-tile budget: stop chunk scan cleanly when exceeded (scan_truncated).
local WATER_TILE_CAP = 20000
local CHUNK = 32
-- Grid-bucket cell sizes (plan #735 §2): solid ores merge 1-tile gaps at 4;
-- fluid resources (crude-oil) form one oilfield at 16; water 8; factory 16.
local ORE_CELL = 4
local FLUID_CELL = 16
local WATER_CELL = 8
local FACTORY_CELL = 16
local TOP_ENTITIES_CAP = 5

local KINDS = { resources = true, water = true, factory = true }
-- 8-way compass, same octant order as util.DIR_OCTANTS (Factorio north = -y).
local BEARINGS = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" }

local ALLOWED = {
  kind = true,
  resource_name = true,
  x = true,
  y = true,
  max_radius = true,
  limit = true,
  surface = true,
}

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED[key] then
      return false
    end
  end
  return true
end

local function round1(v)
  return math.floor(v * 10 + 0.5) / 10
end

-- 8-way compass bearing from origin to (nx, ny); north = -y.
local function bearing_of(ox, oy, nx, ny)
  local dx, dy = nx - ox, ny - oy
  if math.abs(dx) < 1e-6 and math.abs(dy) < 1e-6 then
    return "N"
  end
  local angle = math.atan2(dx, -dy)
  local octant = math.floor((angle / (math.pi / 4)) + 0.5) % 8
  return BEARINGS[octant + 1]
end

-- Fluid resource detection (plan #735 cell sizing). Runtime shape verified
-- against the 2.1 docs cache: LuaPrototypes has NO resource table —
-- resources live in prototypes.entity[name] (LuaEntityPrototype), and the
-- runtime property is resource_category (Read string?; data-stage name was
-- "category"). Fluid categories contain "fluid" (e.g. "basic-fluid" for
-- crude-oil vs "basic-solid" ores). Cached; static per save.
local fluid_cache = {}
local function is_fluid_resource(name)
  local cached = fluid_cache[name]
  if cached ~= nil then
    return cached
  end
  local result = false
  local ok, proto = pcall(function()
    return prototypes.entity[name]
  end)
  if ok and proto then
    local cat_ok, cat = pcall(function()
      return proto.resource_category
    end)
    if
      cat_ok
      and type(cat) == "string"
      and string.find(cat, "fluid", 1, true)
    then
      result = true
    end
  end
  fluid_cache[name] = result
  return result
end

local function cell_key(cx, cy)
  return cx .. "," .. cy
end

-- Chunk-ownership guard (find_nearest.lua pattern, plan PR #750 auditor
-- note): area queries return entities whose bounding box overlaps the chunk
-- even when their position sits in an adjacent chunk — uncharted-neighbor
-- overhang leak and 2x-4x double-counting of multi-tile entities straddling
-- two explored chunks. Only count entities whose position is in this chunk.
local function in_chunk(pos, ch)
  return math.floor(pos.x / CHUNK) == ch.cx
    and math.floor(pos.y / CHUNK) == ch.cy
end

local DIRS = {
  { -1, -1 }, { 0, -1 }, { 1, -1 },
  { -1, 0 }, { 1, 0 },
  { -1, 1 }, { 0, 1 }, { 1, 1 },
}

-- 8-connected components over occupied cells (grid-bucket, O(N)); each
-- component is a list of cell accumulators (plan #735 §2, no O(N²) scans).
local function components_of(cells)
  local seen, comps = {}, {}
  for key in pairs(cells) do
    if not seen[key] then
      seen[key] = true
      local stack = { key }
      local comp = {}
      while #stack > 0 do
        local cur = table.remove(stack)
        local acc = cells[cur]
        if acc then
          comp[#comp + 1] = acc
          for _, d in ipairs(DIRS) do
            local nk = cell_key(acc.cx + d[1], acc.cy + d[2])
            if cells[nk] and not seen[nk] then
              seen[nk] = true
              stack[#stack + 1] = nk
            end
          end
        end
      end
      comps[#comps + 1] = comp
    end
  end
  return comps
end

local function new_acc(cx, cy)
  return {
    cx = cx,
    cy = cy,
    count = 0,
    sumx = 0,
    sumy = 0,
    minx = math.huge,
    maxx = -math.huge,
    miny = math.huge,
    maxy = -math.huge,
    best_d2 = math.huge,
    best_pos = nil,
  }
end

local function acc_add(acc, px, py, ox, oy)
  acc.count = acc.count + 1
  acc.sumx = acc.sumx + px
  acc.sumy = acc.sumy + py
  acc.minx = math.min(acc.minx, math.floor(px))
  acc.maxx = math.max(acc.maxx, math.floor(px))
  acc.miny = math.min(acc.miny, math.floor(py))
  acc.maxy = math.max(acc.maxy, math.floor(py))
  local d2 = util.dist2({ x = ox, y = oy }, { x = px, y = py })
  if d2 < acc.best_d2 then
    acc.best_d2 = d2
    acc.best_pos = { x = px, y = py }
  end
end

local function merge_cluster(comp, ox, oy, extra)
  local count, sumx, sumy = 0, 0, 0
  local minx, maxx, miny, maxy = math.huge, -math.huge, math.huge, -math.huge
  local best_d2, best_pos = math.huge, nil
  for _, acc in ipairs(comp) do
    count = count + acc.count
    sumx = sumx + acc.sumx
    sumy = sumy + acc.sumy
    minx = math.min(minx, acc.minx)
    maxx = math.max(maxx, acc.maxx)
    miny = math.min(miny, acc.miny)
    maxy = math.max(maxy, acc.maxy)
    if acc.best_d2 < best_d2 then
      best_d2 = acc.best_d2
      best_pos = acc.best_pos
    end
  end
  local cluster = extra or {}
  cluster.tile_count = count
  cluster.bbox = {
    left_top = { x = minx, y = miny },
    right_bottom = { x = maxx, y = maxy },
  }
  cluster.centroid = { x = round1(sumx / count), y = round1(sumy / count) }
  cluster.nearest_tile = { x = best_pos.x, y = best_pos.y }
  cluster.distance = round1(math.sqrt(best_d2))
  cluster.bearing = bearing_of(ox, oy, best_pos.x, best_pos.y)
  return cluster
end

-- Deterministic order: distance asc, name asc, centroid.x asc, centroid.y asc.
local function cluster_less(a, b)
  if a.distance ~= b.distance then
    return a.distance < b.distance
  end
  local an, bn = a.name or "", b.name or ""
  if an ~= bn then
    return an < bn
  end
  if a.centroid.x ~= b.centroid.x then
    return a.centroid.x < b.centroid.x
  end
  return a.centroid.y < b.centroid.y
end

function find_patches.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local kind = args.kind
  if kind == nil then
    kind = "resources"
  end
  if type(kind) ~= "string" or not KINDS[kind] then
    return util.err_result("bad arguments")
  end

  local resource_name_set, resource_name_list_or_err =
    find_nearest.normalize_string_filter(args.resource_name)
  if resource_name_list_or_err == "bad arguments" then
    return util.err_result("bad arguments")
  end
  -- resource_name is a resources-only filter (plan #735 §1).
  if args.resource_name ~= nil and kind ~= "resources" then
    return util.err_result("bad arguments")
  end
  local resource_name_list = resource_name_list_or_err

  local surface, surf_err = util.resolve_surface(args.surface)
  if not surface then
    return util.err_result(surf_err or "unknown surface")
  end
  local force = game.forces["player"]
  if not force then
    return util.err_result("unknown force")
  end

  local x, y = args.x, args.y
  if x == nil and y == nil then
    -- Default origin: Clanker's current position (find-only; never spawns);
    -- fallback {0, 0} when no character (plan #735 §1).
    local character = agent.find_agent_character(surface, force)
    if character and character.valid then
      x, y = character.position.x, character.position.y
    else
      x, y = 0, 0
    end
  elseif type(x) ~= "number" or type(y) ~= "number" or x ~= x or y ~= y then
    return util.err_result("bad arguments")
  end

  local max_radius = DEFAULT_MAX_RADIUS
  if args.max_radius ~= nil then
    if
      type(args.max_radius) ~= "number"
      or args.max_radius ~= args.max_radius
      or args.max_radius < 0
    then
      return util.err_result("bad arguments")
    end
    max_radius = math.min(math.floor(args.max_radius), HARD_MAX_RADIUS)
  end

  local limit = DEFAULT_LIMIT
  if args.limit ~= nil then
    if
      type(args.limit) ~= "number"
      or args.limit ~= args.limit
      or args.limit < 1
    then
      return util.err_result("bad arguments")
    end
    limit = math.min(math.floor(args.limit), MAX_LIMIT)
  end

  -- Charted-only chunk candidates overlapping the origin window, nearest-first.
  local max_r2 = max_radius * max_radius
  local cx0 = math.floor((x - max_radius) / CHUNK)
  local cx1 = math.floor((x + max_radius) / CHUNK)
  local cy0 = math.floor((y - max_radius) / CHUNK)
  local cy1 = math.floor((y + max_radius) / CHUNK)
  local candidates = {}
  for cx = cx0, cx1 do
    for cy = cy0, cy1 do
      local d2 = find_nearest.chunk_min_dist2(x, y, cx, cy)
      if
        d2 <= max_r2
        and agent.is_chunk_explored(force, surface, { x = cx, y = cy })
      then
        candidates[#candidates + 1] = { cx = cx, cy = cy, d2 = d2 }
      end
    end
  end
  table.sort(candidates, function(a, b)
    if a.d2 ~= b.d2 then
      return a.d2 < b.d2
    end
    if a.cx ~= b.cx then
      return a.cx < b.cx
    end
    return a.cy < b.cy
  end)

  local scanned, scan_truncated = 0, false
  local water_tiles = 0
  local ghost_count = 0
  -- Cell buckets: groups[name][cellkey] for resources; groups[true] otherwise.
  local groups = {}
  local stop_scan = false

  local function bucket(groups, name, cell, px, py, ox, oy)
    local cx = math.floor(px / cell)
    local cy = math.floor(py / cell)
    local key = cell_key(cx, cy)
    local cells = groups[name]
    if not cells then
      cells = {}
      groups[name] = cells
    end
    local acc = cells[key]
    if not acc then
      acc = new_acc(cx, cy)
      cells[key] = acc
    end
    acc_add(acc, px, py, ox, oy)
    return acc
  end

  for i = 1, #candidates do
    if stop_scan or scanned >= CHUNK_SCAN_CAP then
      if #candidates > scanned then
        scan_truncated = true
      end
      break
    end
    local ch = candidates[i]
    scanned = scanned + 1
    -- FoW gate already passed for this chunk; engine query stays per-chunk.
    local area = {
      { x = ch.cx * CHUNK, y = ch.cy * CHUNK },
      { x = (ch.cx + 1) * CHUNK, y = (ch.cy + 1) * CHUNK },
    }

    if kind == "resources" then
      local query = { area = area, type = "resource" }
      query.name = find_nearest.filter_list_to_query(resource_name_list)
      for _, ent in pairs(surface.find_entities_filtered(query) or {}) do
        if
          ent.valid
          and in_chunk(ent.position, ch)
          and find_nearest.matches_set(resource_name_set, ent.name)
        then
          local cell = is_fluid_resource(ent.name) and FLUID_CELL or ORE_CELL
          local acc = bucket(
            groups, ent.name, cell, ent.position.x, ent.position.y, x, y
          )
          acc.amount = (acc.amount or 0) + (ent.amount or 0)
        end
      end
    elseif kind == "water" then
      local tiles = surface.find_tiles_filtered({ area = area }) or {}
      for _, tile in pairs(tiles) do
        if find_nearest.tile_matches(tile.name, true, nil) then
          water_tiles = water_tiles + 1
          -- Tile center for distance parity with find_nearest tile hits.
          local px, py = tile.position.x + 0.5, tile.position.y + 0.5
          bucket(groups, true, WATER_CELL, px, py, x, y)
        end
      end
      if water_tiles > WATER_TILE_CAP then
        -- Clean stop: chunks are visited nearest-first, so nearest shores are
        -- already captured (plan #735 risk note).
        scan_truncated = true
        stop_scan = true
      end
    else
      local query = { area = area, force = "player" }
      for _, ent in pairs(surface.find_entities_filtered(query) or {}) do
        if
          ent.valid
          and ent.type ~= "character"
          and in_chunk(ent.position, ch)
        then
          if ent.type == "entity-ghost" then
            -- Ghosts count in ghost_count; not clustered into top_entities.
            ghost_count = ghost_count + 1
          else
            local acc = bucket(
              groups, true, FACTORY_CELL, ent.position.x, ent.position.y, x, y
            )
            acc.name_counts = acc.name_counts or {}
            acc.name_counts[ent.name] = (acc.name_counts[ent.name] or 0) + 1
          end
        end
      end
    end
  end

  -- Cluster cells → deterministic clusters, sorted and capped.
  local clusters = {}
  if kind == "resources" then
    for name, cells in pairs(groups) do
      for _, comp in ipairs(components_of(cells)) do
        local amount = 0
        for _, acc in ipairs(comp) do
          amount = amount + (acc.amount or 0)
        end
        clusters[#clusters + 1] =
          merge_cluster(comp, x, y, { name = name, total_amount = amount })
      end
    end
  elseif kind == "water" then
    for _, comp in ipairs(components_of(groups[true] or {})) do
      clusters[#clusters + 1] = merge_cluster(comp, x, y)
    end
  else
    for _, comp in ipairs(components_of(groups[true] or {})) do
      local counts = {}
      for _, acc in ipairs(comp) do
        for name, n in pairs(acc.name_counts or {}) do
          counts[name] = (counts[name] or 0) + n
        end
      end
      local top = {}
      for name, n in pairs(counts) do
        top[#top + 1] = { name = name, count = n }
      end
      table.sort(top, function(a, b)
        if a.count ~= b.count then
          return a.count > b.count
        end
        return a.name < b.name
      end)
      local top_entities = {}
      for i = 1, math.min(#top, TOP_ENTITIES_CAP) do
        top_entities[i] = { name = top[i].name, count = top[i].count }
      end
      local cluster = merge_cluster(comp, x, y)
      cluster.entity_count = cluster.tile_count
      cluster.tile_count = nil
      cluster.nearest_entity = cluster.nearest_tile
      cluster.nearest_tile = nil
      cluster.top_entities = top_entities
      clusters[#clusters + 1] = cluster
    end
  end

  table.sort(clusters, cluster_less)
  local total_clusters = #clusters
  local truncated = total_clusters > limit
  local out = {}
  for i = 1, math.min(total_clusters, limit) do
    out[i] = clusters[i]
  end

  local payload = {
    kind = kind,
    origin = { x = x, y = y },
    max_radius = max_radius,
    charted_chunks_scanned = scanned,
    total_clusters = total_clusters,
    truncated = truncated,
    scan_truncated = scan_truncated,
    clusters = out,
  }
  if kind == "factory" and ghost_count > 0 then
    payload.ghost_count = ghost_count
  end

  util.flog(
    "find_patches kind="
      .. kind
      .. " origin="
      .. tostring(x)
      .. ","
      .. tostring(y)
      .. " r="
      .. tostring(max_radius)
      .. " charted="
      .. tostring(scanned)
      .. " clusters="
      .. tostring(total_clusters)
      .. " truncated="
      .. tostring(truncated)
      .. " scan_truncated="
      .. tostring(scan_truncated)
  )
  return util.ok_result(payload)
end

-- Shared fluid-resource predicate reused by ore_patch_details (#737) —
-- no forks (module-shape decision).
find_patches.is_fluid_resource = is_fluid_resource

return find_patches