-- Prototype orientation for get_item placeable rows (#546).
-- Relative geometry is for place.direction=north, mirroring=false.
-- fluid_ports_by_direction rotates (or uses engine positions[]) for N/E/S/W.

local util = require("util")

local placeable_orientation = {}

local CARDINALS = { "north", "east", "south", "west" }

local function map_xy(pos)
  if not pos then
    return nil
  end
  local x = pos.x
  local y = pos.y
  if type(x) ~= "number" or type(y) ~= "number" then
    -- Some Vectors expose [1]/[2] instead of .x/.y.
    x = pos[1]
    y = pos[2]
  end
  if type(x) ~= "number" or type(y) ~= "number" then
    return nil
  end
  return { x = x, y = y }
end

--- Rotate entity-local offset from north-facing to target cardinal (CW, +y south).
local function rotate_offset(pos, cardinal)
  local x = pos.x
  local y = pos.y
  if cardinal == "north" then
    return { x = x, y = y }
  elseif cardinal == "east" then
    return { x = -y, y = x }
  elseif cardinal == "south" then
    return { x = -x, y = -y }
  elseif cardinal == "west" then
    return { x = y, y = -x }
  end
  return nil
end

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

local function connection_type_of(conn)
  local ok, ctype = pcall(function()
    return conn.connection_type
  end)
  if ok and type(ctype) == "string" then
    return ctype
  end
  return nil
end

--- Skip underground/linked — no normal relative place ports.
local function is_normal_connection(conn)
  local ctype = connection_type_of(conn)
  if ctype == "underground" or ctype == "linked" then
    return false
  end
  return true
end

local function flow_direction_of(conn)
  local ok, flow = pcall(function()
    return conn.flow_direction
  end)
  if ok and type(flow) == "string" and flow ~= "" then
    return flow
  end
  return nil
end

local function face_direction_of(conn)
  local ok, dir = pcall(function()
    return conn.direction
  end)
  if not ok then
    return nil
  end
  return util.direction_name(dir)
end

--- Engine positions[1..4] → north/east/south/west when present.
local function positions_by_cardinal(conn)
  local ok, positions = pcall(function()
    return conn.positions
  end)
  if not ok or not positions then
    return nil
  end
  local by = {}
  local any = false
  for i, cardinal in ipairs(CARDINALS) do
    local mapped = map_xy(positions[i])
    if mapped then
      by[cardinal] = mapped
      any = true
    end
  end
  if not any then
    return nil
  end
  return by
end

local function reference_position(conn, by_cardinal)
  if by_cardinal and by_cardinal.north then
    return by_cardinal.north
  end
  -- Fallback: single position field (prototype-time shape; rare at runtime).
  local ok, pos = pcall(function()
    return conn.position
  end)
  if ok then
    return map_xy(pos)
  end
  return nil
end

local function append_port_meta(row, production_type, filter, flow)
  if type(production_type) == "string" then
    row.production_type = production_type
  end
  if type(filter) == "string" then
    row.filter = filter
  end
  if type(flow) == "string" then
    row.flow_direction = flow
  end
end

local function build_fluid_orientation(eproto)
  local ok_boxes, boxes = pcall(function()
    return eproto.fluidbox_prototypes
  end)
  if not ok_boxes or not boxes then
    return nil, nil
  end

  local fluidboxes = {}
  local by_direction = {
    north = {},
    east = {},
    south = {},
    west = {},
  }
  local any_port = false

  for _, fbp in pairs(boxes) do
    if fbp then
      local ok_idx, index = pcall(function()
        return fbp.index
      end)
      if not ok_idx or type(index) ~= "number" then
        index = nil
      end

      local production_type = nil
      local ok_pt, pt = pcall(function()
        return fbp.production_type
      end)
      if ok_pt and type(pt) == "string" and pt ~= "" and pt ~= "none" then
        production_type = pt
      end

      local filter = nil
      local ok_f, f = pcall(function()
        return fbp.filter
      end)
      if ok_f then
        filter = fluid_name_of(f)
      end

      local ok_conns, conns = pcall(function()
        return fbp.pipe_connections
      end)
      local connections = {}
      if ok_conns and conns then
        for _, conn in pairs(conns) do
          if conn and is_normal_connection(conn) then
            local by_card = positions_by_cardinal(conn)
            local ref = reference_position(conn, by_card)
            if ref then
              local flow = flow_direction_of(conn)
              local face = face_direction_of(conn)
              local entry = { position = ref }
              if face then
                entry.direction = face
              end
              if flow then
                entry.flow_direction = flow
              end
              connections[#connections + 1] = entry

              for _, cardinal in ipairs(CARDINALS) do
                local pos = nil
                if by_card and by_card[cardinal] then
                  pos = by_card[cardinal]
                else
                  pos = rotate_offset(ref, cardinal)
                end
                if pos then
                  local port = {
                    box_index = index,
                    position = pos,
                  }
                  append_port_meta(port, production_type, filter, flow)
                  local bucket = by_direction[cardinal]
                  bucket[#bucket + 1] = port
                  any_port = true
                end
              end
            end
          end
        end
      end

      if #connections > 0 and index ~= nil then
        local box = { index = index, connections = connections }
        if production_type then
          box.production_type = production_type
        end
        if filter then
          box.filter = filter
        end
        fluidboxes[#fluidboxes + 1] = box
      end
    end
  end

  if #fluidboxes == 0 then
    fluidboxes = nil
  end
  if not any_port then
    by_direction = nil
  end
  return fluidboxes, by_direction
end

local function build_inserter(eproto)
  local ok_p, pickup = pcall(function()
    return eproto.inserter_pickup_position
  end)
  local ok_d, drop = pcall(function()
    return eproto.inserter_drop_position
  end)
  if not ok_p or not ok_d then
    return nil
  end
  local p = map_xy(pickup)
  local d = map_xy(drop)
  if not p or not d then
    return nil
  end
  return { pickup = p, drop = d }
end

local function build_belt(eproto)
  local ok, speed = pcall(function()
    return eproto.belt_speed
  end)
  if not ok or type(speed) ~= "number" then
    return nil
  end
  return { items_move = "place_direction" }
end

--- Electric-pole supply area + copper connection distance (#550 / #546).
--- JSON keys match prototype / runtime names (no invented alias keys):
---   supply_area_distance ← get_supply_area_distance (radius; tooltip supply area ≈ 2×)
---   maximum_wire_distance ← get_max_wire_distance (tooltip copper connection distance)
--- Two poles connect when distance ≤ min(their maximum_wire_distance) (vanilla copper).
local function build_electric_pole(eproto)
  local ok_type, etype = pcall(function()
    return eproto.type
  end)
  if not ok_type or etype ~= "electric-pole" then
    return nil
  end

  local supply = nil
  local ok_s, sdist = pcall(function()
    return eproto.get_supply_area_distance()
  end)
  if ok_s and type(sdist) == "number" then
    supply = sdist
  end

  local wire = nil
  local ok_w, wdist = pcall(function()
    return eproto.get_max_wire_distance()
  end)
  if ok_w and type(wdist) == "number" and wdist > 0 then
    wire = wdist
  end

  local circuit = nil
  local ok_c, cdist = pcall(function()
    return eproto.get_max_circuit_wire_distance()
  end)
  if ok_c and type(cdist) == "number" and cdist > 0 then
    circuit = cdist
  end

  if supply == nil and wire == nil then
    return nil
  end

  local pole = {}
  if supply ~= nil then
    pole.supply_area_distance = supply
    -- Convenience: square coverage side ≈ tooltip supply area (2 × radius).
    pole.supply_area_span = supply * 2
  end
  if wire ~= nil then
    pole.maximum_wire_distance = wire
  end
  if circuit ~= nil then
    pole.maximum_circuit_wire_distance = circuit
  end
  -- Connection rule for agents (vanilla): poles link when Euclidean distance
  -- between them is ≤ min(maximum_wire_distance of each pole).
  pole.wire_connects_within = "min_maximum_wire_distance"
  return pole
end

--- Build sparse orientation object for a place_result entity prototype, or nil.
function placeable_orientation.build(eproto)
  if not eproto then
    return nil
  end

  local fluidboxes, by_direction = build_fluid_orientation(eproto)
  local inserter = build_inserter(eproto)
  local belt = build_belt(eproto)
  local electric_pole = build_electric_pole(eproto)

  if not fluidboxes and not by_direction and not inserter and not belt and not electric_pole then
    return nil
  end

  local orientation = {
    reference_direction = "north",
    reference_mirroring = false,
  }

  local ok_sd, supports = pcall(function()
    return eproto.supports_direction
  end)
  if ok_sd and type(supports) == "boolean" then
    orientation.supports_direction = supports
  end

  if fluidboxes then
    orientation.fluidboxes = fluidboxes
  end
  if by_direction then
    orientation.fluid_ports_by_direction = by_direction
  end
  if inserter then
    orientation.inserter = inserter
  end
  if belt then
    orientation.belt = belt
  end
  if electric_pole then
    orientation.electric_pole = electric_pole
  end

  return orientation
end

return placeable_orientation
