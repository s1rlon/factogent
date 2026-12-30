-- Place one entity; spends agent character inventory.
-- After successful create, vacuums footprint item-on-ground into main (#598).
-- Success payload carries unit_number / mirroring / bounding_box / tile dims
-- and live ports + link targets (#732) via observe_entity_detail.
-- Optional fast_replace (#988): engine can_fast_replace + create_entity
-- {fast_replace=true, spill=true} with exact item conservation.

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

local SKIP_REPLACE_TYPES = {
  character = true,
  ["item-entity"] = true,
  ["entity-ghost"] = true,
  ["tile-ghost"] = true,
  resource = true,
  corpse = true,
}

local function box_contains(bb, pos)
  if not bb or not bb.left_top or not bb.right_bottom then
    return false
  end
  return pos.x >= bb.left_top.x
    and pos.x < bb.right_bottom.x
    and pos.y >= bb.left_top.y
    and pos.y < bb.right_bottom.y
end

-- Occupant actually being replaced at pos. A radius search can
-- return a neighbor first (live: inserter beside a belt).
local function find_replace_target(surface, pos, force)
  local area = {
    left_top = { x = pos.x - 0.01, y = pos.y - 0.01 },
    right_bottom = { x = pos.x + 0.01, y = pos.y + 0.01 },
  }
  local ents = surface.find_entities_filtered({
    area = area,
    force = force,
  })
  local best = nil
  local best_d2 = nil
  for _, ent in pairs(ents) do
    if ent.valid and not SKIP_REPLACE_TYPES[ent.type] then
      local ok_bb, bb = pcall(function()
        return ent.bounding_box
      end)
      if ok_bb and box_contains(bb, pos) then
        local dx = ent.position.x - pos.x
        local dy = ent.position.y - pos.y
        local d2 = dx * dx + dy * dy
        if best_d2 == nil or d2 < best_d2 then
          best = ent
          best_d2 = d2
        end
      end
    end
  end
  return best
end

local function expand_box(bb, pad)
  pad = pad or 0.5
  return {
    left_top = {
      x = bb.left_top.x - pad,
      y = bb.left_top.y - pad,
    },
    right_bottom = {
      x = bb.right_bottom.x + pad,
      y = bb.right_bottom.y + pad,
    },
  }
end

local function quality_name(ent)
  local ok, q = pcall(function()
    return ent.quality
  end)
  if ok and q and type(q.name) == "string" then
    return q.name
  end
  return "normal"
end

local function stack_id(name, count, quality)
  if quality and quality ~= "normal" then
    return { name = name, count = count, quality = quality }
  end
  return { name = name, count = count }
end

local function inv_count(inv, name, quality)
  if quality and quality ~= "normal" then
    return inv.get_item_count({ name = name, quality = quality })
  end
  return inv.get_item_count(name)
end

-- Refund the replaced building item only for the shortfall after
-- spill+vacuum (or a character-deposit path). Never double-refund.
local function conserve_replaced_item(
  inv, old_item_name, old_item_count, old_quality,
  old_before, spent_name, spent_count
)
  if not old_item_name or not inv then
    return
  end
  local expect = old_before + old_item_count
  if spent_name == old_item_name then
    expect = old_before - spent_count + old_item_count
  end
  local have = inv_count(inv, old_item_name, old_quality)
  if have < expect then
    inv.insert(stack_id(
      old_item_name, expect - have, old_quality
    ))
  end
end

local function attach_place_payload(payload, entity, direction_name)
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
  observe_entity_detail.attach_live_ports(payload, entity)
  payload.direction = direction_name
end

function place.run(args)
  local ename = args.name
  local x = args.x
  local y = args.y
  if type(ename) ~= "string" or ename == "" or type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end

  local want_fast = false
  if args.fast_replace ~= nil then
    if type(args.fast_replace) ~= "boolean" then
      return util.err_result("bad arguments")
    end
    want_fast = args.fast_replace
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

  local entity = nil
  local fast_replaced = false
  local replaced_name = nil

  if want_fast then
    local ok_cfr, can_fr = pcall(function()
      return surface.can_fast_replace({
        name = ename,
        position = pos,
        direction = direction,
        force = place_force,
      })
    end)
    if ok_cfr and can_fr then
      local old_ent = find_replace_target(surface, pos, place_force)
      local old_name = nil
      local old_item_name = nil
      local old_item_count = 1
      local old_quality = "normal"
      local old_before = 0
      if old_ent and old_ent.valid then
        old_name = old_ent.name
        old_item_name, old_item_count =
          place_item_for_entity(old_name)
        old_item_count = old_item_count or 1
        old_quality = quality_name(old_ent)
        if old_item_name then
          old_before = inv_count(inv, old_item_name, old_quality)
        end
      end

      local removed = inv.remove({ name = item_name, count = item_count })
      if removed < item_count then
        if removed > 0 then
          inv.insert({ name = item_name, count = removed })
        end
        return util.err_result("missing items")
      end

      entity = surface.create_entity({
        name = ename,
        position = pos,
        direction = direction,
        force = place_force,
        fast_replace = true,
        spill = true,
      })
      if not entity then
        inv.insert({ name = item_name, count = item_count })
        return util.err_result(
          place_cannot_place.place_error(
            surface, ename, pos, direction_name, character
          )
        )
      end
      fast_replaced = true
      replaced_name = old_name

      if entity.valid then
        local box = entity.bounding_box
        if box then
          ground_items.collect_in_area(
            surface, inv, expand_box(box, 0.5)
          )
        end
        conserve_replaced_item(
          inv, old_item_name, old_item_count, old_quality,
          old_before, item_name, item_count
        )
      end
    end
  end

  if not entity then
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

    entity = surface.create_entity({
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
  if fast_replaced then
    payload.fast_replaced = true
    if replaced_name then
      payload.replaced_name = replaced_name
    end
  end
  attach_place_payload(payload, entity, direction_name)
  return util.ok_result(payload)
end

return place
