-- Connected belt-family section tracer (#786 Slice 2): one-call bounded BFS
-- over the belt graph from a seed — belt_neighbours inputs/outputs plus the
-- underground_belt_neighbour pair end (the 2.1 successor to the removed
-- LuaEntity `neighbours` field) — returning static topology (belt_count,
-- bbox, heads/tails/open_ends, splitters/undergrounds), tile-matched
-- feeders/consumers (drop/pickup position vs visited belt tiles — #732
-- lazy-wiring-safe), and a visible-only aggregated contents.total.
-- Strictly read-only / find-only (never spawns a character; never mutates
-- connection links — #732 corruption guard). 3-tier #66 FoW via
-- agent.chunk_visibility: uncharted nodes set touches_fog and are never
-- traversed; charted nodes yield static topology only (partial_visibility,
-- no live contents); visible nodes carry contents.

local util = require("util")
local agent = require("agent")
local observe_entity_detail = require("observe_entity_detail")

local trace_network_belt = {}

-- Plan #786 §2 caps (unbounded-trace payload honesty).
local NODE_CAP = 500
local ENDPOINT_CAP = 60 -- feeders / consumers
local ENDS_CAP = 20 -- heads / tails
local SPLITS_CAP = 40 -- splitters / undergrounds (each)
local CHUNK = 32
local FEEDER_SCAN_MARGIN = 3 -- bbox expansion for the feeder/consumer scan

-- Belt-family dispatch set = TransportBeltConnectablePrototype children
-- (official 2.1 API; linked-belt / lane-splitter / loader-1x1 are real but
-- hidden in-game). Verified against lua-api.factorio.com runtime-api.json.
local BELT_FAMILY = {
  ["transport-belt"] = true,
  ["underground-belt"] = true,
  ["splitter"] = true,
  ["loader"] = true,
  ["loader-1x1"] = true,
  ["linked-belt"] = true,
  ["lane-splitter"] = true,
}

-- LuaObject reads raise on absent / subclass-scoped fields — always pcall
-- (#728 convention; Slice-1 trace_network pattern).
local function pcall_read(fn)
  local ok, value = pcall(fn)
  if ok then
    return value
  end
  return nil
end

-- LuaEntity validity (entity_link_ref pattern): LuaEntity is userdata, so
-- never type-check it as a table — pcall the .valid read instead.
local function entity_valid(ent)
  if not ent then
    return false
  end
  return pcall_read(function()
    return ent.valid
  end) == true
end

local function chunk_of(pos)
  return {
    x = math.floor(pos.x / CHUNK),
    y = math.floor(pos.y / CHUNK),
  }
end

-- Tile key for belt_tiles / consumed_tiles membership (#786 feeder and
-- consumer tile matching).
local function tile_key(pos)
  return math.floor(pos.x) .. "," .. math.floor(pos.y)
end

-- World bounding_box corners for bbox accumulation (fallback: position —
-- Slice-1 bbox_points pattern).
local function bbox_corners(ent)
  local bb = pcall_read(function()
    return ent.bounding_box
  end)
  if
    type(bb) == "table"
    and type(bb.left_top) == "table"
    and type(bb.right_bottom) == "table"
    and type(bb.left_top.x) == "number"
    and type(bb.right_bottom.x) == "number"
  then
    return bb.left_top, bb.right_bottom
  end
  return ent.position, ent.position
end

-- Chunk visibility with a per-call memo (belt sections are dense; the same
-- chunk is hit by many neighbours). Plan #786 signature carries vis_cache.
local function vis_of(chart_force, surface, pos, char, vis_cache)
  local ch = chunk_of(pos)
  local key = ch.x .. "," .. ch.y
  local vis = vis_cache[key]
  if vis == nil then
    vis = agent.chunk_visibility(chart_force, surface, ch, char)
    vis_cache[key] = vis
  end
  return vis
end

-- Static topology row: {unit_number?, name, position, direction?}
-- (plan §2.1/§3 — heads/tails/open_ends/splitters/undergrounds share it).
local function topo_row(ent)
  local row = {
    name = ent.name,
    position = { x = ent.position.x, y = ent.position.y },
  }
  local unit = ent.unit_number
  if type(unit) == "number" then
    row.unit_number = unit
  end
  local dname = util.direction_name(ent.direction)
  if dname then
    row.direction = dname
  end
  return row
end

-- Feeder row: {via, unit_number?, name, position[, source]}. `source`
-- (pickup_target link, #732 shape) only on visible nodes (plan §2.2).
local function feeder_row(ent, via, vis)
  local row = {
    via = via,
    name = ent.name,
    position = { x = ent.position.x, y = ent.position.y },
  }
  local unit = ent.unit_number
  if type(unit) == "number" then
    row.unit_number = unit
  end
  if vis == "visible" and via == "inserter" then
    local pt = pcall_read(function()
      return ent.pickup_target
    end)
    local ref = observe_entity_detail.entity_link_ref(pt)
    if ref then
      row.source = ref
    end
  end
  return row
end

-- Consumer row: {via, unit_number?, name, position[, target]}. `target`
-- (drop_target link, #732 shape) only on visible nodes (plan §2.2).
local function consumer_row(ent, vis)
  local row = {
    via = "inserter",
    name = ent.name,
    position = { x = ent.position.x, y = ent.position.y },
  }
  local unit = ent.unit_number
  if type(unit) == "number" then
    row.unit_number = unit
  end
  if vis == "visible" then
    local dt = pcall_read(function()
      return ent.drop_target
    end)
    local ref = observe_entity_detail.entity_link_ref(dt)
    if ref then
      row.target = ref
    end
  end
  return row
end

--- Record every tile an entity covers into belt_tiles and return its tile
--- keys (open_ends consumer check). bounding_box floor range covers 2-tile
--- splitters (plan §2.1: "cover both tiles of bounding_box").
local function record_tiles(ent, belt_tiles)
  local lt, rb = bbox_corners(ent)
  local x0 = math.floor(lt.x)
  local y0 = math.floor(lt.y)
  local x1 = math.ceil(rb.x) - 1
  local y1 = math.ceil(rb.y) - 1
  if x1 < x0 then
    x1 = x0
  end
  if y1 < y0 then
    y1 = y0
  end
  local keys = {}
  for tx = x0, x1 do
    for ty = y0, y1 do
      local key = tx .. "," .. ty
      belt_tiles[key] = true
      keys[#keys + 1] = key
    end
  end
  return keys
end

--- Aggregate one belt's transport-line contents into totals (visible nodes
--- only; plan §2.1). DOT calls with pcall per read — 2.1 LuaObject methods
--- are self-baked closures; a colon call shifts the entity into arg 1 and
--- fails silently (Slice-1 #891 fix-round lesson).
local function accumulate_contents(ent, totals_by_name, totals_order)
  local max_idx = pcall_read(function()
    return ent.get_max_transport_line_index()
  end)
  if type(max_idx) ~= "number" or max_idx < 1 then
    return
  end
  for i = 1, max_idx do
    local line = pcall_read(function()
      return ent.get_transport_line(i)
    end)
    if line then
      local contents = pcall_read(function()
        return line.get_contents()
      end)
      local items = observe_entity_detail.contents_to_items(contents)
      for _, item in ipairs(items or {}) do
        if totals_by_name[item.name] == nil then
          totals_by_name[item.name] = 0
          totals_order[#totals_order + 1] = item.name
        end
        totals_by_name[item.name] =
          totals_by_name[item.name] + item.count
      end
    end
  end
end

--- Dispatch predicate: true when ent is belt-family (TransportBeltConnectable
--- children). trace_network.run routes these BEFORE the fluidbox gate.
function trace_network_belt.is_belt_family(ent)
  local etype = pcall_read(function()
    return ent.type
  end)
  return type(etype) == "string" and BELT_FAMILY[etype] == true
end

--- Bounded belt-section trace from a validated seed (plan #786 §2). FIFO
--- queue with head pointer (ore_patch_details review pattern — no LIFO
--- table.remove); at most NODE_CAP distinct entities processed.
function trace_network_belt.trace(seed, surface, chart_force, char, vis_cache)
  local visited = {}
  local visited_count = 0
  local queue = { seed }
  local head = 1
  local truncated = false
  local touches_fog = false
  local partial_visibility = false
  local belt_count = 0
  local belt_tiles = {}
  local ent_tiles = {} -- state key -> covered tile keys
  local ent_order = {} -- visited state keys, traversal order
  local ent_by_key = {}
  local splits = {}
  local unders = {}
  local totals_by_name = {}
  local totals_order = {}
  local bbox_min_x, bbox_min_y
  local bbox_max_x, bbox_max_y

  -- State key: unit_number identity when present, position fallback
  -- (Slice-1 state_key pattern; belts carry no fluidbox index).
  local function state_key(ent)
    local unit = ent.unit_number
    if type(unit) == "number" then
      return "u" .. unit
    end
    return math.floor(ent.position.x) .. "," .. math.floor(ent.position.y)
  end

  local function enqueue_entity(other)
    if not entity_valid(other) then
      return
    end
    local opos = pcall_read(function()
      return other.position
    end)
    if not opos then
      return
    end
    local vis = vis_of(chart_force, surface, opos, char, vis_cache)
    if vis == "uncharted" then
      touches_fog = true
    else
      queue[#queue + 1] = other
    end
  end

  local function enqueue_neighbors(ent)
    local nb = pcall_read(function()
      return ent.belt_neighbours
    end)
    if type(nb) == "table" then
      for _, list in pairs({ nb.inputs, nb.outputs }) do
        if type(list) == "table" then
          for _, other in pairs(list) do
            enqueue_entity(other)
          end
        end
      end
    end
    -- Underground pair end: belt_neighbours explicitly excludes it (official
    -- 2.1 docs). Read only on underground-belt (subclass-scoped key raises
    -- on other belt types), then require a valid neighbour — audit guard
    -- order: type gate → pcall → valid.
    local etype = pcall_read(function()
      return ent.type
    end)
    if etype == "underground-belt" then
      local pair = pcall_read(function()
        return ent.underground_belt_neighbour
      end)
      enqueue_entity(pair)
    end
  end

  while head <= #queue do
    if visited_count >= NODE_CAP then
      -- Cap reached: remaining queued entities are not processed.
      truncated = true
      break
    end
    local ent = queue[head]
    head = head + 1
    if entity_valid(ent) then
      local key = state_key(ent)
      if not visited[key] then
        visited[key] = true
        visited_count = visited_count + 1
        local vis =
          vis_of(chart_force, surface, ent.position, char, vis_cache)
        if vis == "uncharted" then
          touches_fog = true
        else
          if vis == "charted" then
            partial_visibility = true
          end
          belt_count = belt_count + 1
          local lt, rb = bbox_corners(ent)
          if not bbox_min_x or lt.x < bbox_min_x then
            bbox_min_x = lt.x
          end
          if not bbox_min_y or lt.y < bbox_min_y then
            bbox_min_y = lt.y
          end
          if not bbox_max_x or rb.x > bbox_max_x then
            bbox_max_x = rb.x
          end
          if not bbox_max_y or rb.y > bbox_max_y then
            bbox_max_y = rb.y
          end
          local tiles = record_tiles(ent, belt_tiles)
          ent_tiles[key] = tiles
          ent_by_key[key] = ent
          ent_order[#ent_order + 1] = key
          local etype = pcall_read(function()
            return ent.type
          end)
          if etype == "splitter" or etype == "lane-splitter" then
            if #splits < SPLITS_CAP then
              splits[#splits + 1] = topo_row(ent)
            end
          elseif etype == "underground-belt" then
            if #unders < SPLITS_CAP then
              unders[#unders + 1] = topo_row(ent)
            end
          end
          if vis == "visible" then
            accumulate_contents(ent, totals_by_name, totals_order)
          end
          enqueue_neighbors(ent)
        end
      end
    end
  end

  -- heads/tails: visited belts with 0 visited upstream inputs / downstream
  -- outputs (plan §2.1). The underground pair end is a bidirectional graph
  -- edge (the traversal includes it), so a visited pair counts on BOTH
  -- sides — paired undergrounds are bridges, never heads/tails.
  local function count_visited(list)
    local n = 0
    if type(list) == "table" then
      for _, other in pairs(list) do
        if entity_valid(other) and visited[state_key(other)] then
          n = n + 1
        end
      end
    end
    return n
  end

  local heads = {}
  local tails = {}
  local tail_keys = {}
  for _, key in ipairs(ent_order) do
    local ent = ent_by_key[key]
    local nb = pcall_read(function()
      return ent.belt_neighbours
    end)
    local n_in = 0
    local n_out = 0
    if type(nb) == "table" then
      n_in = count_visited(nb.inputs)
      n_out = count_visited(nb.outputs)
    end
    local etype = pcall_read(function()
      return ent.type
    end)
    if etype == "underground-belt" then
      local pair = pcall_read(function()
        return ent.underground_belt_neighbour
      end)
      if entity_valid(pair) and visited[state_key(pair)] then
        n_in = n_in + 1
        n_out = n_out + 1
      end
    end
    if n_in == 0 and #heads < ENDS_CAP then
      heads[#heads + 1] = topo_row(ent)
    end
    if n_out == 0 and #tails < ENDS_CAP then
      tails[#tails + 1] = topo_row(ent)
      tail_keys[#tail_keys + 1] = key
    end
  end

  -- Adjacent feeder/consumer scan (plan §2.2): one bounded area query over
  -- the bbox expanded by 3 tiles (covers long-handed inserters), strictly
  -- FoW-gated. drop/pickup POSITION tile matching against belt_tiles avoids
  -- the #732 lazy-wiring false-miss (drop_target/pickup_target may be
  -- unwired on freshly placed entities — machine refs attach on visible
  -- rows only).
  local feeders = {}
  local consumers = {}
  local feeders_truncated = false
  local consumers_truncated = false
  local consumed_tiles = {}
  if bbox_min_x then
    local area = {
      {
        x = bbox_min_x - FEEDER_SCAN_MARGIN,
        y = bbox_min_y - FEEDER_SCAN_MARGIN,
      },
      {
        x = bbox_max_x + FEEDER_SCAN_MARGIN,
        y = bbox_max_y + FEEDER_SCAN_MARGIN,
      },
    }
    local found = surface.find_entities_filtered({
      area = area,
      type = { "inserter", "mining-drill" },
    }) or {}
    for _, ent in pairs(found) do
      local etype = pcall_read(function()
        return ent.type
      end)
      if
        entity_valid(ent) and (etype == "inserter" or etype == "mining-drill")
      then
        local vis =
          vis_of(chart_force, surface, ent.position, char, vis_cache)
        if vis ~= "uncharted" then
          if etype == "mining-drill" then
            local drop = pcall_read(function()
              return ent.drop_position
            end)
            if drop and belt_tiles[tile_key(drop)] then
              if #feeders < ENDPOINT_CAP then
                feeders[#feeders + 1] = feeder_row(ent, "mining-drill", vis)
              else
                feeders_truncated = true
              end
            end
          else
            local drop = pcall_read(function()
              return ent.drop_position
            end)
            local pickup = pcall_read(function()
              return ent.pickup_position
            end)
            if drop and belt_tiles[tile_key(drop)] then
              if #feeders < ENDPOINT_CAP then
                feeders[#feeders + 1] = feeder_row(ent, "inserter", vis)
              else
                feeders_truncated = true
              end
            end
            if pickup and belt_tiles[tile_key(pickup)] then
              if #consumers < ENDPOINT_CAP then
                consumers[#consumers + 1] = consumer_row(ent, vis)
              else
                consumers_truncated = true
              end
              consumed_tiles[tile_key(pickup)] = true
            end
          end
        end
      end
    end
  end

  -- open_ends: tails whose covered tiles have no consumer inserter attached
  -- (dead-ended belt runs; plan §2.3).
  local open_ends = {}
  for idx, key in ipairs(tail_keys) do
    local open = true
    for _, tile in ipairs(ent_tiles[key] or {}) do
      if consumed_tiles[tile] then
        open = false
        break
      end
    end
    if open and #open_ends < ENDS_CAP then
      open_ends[#open_ends + 1] = tails[idx]
    end
  end

  local totals = {}
  for _, name in ipairs(totals_order) do
    totals[#totals + 1] = { name = name, count = totals_by_name[name] }
  end

  local result = {
    kind = "belt",
    surface = surface.name,
    seed = {
      name = seed.name,
      position = { x = seed.position.x, y = seed.position.y },
    },
    belt_count = belt_count,
    heads = heads,
    tails = tails,
    open_ends = open_ends,
    splitters = splits,
    undergrounds = unders,
    feeders = feeders,
    consumers = consumers,
    contents = { total = totals },
    touches_fog = touches_fog,
    partial_visibility = partial_visibility,
    truncated = truncated,
  }
  local seed_unit = seed.unit_number
  if type(seed_unit) == "number" then
    result.seed.unit_number = seed_unit
  end
  if bbox_min_x then
    result.bbox = {
      left_top = { x = bbox_min_x, y = bbox_min_y },
      right_bottom = { x = bbox_max_x, y = bbox_max_y },
    }
  end
  if feeders_truncated then
    result.feeders_truncated = true
  end
  if consumers_truncated then
    result.consumers_truncated = true
  end
  return util.ok_result(result)
end

return trace_network_belt