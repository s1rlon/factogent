-- Reverse topology for one entity (#829): who targets THIS entity.
-- Complements get_entity's own forward ports/links and trace_network's
-- multi-hop walk with a one-call 1-hop answer:
--   feeders            — nearby player-force inserters / mining drills
--                        dropping INTO (role "in") or picking up OUT OF
--                        (role "out") this entity (+ inserter held stack).
--   fluid_connections  — direct fluidbox neighbours per port (real 2.1
--                        fluids_count + get_fluid_box_neighbours; the 1.x
--                        fluidbox-connection API was removed in 2.0).
--   logistic_network   — compact membership summary (cells + available/all
--                        logistic & construction robots; no roboport-count
--                        attribute exists — the field label is cells).
--   circuit_connections— red/green wire neighbours via get_wire_connectors
--                        (or_create=false) + real_connections .target.owner.
-- Attached by get_entity on the visible tier ONLY (charted / uncharted rows
-- never reach here — zero fog leak). Read-only / find-only: never spawns,
-- never the engine connection-refresh call (#732 corruption guard). Sparse:
-- every empty sub-key omitted; nil when all four blocks are empty. Capped
-- lists (24) set truncated (#772 precedent). All LuaObject reads are
-- pcall-guarded dot-calls (#721/#891).

local agent = require("agent")
local observe_common = require("observe_common")

local entity_connections = {}

entity_connections.FEEDERS_CAP = 24
entity_connections.FLUID_CONN_CAP = 24
entity_connections.CIRCUIT_CONN_CAP = 24

-- 3-tile pad around the bounding box covers normal/fast/bulk inserters,
-- long-handed inserters (reach 2), and mining drills (plan §1.1).
local FEEDER_PAD = 3

-- LuaObject reads raise on absent fields — always pcall (#728 convention);
-- dot-call only, never colon (#721/#891).
local function pcall_read(fn)
  local ok, value = pcall(fn)
  if ok then
    return value
  end
  return nil
end

local function map_position(pos)
  if type(pos) ~= "table" then
    return nil
  end
  local x = pos.x
  local y = pos.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return nil
  end
  return { x = x, y = y }
end

-- Identity row {name, unit_number?, position} for a neighbour LuaEntity;
-- nil when unreadable (fluid/wire owners can be mid-destroy).
local function neighbour_ident(other)
  local ok_valid, valid = pcall(function()
    return other.valid
  end)
  if not ok_valid or valid ~= true then
    return nil
  end
  local name = pcall_read(function()
    return other.name
  end)
  if type(name) ~= "string" or name == "" then
    return nil
  end
  local pos = map_position(pcall_read(function()
    return other.position
  end))
  if not pos then
    return nil
  end
  local ident = { name = name, position = pos }
  local unit = pcall_read(function()
    return other.unit_number
  end)
  if type(unit) == "number" then
    ident.unit_number = unit
  end
  return ident
end

-- Deterministic sort: optional leading key (role / fluidbox_index), then
-- (position.x, position.y, name) — same convention as observe row sorts.
local function sort_rows(rows, first_key)
  table.sort(rows, function(a, b)
    if first_key ~= nil then
      local ka = a[first_key]
      local kb = b[first_key]
      if ka ~= kb then
        return ka < kb
      end
    end
    if a.position.x ~= b.position.x then
      return a.position.x < b.position.x
    end
    if a.position.y ~= b.position.y then
      return a.position.y < b.position.y
    end
    return a.name < b.name
  end)
end

-- Cap a sorted list at limit; returns (page, truncated) — an agent seeing
-- exactly CAP rows can tell "24" from "capped" (#772 precedent).
local function cap_rows(rows, limit)
  if #rows <= limit then
    return rows, false
  end
  local page = {}
  for i = 1, limit do
    page[i] = rows[i]
  end
  return page, true
end

-- 1. feeders (#829 plan §1.1): inserters/drills whose drop_target or
-- pickup_target is ent. Per-neighbour chunk-visibility gate: this is the
-- only block carrying live entity state (held stacks, roles), so a chunk
-- boundary must never leak fogged neighbours (plan §1 asymmetry).
local function read_feeders(ent, surface, chart_force)
  local bb = pcall_read(function()
    return ent.bounding_box
  end)
  if type(bb) ~= "table" then
    return nil
  end
  local lt = bb.left_top
  local rb = bb.right_bottom
  if type(lt) ~= "table" or type(rb) ~= "table" then
    return nil
  end
  local ok_ents, ents = pcall(function()
    return surface.find_entities_filtered({
      area = {
        { lt.x - FEEDER_PAD, lt.y - FEEDER_PAD },
        { rb.x + FEEDER_PAD, rb.y + FEEDER_PAD },
      },
      force = chart_force,
      type = { "inserter", "mining-drill" },
    })
  end)
  if not ok_ents or type(ents) ~= "table" then
    return nil
  end
  -- Find-only character lookup once per call (never spawns).
  local character = agent.find_agent_character(surface, chart_force) or false
  local rows = {}
  for _, n in pairs(ents) do
    if n ~= ent then
      local npos = map_position(pcall_read(function()
        return n.position
      end))
      if npos then
        local nchunk = {
          x = math.floor(npos.x / 32),
          y = math.floor(npos.y / 32),
        }
        local role
        if
          agent.chunk_visibility(chart_force, surface, nchunk, character)
            == "visible"
        then
          local dt = pcall_read(function()
            return n.drop_target
          end)
          local pt = pcall_read(function()
            return n.pickup_target
          end)
          -- Drills have no pickup_target — a drill covering a chest /
          -- furnace matches drop_target only (role "in").
          if dt == ent then
            role = "in"
          elseif pt == ent then
            role = "out"
          end
        end
        if role then
          local ident = neighbour_ident(n)
          if ident then
            local row = {
              name = ident.name,
              position = ident.position,
              role = role,
            }
            if ident.unit_number then
              row.unit_number = ident.unit_number
            end
            -- Held stack (inserter only; drills hold nothing).
            local ntype = pcall_read(function()
              return n.type
            end)
            if ntype == "inserter" then
              local held = pcall_read(function()
                return n.held_stack
              end)
              local ok_vr, vr = pcall(function()
                return held and held.valid_for_read
              end)
              local hname = pcall_read(function()
                return held and held.name
              end)
              if ok_vr and vr == true and type(hname) == "string" then
                row.held = hname
              end
            end
            rows[#rows + 1] = row
          end
        end
      end
    end
  end
  if #rows == 0 then
    return nil
  end
  sort_rows(rows, "role")
  return cap_rows(rows, entity_connections.FEEDERS_CAP)
end

-- 2. fluid_connections (#829 plan §1.2): real 2.1 shapes only —
-- fluids_count attribute + get_fluid_box_neighbours(index) →
-- FluidBoxNeighbourRecord {entity, index}. fluids_count also counts
-- non-fluidbox storages (fluid-wagon tanks, turret buffers); indices past
-- the real fluidbox count simply return empty (harmless). Static topology
-- the charted tier already shows — no per-neighbour chunk gate (plan §1).
local function read_fluid_connections(ent)
  local count = pcall_read(function()
    return ent.fluids_count
  end)
  if type(count) ~= "number" or count < 1 then
    return nil
  end
  local rows = {}
  for i = 1, count do
    local ok_nb, nbs = pcall(function()
      return ent.get_fluid_box_neighbours(i)
    end)
    if ok_nb and type(nbs) == "table" then
      for _, rec in pairs(nbs) do
        local owner = rec and rec.entity
        if owner and owner ~= ent then
          local ident = neighbour_ident(owner)
          if ident then
            rows[#rows + 1] = {
              fluidbox_index = i,
              name = ident.name,
              position = ident.position,
              unit_number = ident.unit_number,
            }
          end
        end
      end
    end
  end
  if #rows == 0 then
    return nil
  end
  sort_rows(rows, "fluidbox_index")
  return cap_rows(rows, entity_connections.FLUID_CONN_CAP)
end

-- 3. logistic_network (#829 plan §1.3): compact membership summary when
-- the entity sits inside a logistic network. cells = logistic CELLS
-- (LuaLogisticNetwork.cells); no roboport-count attribute exists.
-- Static topology — no per-neighbour gate (plan §1).
local function read_logistic_network(ent)
  local net = pcall_read(function()
    return ent.logistic_network
  end)
  if not net then
    return nil
  end
  local cells = pcall_read(function()
    return net.cells
  end)
  local out = { cells = type(cells) == "table" and #cells or 0 }
  local function num(field)
    local v = pcall_read(function()
      return net[field]
    end)
    if type(v) == "number" then
      out[field] = v
    end
  end
  num("available_logistic_robots")
  num("all_logistic_robots")
  num("available_construction_robots")
  num("all_construction_robots")
  return out
end

-- 4. circuit_connections (#829 plan §1.4): red/green wire neighbours via
-- get_wire_connectors(false) (dict keyed by defines.wire_connector_id, no
-- connector creation) → real_connections entries → .target.owner. Static
-- topology — no per-neighbour gate (plan §1).
local function read_circuit_connections(ent)
  local ok_wc, connectors = pcall(function()
    return ent.get_wire_connectors(false)
  end)
  if not ok_wc or type(connectors) ~= "table" then
    return nil
  end
  local red_id = pcall_read(function()
    return defines.wire_connector_id.circuit_red
  end)
  local green_id = pcall_read(function()
    return defines.wire_connector_id.circuit_green
  end)
  local colors = {
    { "red", red_id },
    { "green", green_id },
  }
  local out = {}
  local any = false
  local truncated = false
  for _, color in ipairs(colors) do
    local color_name = color[1]
    local connector_id = color[2]
    local conn = connector_id ~= nil and connectors[connector_id] or nil
    if conn then
      local ok_rc, rcs = pcall(function()
        return conn.real_connections
      end)
      if ok_rc and type(rcs) == "table" then
        local rows = {}
        for _, wc in pairs(rcs) do
          local target = pcall_read(function()
            return wc and wc.target
          end)
          local owner = pcall_read(function()
            return target and target.owner
          end)
          if owner and owner ~= ent then
            local ident = neighbour_ident(owner)
            if ident then
              rows[#rows + 1] = ident
            end
          end
        end
        if #rows > 0 then
          sort_rows(rows, nil)
          local page, cut = cap_rows(rows, entity_connections.CIRCUIT_CONN_CAP)
          out[color_name] = page
          any = true
          truncated = truncated or cut
        end
      end
    end
  end
  if not any then
    return nil
  end
  return out, truncated
end

--- Sparse connections payload for ent, or nil when nothing to report.
--- Gated: valid, not a ghost, player-force (ent.force == chart_force).
function entity_connections.read(ent, surface, chart_force)
  if not ent then
    return nil
  end
  local ok_valid, valid = pcall(function()
    return ent.valid
  end)
  if not ok_valid or valid ~= true then
    return nil
  end
  if observe_common.is_ghost(ent) then
    return nil
  end
  local eforce = pcall_read(function()
    return ent.force
  end)
  if not eforce or eforce ~= chart_force then
    return nil
  end

  local out = {}
  local truncated = false

  local feeders, f_cut = read_feeders(ent, surface, chart_force)
  if feeders then
    out.feeders = feeders
    truncated = truncated or f_cut
  end

  local fluid, fl_cut = read_fluid_connections(ent)
  if fluid then
    out.fluid_connections = fluid
    truncated = truncated or fl_cut
  end

  local logistic = read_logistic_network(ent)
  if logistic then
    out.logistic_network = logistic
  end

  local circuit, c_cut = read_circuit_connections(ent)
  if circuit then
    out.circuit_connections = circuit
    truncated = truncated or c_cut
  end

  if next(out) == nil then
    return nil
  end
  if truncated then
    out.truncated = true
  end
  return out
end

return entity_connections