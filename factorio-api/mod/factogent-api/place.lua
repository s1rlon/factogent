-- Place one entity; spends agent character inventory.
-- After successful create, vacuums footprint item-on-ground into main (#598).
-- Success payload carries unit_number / mirroring / bounding_box / tile dims
-- and live ports + link targets (#732) via observe_entity_detail.

local util = require("util")
local agent = require("agent")
local ground_items = require("ground_items")
local place_cannot_place = require("place_cannot_place")
local observe_entity_detail = require("observe_entity_detail")

local place = {}

-- Item name used to place an entity (first items_to_place_this entry).
local function place_item_for_entity(ename)
  local proto = prototypes.entity[ename]
  if not proto then
    return nil
  end
  local items = proto.items_to_place_this
  if items and #items > 0 and items[1].name then
    return items[1].name, items[1].count or 1
  end
  -- Fallback: many entities share the item name.
  if prototypes.item[ename] then
    return ename, 1
  end
  return nil
end

-- Exported for place_line.lua (#910): the line walk spends the same item.
place.place_item_for_entity = place_item_for_entity

function place.run(args)
  local ename = args.name
  local x = args.x
  local y = args.y
  if type(ename) ~= "string" or ename == "" or type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end

  local direction, direction_name, derr = util.resolve_direction(args.direction)
  if derr then
    return util.err_result(derr)
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  -- Entity ownership force (placement only). Agent character is always force "player".
  local place_force, ferr = util.resolve_force(args.force)
  if ferr then
    return util.err_result(ferr)
  end
  local agent_force, aferr = util.resolve_force("player")
  if aferr then
    return util.err_result(aferr)
  end

  if not prototypes.entity[ename] then
    return util.err_result("unknown entity")
  end

  local character, cerr = agent.ensure_agent_character(surface, agent_force)
  if cerr then
    return util.err_result(cerr)
  end

  local item_name, item_count = place_item_for_entity(ename)
  if not item_name then
    return util.err_result("unknown entity")
  end

  local inv = character.get_main_inventory()
  if not inv or inv.get_item_count(item_name) < item_count then
    return util.err_result("missing items")
  end

  local pos = { x = x, y = y }
  -- Empty-tile place has no entity for can_reach_entity — use build_distance (#198).
  local build_distance = character.prototype.build_distance or 0
  if util.dist2(character.position, pos) > (build_distance * build_distance) then
    return util.err_result("out of range")
  end

  if not surface.can_place_entity({
    name = ename,
    position = pos,
    direction = direction,
    force = place_force,
    build_check_type = defines.build_check_type.manual,
  }) then
    -- Engine boolean reject → classify character / occupied / terrain (#506).
    return util.err_result(
      place_cannot_place.place_error(surface, ename, pos, direction_name, character)
    )
  end

  local removed = inv.remove({ name = item_name, count = item_count })
  if removed < item_count then
    if removed > 0 then
      inv.insert({ name = item_name, count = removed })
    end
    return util.err_result("missing items")
  end

  local entity = surface.create_entity({
    name = ename,
    position = pos,
    direction = direction,
    force = place_force,
  })
  if not entity then
    inv.insert({ name = item_name, count = item_count })
    return util.err_result(
      place_cannot_place.place_error(surface, ename, pos, direction_name, character)
    )
  end

  -- Vanilla hand-place vacuum: collect item-entity piles inside the new collision.
  -- Failed place paths above never reach here. place_preview stays placeability-only.
  if entity.valid then
    ground_items.collect_in_area(surface, inv, entity.bounding_box)
  end

  -- Deliberately NO update_connections() here: on Factorio 2.1.25 the live
  -- #732 run showed it never wires links for script-placed covers
  -- (drop_target stayed nil 10+ min after a cover landed on the drop tile),
  -- and calling it on a drill whose drop tile holds a script-created entity
  -- corrupted the server (every LuaEntity write method then failed
  -- "bad self"). Target-first link wiring stays an open planner question.

  storage.agent_character_position = { x = character.position.x, y = character.position.y }
  util.flog("place name=" .. ename .. " x=" .. tostring(x) .. " y=" .. tostring(y))
  local payload = {
    name = entity.name,
    position = { x = entity.position.x, y = entity.position.y },
    direction = direction_name,
  }
  -- Placement metadata (#732): unit_number, mirroring, tile dims.
  if type(entity.unit_number) == "number" then
    payload.unit_number = entity.unit_number
  end
  local ok_mir, mir = pcall(function()
    return entity.mirroring
  end)
  if ok_mir and type(mir) == "boolean" then
    payload.mirroring = mir
  end
  local ok_tw, tw = pcall(function()
    return entity.tile_width
  end)
  if ok_tw and type(tw) == "number" then
    payload.tile_width = tw
  end
  local ok_th, th = pcall(function()
    return entity.tile_height
  end)
  if ok_th and type(th) == "number" then
    payload.tile_height = th
  end
  -- Live ports / link targets / bounding_box / fluidboxes (#732).
  observe_entity_detail.attach_live_ports(payload, entity)
  return util.ok_result(payload)
end

return place
