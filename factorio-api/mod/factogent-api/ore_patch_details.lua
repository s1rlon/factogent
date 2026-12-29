-- Charted single ore patch deep readout (#737): flood-fill one resource
-- patch from a seed (x, y) in a single RCON round-trip — exact total_amount /
-- tile_count / bbox / centroid / richness + optional row_runs. Complements
-- find_patches (#735 macro overview of all charted patches) and find_nearest
-- (single nearest hit). Strictly read-only: never forces connection
-- updates (#732 corruption guard). FoW gate: agent.is_chunk_explored before
-- EVERY engine query, per chunk; uncharted strictly hidden (never a god-view
-- flood-fill); the fog boundary surfaces as touches_fog, not fogged tiles.

local util = require("util")
local agent = require("agent")
local find_patches = require("find_patches")
local prototype_stats = require("prototype_stats")

local ore_patch_details = {}

local CHUNK = 32
-- Flood-fill payload caps (plan #737 §2). TILE_CAP bounds the returned tile
-- set (a pathological patch must not blow the payload); CHUNK_CAP bounds
-- chunk loads (a 2000-tile patch spans ~3×3..7×7 chunks; 64 is a generous
-- backstop). Frontier non-empty when a cap hits → stop cleanly, truncated.
-- Coordinates (row_runs / spots) come from the pop-marked counted set only,
-- so they always match tile_count/bbox under truncation (review #778).
local TILE_CAP = 2000
local CHUNK_CAP = 64
-- Fluid resources (crude-oil): spots link within FLUID_LINK_RADIUS tiles
-- (plan: oil spots sit 3–10 tiles apart; 12 groups a standard vanilla
-- oilfield without merging distant fields). The scan window is the seed
-- chunk ± FLUID_WINDOW_CHUNKS chunks — bounded so a chained fluid field
-- cannot walk the flood-fill arbitrarily far.
local FLUID_LINK_RADIUS = 12
local FLUID_WINDOW_CHUNKS = 2
-- Optional-coord caps (plan §3 row_runs 200; §1 coords cap 400).
local ROW_RUNS_CAP = 200
local SPOTS_CAP = 400

local DIRS = {
  { -1, -1 }, { 0, -1 }, { 1, -1 },
  { -1, 0 }, { 1, 0 },
  { -1, 1 }, { 0, 1 }, { 1, 1 },
}

local ALLOWED = {
  x = true,
  y = true,
  include_coords = true,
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

local function tile_key(tx, ty)
  return tx .. "," .. ty
end

local function chunk_key(cx, cy)
  return cx .. "," .. cy
end

-- Position-chunk overhang guard (find_nearest.lua / find_patches.lua
-- pattern, plan PR #749 auditor note): area queries return entities whose
-- collision box overlaps the area even when their position sits in an
-- adjacent chunk — never count/seed those across an uncharted border.
local function position_chunk_of(pos)
  return math.floor(pos.x / CHUNK), math.floor(pos.y / CHUNK)
end

-- Seed lookup: nearest valid resource in the ±0.6 seed box whose own
-- position chunk is explored (plan §2.3).
local function find_seed(surface, force, x, y)
  local best, best_d2 = nil, math.huge
  local area = {
    { x = x - 0.6, y = y - 0.6 },
    { x = x + 0.6, y = y + 0.6 },
  }
  for _, ent in pairs(surface.find_entities_filtered({
    area = area,
    type = "resource",
  }) or {}) do
    if ent.valid then
      local pcx, pcy = position_chunk_of(ent.position)
      if agent.is_chunk_explored(force, surface, { x = pcx, y = pcy }) then
        local dx, dy = ent.position.x - x, ent.position.y - y
        local d2 = dx * dx + dy * dy
        if d2 < best_d2 then
          best, best_d2 = ent, d2
        end
      end
    end
  end
  return best
end

-- resource_category read under pcall with a closure (plan PR #749 auditor
-- note: the plan's `pcall(seed.prototype.resource_category)` is shorthand —
-- property access must be wrapped). Verified against the 2.1 docs cache:
-- LuaEntityPrototype.resource_category — "basic-solid" ores / "basic-fluid".
local function resource_category_of(ent)
  local ok, cat = pcall(function()
    return ent.prototype.resource_category
  end)
  if ok and type(cat) == "string" then
    return cat
  end
  return nil
end

-- seed.prototype read under a pcall closure (#802 — same #749 pattern:
-- property access must be wrapped); feeds prototype_stats
-- .resource_mining_for_entity.
local function seed_prototype_of(ent)
  local ok, proto = pcall(function()
    return ent.prototype
  end)
  if ok and proto then
    return proto
  end
  return nil
end

-- Collect counted tiles' x per y row, sort, and run-length encode
-- horizontal spans (plan §3): a 1,000-tile patch is ~30 rows instead of
-- 1,000 {x,y} objects. `counted` is the pop-marked subset of visited keys
-- (review #778 finding 2), so runs always match tile_count/bbox even when
-- truncated. Returns capped runs + truncated flag (cap checked after
-- building: #runs > ROW_RUNS_CAP).
local function row_runs_of(counted, tiles)
  local by_row = {}
  for key in pairs(counted) do
    local t = tiles[key]
    local row = by_row[t.y]
    if not row then
      row = {}
      by_row[t.y] = row
    end
    row[#row + 1] = t.x
  end
  local ys = {}
  for yrow in pairs(by_row) do
    ys[#ys + 1] = yrow
  end
  table.sort(ys)
  local runs = {}
  for _, yrow in ipairs(ys) do
    local xs = by_row[yrow]
    table.sort(xs)
    local run_start, run_end = xs[1], xs[1]
    for i = 2, #xs do
      if xs[i] == run_end + 1 then
        run_end = xs[i]
      else
        runs[#runs + 1] = { y = yrow, x_min = run_start, x_max = run_end }
        run_start, run_end = xs[i], xs[i]
      end
    end
    runs[#runs + 1] = { y = yrow, x_min = run_start, x_max = run_end }
  end
  local truncated = #runs > ROW_RUNS_CAP
  if truncated then
    local capped = {}
    for i = 1, ROW_RUNS_CAP do
      capped[i] = runs[i]
    end
    runs = capped
  end
  return runs, truncated
end

-- Public flood-fill fields copied onto the ore_patch_details payload.
-- fluid and the internal tile/spot sets stay off the payload.
local PAYLOAD_FIELDS = {
  "total_amount",
  "tile_count",
  "min_amount",
  "max_amount",
  "bbox",
  "centroid",
  "touches_fog",
  "truncated",
}

-- Shared charted flood-fill (#863) behind run and summarize_seed. The
-- caller gates the seed's chunk first. Returns the full intermediate
-- result; row_runs / spots payloads are built by run.
local function flood_fill_seed(surface, force, seed)
  local target_name = seed.name
  local fluid = find_patches.is_fluid_resource(target_name)
  local seed_cx, seed_cy = position_chunk_of(seed.position)
  local result = { fluid = fluid }

  if not fluid then
    -- Solid ore: 8-connected tile BFS with a chunk-batched cache. When the
    -- BFS visits a chunk, load all target_name resources in it once into the
    -- tile map, then flood-fill purely in Lua memory (plan §2.4 — keeps a
    -- 2,000-tile mega-patch to a handful of find_entities_filtered calls).
    local tiles = {} -- tile_key -> {x, y, amount, px, py}
    local loaded = {} -- chunk_key -> true
    local chunks_loaded = 0
    local touched_fog = false
    local truncated = false

    local function load_chunk(cx, cy)
      loaded[chunk_key(cx, cy)] = true
      chunks_loaded = chunks_loaded + 1
      local area = {
        { x = cx * CHUNK, y = cy * CHUNK },
        { x = (cx + 1) * CHUNK, y = (cy + 1) * CHUNK },
      }
      local query = { area = area, type = "resource", name = target_name }
      for _, ent in pairs(surface.find_entities_filtered(query) or {}) do
        if ent.valid then
          local ecx, ecy = position_chunk_of(ent.position)
          if ecx == cx and ecy == cy then
            local tx, ty =
              math.floor(ent.position.x), math.floor(ent.position.y)
            local key = tile_key(tx, ty)
            if not tiles[key] then
              tiles[key] = {
                x = tx,
                y = ty,
                amount = ent.amount or 0,
                px = ent.position.x,
                py = ent.position.y,
              }
            end
          end
        end
      end
    end

    -- Load the seed's own chunk first (already explored), then BFS from the
    -- seed tile (FIFO queue — plan §2.4: radial expansion, not DFS snaking;
    -- review #778 nit).
    if chunks_loaded >= CHUNK_CAP then
      truncated = true
    else
      load_chunk(seed_cx, seed_cy)
    end

    local seed_key = tile_key(
      math.floor(seed.position.x),
      math.floor(seed.position.y)
    )
    local queue = {}
    local q_head = 1
    local visited = {}
    -- Review #778 finding 2: keys marked on POP only. row_runs is built from
    -- `counted`, so coordinates always match tile_count/bbox even when a cap
    -- breaks with an unpopped frontier on the queue.
    local counted = {}
    local seed_tile = tiles[seed_key]
    if seed_tile and not visited[seed_key] then
      visited[seed_key] = true
      queue[#queue + 1] = { tile = seed_tile, key = seed_key }
    end

    local count = 0
    local sum_amount = 0
    local min_amount, max_amount = nil, nil
    local sum_x, sum_y = 0, 0
    local minx, maxx = math.huge, -math.huge
    local miny, maxy = math.huge, -math.huge

    while q_head <= #queue do
      if count >= TILE_CAP then
        -- Plan §2.4: frontier non-empty at the tile cap → clean stop.
        truncated = true
        break
      end
      local entry = queue[q_head]
      q_head = q_head + 1
      local t = entry.tile
      counted[entry.key] = true
      count = count + 1
      sum_amount = sum_amount + t.amount
      if min_amount == nil or t.amount < min_amount then
        min_amount = t.amount
      end
      if max_amount == nil or t.amount > max_amount then
        max_amount = t.amount
      end
      sum_x = sum_x + t.px
      sum_y = sum_y + t.py
      if t.x < minx then
        minx = t.x
      end
      if t.x > maxx then
        maxx = t.x
      end
      if t.y < miny then
        miny = t.y
      end
      if t.y > maxy then
        maxy = t.y
      end
      local stop = false
      for _, d in ipairs(DIRS) do
        local nx, ny = t.x + d[1], t.y + d[2]
        local nk = tile_key(nx, ny)
        local nt = tiles[nk]
        if nt and not visited[nk] then
          visited[nk] = true
          queue[#queue + 1] = { tile = nt, key = nk }
        elseif nt == nil then
          -- Neighbor tile empty in a loaded chunk → patch boundary (no fog).
          -- Otherwise gate the neighbor's chunk BEFORE any engine query.
          local ncx, ncy = math.floor(nx / CHUNK), math.floor(ny / CHUNK)
          local nck = chunk_key(ncx, ncy)
          if not loaded[nck] then
            if
              agent.is_chunk_explored(force, surface, { x = ncx, y = ncy })
            then
              if chunks_loaded >= CHUNK_CAP then
                truncated = true
                stop = true
                break
              end
              load_chunk(ncx, ncy)
              nt = tiles[nk]
              if nt and not visited[nk] then
                visited[nk] = true
                queue[#queue + 1] = { tile = nt, key = nk }
              end
            else
              -- Plan §2.4: uncharted neighbor → touches_fog, never queried.
              touched_fog = true
            end
          end
        end
      end
      if stop then
        break
      end
    end

    result.total_amount = sum_amount
    result.tile_count = count
    if min_amount ~= nil then
      result.min_amount = min_amount
      result.max_amount = max_amount
    end
    result.bbox = {
      left_top = { x = minx, y = miny },
      right_bottom = { x = maxx, y = maxy },
    }
    -- Review #778 nit: mirror the fluid branch's guard (division-by-zero
    -- safety under future chunk-cap refactors).
    if count > 0 then
      result.centroid =
        { x = round1(sum_x / count), y = round1(sum_y / count) }
    end
    result.touches_fog = touched_fog
    result.truncated = truncated
    result.counted = counted
    result.tiles = tiles
  else
    -- Fluid resource (crude-oil …): spots are discrete entities spaced
    -- several tiles apart (plan §2.4). Collect every target_name spot in the
    -- bounded window of explored chunks, link spots within
    -- FLUID_LINK_RADIUS, BFS the linked component from the seed spot.
    local spots = {} -- list of {px, py, amount}
    local seen_spots = {}
    local touched_fog = false
    local truncated = false

    for dcx = -FLUID_WINDOW_CHUNKS, FLUID_WINDOW_CHUNKS do
      for dcy = -FLUID_WINDOW_CHUNKS, FLUID_WINDOW_CHUNKS do
        local cx, cy = seed_cx + dcx, seed_cy + dcy
        if #spots >= TILE_CAP then
          truncated = true
          break
        end
        if agent.is_chunk_explored(force, surface, { x = cx, y = cy }) then
          local area = {
            { x = cx * CHUNK, y = cy * CHUNK },
            { x = (cx + 1) * CHUNK, y = (cy + 1) * CHUNK },
          }
          local query = { area = area, type = "resource", name = target_name }
          for _, ent in pairs(surface.find_entities_filtered(query) or {}) do
            if ent.valid then
              local ecx, ecy = position_chunk_of(ent.position)
              if ecx == cx and ecy == cy then
                local px, py = ent.position.x, ent.position.y
                local key = tile_key(math.floor(px), math.floor(py))
                if not seen_spots[key] then
                  seen_spots[key] = true
                  spots[#spots + 1] = {
                    px = px,
                    py = py,
                    amount = ent.amount or 0,
                  }
                end
              end
            end
          end
        end
      end
      if truncated then
        break
      end
    end

    -- Link BFS over spots within FLUID_LINK_RADIUS (O(N²) pairwise; the
    -- bounded window keeps N small — crude-oil fields are dozens of spots).
    local link_r2 = FLUID_LINK_RADIUS * FLUID_LINK_RADIUS
    local seed_px, seed_py = seed.position.x, seed.position.y
    local visited_spots = {}
    -- Review #778 finding 2: indices marked on POP only — the spots payload
    -- is built from `counted_spots` so coordinates match tile_count/bbox
    -- even when TILE_CAP breaks with an unpopped frontier on the queue.
    local counted_spots = {}
    local queue = {}
    local q_head = 1
    local seed_i = nil
    local best_d2 = math.huge
    for i, s in ipairs(spots) do
      local dx, dy = s.px - seed_px, s.py - seed_py
      local d2 = dx * dx + dy * dy
      if d2 <= 0.01 then
        seed_i = i
        break
      end
      if d2 < best_d2 then
        best_d2 = d2
        seed_i = i
      end
    end
    if seed_i then
      visited_spots[seed_i] = true
      queue[#queue + 1] = seed_i
    end

    local count = 0
    local sum_amount = 0
    local min_amount, max_amount = nil, nil
    local sum_x, sum_y = 0, 0
    local minx, maxx = math.huge, -math.huge
    local miny, maxy = math.huge, -math.huge

    -- Review #778 nit: scan-window bounds. A visited spot's link box reaching
    -- an EXPLORED chunk OUTSIDE the window means the field may continue past
    -- it unscanned → honest truncated=true (closes the silent window-clip gap
    -- flagged by both reviewers).
    local win_x0 = seed_cx - FLUID_WINDOW_CHUNKS
    local win_x1 = seed_cx + FLUID_WINDOW_CHUNKS
    local win_y0 = seed_cy - FLUID_WINDOW_CHUNKS
    local win_y1 = seed_cy + FLUID_WINDOW_CHUNKS

    while q_head <= #queue do
      if count >= TILE_CAP then
        truncated = true
        break
      end
      local i = queue[q_head]
      q_head = q_head + 1
      local s = spots[i]
      counted_spots[i] = true
      count = count + 1
      sum_amount = sum_amount + s.amount
      if min_amount == nil or s.amount < min_amount then
        min_amount = s.amount
      end
      if max_amount == nil or s.amount > max_amount then
        max_amount = s.amount
      end
      sum_x = sum_x + s.px
      sum_y = sum_y + s.py
      local tx, ty = math.floor(s.px), math.floor(s.py)
      if tx < minx then
        minx = tx
      end
      if tx > maxx then
        maxx = tx
      end
      if ty < miny then
        miny = ty
      end
      if ty > maxy then
        maxy = ty
      end
      for j = 1, #spots do
        if not visited_spots[j] then
          local o = spots[j]
          local dx, dy = o.px - s.px, o.py - s.py
          if dx * dx + dy * dy <= link_r2 then
            visited_spots[j] = true
            queue[#queue + 1] = j
          end
        end
      end
      -- FoW honesty: chunks overlapping the spot's link radius that are
      -- unexplored mean the field may continue into fog — flag, never query.
      -- Explored chunks outside the scan window set truncated (above bounds).
      local fcx0 = math.floor((s.px - FLUID_LINK_RADIUS) / CHUNK)
      local fcx1 = math.floor((s.px + FLUID_LINK_RADIUS) / CHUNK)
      local fcy0 = math.floor((s.py - FLUID_LINK_RADIUS) / CHUNK)
      local fcy1 = math.floor((s.py + FLUID_LINK_RADIUS) / CHUNK)
      for fcx = fcx0, fcx1 do
        for fcy = fcy0, fcy1 do
          local explored =
            agent.is_chunk_explored(force, surface, { x = fcx, y = fcy })
          if not explored then
            touched_fog = true
          elseif
            fcx < win_x0
            or fcx > win_x1
            or fcy < win_y0
            or fcy > win_y1
          then
            truncated = true
          end
        end
      end
    end

    result.total_amount = sum_amount
    result.tile_count = count
    if min_amount ~= nil then
      result.min_amount = min_amount
      result.max_amount = max_amount
    end
    result.bbox = {
      left_top = { x = minx, y = miny },
      right_bottom = { x = maxx, y = maxy },
    }
    if count > 0 then
      result.centroid =
        { x = round1(sum_x / count), y = round1(sum_y / count) }
    end
    result.touches_fog = touched_fog
    result.truncated = truncated
    result.counted_spots = counted_spots
    result.spots = spots
  end

  return result
end

-- Compact patch summary for find_nearest resource hits (#863). Wired in
-- control.lua; nil for an invalid seed or a seed in an unexplored chunk.
function ore_patch_details.summarize_seed(surface, force, seed)
  if not seed or not seed.valid then
    return nil
  end
  local cx, cy = position_chunk_of(seed.position)
  if not agent.is_chunk_explored(force, surface, { x = cx, y = cy }) then
    return nil
  end
  local result = flood_fill_seed(surface, force, seed)
  return {
    total_amount = result.total_amount,
    tile_count = result.tile_count,
    touches_fog = result.touches_fog,
    truncated = result.truncated,
  }
end

function ore_patch_details.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local x, y = args.x, args.y
  if type(x) ~= "number" or type(y) ~= "number" or x ~= x or y ~= y then
    return util.err_result("bad arguments")
  end
  if args.include_coords ~= nil and type(args.include_coords) ~= "boolean" then
    return util.err_result("bad arguments")
  end
  local include_coords = args.include_coords == true

  local surface, surf_err = util.resolve_surface(args.surface)
  if not surface then
    return util.err_result(surf_err or "unknown surface")
  end
  -- Plan §2.1: chart force is always player; fail closed when absent.
  local force = game.forces["player"]
  if not force then
    return util.err_result("unknown force")
  end

  -- Plan §2.2: seed FoW gate — never peek the engine in fog.
  local scx, scy = math.floor(x / CHUNK), math.floor(y / CHUNK)
  if not agent.is_chunk_explored(force, surface, { x = scx, y = scy }) then
    return util.ok_result({
      found = false,
      charted = false,
      center = { x = x, y = y },
    })
  end

  -- Plan §2.3: seed resource lookup (charted position-chunks only).
  local seed = find_seed(surface, force, x, y)
  if not seed then
    return util.ok_result({
      found = false,
      charted = true,
      center = { x = x, y = y },
    })
  end

  local target_name = seed.name
  -- Sparse mining metadata (#802): the seed chunk is charted (gate above),
  -- so prototype reads here are FoW-safe. mining.category reuses the
  -- existing resource_category payload key; resource_category_of stays the
  -- fallback when the prototype carries no mining block.
  local mining =
    prototype_stats.resource_mining_for_entity(seed_prototype_of(seed))
  local category = (mining and mining.category) or resource_category_of(seed)

  local payload = {
    found = true,
    charted = true,
    name = target_name,
  }
  if category then
    payload.resource_category = category
  end
  if mining then
    payload.mining_time = mining.mining_time
    if mining.required_fluid then
      payload.required_fluid = mining.required_fluid
      if mining.fluid_amount then
        payload.fluid_amount = mining.fluid_amount
      end
    end
  end

  local result = flood_fill_seed(surface, force, seed)
  for _, key in ipairs(PAYLOAD_FIELDS) do
    payload[key] = result[key]
  end

  if not result.fluid then
    local counted, tiles = result.counted, result.tiles
    if include_coords then
      -- Review #778 finding 2: from `counted` (pop-marked), never `visited`.
      payload.row_runs,
        payload.coords_truncated = row_runs_of(counted, tiles)
      if payload.coords_truncated == false then
        payload.coords_truncated = nil
      end
    end
  else
    local counted_spots, spots = result.counted_spots, result.spots
    if include_coords then
      -- spots: discrete pumpjack positions (plan §3) — no row runs for fluids.
      -- Review #778: from counted_spots (pop-marked) only, and the cap is
      -- checked BEFORE the append (row_runs_of pattern) so exactly-SPOTS_CAP
      -- spots do NOT set coords_truncated.
      local coord_list = {}
      local coords_truncated = false
      for i, s in ipairs(spots) do
        if counted_spots[i] then
          if #coord_list >= SPOTS_CAP then
            coords_truncated = true
            break
          end
          coord_list[#coord_list + 1] = {
            x = s.px,
            y = s.py,
            amount = s.amount,
          }
        end
      end
      payload.spots = coord_list
      if coords_truncated then
        payload.coords_truncated = true
      end
    end
  end

  util.flog(
    "ore_patch_details x="
      .. tostring(x)
      .. " y="
      .. tostring(y)
      .. " name="
      .. tostring(target_name)
      .. " tiles="
      .. tostring(payload.tile_count)
      .. " fog="
      .. tostring(payload.touches_fog)
      .. " truncated="
      .. tostring(payload.truncated)
  )
  return util.ok_result(payload)
end

return ore_patch_details
