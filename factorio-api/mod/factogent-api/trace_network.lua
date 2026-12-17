-- Connected fluid/pipe segment tracer (#785 Slice 1): one-call bounded BFS
-- over a fluid segment from a seed entity — endpoints, unconnected ports,
-- live fluid summary, bbox, and caps. Belt-family seeds dispatch to the
-- sibling trace_network_belt.lua (#786 Slice 2) ahead of the fluidbox gate.
-- Strictly read-only / find-only (never
-- spawns character; place.lua guard pattern, #732). 3-tier #66 FoW via
-- agent.chunk_visibility: uncharted seed fails closed; uncharted neighbors
-- set touches_fog; charted nodes yield static topology only (no live fluid,
-- partial_visibility); visible nodes may carry live fluid.

local util = require("util")
local agent = require("agent")
local observe_entity_detail = require("observe_entity_detail")
local trace_network_belt = require("trace_network_belt")

local trace_network = {}

-- Plan #785 §2 caps (unbounded-trace payload honesty).
local NODE_CAP = 500
local PORT_CAP = 40
local ENDPOINT_CAP = 60
local CHUNK = 32

local ALLOWED = {
  x = true,
  y = true,
  name = true,
  fluidbox_index = true,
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

-- LuaObject reads raise on absent fields — always pcall (#728 convention).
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

-- Nearest valid non-character entity within util.MINE_RADIUS of (x, y),
-- matching optional `name`; only entities whose position chunk is
-- charted/visible count (get_entity.find_target pattern + FoW filter).
local function find_seed(surface, x, y, name_filter, chart_force, char)
  local explicit = type(name_filter) == "string" and name_filter ~= ""
  local area = {
    { x - util.MINE_RADIUS, y - util.MINE_RADIUS },
    { x + util.MINE_RADIUS, y + util.MINE_RADIUS },
  }
  local filter = { area = area }
  if explicit then
    filter.name = name_filter
  end
  local best
  local best_d2
  for _, ent in pairs(surface.find_entities_filtered(filter) or {}) do
    if ent.valid and ent.name ~= "character" then
      local vis = agent.chunk_visibility(
        chart_force,
        surface,
        chunk_of(ent.position),
        char
      )
      if vis ~= "uncharted" then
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

-- State key: unit_number identity when present, position fallback (#848
-- note: nil unit_number re-resolve pattern).
local function state_key(ent, fb_idx)
  local unit = ent.unit_number
  if type(unit) == "number" then
    return unit .. ":" .. fb_idx
  end
  return math.floor(ent.position.x)
    .. ","
    .. math.floor(ent.position.y)
    .. ":"
    .. fb_idx
end

-- World bounding_box corners for bbox accumulation (fallback: position).
local function bbox_points(ent)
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

-- Endpoint row: identity + fluidbox + static prototype fields; live fluid
-- only on "visible" nodes (plan §2.3).
local function endpoint_row(ent, fb_idx, vis)
  local row = {
    name = ent.name,
    type = ent.type,
    position = { x = ent.position.x, y = ent.position.y },
    fluidbox_index = fb_idx,
  }
  local unit = ent.unit_number
  if type(unit) == "number" then
    row.unit_number = unit
  end
  local fbp = pcall_read(function()
    return ent.get_fluid_box_prototype(fb_idx)
  end)
  local production_type = observe_entity_detail.production_type_of(fbp)
  if production_type then
    row.production_type = production_type
  end
  local filter = observe_entity_detail.filter_of(fbp)
  if filter then
    row.filter = filter
  end
  if vis == "visible" then
    local fluid = pcall_read(function()
      return ent.get_fluid(fb_idx)
    end)
    if fluid and type(fluid.name) == "string" then
      local live = { name = fluid.name }
      if type(fluid.amount) == "number" then
        live.amount = fluid.amount
      end
      if type(fluid.temperature) == "number" then
        live.temperature = fluid.temperature
      end
      row.fluid = live
    end
  end
  return row
end

-- Unconnected port row (#732 connection shape): a fluidbox connection with
-- no engine target. LuaPosition field access follows observe_entity_detail
-- map_position (no table type check — engine struct positions).
local function unconnected_row(ent, conn)
  local row = {
    entity = observe_entity_detail.entity_link_ref(ent),
  }
  local pos = pcall_read(function()
    return conn.position
  end)
  if pos and type(pos.x) == "number" and type(pos.y) == "number" then
    row.position = { x = pos.x, y = pos.y }
  end
  local target_position = pcall_read(function()
    return conn.target_position
  end)
  if
    target_position
    and type(target_position.x) == "number"
    and type(target_position.y) == "number"
  then
    row.target_position = {
      x = target_position.x,
      y = target_position.y,
    }
  end
  local flow = pcall_read(function()
    return conn.flow_direction
  end)
  if type(flow) == "string" and flow ~= "" then
    row.flow_direction = flow
  end
  return row
end

--- Segment fluid summary (plan §2.4): prefer the 2.1 fluid-segment APIs on
--- the first visible node; fall back to summing per-entity get_fluid /
--- get_fluid_capacity across visible nodes. Each call is a DOT call on the
--- entity with that node's OWN fluidbox index (2.1 LuaObject methods are
--- self-baked closures; a colon call shifts the entity into arg 1 and fails).
--- Returns fluid row or nil.
local function segment_fluid_summary(first_visible)
  if not first_visible then
    return nil
  end
  local seg_fluid
  local seg_cap
  local ok_seg = pcall(function()
    seg_fluid = first_visible.ent.get_fluid_segment_fluid(first_visible.fb_idx)
    seg_cap =
      first_visible.ent.get_fluid_segment_capacity(first_visible.fb_idx)
  end)
  -- get_fluid_segment_fluid returns a Fluid concept (name/amount/temperature);
  -- dry segments may carry amount 0 — require a positive amount so the
  -- summary stays omitted when the segment is empty.
  if
    ok_seg
    and seg_fluid
    and type(seg_fluid.name) == "string"
    and seg_fluid.name ~= ""
    and type(seg_fluid.amount) == "number"
    and seg_fluid.amount > 0
  then
    local row = { name = seg_fluid.name }
    if type(seg_fluid.amount) == "number" then
      row.amount = seg_fluid.amount
    end
    if type(seg_cap) == "number" then
      row.capacity = seg_cap
    end
    if type(seg_fluid.temperature) == "number" then
      row.temperature = seg_fluid.temperature
    end
    return row
  end
  -- Fallback: sum per-entity fluids across visited visible nodes.
  local total = 0
  local capacity = 0
  local name
  local temperature
  for _, node in ipairs(first_visible.nodes or {}) do
    local fluid = pcall_read(function()
      return node.ent.get_fluid(node.fb_idx)
    end)
    if fluid then
      if name == nil and type(fluid.name) == "string" then
        name = fluid.name
      end
      if type(fluid.amount) == "number" then
        total = total + fluid.amount
      end
      if
        temperature == nil
        and type(fluid.temperature) == "number"
      then
        temperature = fluid.temperature
      end
    end
    local cap = pcall_read(function()
      return node.ent.get_fluid_capacity(node.fb_idx)
    end)
    if type(cap) == "number" then
      capacity = capacity + cap
    end
  end
  if name == nil or not (total > 0) then
    return nil
  end
  local row = { name = name, amount = total }
  if capacity > 0 then
    row.capacity = capacity
  end
  if temperature ~= nil then
    row.temperature = temperature
  end
  return row
end

function trace_network.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local x = args.x
  local y = args.y
  if
    type(x) ~= "number"
    or type(y) ~= "number"
    or x ~= x
    or y ~= y
  then
    return util.err_result("bad arguments")
  end

  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return util.err_result("bad arguments")
  end

  local fb_idx = 1
  if args.fluidbox_index ~= nil then
    local fb = args.fluidbox_index
    if
      type(fb) ~= "number"
      or fb ~= fb
      or math.floor(fb) ~= fb
      or fb < 1
    then
      return util.err_result("bad arguments")
    end
    fb_idx = math.floor(fb)
  end

  local surface, serr = util.resolve_surface(args.surface)
  if not surface then
    return util.err_result(serr or "unknown surface")
  end

  -- Fail closed on the chart force before any engine query (#66).
  local chart_force, ferr = util.resolve_force("player")
  if not chart_force then
    return util.err_result(ferr or "unknown force")
  end
  -- Find-only: pre-fetch the orphan character for the 3-tier gate; never
  -- spawn one (get_entity pattern).
  local char = agent.find_agent_character(surface, chart_force)

  -- Seed FoW check before entity lookup (fog never reveals existence).
  local seed_chunk = chunk_of({ x = x, y = y })
  if
    agent.chunk_visibility(chart_force, surface, seed_chunk, char)
    == "uncharted"
  then
    return util.err_result("uncharted")
  end

  local seed = find_seed(surface, x, y, name_filter, chart_force, char)
  if not seed then
    return util.err_result("no entity")
  end

  -- Belt-family seeds dispatch to the sibling belt tracer (#786 Slice 2)
  -- BEFORE the fluidbox gate — belts have no fluids_count, and the plan
  -- routes by ent.type ahead of it. kind="belt" is additive; the fluid
  -- path below is unchanged (Slice-1 consumers stay back-compat).
  if trace_network_belt.is_belt_family(seed) then
    return trace_network_belt.trace(seed, surface, chart_force, char, {})
  end

  local seed_count = pcall_read(function()
    return seed.fluids_count
  end)
  if type(seed_count) ~= "number" or seed_count < 1 then
    return util.err_result("not a network entity")
  end
  if fb_idx > seed_count then
    return util.err_result("invalid fluidbox_index")
  end

  -- Bounded BFS over (entity, fluidbox_index) states (plan §2.3): FIFO
  -- queue (ore_patch_details review pattern — no LIFO table.remove), at
  -- most NODE_CAP distinct states processed.
  local visited = {}
  local visited_count = 0
  local queue = { { ent = seed, fb_idx = fb_idx } }
  local head = 1
  local truncated = false
  local entity_count = 0
  local pipe_count = 0
  local touches_fog = false
  local partial_visibility = false
  local endpoints = {}
  local endpoints_truncated = false
  local unconnected = {}
  local unconnected_truncated = false
  local bbox_min_x, bbox_min_y
  local bbox_max_x, bbox_max_y
  local first_visible
  local visible_nodes = {}

  while head <= #queue do
    if visited_count >= NODE_CAP then
      -- Cap reached: remaining queued states are not processed.
      truncated = true
      break
    end
    local state = queue[head]
    head = head + 1
    local ent = state.ent
    local cur_fb = state.fb_idx
    if ent.valid and not visited[state_key(ent, cur_fb)] then
      visited[state_key(ent, cur_fb)] = true
      visited_count = visited_count + 1
      local vis = agent.chunk_visibility(
        chart_force,
        surface,
        chunk_of(ent.position),
        char
      )
      if vis == "uncharted" then
        touches_fog = true
      else
        if vis == "charted" then
          partial_visibility = true
        end
        entity_count = entity_count + 1
        if ent.type == "pipe" or ent.type == "pipe-to-ground" then
          pipe_count = pipe_count + 1
        end
        local lt, rb = bbox_points(ent)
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
        if vis == "visible" then
          if not first_visible then
            first_visible = {
              ent = ent,
              fb_idx = cur_fb,
              nodes = visible_nodes,
            }
          end
          visible_nodes[#visible_nodes + 1] = { ent = ent, fb_idx = cur_fb }
        end

        -- Endpoint machines (non-pipe fluidbox entities).
        if
          ent.type ~= "pipe" and ent.type ~= "pipe-to-ground"
        then
          if #endpoints >= ENDPOINT_CAP then
            endpoints_truncated = true
          else
            endpoints[#endpoints + 1] = endpoint_row(ent, cur_fb, vis)
          end
        end

        -- Fluidbox pipe connections: enqueue targets, record open ports.
        local conns = pcall_read(function()
          return ent.get_fluid_box_pipe_connections(cur_fb)
        end)
        if type(conns) == "table" then
          for _, conn in pairs(conns) do
            local target = pcall_read(function()
              return conn and conn.target
            end)
            if entity_valid(target) then
              local tpos = pcall_read(function()
                return target.position
              end)
              if tpos then
                local tvis = agent.chunk_visibility(
                  chart_force,
                  surface,
                  chunk_of(tpos),
                  char
                )
                if tvis == "uncharted" then
                  touches_fog = true
                else
                  local t_fb = pcall_read(function()
                    return conn.target_fluidbox_index
                  end)
                  if
                    type(t_fb) ~= "number"
                    or math.floor(t_fb) ~= t_fb
                    or t_fb < 1
                  then
                    t_fb = 1
                  end
                  queue[#queue + 1] = { ent = target, fb_idx = t_fb }
                end
              end
            else
              if #unconnected >= PORT_CAP then
                unconnected_truncated = true
              else
                unconnected[#unconnected + 1] = unconnected_row(ent, conn)
              end
            end
          end
        end
      end
    end
  end

  local fluid = segment_fluid_summary(first_visible)

  local result = {
    kind = "fluid",
    surface = surface.name,
    seed = {
      name = seed.name,
      position = { x = seed.position.x, y = seed.position.y },
      fluidbox_index = fb_idx,
    },
    entity_count = entity_count,
    pipe_count = pipe_count,
    endpoints = endpoints,
    unconnected_ports = unconnected,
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
  if endpoints_truncated then
    result.endpoints_truncated = true
  end
  if unconnected_truncated then
    result.unconnected_ports_truncated = true
  end
  if fluid then
    result.fluid = fluid
  end
  return util.ok_result(result)
end

return trace_network