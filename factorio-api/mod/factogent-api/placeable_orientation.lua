-- Shared placeable display: orientation / boxes / poles (#546 / #550).
-- Used by get_item (prototype, reference north) and observe (placed; boxes
-- rotated to live *cardinal* direction only). Relative geometry: +x east, +y south.
-- fluid_ports_by_direction uses engine positions[] or deterministic rotate.
-- Observe boxes ignore mirroring (direction-only); mirrored layouts may disagree
-- with live collision until flip is handled.

local util = require("util")

local placeable_orientation = {}

local CARDINALS = { "north", "east", "south", "west" }
local CARDINAL_SET = {
  north = true,
  east = true,
  south = true,
  west = true,
}

local function is_cardinal(name)
  return type(name) == "string" and CARDINAL_SET[name] == true
end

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

--- Map Lua BoundingBox → {left_top={x,y}, right_bottom={x,y}} (prototype field names).
--- Omit empty {{0,0},{0,0}} boxes.
function placeable_orientation.map_bounding_box(box)
  if not box then
    return nil
  end
  local lt = map_xy(box.left_top)
  local rb = map_xy(box.right_bottom)
  if not lt or not rb then
    -- Short-hand array form {{x1,y1},{x2,y2}}.
    lt = map_xy(box[1])
    rb = map_xy(box[2])
  end
  if not lt or not rb then
    return nil
  end
  if lt.x == 0 and lt.y == 0 and rb.x == 0 and rb.y == 0 then
    return nil
  end
  return { left_top = lt, right_bottom = rb }
end

--- Rotate entity-local offset from north-facing to target cardinal (CW, +y south).
--- Exported for place_preview port projection (#733); nil outside cardinals.
function placeable_orientation.rotate_offset(pos, cardinal)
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

local rotate_offset = placeable_orientation.rotate_offset

local function rotate_box(box, cardinal)
  -- Safe fallback: unknown / non-cardinal / north → leave north-reference box.
  -- Never nil-index: rotate_offset returns nil outside {N,E,S,W}.
  if not box or not is_cardinal(cardinal) or cardinal == "north" then
    return box
  end
  local corners = {
    rotate_offset({ x = box.left_top.x, y = box.left_top.y }, cardinal),
    rotate_offset({ x = box.right_bottom.x, y = box.left_top.y }, cardinal),
    rotate_offset({ x = box.left_top.x, y = box.right_bottom.y }, cardinal),
    rotate_offset({ x = box.right_bottom.x, y = box.right_bottom.y }, cardinal),
  }
  local first = corners[1]
  if not first then
    return box
  end
  local min_x, max_x = first.x, first.x
  local min_y, max_y = first.y, first.y
  for i = 2, #corners do
    local c = corners[i]
    if not c then
      return box
    end
    if c.x < min_x then
      min_x = c.x
    end
    if c.x > max_x then
      max_x = c.x
    end
    if c.y < min_y then
      min_y = c.y
    end
    if c.y > max_y then
      max_y = c.y
    end
  end
  return {
    left_top = { x = min_x, y = min_y },
    right_bottom = { x = max_x, y = max_y },
  }
end

--- Prototype collision_box / selection_box for placeable clearance (#550).
--- When direction_name is a *cardinal* (north/east/south/west), rotate boxes from
--- north into that facing (observe / placed rows). Factorio 2.1 directions are
--- 16-way — non-cardinal live facings (northeast, character, rails, …) leave
--- north-reference boxes (no rotate, no crash). Mirroring is not applied.
--- get_item passes nil → reference north.
function placeable_orientation.entity_boxes(eproto, direction_name)
  if not eproto then
    return nil, nil
  end
  local collision = nil
  local ok_c, cbox = pcall(function()
    return eproto.collision_box
  end)
  if ok_c then
    collision = placeable_orientation.map_bounding_box(cbox)
  end
  local selection = nil
  local ok_s, sbox = pcall(function()
    return eproto.selection_box
  end)
  if ok_s then
    selection = placeable_orientation.map_bounding_box(sbox)
  end
  if is_cardinal(direction_name) and direction_name ~= "north" then
    collision = rotate_box(collision, direction_name)
    selection = rotate_box(selection, direction_name)
  end
  return collision, selection
end

--- Engine offset quantization (#733): Factorio truncates prototype port
--- offset components toward zero to a 1/256 grid when computing drop /
--- pickup positions (live-verified 2.1.25: 0.35→89/256, 1.3→332/256,
--- 1.85→473/256, 1.2→307/256; placed drop_position matches to the last
--- bit). Projected ports must mirror it or exact-equality assertions drift.
local function engine_offset(v)
  if not v then
    return nil
  end
  local function q(n)
    if type(n) ~= "number" then
      return n
    end
    local s = n < 0 and -1 or 1
    return s * math.floor(math.abs(n) * 256) / 256
  end
  return { x = q(v.x), y = q(v.y) }
end

--- North-facing output-drop offset for MiningDrill (#733).
--- `vector_to_place_result` is a Vector (may expose [1]/[2]); nil for other
--- prototypes or on read error (pcall-guarded). Quantized to the engine's
--- 1/256 grid (engine_offset).
function placeable_orientation.drill_drop_offset(eproto)
  if not eproto then
    return nil
  end
  local ok, v = pcall(function()
    return eproto.vector_to_place_result
  end)
  if not ok then
    return nil
  end
  local m = map_xy(v)
  return m and engine_offset(m) or nil
end

--- Grid-snap a request position to the entity's build centre (#733).
--- Engine-verified parity (Factorio 2.1.25): effective tile dims swap on
--- east/west; odd dim → tile centre (`math.floor(v) + 0.5`), even dim →
--- integer (`math.floor(v + 0.5)`); `build_grid_size` > 1 (rails) snaps to
--- its grid instead. Returns the request unchanged when dims are unknown.
function placeable_orientation.snap_position(proto, x, y, direction_name)
  if type(x) ~= "number" or type(y) ~= "number" then
    return { x = x, y = y }
  end
  local tw, th = util.prototype_tile_size(proto)
  if not tw or not th then
    return { x = x, y = y }
  end
  if direction_name == "east" or direction_name == "west" then
    tw, th = th, tw
  end
  local ok_g, g = pcall(function()
    return proto.build_grid_size
  end)
  if ok_g and type(g) == "number" and g > 1 then
    return {
      x = math.floor(x / g + 0.5) * g,
      y = math.floor(y / g + 0.5) * g,
    }
  end
  local sx = (tw % 2 == 1) and (math.floor(x) + 0.5) or math.floor(x + 0.5)
  local sy = (th % 2 == 1) and (math.floor(y) + 0.5) or math.floor(y + 0.5)
  return { x = sx, y = sy }
end

--- World-space bounding box for a would-be placement (#733).
--- Prototype collision_box (entity-local, rotated to the cardinal via
--- entity_boxes) translated by the snapped centre; falls back to the full
--- tile box when the prototype collision box is empty. Mirroring is not
--- applied (vanilla placement starts unmirrored).
function placeable_orientation.world_bounding_box(
  proto, snapped_pos, direction_name
)
  if not proto or not snapped_pos then
    return nil
  end
  local collision = nil
  local ok, box = pcall(function()
    return placeable_orientation.entity_boxes(proto, direction_name)
  end)
  if ok then
    collision = box
  end
  if not collision then
    local tw, th = util.prototype_tile_size(proto)
    if not tw or not th then
      return nil
    end
    if direction_name == "east" or direction_name == "west" then
      tw, th = th, tw
    end
    collision = {
      left_top = { x = -tw / 2, y = -th / 2 },
      right_bottom = { x = tw / 2, y = th / 2 },
    }
  end
  return {
    left_top = {
      x = snapped_pos.x + collision.left_top.x,
      y = snapped_pos.y + collision.left_top.y,
    },
    right_bottom = {
      x = snapped_pos.x + collision.right_bottom.x,
      y = snapped_pos.y + collision.right_bottom.y,
    },
  }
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
  -- Engine quantizes inserter port offsets to 1/256 toward zero (#733):
  -- placed drop_position = position + q(inserter_drop_position) rotated.
  return { pickup = engine_offset(p), drop = engine_offset(d) }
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
