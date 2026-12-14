-- Compact 2D charted-only ASCII tile map with rulers & legend (#734).
-- Enforces #66 3-tier FoW via agent.chunk_visibility.

local util = require("util")
local move = require("move")
local agent = require("agent")
local observe_common = require("observe_common")

local observe_map = {}

local DEFAULT_RADIUS = 10
local MAX_RADIUS = 16
local LEGEND_CAP = 60
local TILE_COUNTS_CAP = 24

local ALLOWED = { x = true, y = true, radius = true, surface = true }

local RESOURCE_CODES = {
  ["iron-ore"] = "Fe",
  ["copper-ore"] = "Cu",
  ["coal"] = "Co",
  ["stone"] = "St",
  ["uranium-ore"] = "Ur",
  ["crude-oil"] = "Oi",
}

local MOVING_UNIT_TYPES = {
  ["unit"] = true,
  ["spider-unit"] = true,
  ["segmented-unit"] = true,
  ["segment"] = true,
}

local IGNORED_TYPES = {
  ["resource"] = true, ["cliff"] = true, ["tree"] = true,
  ["item-entity"] = true, ["character"] = true, ["corpse"] = true,
  ["fish"] = true, ["fire"] = true, ["projectile"] = true,
  ["beam"] = true, ["sticker"] = true, ["particle"] = true,
  ["decorative"] = true, ["smoke-with-trigger"] = true,
  ["speech-bubble"] = true, ["highlight-box"] = true,
}

local DIR_ARROWS = {
  [defines.direction.north] = "^",
  [defines.direction.east] = ">",
  [defines.direction.south] = "v",
  [defines.direction.west] = "<",
}

local ID_CHARS =
  "123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"

local SYMBOL_KEY = "..=walk ~~=water xx=block ##=cliff TT=tree RR=rock "
  .. "**=pile oo=drill-drop Fe/Cu/Co/St/Ur/Oi=ore "
  .. "B/U/I+^>v<=belt/ug/ins Pi/Pg=pipe Sp=split @@=agent ??=fog"

local function is_finite_number(v)
  return type(v) == "number"
    and v == v
    and v ~= math.huge
    and v ~= -math.huge
end

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED[key] then
      return false
    end
  end
  return true
end

local function clamp_radius(raw)
  if raw == nil then
    return DEFAULT_RADIUS
  end
  if not is_finite_number(raw) or raw < 0 then
    return nil
  end
  return math.min(math.max(math.floor(raw), 1), MAX_RADIUS)
end

local function make_vis_lookup(force, surface, char_arg)
  local cache = {}
  return function(tx, ty)
    local chx = math.floor(tx / 32)
    local chy = math.floor(ty / 32)
    local key = chx .. "," .. chy
    local vis = cache[key]
    if vis == nil then
      vis = agent.chunk_visibility(
        force, surface, { x = chx, y = chy }, char_arg
      )
      cache[key] = vis
    end
    return vis
  end
end

local function dir_arrow(ent)
  local ok, d = pcall(function()
    return ent.direction
  end)
  if ok and d ~= nil then
    return DIR_ARROWS[d] or "?"
  end
  return "?"
end

local function entity_tile_bounds(ent, x_min, x_max, y_min, y_max)
  local ok, bb = pcall(function()
    return ent.bounding_box
  end)
  if ok and bb and bb.left_top and bb.right_bottom then
    local lx = math.floor(bb.left_top.x)
    local ly = math.floor(bb.left_top.y)
    local rx = math.ceil(bb.right_bottom.x) - 1
    local ry = math.ceil(bb.right_bottom.y) - 1
    if rx < lx then
      rx = lx
    end
    if ry < ly then
      ry = ly
    end
    lx = math.max(lx, x_min)
    rx = math.min(rx, x_max)
    ly = math.max(ly, y_min)
    ry = math.min(ry, y_max)
    return lx, rx, ly, ry
  end
  local pos = ent.position
  local tx = math.floor(pos.x)
  local ty = math.floor(pos.y)
  if tx < x_min or tx > x_max or ty < y_min or ty > y_max then
    return 1, 0, 1, 0
  end
  return tx, tx, ty, ty
end

local function next_indexed_id(counters, prefix)
  local n = (counters[prefix] or 0) + 1
  counters[prefix] = n
  if n <= #ID_CHARS then
    return prefix .. string.sub(ID_CHARS, n, n)
  end
  return prefix .. "+"
end

--- Classify entity into (code, include_in_legend).
local function classify_entity(ent, counters)
  local etype = ent.type
  if etype == "transport-belt" then
    return "B" .. dir_arrow(ent), false
  elseif etype == "underground-belt" then
    return "U" .. dir_arrow(ent), false
  elseif etype == "inserter" then
    return "I" .. dir_arrow(ent), false
  elseif etype == "pipe" then
    return "Pi", false
  elseif etype == "pipe-to-ground" then
    return "Pg", false
  elseif etype == "splitter" then
    return "Sp", false
  elseif etype == "wall" or etype == "gate" then
    return "Wa", false
  elseif etype == "boiler" then
    return "Bo", true
  elseif etype == "generator" then
    return "Se", true
  elseif etype == "offshore-pump" then
    return "Op", true
  elseif
    etype == "ammo-turret"
    or etype == "electric-turret"
    or etype == "fluid-turret"
    or etype == "turret"
  then
    return "Tu", true
  elseif etype == "entity-ghost" or etype == "tile-ghost" then
    return "Gh", true
  elseif etype == "mining-drill" then
    return next_indexed_id(counters, "M"), true
  elseif etype == "furnace" then
    return next_indexed_id(counters, "F"), true
  elseif
    etype == "assembling-machine"
    or etype == "rocket-silo"
    or etype == "agricultural-tower"
    or etype == "biochamber"
  then
    return next_indexed_id(counters, "A"), true
  elseif
    etype == "container"
    or etype == "logistic-container"
    or etype == "cargo-wagon"
  then
    return next_indexed_id(counters, "C"), true
  elseif etype == "lab" then
    return next_indexed_id(counters, "L"), true
  elseif etype == "electric-pole" then
    return next_indexed_id(counters, "P"), true
  end
  return next_indexed_id(counters, "E"), true
end

local function safe_pos(fn)
  local ok, pos = pcall(fn)
  if ok and pos and type(pos.x) == "number" and type(pos.y) == "number" then
    return { x = pos.x, y = pos.y }
  end
  return nil
end

local function build_legend_row(id, ent, vis)
  local pos = ent.position
  local row = {
    id = id,
    name = ent.name,
    position = { x = pos.x, y = pos.y },
  }
  local ok_un, un = pcall(function()
    return ent.unit_number
  end)
  if ok_un and un ~= nil then
    row.unit_number = un
  end
  if ent.type == "entity-ghost" or ent.type == "tile-ghost" then
    local ok_gn, gn = pcall(function()
      return ent.ghost_name
    end)
    if ok_gn and type(gn) == "string" and gn ~= "" then
      row.ghost_name = gn
    end
  end
  local ok_sd, supports_dir = pcall(function()
    return ent.supports_direction
  end)
  if ok_sd and supports_dir then
    local ok_d, d = pcall(function()
      return ent.direction
    end)
    if ok_d and d ~= nil then
      local dname = util.direction_name(d)
      if dname then
        row.direction = dname
      end
    end
  end

  local etype = ent.type
  local drop_pos = nil
  if etype == "mining-drill" or etype == "inserter" then
    drop_pos = safe_pos(function()
      return ent.drop_position
    end)
    if drop_pos then
      row.drop_position = drop_pos
    end
  end
  if etype == "inserter" then
    local pickup_pos = safe_pos(function()
      return ent.pickup_position
    end)
    if pickup_pos then
      row.pickup_position = pickup_pos
    end
  end

  if vis == "charted" then
    row.visibility = "charted"
  else
    local st = observe_common.status_name(ent)
    if st ~= nil then
      row.status = st
    end
    if etype == "mining-drill" or etype == "inserter" then
      local ok_dt, dt = pcall(function()
        return ent.drop_target
      end)
      if ok_dt and dt and dt.valid then
        local target = { name = dt.name }
        local ok_tun, tun = pcall(function()
          return dt.unit_number
        end)
        if ok_tun and tun ~= nil then
          target.unit_number = tun
        end
        row.drop_target = target
      elseif drop_pos ~= nil then
        row.drop_target = "ground"
      end
    end
  end
  return row
end

local function build_x_headers(x_min, x_max, prefix)
  local headers = {}
  if x_min >= -9 and x_max <= 99 then
    local parts = {}
    for tx = x_min, x_max do
      parts[#parts + 1] = string.format("%2d", tx)
    end
    headers[1] = prefix .. table.concat(parts, " ")
    return headers
  end

  local max_abs = math.max(math.abs(x_min), math.abs(x_max))
  local digits = #tostring(max_abs)
  if x_min < 0 then
    local signs = {}
    for tx = x_min, x_max do
      signs[#signs + 1] = (tx < 0) and " -" or "  "
    end
    headers[#headers + 1] = prefix .. table.concat(signs, " ")
  end
  for place = digits, 1, -1 do
    local parts = {}
    for tx = x_min, x_max do
      local s = tostring(math.abs(tx))
      local idx = #s - place + 1
      if idx >= 1 then
        parts[#parts + 1] = " " .. string.sub(s, idx, idx)
      else
        parts[#parts + 1] = "  "
      end
    end
    headers[#headers + 1] = prefix .. table.concat(parts, " ")
  end
  return headers
end

local function sort_entities_tlbr(list)
  table.sort(list, function(a, b)
    local pa, pb = a.position, b.position
    if pa.y ~= pb.y then
      return pa.y < pb.y
    end
    if pa.x ~= pb.x then
      return pa.x < pb.x
    end
    local ua = a.unit_number or 0
    local ub = b.unit_number or 0
    if ua ~= ub then
      return ua < ub
    end
    return a.name < b.name
  end)
end

local function sort_legend(list)
  table.sort(list, function(a, b)
    if a.id ~= b.id then
      return a.id < b.id
    end
    if a.position.y ~= b.position.y then
      return a.position.y < b.position.y
    end
    if a.position.x ~= b.position.x then
      return a.position.x < b.position.x
    end
    return (a.unit_number or 0) < (b.unit_number or 0)
  end)
end

local function cap_tile_counts(name_counts)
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
  local out = {}
  for i = 1, math.min(#rows, TILE_COUNTS_CAP) do
    out[rows[i].name] = rows[i].count
  end
  return out
end

function observe_map.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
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

  local chart_force = game.forces["player"]
  if not chart_force then
    return util.err_result("unknown force")
  end

  local character = agent.find_agent_character(surface, chart_force)
  local char_arg = (character and character.valid) and character or false

  local x, y = args.x, args.y
  if x == nil and y == nil then
    if not char_arg then
      return util.err_result("no character")
    end
    x = character.position.x
    y = character.position.y
  elseif x == nil or y == nil then
    return util.err_result("bad arguments")
  elseif not is_finite_number(x) or not is_finite_number(y) then
    return util.err_result("bad arguments")
  end

  local cx, cy = math.floor(x), math.floor(y)
  local x_min, x_max = cx - radius, cx + radius
  local y_min, y_max = cy - radius, cy + radius
  local vis_at = make_vis_lookup(chart_force, surface, char_arg)

  -- Layer 1: initialize grid with ?? (uncharted) or .. (charted/visible).
  local cells = {}
  local charted_tiles = 0
  local uncharted_tiles = 0
  for ty = y_min, y_max do
    local row = {}
    for tx = x_min, x_max do
      if vis_at(tx, ty) == "uncharted" then
        row[tx] = "??"
        uncharted_tiles = uncharted_tiles + 1
      else
        row[tx] = ".."
        charted_tiles = charted_tiles + 1
      end
    end
    cells[ty] = row
  end

  local area = {
    { x = x_min, y = y_min },
    { x = x_max + 1, y = y_max + 1 },
  }

  -- Layer 2: base terrain (walkable / water / blocked) + charted tile_counts.
  local name_counts = {}
  local tiles = surface.find_tiles_filtered({ area = area }) or {}
  for _, tile in pairs(tiles) do
    if tile and tile.valid then
      local pos = tile.position
      local tx, ty = pos.x, pos.y
      if
        tx >= x_min
        and tx <= x_max
        and ty >= y_min
        and ty <= y_max
        and vis_at(tx, ty) ~= "uncharted"
      then
        local tname = tile.name
        if type(tname) == "string" then
          name_counts[tname] = (name_counts[tname] or 0) + 1
        end
        if type(tname) == "string" and string.find(tname, "water", 1, true) then
          cells[ty][tx] = "~~"
        elseif move.tile_blocks_player(tile) then
          cells[ty][tx] = "xx"
        else
          cells[ty][tx] = ".."
        end
      end
    end
  end

  -- Collect entities once and bucket by layer.
  local all_ents = surface.find_entities_filtered({ area = area }) or {}
  local resources = {}
  local obstacles = {}
  local piles = {}
  local buildings = {}

  for _, ent in pairs(all_ents) do
    if ent and ent.valid then
      local pos = ent.position
      local evis = vis_at(math.floor(pos.x), math.floor(pos.y))
      if evis ~= "uncharted" then
        local etype = ent.type
        if etype == "resource" then
          resources[#resources + 1] = ent
        elseif etype == "cliff" or etype == "tree" then
          obstacles[#obstacles + 1] = ent
        elseif
          etype == "simple-entity"
          and string.find(ent.name, "rock", 1, true)
        then
          obstacles[#obstacles + 1] = ent
        elseif etype == "item-entity" then
          if evis == "visible" then
            piles[#piles + 1] = ent
          end
        elseif not IGNORED_TYPES[etype] then
          local hide_fog = evis == "charted"
            and MOVING_UNIT_TYPES[etype]
            and (not ent.force or ent.force.name ~= "player")
          if not hide_fog then
            buildings[#buildings + 1] = ent
          end
        end
      end
    end
  end

  local function paint_ent(ent, code)
    local lx, rx, ly, ry = entity_tile_bounds(ent, x_min, x_max, y_min, y_max)
    for ty = ly, ry do
      for tx = lx, rx do
        if vis_at(tx, ty) ~= "uncharted" then
          cells[ty][tx] = code
        end
      end
    end
  end

  -- Layer 3: resources.
  for _, ent in ipairs(resources) do
    paint_ent(ent, RESOURCE_CODES[ent.name] or "Or")
  end

  -- Layer 4: natural obstacles.
  for _, ent in ipairs(obstacles) do
    local code = "RR"
    if ent.type == "cliff" then
      code = "##"
    elseif ent.type == "tree" then
      code = "TT"
    end
    paint_ent(ent, code)
  end

  -- Layer 5: ground item piles (visible chunks only).
  for _, ent in ipairs(piles) do
    local tx = math.floor(ent.position.x)
    local ty = math.floor(ent.position.y)
    if
      tx >= x_min
      and tx <= x_max
      and ty >= y_min
      and ty <= y_max
      and vis_at(tx, ty) == "visible"
    then
      cells[ty][tx] = "**"
    end
  end

  -- Layer 6: uncovered drill drop markers (live visible drills only).
  sort_entities_tlbr(buildings)
  for _, ent in ipairs(buildings) do
    if ent.type == "mining-drill" then
      local pos = ent.position
      if vis_at(math.floor(pos.x), math.floor(pos.y)) == "visible" then
        local dp = safe_pos(function()
          return ent.drop_position
        end)
        if dp then
          local dtx, dty = math.floor(dp.x), math.floor(dp.y)
          if
            dtx >= x_min
            and dtx <= x_max
            and dty >= y_min
            and dty <= y_max
            and vis_at(dtx, dty) == "visible"
          then
            cells[dty][dtx] = "oo"
          end
        end
      end
    end
  end

  -- Layer 7: buildings, logistics, and ghosts (overwrites oo when covered).
  local counters = {}
  local full_legend = {}
  for _, ent in ipairs(buildings) do
    local code, in_legend = classify_entity(ent, counters)
    paint_ent(ent, code)
    if in_legend then
      local pos = ent.position
      local evis = vis_at(math.floor(pos.x), math.floor(pos.y))
      full_legend[#full_legend + 1] = build_legend_row(code, ent, evis)
    end
  end

  -- Layer 8: agent character @@ on top.
  local agent_tile = nil
  if char_arg then
    local atx = math.floor(character.position.x)
    local aty = math.floor(character.position.y)
    agent_tile = { x = atx, y = aty }
    if
      atx >= x_min
      and atx <= x_max
      and aty >= y_min
      and aty <= y_max
      and vis_at(atx, aty) ~= "uncharted"
    then
      cells[aty][atx] = "@@"
    end
  end

  -- Assemble grid with aligned x/y rulers.
  local y_width = math.max(#tostring(y_min), #tostring(y_max), 2)
  local y_fmt = "%" .. tostring(y_width) .. "d| "
  local x_prefix = string.rep(" ", y_width + 2)
  local grid = build_x_headers(x_min, x_max, x_prefix)
  for ty = y_min, y_max do
    local row_cells = {}
    local crow = cells[ty]
    for tx = x_min, x_max do
      row_cells[#row_cells + 1] = crow[tx]
    end
    grid[#grid + 1] = string.format(y_fmt, ty) .. table.concat(row_cells, " ")
  end

  sort_legend(full_legend)
  local legend_truncated = #full_legend > LEGEND_CAP
  local legend = {}
  for i = 1, math.min(#full_legend, LEGEND_CAP) do
    legend[i] = full_legend[i]
  end

  local payload = {
    center = { x = cx, y = cy },
    radius = radius,
    bounds = {
      x_min = x_min,
      x_max = x_max,
      y_min = y_min,
      y_max = y_max,
    },
    charted_tiles = charted_tiles,
    uncharted_tiles = uncharted_tiles,
    tile_counts = cap_tile_counts(name_counts),
    grid = grid,
    legend = legend,
    legend_truncated = legend_truncated,
    symbol_key = SYMBOL_KEY,
  }
  if agent_tile then
    payload.agent_tile = agent_tile
  end

  util.flog(
    "observe_map x="
      .. tostring(cx)
      .. " y="
      .. tostring(cy)
      .. " r="
      .. tostring(radius)
      .. " charted="
      .. tostring(charted_tiles)
      .. " uncharted="
      .. tostring(uncharted_tiles)
      .. " legend="
      .. tostring(#legend)
  )
  return util.ok_result(payload)
end

return observe_map
