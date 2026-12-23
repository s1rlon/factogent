-- Unified single-entity inspect (#771): static layout + live runtime +
-- machine inventories (fuel/input/output/module) + ports/links/fluidboxes/
-- belt_contents in one call, gated by the 3-tier agent.chunk_visibility
-- (#66). Read-only and find-only — never spawns the agent character
-- (same invariant as #559 reads). Composes the shared helpers:
-- observe_common.entity_row (layout/ports), entity_inventory.read_all
-- (inventories), entity_runtime.live_state (live runtime),
-- prototype_stats.machine_stats (static module_slots),
-- entity_connections.read (reverse topology; visible tier only, #829).

local util = require("util")
local agent = require("agent")
local observe_common = require("observe_common")
local entity_inventory = require("entity_inventory")
local entity_runtime = require("entity_runtime")
local prototype_stats = require("prototype_stats")
local entity_connections = require("entity_connections")

local get_entity = {}

-- Ground-collectible / fog-hidden types skipped by the default finder;
-- an explicit `name` filter re-enables them (plan §1).
local SKIP_TYPES = {
  ["resource"] = true,
  ["tree"] = true,
  ["item-entity"] = true,
}

-- LuaObject reads raise on absent fields — always pcall (#728 convention).
local function pcall_read(fn)
  local ok, value = pcall(fn)
  if ok then
    return value
  end
  return nil
end

-- Nearest valid non-character entity within util.MINE_RADIUS of (x, y).
-- Mirrors rotate_flip.find_orient_target: resource/tree/item-entity are
-- skipped unless `name` explicitly filters to one.
local function find_target(surface, x, y, name_filter)
  local explicit = type(name_filter) == "string" and name_filter ~= ""
  local area = {
    { x - util.MINE_RADIUS, y - util.MINE_RADIUS },
    { x + util.MINE_RADIUS, y + util.MINE_RADIUS },
  }
  local filter = { area = area }
  if explicit then
    filter.name = name_filter
  end
  local ents = surface.find_entities_filtered(filter)
  local best
  local best_d2
  for _, ent in pairs(ents) do
    if ent.valid and ent.name ~= "character" then
      if explicit or not SKIP_TYPES[ent.type] then
        local dx = ent.position.x - x
        local dy = ent.position.y - y
        local d2 = dx * dx + dy * dy
        if not best_d2 or d2 < best_d2 then
          best = ent
          best_d2 = d2
        end
      end
    end
  end
  return best
end

-- World bounding_box (static layout; both tiers). entity_row does not
-- carry it — observe gets it via place/rotate/flip payloads only.
local function attach_bounding_box(row, ent)
  local bb = pcall_read(function()
    return ent.bounding_box
  end)
  if type(bb) ~= "table" then
    return
  end
  local left_top = bb.left_top
  local right_bottom = bb.right_bottom
  if
    type(left_top) == "table"
    and type(right_bottom) == "table"
    and type(left_top.x) == "number"
    and type(left_top.y) == "number"
    and type(right_bottom.x) == "number"
    and type(right_bottom.y) == "number"
  then
    row.bounding_box = {
      left_top = { x = left_top.x, y = left_top.y },
      right_bottom = { x = right_bottom.x, y = right_bottom.y },
    }
  end
end

-- Static module slots from the entity (or ghost) prototype via the
-- shared #728 domain module; omitted when zero/unknown (plan §2).
local function attach_module_slots(row, ent)
  local proto
  if observe_common.is_ghost(ent) then
    proto = pcall_read(function()
      return ent.ghost_prototype
    end)
  else
    proto = pcall_read(function()
      return ent.prototype
    end)
  end
  local stats = prototype_stats.machine_stats(proto)
  if stats and stats.module_slots then
    row.module_slots = stats.module_slots
  end
end

function get_entity.run(args)
  if type(args) ~= "table" then
    return util.err_result("bad arguments")
  end
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end
  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return util.err_result("bad arguments")
  end
  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  local chart_force, ferr = util.resolve_force("player")
  if ferr then
    return util.err_result(ferr)
  end

  -- Fail closed on the SEED chunk before the lookup: fogged coordinates
  -- must never reveal whether an entity exists (#66).
  local seed_chunk = { x = math.floor(x / 32), y = math.floor(y / 32) }
  if agent.chunk_visibility(chart_force, surface, seed_chunk) == "uncharted" then
    return util.err_result("uncharted")
  end

  local ent = find_target(surface, x, y, name_filter)
  if not ent then
    return util.err_result("no entity")
  end

  -- The aim box can cross a chunk boundary: re-gate on the entity's own
  -- chunk so fogged neighbours never leak either.
  local chunk = {
    x = math.floor(ent.position.x / 32),
    y = math.floor(ent.position.y / 32),
  }
  local vis = agent.chunk_visibility(chart_force, surface, chunk)
  if vis == "uncharted" then
    return util.err_result("uncharted")
  end

  if vis == "charted" then
    -- Match observe: moving non-player units + ground piles stay hidden
    -- under map fog (plan §2 charted tier).
    if observe_common.is_hidden_under_fog(ent) then
      return util.err_result("no entity")
    end
    local row = observe_common.entity_row(ent, "charted")
    attach_bounding_box(row, ent)
    attach_module_slots(row, ent)
    util.flog(
      "get_entity charted name="
        .. ent.name
        .. " unit="
        .. tostring(ent.unit_number)
    )
    return util.ok_result(row)
  end

  -- Visible tier: full live payload (plan §2).
  local row = observe_common.entity_row(ent, "visible")
  attach_bounding_box(row, ent)
  attach_module_slots(row, ent)

  -- Inventories only on player-force entities (plan §2); omit entirely
  -- when the entity has none (belts / pipes / ghosts).
  if ent.force == chart_force then
    local inventories = pcall_read(function()
      return entity_inventory.read_all(ent)
    end)
    if type(inventories) == "table" and next(inventories) ~= nil then
      row.inventories = inventories
    end
  end

  local live = entity_runtime.live_state(ent)
  if live then
    for key, value in pairs(live) do
      row[key] = value
    end
  end

  -- Reverse topology (#829): visible tier ONLY — the charted / uncharted
  -- branches above return before this point, so connections never leak
  -- under fog. Sparse: omitted entirely when there is nothing to report.
  local connections = entity_connections.read(ent, surface, chart_force)
  if connections ~= nil then
    row.connections = connections
  end

  util.flog(
    "get_entity name="
      .. ent.name
      .. " unit="
      .. tostring(ent.unit_number)
  )
  return util.ok_result(row)
end

return get_entity