-- Post-place rotate + flip for reachable player-force entities (#501).
-- Absolute direction/mirroring xor relative entity.rotate / entity.flip.
-- Not inventory-gated — belts / pipe-to-ground / boilers are valid targets.
-- Success payload carries bounding_box + live ports / link targets (#732).

local util = require("util")
local agent = require("agent")
local observe_entity_detail = require("observe_entity_detail")

local rotate_flip = {}

local function is_ground_collectible(ent)
  -- Match insert's pile/resource/tree skip without the inventory gate (#501).
  if not ent.valid then
    return false
  end
  return ent.type == "resource" or ent.type == "item-entity" or ent.type == "tree"
end

--- Nearest orientable entity at/near aim (no machine-inventory gate).
function rotate_flip.find_orient_target(surface, x, y, name_filter)
  local area = {
    { x - util.MINE_RADIUS, y - util.MINE_RADIUS },
    { x + util.MINE_RADIUS, y + util.MINE_RADIUS },
  }
  local filter = { area = area }
  if name_filter and name_filter ~= "" then
    filter.name = name_filter
  end
  local ents = surface.find_entities_filtered(filter)
  local best
  local best_d2
  for _, ent in pairs(ents) do
    if ent.valid and ent.name ~= "character" and not is_ground_collectible(ent) then
      local dx = ent.position.x - x
      local dy = ent.position.y - y
      local d2 = dx * dx + dy * dy
      if not best_d2 or d2 < best_d2 then
        best = ent
        best_d2 = d2
      end
    end
  end
  return best
end

local function live_direction_name(entity)
  local ok, value = pcall(function()
    return entity.direction
  end)
  if not ok then
    return nil
  end
  return util.direction_name(value)
end

local function live_mirroring(entity)
  local ok, mir = pcall(function()
    return entity.mirroring
  end)
  if ok and type(mir) == "boolean" then
    return mir
  end
  return false
end

local function success_payload(entity)
  local payload = {
    name = entity.name,
    position = { x = entity.position.x, y = entity.position.y },
    unit_number = entity.unit_number,
    direction = live_direction_name(entity),
    mirroring = live_mirroring(entity),
  }
  -- Reoriented world bounds + live ports / link targets / fluidboxes (#732).
  observe_entity_detail.attach_live_ports(payload, entity)
  return payload
end

local function resolve_target(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return nil, "bad arguments"
  end

  local name_filter = args.name
  if name_filter ~= nil and type(name_filter) ~= "string" then
    return nil, "bad arguments"
  end

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return nil, serr
  end

  local force, ferr = util.resolve_force("player")
  if ferr then
    return nil, ferr
  end

  local character, cerr = agent.ensure_agent_character(surface, force)
  if cerr then
    return nil, cerr
  end

  local entity = rotate_flip.find_orient_target(surface, x, y, name_filter)
  if not entity then
    return nil, "no entity"
  end

  if entity.force ~= character.force then
    return nil, "wrong force"
  end

  if not character.can_reach_entity(entity) then
    return nil, "out of range"
  end

  return entity, nil
end

function rotate_flip.rotate(args)
  local has_direction = args.direction ~= nil
  local has_reverse = args.reverse ~= nil

  if has_direction and has_reverse then
    return util.err_result("bad arguments")
  end

  if has_direction then
    if type(args.direction) ~= "string" or args.direction == "" then
      return util.err_result("bad arguments")
    end
  end

  if has_reverse and type(args.reverse) ~= "boolean" then
    return util.err_result("bad arguments")
  end

  local entity, err = resolve_target(args)
  if err then
    return util.err_result(err)
  end

  if has_direction then
    local direction, direction_name, derr = util.resolve_direction(args.direction)
    if derr then
      return util.err_result(derr)
    end
    local ok_set, set_err = pcall(function()
      entity.direction = direction
    end)
    if not ok_set then
      util.flog("rotate absolute pcall: " .. tostring(set_err))
      return util.err_result("cannot rotate")
    end
    local after = live_direction_name(entity)
    if after ~= direction_name then
      return util.err_result("cannot rotate")
    end
    util.flog(
      "rotate absolute dir="
        .. tostring(direction_name)
        .. " name="
        .. entity.name
        .. " unit="
        .. tostring(entity.unit_number)
    )
    return util.ok_result(success_payload(entity))
  end

  local before = live_direction_name(entity)
  local reverse = false
  if has_reverse then
    reverse = args.reverse
  end
  local ok_rot, rotated_or_err = pcall(function()
    return entity.rotate({ reverse = reverse })
  end)
  if not ok_rot then
    util.flog("rotate relative pcall: " .. tostring(rotated_or_err))
    return util.err_result("cannot rotate")
  end
  if rotated_or_err == false then
    return util.err_result("cannot rotate")
  end
  local after = live_direction_name(entity)
  if after == before then
    return util.err_result("cannot rotate")
  end
  util.flog(
    "rotate relative reverse="
      .. tostring(reverse)
      .. " name="
      .. entity.name
      .. " unit="
      .. tostring(entity.unit_number)
  )
  return util.ok_result(success_payload(entity))
end

function rotate_flip.flip(args)
  local has_mirroring = args.mirroring ~= nil
  local has_horizontal = args.horizontal ~= nil

  if has_mirroring and has_horizontal then
    return util.err_result("bad arguments")
  end

  if not has_mirroring and not has_horizontal then
    return util.err_result("bad arguments")
  end

  if has_mirroring and type(args.mirroring) ~= "boolean" then
    return util.err_result("bad arguments")
  end

  if has_horizontal and type(args.horizontal) ~= "boolean" then
    return util.err_result("bad arguments")
  end

  local entity, err = resolve_target(args)
  if err then
    return util.err_result(err)
  end

  local before_mir = live_mirroring(entity)
  local before_dir = live_direction_name(entity)

  if has_mirroring then
    local want = args.mirroring
    local ok_set, set_err = pcall(function()
      entity.mirroring = want
    end)
    if not ok_set then
      util.flog("flip absolute pcall: " .. tostring(set_err))
      return util.err_result("cannot flip")
    end
    local after_mir = live_mirroring(entity)
    if after_mir ~= want then
      return util.err_result("cannot flip")
    end
    util.flog(
      "flip absolute mirroring="
        .. tostring(want)
        .. " name="
        .. entity.name
        .. " unit="
        .. tostring(entity.unit_number)
    )
    return util.ok_result(success_payload(entity))
  end

  local ok_flip, flipped_or_err = pcall(function()
    return entity.flip({ horizontal = args.horizontal })
  end)
  if not ok_flip then
    util.flog("flip relative pcall: " .. tostring(flipped_or_err))
    return util.err_result("cannot flip")
  end
  if flipped_or_err == false then
    return util.err_result("cannot flip")
  end
  local after_mir = live_mirroring(entity)
  local after_dir = live_direction_name(entity)
  if after_mir == before_mir and after_dir == before_dir then
    return util.err_result("cannot flip")
  end
  util.flog(
    "flip relative horizontal="
      .. tostring(args.horizontal)
      .. " name="
      .. entity.name
      .. " unit="
      .. tostring(entity.unit_number)
  )
  return util.ok_result(success_payload(entity))
end

return rotate_flip
