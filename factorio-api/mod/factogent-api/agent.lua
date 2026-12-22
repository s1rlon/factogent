-- Mod-owned orphan agent character: find/ensure + optional Clanker chart-tag blip.
-- Actor SoT is surface.create_entity{name="character"} + storage unit_number.
-- Never bind to game.get_player("Clanker") / connected LuaPlayer.character (#341).

local util = require("util")

local agent = {}

-- Product name for chat / optional map chart-tag text (not a LuaPlayer bind).
agent.CLANKER_NAME = "Clanker"

-- Preferred spawn search: widen once if the first radius is fully blocked.
local SPAWN_RADIUS = 64
local SPAWN_RADIUS_WIDE = 256
local SPAWN_PRECISION = 1
-- Cheap chart-tag position sync while moving / standing (ticks).
local CHART_TAG_SYNC_TICKS = 30
-- Orphan vision → force.chart cadence (same spirit as chart-tag throttle) (#366).
local VISION_CHART_TICKS = 30
-- Pin (vanilla character continuous reveal — wiki Player / Radar): 5×5 chunks
-- (160×160 tiles) centered on the chunk the character occupies. Not camera zoom,
-- not radar local 7×7, not radar sector scan. Chunk-aligned; not a tile ±N box.
-- Separate from freeplay one-shot starting chart (#591) below.
local VISION_CHART_CHUNK_RADIUS = 2 -- ±2 around current chunk → 5×5
local CHUNK_SIZE = 32
-- Freeplay chart_starting_area default (storage.chart_distance or 200). One-shot
-- per save for headless orphan worlds that never fire on_player_created (#591).
-- Not continuous vision — do not raise VISION_CHART_CHUNK_RADIUS to match this.
local STARTING_CHART_DISTANCE = 200

-- Project baseline create-time starters (#338) — not vanilla freeplay created_items.
-- Always this constant; never prefer the freeplay remote (would reintroduce iron plates / mag×10).
local CREATED_ITEMS = {
  ["wood"] = 1,
  ["pistol"] = 1,
  ["firearm-magazine"] = 2,
  ["burner-mining-drill"] = 1,
  ["stone-furnace"] = 1,
}

-- Create-time grant only: guns → weapon slot, ammo → ammo, else main (insert_safe spirit).
local function grant_starter_inventory(character)
  local items = CREATED_ITEMS
  local guns = character.get_inventory(defines.inventory.character_guns)
  local ammo = character.get_inventory(defines.inventory.character_ammo)
  local main = character.get_main_inventory()

  for name, count in pairs(items) do
    if type(name) == "string" and type(count) == "number" and count > 0 then
      local proto = prototypes.item[name]
      if proto then
        if proto.type == "gun" and guns then
          guns.insert({ name = name, count = count })
        elseif proto.type == "ammo" and ammo then
          ammo.insert({ name = name, count = count })
        elseif main then
          main.insert({ name = name, count = count })
        else
          character.insert({ name = name, count = count })
        end
      end
    end
  end
end

local function sync_character_storage(character)
  if not character or not character.valid then
    return
  end
  storage.agent_character_unit_number = character.unit_number
  storage.agent_character_surface = character.surface and character.surface.name or nil
  storage.agent_character_position = { x = character.position.x, y = character.position.y }
end

-- True when this character belongs to a connected LuaPlayer (observer / curiosity client).
local function is_player_owned(character)
  if not character or not character.valid then
    return false
  end
  local owner = character.player
  return owner ~= nil and owner.valid
end

local function find_chart_tag(force, surface)
  local tag_number = storage.agent_chart_tag_number
  if not tag_number or not force or not surface then
    return nil
  end
  local tags = force.find_chart_tags(surface)
  if not tags then
    return nil
  end
  for _, tag in pairs(tags) do
    if tag.valid and tag.tag_number == tag_number then
      return tag
    end
  end
  return nil
end

function agent.destroy_chart_tag(force, surface)
  if not force then
    storage.agent_chart_tag_number = nil
    return
  end
  local surf = surface
  if not surf then
    local name = storage.agent_character_surface
    surf = (name and game.surfaces[name]) or game.surfaces["nauvis"] or game.surfaces[1]
  end
  if surf then
    local tag = find_chart_tag(force, surf)
    if tag and tag.valid then
      tag.destroy()
    end
  end
  storage.agent_chart_tag_number = nil
end

-- Optional map/minimap blip: force chart tag text "Clanker". Soft-fails if uncharted.
-- Writes must not depend on tag success (#341).
function agent.sync_chart_tag(character, force)
  if not character or not character.valid or not force then
    return
  end
  local surface = character.surface
  if not surface then
    return
  end
  local pos = character.position
  local existing = find_chart_tag(force, surface)
  if existing and existing.valid then
    existing.position = { x = pos.x, y = pos.y }
    if existing.text ~= agent.CLANKER_NAME then
      existing.text = agent.CLANKER_NAME
    end
    storage.agent_chart_tag_last_sync_tick = game.tick
    return
  end

  -- First place requires a charted chunk; chart a small area then retry once.
  local pad = 16
  force.chart(surface, {
    { x = pos.x - pad, y = pos.y - pad },
    { x = pos.x + pad, y = pos.y + pad },
  })
  local tag = force.add_chart_tag(surface, {
    position = { x = pos.x, y = pos.y },
    text = agent.CLANKER_NAME,
  })
  if not tag or not tag.valid then
    util.flog(
      "chart tag add soft-fail (uncharted?) tick="
        .. tostring(game.tick)
        .. " unit="
        .. tostring(character.unit_number)
    )
    storage.agent_chart_tag_number = nil
    storage.agent_chart_tag_last_sync_tick = game.tick
    return
  end
  storage.agent_chart_tag_number = tag.tag_number
  storage.agent_chart_tag_last_sync_tick = game.tick
end

-- Throttled chart-tag sync from on_tick (cheap; never fails tools).
function agent.maybe_sync_chart_tag(character, force)
  if not character or not character.valid or not force then
    return
  end
  local last = storage.agent_chart_tag_last_sync_tick or 0
  if game.tick - last < CHART_TAG_SYNC_TICKS then
    return
  end
  agent.sync_chart_tag(character, force)
end

-- Persist vision-explored chunks for charted-only tools (#468).
-- Engine force.chart only *queues* scan; with zero players on the force the
-- scan never runs (Rseding) so is_chunk_charted stays false headless. Bookkeep
-- the same 5×5 vision footprint so QA/tools work without a connected client.
local function explored_key(surface_name, cx, cy)
  return tostring(surface_name) .. ":" .. tostring(cx) .. ":" .. tostring(cy)
end

function agent.mark_chunk_explored(surface, cx, cy)
  if not surface then
    return
  end
  local map = storage.agent_explored_chunks
  if not map then
    map = {}
    storage.agent_explored_chunks = map
  end
  map[explored_key(surface.name, cx, cy)] = true
end

function agent.mark_vision_chunks_explored(surface, cx, cy)
  if not surface then
    return
  end
  local r = VISION_CHART_CHUNK_RADIUS
  for dx = -r, r do
    for dy = -r, r do
      agent.mark_chunk_explored(surface, cx + dx, cy + dy)
    end
  end
end

-- Charted-only predicate: engine chart when a player is on the force, else
-- mod vision bookkeeping from orphan explore (#366 / #468).
function agent.is_chunk_explored(force, surface, chunk)
  if not surface or not chunk then
    return false
  end
  local cx = chunk.x
  local cy = chunk.y
  if force and force.is_chunk_charted(surface, { x = cx, y = cy }) then
    return true
  end
  local map = storage.agent_explored_chunks
  if not map then
    return false
  end
  return map[explored_key(surface.name, cx, cy)] == true
end

-- Live vision predicate (#66): engine force.is_chunk_visible OR orphan
-- character's 5×5 chunk window (find-only; never spawns character).
-- Pass optional pre-fetched character (or false to skip lookup) per call.
function agent.is_chunk_live_visible(force, surface, chunk, character)
  if not surface or not chunk then
    return false
  end
  local cx = chunk.x
  local cy = chunk.y
  if force and force.is_chunk_visible(surface, { x = cx, y = cy }) then
    return true
  end
  local char = character
  if char == nil and force then
    char = agent.find_agent_character(surface, force)
  end
  if char and char.valid and char.surface == surface then
    local char_cx = math.floor(char.position.x / CHUNK_SIZE)
    local char_cy = math.floor(char.position.y / CHUNK_SIZE)
    if
      math.abs(cx - char_cx) <= VISION_CHART_CHUNK_RADIUS
      and math.abs(cy - char_cy) <= VISION_CHART_CHUNK_RADIUS
    then
      return true
    end
  end
  return false
end

-- Canonical 3-tier FoW visibility (#66): "uncharted" | "charted" | "visible".
-- Strictly read-only / find-only (never spawns character).
function agent.chunk_visibility(force, surface, chunk, character)
  if agent.is_chunk_live_visible(force, surface, chunk, character) then
    return "visible"
  end
  if agent.is_chunk_explored(force, surface, chunk) then
    return "charted"
  end
  return "uncharted"
end

-- One-shot freeplay ±STARTING_CHART_DISTANCE starting chart around force spawn.
-- Bookkeep (#468) then force.chart; soft-fail; once-per-save flag. Not continuous
-- 5×5 vision and not the chart-tag ±16 pad (#366 / #341 / #591).
function agent.chart_starting_area(character, force)
  if storage.agent_starting_chart_done then
    return
  end
  if not character or not character.valid or not force then
    return
  end
  local surface = character.surface
  if not surface then
    return
  end
  -- Set after a valid attempt starts so soft-fail does not spin (same honesty as
  -- agent_world_bootstrapped / agent_starters_granted).
  storage.agent_starting_chart_done = true

  local spawn = character.position
  local ok_spawn, spawn_pos = pcall(function()
    return force.get_spawn_position(surface)
  end)
  if ok_spawn and spawn_pos then
    spawn = spawn_pos
  end

  local d = STARTING_CHART_DISTANCE
  local left = spawn.x - d
  local top = spawn.y - d
  local right = spawn.x + d
  local bottom = spawn.y + d
  local cx0 = math.floor(left / CHUNK_SIZE)
  local cy0 = math.floor(top / CHUNK_SIZE)
  local cx1 = math.floor(right / CHUNK_SIZE)
  local cy1 = math.floor(bottom / CHUNK_SIZE)
  for cx = cx0, cx1 do
    for cy = cy0, cy1 do
      agent.mark_chunk_explored(surface, cx, cy)
    end
  end
  local ok, err = pcall(function()
    force.chart(surface, {
      { x = left, y = top },
      { x = right, y = bottom },
    })
  end)
  if not ok then
    util.flog(
      "starting chart soft-fail tick="
        .. tostring(game.tick)
        .. " err="
        .. tostring(err)
    )
  end
end

-- Request + force-generate a chunk neighborhood around position (radius in chunks).
-- Soft-fail; skips work when every chunk in the footprint already exists (#604).
-- Does not mark explored — callers keep #468 bookkeeping on the same AABB.
function agent.ensure_chunks_generated(surface, position, chunk_radius)
  if not surface or not surface.valid or type(position) ~= "table" then
    return false
  end
  if type(position.x) ~= "number" or type(position.y) ~= "number" then
    return false
  end
  local r = chunk_radius
  if type(r) ~= "number" or r < 0 then
    r = 0
  end
  local cx = math.floor(position.x / CHUNK_SIZE)
  local cy = math.floor(position.y / CHUNK_SIZE)
  local need = false
  for dx = -r, r do
    for dy = -r, r do
      if not surface.is_chunk_generated({ x = cx + dx, y = cy + dy }) then
        need = true
        break
      end
    end
    if need then
      break
    end
  end
  if not need then
    return true
  end
  local ok, err = pcall(function()
    surface.request_to_generate_chunks(position, r)
    surface.force_generate_chunk_requests()
  end)
  if not ok then
    util.flog(
      "ensure chunks soft-fail tick="
        .. tostring(game.tick)
        .. " err="
        .. tostring(err)
    )
    return false
  end
  return surface.is_chunk_generated({ x = cx, y = cy })
end

-- Generate a start→goal chunk corridor for pathfinding (#627).
-- Bresenham chunk-line + lateral radius (binding 0–1). Soft-fail; does **not**
-- force.chart or mark explored — generation ≠ exploration / FoW honesty.
-- Ends with request_to_generate_chunks + force_generate_chunk_requests (same call).
function agent.ensure_corridor_generated(surface, start, goal, lateral_radius)
  if not surface or not surface.valid then
    return false
  end
  if type(start) ~= "table" or type(goal) ~= "table" then
    return false
  end
  if type(start.x) ~= "number" or type(start.y) ~= "number" then
    return false
  end
  if type(goal.x) ~= "number" or type(goal.y) ~= "number" then
    return false
  end
  local lat = lateral_radius
  if type(lat) ~= "number" or lat < 0 then
    lat = 0
  elseif lat > 1 then
    -- Binding default 0–1; reject huge AABB / fat corridors (#627 risk).
    lat = 1
  else
    lat = math.floor(lat)
  end

  local x0 = math.floor(start.x / CHUNK_SIZE)
  local y0 = math.floor(start.y / CHUNK_SIZE)
  local x1 = math.floor(goal.x / CHUNK_SIZE)
  local y1 = math.floor(goal.y / CHUNK_SIZE)

  -- Bresenham chunk-line (integer).
  local line = {}
  local dx = math.abs(x1 - x0)
  local dy = math.abs(y1 - y0)
  local sx = x0 < x1 and 1 or -1
  local sy = y0 < y1 and 1 or -1
  local err = dx - dy
  local cx, cy = x0, y0
  while true do
    line[#line + 1] = { x = cx, y = cy }
    if cx == x1 and cy == y1 then
      break
    end
    local e2 = err * 2
    if e2 > -dy then
      err = err - dy
      cx = cx + sx
    end
    if e2 < dx then
      err = err + dx
      cy = cy + sy
    end
  end

  local need = false
  for _, ch in ipairs(line) do
    for ox = -lat, lat do
      for oy = -lat, lat do
        if not surface.is_chunk_generated({ x = ch.x + ox, y = ch.y + oy }) then
          need = true
          break
        end
      end
      if need then
        break
      end
    end
    if need then
      break
    end
  end
  if not need then
    return true
  end

  local ok, err = pcall(function()
    for _, ch in ipairs(line) do
      local pos = {
        x = ch.x * CHUNK_SIZE + CHUNK_SIZE / 2,
        y = ch.y * CHUNK_SIZE + CHUNK_SIZE / 2,
      }
      surface.request_to_generate_chunks(pos, lat)
    end
    surface.force_generate_chunk_requests()
  end)
  if not ok then
    util.flog(
      "ensure corridor soft-fail tick="
        .. tostring(game.tick)
        .. " err="
        .. tostring(err)
    )
    return false
  end
  return true
end

-- Ongoing orphan vision → generate + force.chart vanilla 5×5 chunk reveal +
-- explored mark. Soft-fail; never blocks writes. Separate from chart-tag
-- first-place pad (#366). Generate-with-FoW (#604) so headless orphan expands
-- the engine generation frontier like a connected character clearing fog.
function agent.chart_vision(character, force)
  if not character or not character.valid or not force then
    return
  end
  local surface = character.surface
  if not surface then
    return
  end
  local pos = character.position
  local cx = math.floor(pos.x / CHUNK_SIZE)
  local cy = math.floor(pos.y / CHUNK_SIZE)
  local r = VISION_CHART_CHUNK_RADIUS
  -- Inclusive chunk range [cx-r, cx+r] → tile AABB [left, right) style corners.
  local left = (cx - r) * CHUNK_SIZE
  local top = (cy - r) * CHUNK_SIZE
  local right = (cx + r + 1) * CHUNK_SIZE
  local bottom = (cy + r + 1) * CHUNK_SIZE
  -- Same 5×5 footprint: materialize chunks before chart/bookkeep (#604).
  agent.ensure_chunks_generated(surface, pos, r)
  -- Always bookkeep explored first so charted-only tools work headless even
  -- when the engine leaves is_chunk_charted false (#468).
  agent.mark_vision_chunks_explored(surface, cx, cy)
  local ok, err = pcall(function()
    force.chart(surface, {
      { x = left, y = top },
      { x = right, y = bottom },
    })
  end)
  if not ok then
    util.flog(
      "vision chart soft-fail tick="
        .. tostring(game.tick)
        .. " err="
        .. tostring(err)
    )
  end
  storage.agent_vision_chart_last_tick = game.tick
end

-- Throttled vision chart from on_tick (independent of chart-tag move-only path).
function agent.maybe_chart_vision(character, force)
  if not character or not character.valid or not force then
    return
  end
  local last = storage.agent_vision_chart_last_tick or 0
  if game.tick - last < VISION_CHART_TICKS then
    return
  end
  agent.chart_vision(character, force)
end

-- Compact slot summary for get_state (#810): capacity/pressure only, never
-- item rows — get_inventory is the SoT for held character items.
function agent.inventory_slot_summary(character)
  local inv = character and character.get_main_inventory() or nil
  if not inv then
    return { slots = 0, free_slots = 0, distinct = 0 }
  end
  local contents = inv.get_contents()
  local distinct = 0
  if contents then
    for _, stack in pairs(contents) do
      if type(stack) == "table" and stack.name then
        distinct = distinct + 1
      end
    end
  end
  return {
    slots = #inv,
    free_slots = inv.count_empty_stacks(),
    distinct = distinct,
  }
end

-- Capped crafting-queue snippet for get_state / craft results.
function agent.craft_queue_snippet(character)
  local items = {}
  local queue = character.crafting_queue
  if queue then
    for i = 1, math.min(#queue, util.QUEUE_CAP) do
      local q = queue[i]
      items[i] = {
        recipe = q.recipe,
        count = q.count,
        index = q.index,
      }
    end
  end
  return {
    size = character.crafting_queue_size or 0,
    progress = character.crafting_queue_progress or 0,
    items = items,
  }
end

function agent.mining_snippet(character)
  local job = storage.agent_mine
  local state = character.mining_state
  local mining = (state and state.mining) or (job ~= nil)
  if not mining then
    return nil
  end
  local out = { mining = true }
  local pos = (job and job.position) or (state and state.position)
  if pos then
    out.position = { x = pos.x, y = pos.y }
  end
  if job then
    out.name = job.name
    out.remaining_ticks = math.max(0, (job.end_tick or 0) - game.tick)
    out.duration_ticks = job.duration_ticks
  end
  return out
end

function agent.moving_snippet()
  local walk = storage.agent_walk
  local pending = storage.agent_path_request_id
  if not walk and not pending then
    return nil
  end
  local out = { moving = true }
  if walk and walk.goal then
    out.goal = { x = walk.goal.x, y = walk.goal.y }
    out.path_index = walk.index
    out.path_len = walk.path and #walk.path or 0
  elseif storage.agent_pending_move then
    out.goal = {
      x = storage.agent_pending_move.x,
      y = storage.agent_pending_move.y,
    }
    out.pathing = true
  end
  return out
end

-- Recover existing mod-owned orphan character (no spawn). Never adopts a connected player's body.
function agent.find_agent_character(surface, force)
  local unit = storage.agent_character_unit_number
  if not unit then
    return nil
  end
  local surf_name = storage.agent_character_surface
  local surf = (surf_name and game.surfaces[surf_name]) or surface
  if not surf then
    return nil
  end
  local found = surf.find_entities_filtered({ name = "character", force = force })
  for _, ent in pairs(found) do
    if ent.valid and ent.unit_number == unit then
      if is_player_owned(ent) then
        -- Post-#324 / curiosity-client: stored unit may point at a LuaPlayer body — ignore.
        util.flog(
          "skip player-owned character unit="
            .. tostring(unit)
            .. " player="
            .. tostring(ent.player.name)
            .. " tick="
            .. tostring(game.tick)
        )
        storage.agent_character_unit_number = nil
        return nil
      end
      sync_character_storage(ent)
      return ent
    end
  end
  util.flog("agent character missing unit=" .. tostring(unit) .. " tick=" .. tostring(game.tick))
  return nil
end

local function resolve_spawn_position(spawn_surface, preferred)
  local pos = spawn_surface.find_non_colliding_position(
    "character",
    preferred,
    SPAWN_RADIUS,
    SPAWN_PRECISION
  )
  if pos then
    return pos
  end
  -- Widen once; if still nil, create fails with cannot spawn character (#198.4 / #225).
  return spawn_surface.find_non_colliding_position(
    "character",
    preferred,
    SPAWN_RADIUS_WIDE,
    SPAWN_PRECISION
  )
end

-- Create-if-missing mod-owned orphan character. Never touches connected players.
function agent.ensure_agent_character(surface, force)
  local existing = agent.find_agent_character(surface, force)
  if existing then
    agent.chart_starting_area(existing, force)
    agent.chart_vision(existing, force)
    agent.sync_chart_tag(existing, force)
    return existing
  end

  local preferred = storage.agent_character_position or { x = 0, y = 0 }
  local spawn_surface = surface
  if storage.agent_character_surface and game.surfaces[storage.agent_character_surface] then
    spawn_surface = game.surfaces[storage.agent_character_surface]
  end
  local pos = resolve_spawn_position(spawn_surface, preferred)
  if not pos then
    return nil, "cannot spawn character"
  end

  -- Drop stale chart tag before recreating the body.
  agent.destroy_chart_tag(force, spawn_surface)

  local character = spawn_surface.create_entity({
    name = "character",
    position = pos,
    force = force,
  })
  if not character or not character.valid then
    return nil, "cannot spawn character"
  end
  sync_character_storage(character)
  local starters_note = "starters skipped (already granted)"
  if not storage.agent_starters_granted then
    grant_starter_inventory(character)
    storage.agent_starters_granted = true
    starters_note = "starters granted"
  end
  util.flog(
    "agent character created tick="
      .. tostring(game.tick)
      .. " unit="
      .. tostring(character.unit_number)
      .. " "
      .. starters_note
  )
  agent.chart_starting_area(character, force)
  agent.chart_vision(character, force)
  agent.sync_chart_tag(character, force)
  return character
end

-- World-ready ensure once per save (#225). Never call from on_load.
-- Sets agent_world_bootstrapped after the attempt so a failed spawn does not spin.
function agent.bootstrap_if_needed(surface, force)
  if storage.agent_world_bootstrapped then
    return
  end
  if not surface or not force then
    return
  end
  local existing = agent.find_agent_character(surface, force)
  if existing then
    agent.chart_starting_area(existing, force)
    agent.chart_vision(existing, force)
    agent.sync_chart_tag(existing, force)
    storage.agent_world_bootstrapped = true
    return
  end
  local character, err = agent.ensure_agent_character(surface, force)
  storage.agent_world_bootstrapped = true
  if not character then
    util.flog("bootstrap ensure failed: " .. tostring(err))
  else
    util.flog(
      "bootstrap ensure ok unit="
        .. tostring(character.unit_number)
        .. " tick="
        .. tostring(game.tick)
    )
  end
end

return agent
