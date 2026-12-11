-- Orientation, ports, fluidboxes, and footprint enrichment for observe detail rows
-- (#363 / #354). Shared filters/paging stay in observe_common.lua.

local util = require("util")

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

--- Compact orientation-aware fluid-box summary. Omit when empty / unavailable.
local function fluidbox_summary(ent)
  local ok_count, count = pcall(function()
    return ent.fluids_count
  end)
  if not ok_count or type(count) ~= "number" or count < 1 then
    return nil
  end
  local rows = {}
  for i = 1, count do
    local ok_proto, fbp = pcall(function()
      return ent.get_fluid_box_prototype(i)
    end)
    local production_type = nil
    if ok_proto then
      production_type = production_type_of(fbp)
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

    local ok_conns, conns = pcall(function()
      return ent.get_fluid_box_pipe_connections(i)
    end)
    local emitted = false
    if ok_conns and conns then
      for _, conn in pairs(conns) do
        local pos = map_position(conn and conn.position)
        if pos then
          local entry = { index = i, position = pos }
          -- Abut / placeable pipe tile (#491); omit when engine lacks the field.
          local target = map_position(conn and conn.target_position)
          if target then
            entry.target_position = target
          end
          if type(production_type) == "string" then
            entry.production_type = production_type
          end
          if fluid_name then
            entry.name = fluid_name
            if fluid_amount ~= nil then
              entry.amount = fluid_amount
            end
          end
          rows[#rows + 1] = entry
          emitted = true
        end
      end
    end
    if not emitted then
      -- Box with no pipe connections still reported when fluid or production_type known.
      if production_type ~= nil or fluid_name ~= nil then
        local entry = { index = i }
        if type(production_type) == "string" then
          entry.production_type = production_type
        end
        if fluid_name then
          entry.name = fluid_name
          if fluid_amount ~= nil then
            entry.amount = fluid_amount
          end
        end
        rows[#rows + 1] = entry
      end
    end
  end
  if #rows == 0 then
    return nil
  end
  return rows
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
    tw, th = util.prototype_tile_size(entity_prototype(ent, ghost))
  end
  if tw ~= nil and th ~= nil then
    row.tile_width = tw
    row.tile_height = th
  end
end

return observe_entity_detail
