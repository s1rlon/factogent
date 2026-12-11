-- Orientation, ports, fluidboxes, and footprint enrichment for observe detail rows
-- (#363 / #354). Shared filters/paging stay in observe_common.lua.
-- Catalog orientation / boxes / poles come from placeable_orientation (#546 / #550).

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
local function fluidbox_summary(ent)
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
    local ok_fluid, fluid = pcall(function()
      return ent.get_fluid(i)
    end)
    if ok_fluid and fluid and type(fluid.name) == "string" then
      fluid_name = fluid.name
      if type(fluid.amount) == "number" then
        fluid_amount = fluid.amount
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

--- Mutate an observe detail row with orientation / ports / fluids / footprint.
function observe_entity_detail.enrich(row, ent, ghost)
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

  local fluids = fluidbox_summary(ent)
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
end

return observe_entity_detail
