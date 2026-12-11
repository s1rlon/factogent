-- Charted-only tile / walkability summary for a bounded area (#358 / #366 / #468 / #630).
-- Same player-collision spirit as move.validate_goal; no god-view beyond fog.
-- Cliffs are entities (type=cliff); flags.cliff + capped cliffs sample are FoW-gated.

local util = require("util")
local move = require("move")
local agent = require("agent")

local inspect_terrain = {}

local DEFAULT_RADIUS = 8
local MAX_RADIUS = 16
local SAMPLE_CAP = 20
local COUNTS_CAP = 24
local CLIFF_SAMPLE_CAP = 20

local function clamp_radius(raw)
  if raw == nil then
    return DEFAULT_RADIUS
  end
  if type(raw) ~= "number" then
    return nil
  end
  if raw ~= raw or raw < 0 then
    return nil
  end
  return math.min(math.floor(raw), MAX_RADIUS)
end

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

function inspect_terrain.run(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end

  local radius = clamp_radius(args.radius)
  if radius == nil then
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

  local area = {
    { x = x - radius, y = y - radius },
    { x = x + radius, y = y + radius },
  }
  local tiles = surface.find_tiles_filtered({ area = area }) or {}

  local charted_tiles = 0
  local walkable = 0
  local blocked = 0
  local water_any = false
  local cliff_tile_any = false
  local name_counts = {}
  local sample = {}

  for _, tile in pairs(tiles) do
    if tile and tile.valid then
      local pos = tile.position
      local tx = pos.x
      local ty = pos.y
      local chunk = { x = math.floor(tx / 32), y = math.floor(ty / 32) }
      if agent.is_chunk_explored(force, surface, chunk) then
        charted_tiles = charted_tiles + 1
        local name = tile.name
        name_counts[name] = (name_counts[name] or 0) + 1
        local is_blocked = move.tile_blocks_player(tile)
        if is_blocked then
          blocked = blocked + 1
        else
          walkable = walkable + 1
        end
        local is_water, is_cliff = tile_name_flags(name)
        if is_water then
          water_any = true
        end
        if is_cliff then
          cliff_tile_any = true
        end
        if #sample < SAMPLE_CAP then
          sample[#sample + 1] = {
            x = tx,
            y = ty,
            name = name,
            walkable = not is_blocked,
          }
        end
      end
    end
  end

  -- Cap distinct tile-name counts (drop lowest counts when over COUNTS_CAP).
  local rows = {}
  for name, count in pairs(name_counts) do
    rows[#rows + 1] = { name = name, count = count }
  end
  table.sort(rows, function(a, b)
    if a.count ~= b.count then
      return a.count > b.count
    end
    return a.name < b.name
  end)
  local counts = {}
  for i = 1, math.min(#rows, COUNTS_CAP) do
    counts[rows[i].name] = rows[i].count
  end

  -- Cliff entities (SoT for flags.cliff / cliffs sample) — FoW-gated like tiles (#630).
  local cliff_ents = surface.find_entities_filtered({
    area = area,
    type = "cliff",
  }) or {}
  local cliff_rows = {}
  for _, ent in pairs(cliff_ents) do
    if ent and ent.valid then
      local pos = ent.position
      local cx = pos.x
      local cy = pos.y
      local chunk = { x = math.floor(cx / 32), y = math.floor(cy / 32) }
      if agent.is_chunk_explored(force, surface, chunk) then
        local d2 = (cx - x) * (cx - x) + (cy - y) * (cy - y)
        cliff_rows[#cliff_rows + 1] = {
          x = cx,
          y = cy,
          name = ent.name,
          _d2 = d2,
        }
      end
    end
  end
  table.sort(cliff_rows, function(a, b)
    if a._d2 ~= b._d2 then
      return a._d2 < b._d2
    end
    if a.name ~= b.name then
      return a.name < b.name
    end
    if a.x ~= b.x then
      return a.x < b.x
    end
    return a.y < b.y
  end)
  local cliff_count = #cliff_rows
  local cliffs = nil
  if cliff_count > 0 then
    cliffs = {}
    for i = 1, math.min(cliff_count, CLIFF_SAMPLE_CAP) do
      local row = cliff_rows[i]
      cliffs[#cliffs + 1] = { x = row.x, y = row.y, name = row.name }
    end
  end
  -- Entity scan is SoT; keep tile-name heuristic as a cheap extra OR.
  local cliff_any = cliff_count > 0 or cliff_tile_any

  local payload = {
    center = { x = x, y = y },
    radius = radius,
    charted_tiles = charted_tiles,
    counts = counts,
    walkable = walkable,
    blocked = blocked,
    flags = {
      water = water_any,
      cliff = cliff_any,
    },
    sample = sample,
  }
  if cliff_count > 0 then
    payload.cliff_count = cliff_count
    payload.cliffs = cliffs
  end

  util.flog(
    "inspect_terrain x="
      .. tostring(x)
      .. " y="
      .. tostring(y)
      .. " r="
      .. tostring(radius)
      .. " charted="
      .. tostring(charted_tiles)
      .. " cliffs="
      .. tostring(cliff_count)
  )
  return util.ok_result(payload)
end

return inspect_terrain
