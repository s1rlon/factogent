-- Orientation, ports, fluidboxes, footprint, belt_contents, and live
-- link targets (drop_target / pickup_target / belt_neighbours / fluid
-- conn.target; #732) enrichment for observe detail rows (#363 / #354 /
-- #583). Also exports attach_live_ports for place / rotate / flip payloads.
-- Shared filters/paging stay in observe_common.lua. Catalog orientation /
-- boxes / poles come from placeable_orientation (#546 / #550).

local util = require("util")
local placeable_orientation = require("placeable_orientation")
local move_speed_modifiers = require("move_speed_modifiers")

local observe_entity_detail = {}

local function map_position(pos)
  if not pos then
    return nil
  end
  local x = pos.x
  local y = pos.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return nil
  end
  return { x = x, y = y }
end

local function entity_prototype(ent, ghost)
  if ghost then
    local ok_gp, gp = pcall(function()
      return ent.ghost_prototype
    end)
    if ok_gp and gp then
      return gp
    end
    local gname = ent.ghost_name
    if type(gname) == "string" and gname ~= "" then
      return prototypes.entity[gname]
    end
    return nil
  end
  local ok, proto = pcall(function()
    return ent.prototype
  end)
  if ok then
    return proto
  end
  return nil
end

local function production_type_of(proto_or_list)
  if not proto_or_list then
    return nil
  end
  if proto_or_list.production_type ~= nil then
    return proto_or_list.production_type
  end
  -- Merged crafting-machine fluidboxes may return an array of prototypes.
  if type(proto_or_list) == "table" then
    for _, part in pairs(proto_or_list) do
      if part and part.production_type ~= nil then
        return part.production_type
      end
    end
  end
  return nil
end

--- Compact entity link reference (#732): {unit_number?, name, position}.
--- Only when target is a valid LuaEntity; unit_number omitted when nil.
--- Exported for place_preview would_drop_on / would_pickup_from (#733) so
--- observe and preview payloads stay in sync (no parallel pcall chain).
function observe_entity_detail.entity_link_ref(target)
  if not target then
    return nil
  end
  local ok_valid, valid = pcall(function()
    return target.valid
  end)
  if not ok_valid or valid ~= true then
    return nil
  end
  local ok_name, name = pcall(function()
    return target.name
  end)
  if not ok_name or type(name) ~= "string" or name == "" then
    return nil
  end
  local ok_pos, pos = pcall(function()
    return target.position
  end)
  local mapped = ok_pos and map_position(pos)
  if not mapped then
    return nil
  end
  local ref = { name = name, position = mapped }
  local ok_un, un = pcall(function()
    return target.unit_number
  end)
  if ok_un and type(un) == "number" then
    ref.unit_number = un
  end
  return ref
end

local entity_link_ref = observe_entity_detail.entity_link_ref

--- Live LuaEntity link field read (drop_target / pickup_target; #732).
local function entity_link_field(ent, field)
  local ok, target = pcall(function()
    return ent[field]
  end)
  if not ok then
    return nil
  end
  return entity_link_ref(target)
end

--- Belt-family live neighbours (#732): {inputs?, outputs?} of EntityLinkRef.
--- Empty sub-keys are omitted (Lua {} vs [] hazard #592); both empty → nil.
local function belt_neighbours_summary(ent)
  local ok_nb, nb = pcall(function()
    return ent.belt_neighbours
  end)
  if not ok_nb or type(nb) ~= "table" then
    return nil
  end
  local function refs(list)
    local out = {}
    if type(list) == "table" then
      for _, item in pairs(list) do
        local ref = entity_link_ref(item)
        if ref then
          out[#out + 1] = ref
        end
      end
    end
    return out
  end
  local summary = {}
  local inputs = refs(nb.inputs)
  local outputs = refs(nb.outputs)
  if #inputs > 0 then
    summary.inputs = inputs
  end
  if #outputs > 0 then
    summary.outputs = outputs
  end
  if summary.inputs == nil and summary.outputs == nil then
    return nil
  end
  return summary
end

--- Fluid prototype / string → name. Omit when absent (never invent from recipe — #499).
local function fluid_name_of(value)
  if type(value) == "string" and value ~= "" then
    return value
  end
  if value ~= nil then
    local ok, name = pcall(function()
      return value.name
    end)
    if ok and type(name) == "string" and name ~= "" then
      return name
    end
  end
  return nil
end

--- Prototype expected fluid (#500). Walks array-ish merged crafting-machine prototypes.
local function filter_of(proto_or_list)
  if not proto_or_list then
    return nil
  end
  local from_self = fluid_name_of(proto_or_list.filter)
  if from_self then
    return from_self
  end
  if type(proto_or_list) == "table" then
    for _, part in pairs(proto_or_list) do
      if part then
        local name = fluid_name_of(part.filter)
        if name then
          return name
        end
      end
    end
  end
  return nil
end

-- Exported for trace_network (#785) so endpoint rows reuse the same
-- prototype-read chain as observe fluidboxes (no parallel pcall chain).
observe_entity_detail.production_type_of = production_type_of
observe_entity_detail.filter_of = filter_of

--- Optional fallbacks when prototype filter is nil (2.1 entity APIs; legacy fluidbox pcall).
local function locked_or_set_filter(ent, index)
  local ok_ent, ent_filter = pcall(function()
    return ent.get_fluid_filter(index)
  end)
  if ok_ent then
    local name = fluid_name_of(ent_filter)
    if name then
      return name
    end
  end
  local ok_locked, locked = pcall(function()
    return ent.fluidbox.get_locked_fluid(index)
  end)
  if ok_locked then
    local name = fluid_name_of(locked)
    if name then
      return name
    end
  end
  local ok_set, set_filter = pcall(function()
    return ent.fluidbox.get_filter(index)
  end)
  if ok_set then
    if type(set_filter) == "table" then
      return fluid_name_of(set_filter.name)
    end
    return fluid_name_of(set_filter)
  end
  return nil
end

--- Nested box → connections summary (#500). One object per fluid box.
--- `include_live` gates live fluid name/amount; `ghost` suppresses live
--- connection `target` links (#732 — ghosts omit live link fields).
local function fluidbox_summary(ent, include_live, ghost)
  local ok_count, count = pcall(function()
    return ent.fluids_count
  end)
  if not ok_count or type(count) ~= "number" or count < 1 then
    return nil
  end
  local boxes = {}
  for i = 1, count do
    local ok_proto, fbp = pcall(function()
      return ent.get_fluid_box_prototype(i)
    end)
    local production_type = nil
    local filter = nil
    if ok_proto then
      production_type = production_type_of(fbp)
      filter = filter_of(fbp)
    end
    -- Cheap fallbacks only when prototype filter is absent (still no recipe walk).
    if filter == nil then
      filter = locked_or_set_filter(ent, i)
    end

    local fluid_name = nil
    local fluid_amount = nil
    if include_live then
      local ok_fluid, fluid = pcall(function()
        return ent.get_fluid(i)
      end)
      if ok_fluid and fluid and type(fluid.name) == "string" then
        fluid_name = fluid.name
        if type(fluid.amount) == "number" then
          fluid_amount = fluid.amount
        end
      end
    end

    local connections = {}
    local ok_conns, conns = pcall(function()
      return ent.get_fluid_box_pipe_connections(i)
    end)
    if ok_conns and conns then
      for _, conn in pairs(conns) do
        local pos = map_position(conn and conn.position)
        if pos then
          local conn_entry = { position = pos }
          -- Abut / placeable pipe tile (#491 / #502); omit when engine lacks the field.
          local target = map_position(conn and conn.target_position)
          if target then
            conn_entry.target_position = target
          end
          local flow = conn and conn.flow_direction
          if type(flow) == "string" and flow ~= "" then
            conn_entry.flow_direction = flow
          end
          -- Connected fluidbox entity (#732): 2.1 conn.target is LuaEntity?.
          if include_live and not ghost then
            local ok_t, t_target = pcall(function()
              return conn and conn.target
            end)
            if ok_t then
              local tref = entity_link_ref(t_target)
              if tref then
                conn_entry.target = tref
              end
            end
          end
          connections[#connections + 1] = conn_entry
        end
      end
    end

    local has_conns = #connections > 0
    local has_identity = production_type ~= nil or filter ~= nil or fluid_name ~= nil
    if has_conns or has_identity then
      local box = { index = i }
      if type(production_type) == "string" then
        box.production_type = production_type
      end
      if type(filter) == "string" then
        box.filter = filter
      end
      if fluid_name then
        box.name = fluid_name
        if fluid_amount ~= nil then
          box.amount = fluid_amount
        end
      end
      if has_conns then
        box.connections = connections
      end
      boxes[#boxes + 1] = box
    end
  end
  if #boxes == 0 then
    return nil
  end
  return boxes
end

--- Option A (#583): aggregate ItemWithQualityCount rows by name (no quality).
--- Exported for trace_network_belt contents.total aggregation (#786) so
--- belt and observe payloads stay in sync (entity_link_ref precedent #733).
function observe_entity_detail.contents_to_items(contents)
  local by_name = {}
  local order = {}
  if type(contents) ~= "table" then
    return {}
  end
  for _, entry in pairs(contents) do
    if type(entry) == "table" then
      local name = entry.name
      local count = entry.count
      if type(name) == "string" and name ~= "" and type(count) == "number" and count > 0 then
        if by_name[name] == nil then
          by_name[name] = 0
          order[#order + 1] = name
        end
        by_name[name] = by_name[name] + count
      end
    end
  end
  local items = {}
  for _, name in ipairs(order) do
    items[#items + 1] = { name = name, count = by_name[name] }
  end
  return items
end

local contents_to_items = observe_entity_detail.contents_to_items

--- Type-aware side labels: underground vs secondary share numeric indices.
local function transport_line_side(etype, index)
  local tl = defines.transport_line
  if etype == "underground-belt" then
    if index == tl.left_line then
      return "left"
    end
    if index == tl.right_line then
      return "right"
    end
    if index == tl.left_underground_line then
      return "left_underground"
    end
    if index == tl.right_underground_line then
      return "right_underground"
    end
  elseif etype == "splitter" or etype == "lane-splitter" then
    if index == tl.left_line then
      return "left"
    end
    if index == tl.right_line then
      return "right"
    end
    if index == tl.secondary_left_line then
      return "secondary_left"
    end
    if index == tl.secondary_right_line then
      return "secondary_right"
    end
    if index == tl.left_split_line then
      return "left_split"
    end
    if index == tl.right_split_line then
      return "right_split"
    end
    if index == tl.secondary_left_split_line then
      return "secondary_left_split"
    end
    if index == tl.secondary_right_split_line then
      return "secondary_right_split"
    end
  else
    -- transport-belt / loader / loader-1x1 / linked-belt / …
    if index == tl.left_line then
      return "left"
    end
    if index == tl.right_line then
      return "right"
    end
  end
  return "line_" .. tostring(index)
end

--- Live belt-family transport-line summary (#583). Capability probe via pcall.
local function belt_contents_summary(ent)
  local ok_max, max_idx = pcall(function()
    return ent.get_max_transport_line_index()
  end)
  if not ok_max or type(max_idx) ~= "number" or max_idx < 1 then
    return nil
  end

  local etype = ent.type
  local lanes = {}
  local total_by_name = {}
  local total_order = {}

  for i = 1, max_idx do
    local ok_line, line = pcall(function()
      return ent.get_transport_line(i)
    end)
    if ok_line and line then
      local ok_c, contents = pcall(function()
        return line.get_contents()
      end)
      -- Failed line read → omit that lane (never invent).
      if ok_c then
        local items = contents_to_items(contents)
        lanes[#lanes + 1] = {
          index = i,
          side = transport_line_side(etype, i),
          items = items,
        }
        for _, it in ipairs(items) do
          if total_by_name[it.name] == nil then
            total_by_name[it.name] = 0
            total_order[#total_order + 1] = it.name
          end
          total_by_name[it.name] = total_by_name[it.name] + it.count
        end
      end
    end
  end

  if #lanes == 0 then
    return nil
  end

  local total = {}
  for _, name in ipairs(total_order) do
    total[#total + 1] = { name = name, count = total_by_name[name] }
  end
  return { lanes = lanes, total = total }
end

--- Live port positions after direction + mirroring (#363).
local function attach_port_positions(row, ent)
  local etype = ent.type
  if etype == "inserter" then
    local ok_pick, pick = pcall(function()
      return ent.pickup_position
    end)
    if ok_pick then
      local mapped = map_position(pick)
      if mapped then
        row.pickup_position = mapped
      end
    end
    local ok_drop, drop = pcall(function()
      return ent.drop_position
    end)
    if ok_drop then
      local mapped = map_position(drop)
      if mapped then
        row.drop_position = mapped
      end
    end
  elseif etype == "mining-drill" then
    local ok_drop, drop = pcall(function()
      return ent.drop_position
    end)
    if ok_drop then
      local mapped = map_position(drop)
      if mapped then
        row.drop_position = mapped
      end
    end
  end
end

--- Engine-computed live link targets (#732): drop_target /
--- drop_target_kind / pickup_target / belt_neighbours. Callers gate on
--- live non-ghost + visible (place/rotate/flip are build-reach ⇒ live).
local function attach_live_links(row, ent)
  local etype = ent.type
  if etype == "inserter" or etype == "mining-drill" then
    local ok_drop, drop = pcall(function()
      return ent.drop_position
    end)
    local drop_pos = ok_drop and map_position(drop)
    local dt = entity_link_field(ent, "drop_target")
    if dt then
      row.drop_target = dt
      row.drop_target_kind = "entity"
    elseif drop_pos then
      -- Ground-spill is explicit so agents never confuse a missing key
      -- with "not a drill" (#732 contract).
      row.drop_target_kind = "ground"
    end
    if etype == "inserter" then
      local pt = entity_link_field(ent, "pickup_target")
      if pt then
        row.pickup_target = pt
      end
    end
  end
  local neighbours = belt_neighbours_summary(ent)
  if neighbours then
    row.belt_neighbours = neighbours
  end
end

--- Attach live ports, engine link targets, world bounding_box, and
--- fluidboxes to a payload (#732). Shared by place / rotate / flip so
--- they never duplicate port/link extraction.
function observe_entity_detail.attach_live_ports(row, ent)
  local ok_bb, bb = pcall(function()
    return ent.bounding_box
  end)
  if ok_bb and bb then
    local left_top = map_position(bb.left_top)
    local right_bottom = map_position(bb.right_bottom)
    if left_top and right_bottom then
      row.bounding_box = {
        left_top = left_top,
        right_bottom = right_bottom,
      }
    end
  end
  attach_port_positions(row, ent)
  attach_live_links(row, ent)
  local fluids = fluidbox_summary(ent, true, false)
  if fluids then
    row.fluidboxes = fluids
  end
end

--- Mutate an observe detail row with orientation / ports / fluids / footprint.
--- Optional visibility ("visible" default | "charted") omits live transient
--- fields (fluid name/amount, ground stack, belt_contents) under map fog (#66).
function observe_entity_detail.enrich(row, ent, ghost, visibility)
  local is_charted = visibility == "charted"
  local etype = ent.type
  -- Orientation: Factorio 2.1 string direction + mirroring (#363).
  local supports = false
  local ok_sup, sup = pcall(function()
    return ent.supports_direction
  end)
  if ok_sup and sup == true then
    supports = true
  end
  if supports then
    local dname = util.direction_name(ent.direction)
    if dname then
      row.direction = dname
    end
    local ok_mir, mir = pcall(function()
      return ent.mirroring
    end)
    if ok_mir and type(mir) == "boolean" then
      row.mirroring = mir
    end
  end

  -- Ports: live engine positions after direction + mirroring (#363).
  attach_port_positions(row, ent)

  local fluids = fluidbox_summary(ent, not is_charted, ghost)
  if fluids then
    row.fluidboxes = fluids
  end

  -- Footprint (#354): prefer live entity dims (direction-aware); else prototype.
  local proto = entity_prototype(ent, ghost)
  local tw, th
  local ok_tw, live_tw = pcall(function()
    return ent.tile_width
  end)
  local ok_th, live_th = pcall(function()
    return ent.tile_height
  end)
  if ok_tw and ok_th and type(live_tw) == "number" and type(live_th) == "number" then
    tw, th = live_tw, live_th
  else
    tw, th = util.prototype_tile_size(proto)
  end
  if tw ~= nil and th ~= nil then
    row.tile_width = tw
    row.tile_height = th
  end

  -- Same catalog fields as get_item placeables (#550): orientation + boxes.
  -- Boxes rotate only for cardinal live direction (16-way non-cardinal → north
  -- reference; mirroring not applied). Orientation keeps north reference +
  -- fluid_ports_by_direction (agent uses row.direction / live fluidboxes too).
  if proto then
    local orientation = placeable_orientation.build(proto)
    if orientation ~= nil then
      row.orientation = orientation
    end
    local live_dir = row.direction
    local collision_box, selection_box = placeable_orientation.entity_boxes(proto, live_dir)
    if collision_box ~= nil then
      row.collision_box = collision_box
    end
    if selection_box ~= nil then
      row.selection_box = selection_box
    end
  end

  -- Tile-ghost (and tile prototypes) walk-speed modifiers (FAC-301).
  local move_speed = move_speed_modifiers.from_observe(ent, proto, ghost)
  if move_speed ~= nil then
    row.move_speed = move_speed
  end

  if is_charted then
    return
  end

  -- Live engine link targets (#732): visible live entities only; ghosts
  -- omit drop_target / drop_target_kind / pickup_target / belt_neighbours.
  if not ghost then
    attach_live_links(row, ent)
  end

  -- Ground pile stack identity (#575) — before mining, not via get_entity_inventory.
  if etype == "item-entity" then
    local ok_stack, stack = pcall(function()
      return ent.stack
    end)
    if ok_stack and stack then
      local ok_valid, valid = pcall(function()
        return stack.valid_for_read
      end)
      if ok_valid and valid then
        local ok_name, sname = pcall(function()
          return stack.name
        end)
        local ok_count, scount = pcall(function()
          return stack.count
        end)
        if ok_name and type(sname) == "string" and sname ~= ""
          and ok_count and type(scount) == "number"
        then
          local stack_row = { name = sname, count = scount }
          local ok_q, quality = pcall(function()
            return stack.quality
          end)
          if ok_q and quality ~= nil then
            local qname = nil
            if type(quality) == "string" then
              qname = quality
            else
              local ok_qn, n = pcall(function()
                return quality.name
              end)
              if ok_qn and type(n) == "string" then
                qname = n
              end
            end
            if qname and qname ~= "" and qname ~= "normal" then
              stack_row.quality = qname
            end
          end
          row.stack = stack_row
        end
      end
    end
  end

  -- Belt-family transport-line contents (#583 Option A). Ghosts omit the field.
  if not ghost then
    local belt_contents = belt_contents_summary(ent)
    if belt_contents then
      row.belt_contents = belt_contents
    end
  end
end

return observe_entity_detail
