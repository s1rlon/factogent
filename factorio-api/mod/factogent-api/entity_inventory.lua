-- Machine inventory insert / take / read for player-force entities.
-- Writes (insert/take): hand-reach on the entity's surface; keys fuel /
-- input / output only (module WRITES stay #163).
-- Read (get / read_all): live-visible FoW gate (#559 / #66) — no reach;
-- cross-surface OK. read_all covers fuel / input / output / module (#771):
-- module READS via get_module_inventory() so #163 plugs writes in cleanly.

local util = require("util")
local agent = require("agent")

local entity_inventory = {}

local INV_KEY_ORDER = { "fuel", "input", "output" }
-- Read-all key order (#771): adds module via get_module_inventory().
local READ_KEY_ORDER = { "fuel", "input", "output", "module" }

-- defines.inventory numeric constants collide across entity types (chest == fuel == 1;
-- crafter_input == mining_drill_modules == 2; lab_input is distinct). Gate by type.
local CRAFTER_INV_TYPES = {
  ["assembling-machine"] = true,
  ["furnace"] = true,
  ["rocket-silo"] = true,
}

local CHEST_TYPES = {
  ["container"] = true,
  ["logistic-container"] = true,
  ["infinity-container"] = true,
  ["temporary-container"] = true,
  ["linked-container"] = true,
}

local function resolve_machine_inventory(entity, key)
  -- Labs use lab_input only (#229); never crafter_input / fuel / output aliases.
  if entity.type == "lab" then
    if key == "input" then
      return entity.get_inventory(defines.inventory.lab_input)
    end
    if key == "module" then
      -- Labs are module-capable (#771): same pcall-gated read as below.
      local ok, inv = pcall(function()
        return entity.get_module_inventory()
      end)
      if ok then
        return inv
      end
      return nil
    end
    return nil
  end
  if key == "fuel" then
    return entity.get_fuel_inventory()
  end
  if key == "input" then
    if not CRAFTER_INV_TYPES[entity.type] then
      return nil
    end
    return entity.get_inventory(defines.inventory.crafter_input)
  end
  if key == "output" then
    local inv = entity.get_output_inventory()
    if inv then
      return inv
    end
    if CRAFTER_INV_TYPES[entity.type] then
      inv = entity.get_inventory(defines.inventory.crafter_output)
      if inv then
        return inv
      end
    end
    if CHEST_TYPES[entity.type] then
      return entity.get_inventory(defines.inventory.chest)
    end
    return nil
  end
  if key == "module" then
    -- Read-only module access (#771): get_module_inventory() returns
    -- LuaInventory? (nil / engine error on non-module entities) — pcall so
    -- an unsupported type omits the key instead of failing the whole read.
    -- Module WRITES stay #163 (insert/take never accept "module").
    local ok, inv = pcall(function()
      return entity.get_module_inventory()
    end)
    if ok then
      return inv
    end
    return nil
  end
  return nil
end

local function has_any_machine_inventory(entity)
  for _, key in ipairs(INV_KEY_ORDER) do
    if resolve_machine_inventory(entity, key) then
      return true
    end
  end
  return false
end

-- Never a get_entity target unless `name` asks for one.
local NON_BUILDING_CLASS = {
  ["item-entity"] = "pile",
  ["resource"] = "natural",
  ["tree"] = "natural",
}

-- What an entity is to a write aim; nil = ignored (stump, corpse).
local function aim_class(ent)
  if has_any_machine_inventory(ent) then
    return "machine"
  end
  local class = NON_BUILDING_CLASS[ent.type]
  if class then
    return class
  end
  local props = ent.prototype.mineable_properties
  if props and props.minable then
    return "building"
  end
  return nil
end

-- Whole tiles under an entity. The raw boxes are inset, so a 2x2 furnace's
-- own corner would fall outside them.
local function tile_footprint(entity)
  local box = entity.bounding_box
  return math.floor(box.left_top.x),
    math.floor(box.left_top.y),
    math.ceil(box.right_bottom.x),
    math.ceil(box.right_bottom.y)
end

-- All four edges count, so ore under a machine's rim never blocks it.
local function in_footprint(machine, x, y)
  local left, top, right, bottom = tile_footprint(machine)
  return x >= left and x <= right and y >= top and y <= bottom
end

-- The aim's tile is (floor x, floor y): a shared edge or corner belongs to
-- whichever entity owns the tile to its south-east, so ties have one answer.
local function owns_aim_tile(machine, x, y)
  local left, top, right, bottom = tile_footprint(machine)
  return x >= left and x < right and y >= top and y < bottom
end

-- Does the nearest entity of a class veto the machine? (d2 = its squared
-- distance, machine_d2 = the machine's.)
local BLOCKS = {
  building = function(d2, machine_d2, machine, x, y)
    return d2 < machine_d2
      or (d2 == machine_d2 and not owns_aim_tile(machine, x, y))
  end,
  -- Aiming at a pile must never reach a nearby machine and misreport
  -- missing items (#319), not even inside the machine's footprint.
  pile = function(d2, machine_d2)
    return d2 <= machine_d2
  end,
  natural = function(d2, machine_d2, machine, x, y)
    return d2 < machine_d2 and not in_footprint(machine, x, y)
  end,
}
-- Naming order when several blockers are equally near.
local BLOCKER_ORDER = { "building", "pile", "natural" }

-- Is the aim on this entity's tiles (edges included)? nil = it has no known
-- tiles: off the building grid (vehicle, robot, rock, land mine), or turned
-- to a diagonal. A ghost's flag is on ghost_prototype, not on entity-ghost.
-- Not tile_footprint: an offshore pump's rounded box covers its neighbours.
local function covers(ent, x, y)
  local proto = ent.prototype
  if ent.type == "entity-ghost" then
    proto = ent.ghost_prototype
  end
  if proto.has_flag("placeable-off-grid") then
    return nil
  end
  if (ent.bounding_box.orientation or 0) % 0.25 ~= 0 then
    return nil
  end
  local pos = ent.position
  return math.abs(x - pos.x) <= ent.tile_width / 2
    and math.abs(y - pos.y) <= ent.tile_height / 2
end

-- Mine asks whether today's nearest candidate covers the aim (#971).
entity_inventory.covers = covers

--- The one aim scan behind get_entity and the machine-inventory tools (#770).
--- Returns the nearest entity within util.MINE_RADIUS per class, and their
--- squared distances: `target` (get_entity's answer), `machine` (has a
--- fuel/input/output inventory), `building` (minable, no such inventory),
--- `pile` (item-on-ground), `natural` (ore / tree). Third result: is the aim
--- on a building's tiles?
---
--- If it is (#965), machines and buildings that are not under the aim are
--- left out, so they cannot win, tie or veto. One without known tiles stays
--- only while strictly nearer than everything left out. A vehicle exactly
--- tied with the building under the aim goes through the same machine /
--- no-inventory tie rule as any machine (BLOCKS.building), which is why a
--- locomotive beats its own rail.
function entity_inventory.scan_aim(surface, x, y, name_filter)
  local explicit = type(name_filter) == "string" and name_filter ~= ""
  local filter = {
    area = {
      { x - util.MINE_RADIUS, y - util.MINE_RADIUS },
      { x + util.MINE_RADIUS, y + util.MINE_RADIUS },
    },
  }
  if explicit then
    filter.name = name_filter
  end
  local aim = { x = x, y = y }
  local hits, covered = {}, false
  for _, ent in pairs(surface.find_entities_filtered(filter)) do
    if ent.valid and ent.name ~= "character" then
      local hit = {
        ent = ent,
        d2 = util.dist2(ent.position, aim),
        class = aim_class(ent),
        passive = NON_BUILDING_CLASS[ent.type] ~= nil,
      }
      if hit.class and not hit.passive then
        hit.under_aim = covers(ent, x, y)
        covered = covered or hit.under_aim == true
      end
      hits[#hits + 1] = hit
    end
  end

  -- Nearest entity that a building under the aim leaves out: buildings
  -- beside the aim, and entities without a class (stump, corpse, biter).
  local out_d2 = math.huge
  if covered then
    for _, hit in ipairs(hits) do
      if hit.under_aim == false or not hit.class then
        out_d2 = math.min(out_d2, hit.d2)
      end
    end
  end

  local near, near_d2 = {}, {}
  local function keep(class, hit)
    if not near[class] or hit.d2 < near_d2[class] then
      near[class] = hit.ent
      near_d2[class] = hit.d2
    end
  end
  for _, hit in ipairs(hits) do
    if hit.passive or hit.under_aim or hit.d2 < out_d2 then
      if explicit or not hit.passive then
        keep("target", hit)
      end
      if hit.class then
        keep(hit.class, hit)
      end
    end
  end
  if
    covered
    and near.machine
    and near.building
    and near_d2.machine == near_d2.building
  then
    local d2 = near_d2.machine
    local blocked = BLOCKS.building(d2, d2, near.machine, x, y)
    near.target = blocked and near.building or near.machine
  end
  return near, near_d2, covered
end

--- Machine an insert / take / set_recipe / inventory read aims at.
--- Returns machine, or nil plus the nearest entity that blocked it (if any).
function entity_inventory.find_entity_target(surface, x, y, name_filter)
  local near, near_d2, covered =
    entity_inventory.scan_aim(surface, x, y, name_filter)
  local machine = near.machine
  local blocker, blocker_d2
  for _, class in ipairs(BLOCKER_ORDER) do
    local d2 = near_d2[class]
    if
      d2
      and (not blocker_d2 or d2 < blocker_d2)
      and (not machine or BLOCKS[class](d2, near_d2.machine, machine, x, y))
    then
      blocker = near[class]
      blocker_d2 = d2
    end
  end
  if blocker then
    -- Ore under a building is not what the aim is at: name the building.
    if covered and blocker == near.natural then
      blocker = near.target
    end
    return nil, blocker
  end
  return machine
end

--- True when the chunk of (x, y) is uncharted (#966). Callers check
--- the seed before lookup and the entity centre before wrong force.
function entity_inventory.aim_uncharted(force, surface, x, y)
  local chunk = {
    x = math.floor(x / 32),
    y = math.floor(y / 32),
  }
  return agent.chunk_visibility(force, surface, chunk) == "uncharted"
end

--- Error text for a failed find_entity_target. Names the blocker only in
--- live vision, so a far aim cannot reveal entities under fog (#66).
function entity_inventory.no_entity_error(force, surface, blocker)
  if blocker then
    local chunk = {
      x = math.floor(blocker.position.x / 32),
      y = math.floor(blocker.position.y / 32),
    }
    if agent.chunk_visibility(force, surface, chunk) == "visible" then
      return "no entity (nearest: " .. blocker.name .. ")"
    end
  end
  return "no entity"
end

local function parse_xy_name_surface(args)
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
  return {
    x = x,
    y = y,
    name_filter = name_filter,
    surface = surface,
  }, nil
end

-- Explicit count only (nil = omitted). Shared validation for insert/take.
local function parse_explicit_count(args)
  local count = args.count
  if count == nil then
    return nil, nil
  end
  if type(count) ~= "number" then
    return nil, "bad arguments"
  end
  count = math.floor(count)
  if count < 1 or count > util.ENTITY_INV_COUNT_MAX then
    return nil, "bad arguments"
  end
  return count, nil
end

-- Write path: character on entity surface + can_reach_entity.
local function resolve_character_and_entity(args, spawn)
  local parsed, perr = parse_xy_name_surface(args)
  if perr then
    return nil, perr
  end

  local force, ferr = util.resolve_force("player")
  if ferr then
    return nil, ferr
  end

  local character
  if spawn then
    local c, cerr = agent.ensure_agent_character(parsed.surface, force)
    if cerr then
      return nil, cerr
    end
    character = c
  else
    character = agent.find_agent_character(parsed.surface, force)
    if not character or not character.valid then
      return nil, "no agent character"
    end
  end

  -- Fail closed on the SEED chunk before lookup (#966).
  if entity_inventory.aim_uncharted(
    force, parsed.surface, parsed.x, parsed.y
  ) then
    return nil, "uncharted"
  end

  local entity, blocker = entity_inventory.find_entity_target(
    parsed.surface,
    parsed.x,
    parsed.y,
    parsed.name_filter
  )
  if not entity then
    return nil,
      entity_inventory.no_entity_error(force, parsed.surface, blocker)
  end

  -- Aim box can cross a chunk edge: re-gate the entity's own chunk
  -- before wrong force / reach.
  if entity_inventory.aim_uncharted(
    force, parsed.surface, entity.position.x, entity.position.y
  ) then
    return nil, "uncharted"
  end

  if entity.force ~= character.force then
    return nil, "wrong force"
  end

  if not character.can_reach_entity(entity) then
    return nil, "out of range"
  end

  return {
    character = character,
    entity = entity,
  }, nil
end

-- Read path (#559 / #66): 3-tier live-vision gate. Never spawn; no reach;
-- character surface may differ (spaceships / other planets).
local function resolve_charted_entity(args)
  local parsed, perr = parse_xy_name_surface(args)
  if perr then
    return nil, perr
  end

  local force, ferr = util.resolve_force("player")
  if ferr then
    return nil, ferr
  end

  -- Fail closed on the SEED chunk before lookup (#966).
  if entity_inventory.aim_uncharted(
    force, parsed.surface, parsed.x, parsed.y
  ) then
    return nil, "uncharted"
  end

  local entity, blocker = entity_inventory.find_entity_target(
    parsed.surface,
    parsed.x,
    parsed.y,
    parsed.name_filter
  )
  if not entity then
    return nil,
      entity_inventory.no_entity_error(force, parsed.surface, blocker)
  end

  -- Aim box can cross a chunk edge: re-gate the entity's own chunk
  -- before wrong force. Charted fog still returns not visible.
  if entity_inventory.aim_uncharted(
    force, parsed.surface, entity.position.x, entity.position.y
  ) then
    return nil, "uncharted"
  end

  if entity.force ~= force then
    return nil, "wrong force"
  end

  local chunk = {
    x = math.floor(entity.position.x / 32),
    y = math.floor(entity.position.y / 32),
  }
  local vis = agent.chunk_visibility(force, parsed.surface, chunk)
  if vis ~= "visible" then
    return nil, "not visible"
  end

  return {
    entity = entity,
  }, nil
end

local function success_payload(entity, inventory_key, item, count)
  return {
    name = entity.name,
    position = { x = entity.position.x, y = entity.position.y },
    unit_number = entity.unit_number,
    inventory = inventory_key,
    item = item,
    count = count,
  }
end

function entity_inventory.insert(args)
  local item = args.item
  local inv_key = args.inventory
  if type(item) ~= "string" or item == "" or type(inv_key) ~= "string" then
    return util.err_result("bad arguments")
  end
  if inv_key ~= "fuel" and inv_key ~= "input" and inv_key ~= "output" then
    return util.err_result("bad arguments")
  end

  -- Omit count → fill the machine to capacity from character main (#880,
  -- vanilla quick-insert): partial fills are kept, remainder stays in hand.
  -- Explicit count keeps all-or-nothing (#196).
  local count, cerr = parse_explicit_count(args)
  if cerr then
    return util.err_result(cerr)
  end

  local ctx, rerr = resolve_character_and_entity(args, true)
  if rerr then
    return util.err_result(rerr)
  end

  local inv = resolve_machine_inventory(ctx.entity, inv_key)
  if not inv then
    return util.err_result("no inventory")
  end

  -- Crafter output is take-only (#208): direct LuaInventory.insert bypasses
  -- crafting-machine product routing and can jam furnaces with fuel/ore.
  if inv_key == "output" and CRAFTER_INV_TYPES[ctx.entity.type] then
    return util.err_result("cannot insert")
  end

  local main = ctx.character.get_main_inventory()
  if not main then
    return util.err_result("missing items")
  end

  local available = main.get_item_count(item)
  local no_count = count == nil
  if no_count then
    if available < 1 then
      return util.err_result("missing items")
    end
    -- No 1000 cap on the no-count request (#880): machine capacity is the
    -- limit; whatever does not fit comes back to main below.
    count = available
  elseif available < count then
    return util.err_result("missing items")
  end

  local removed = main.remove({ name = item, count = count })
  if removed < count then
    if removed > 0 then
      main.insert({ name = item, count = removed })
    end
    return util.err_result("missing items")
  end

  local inserted = inv.insert({ name = item, count = count })
  if no_count then
    -- No-count = fill-to-capacity (#880, vanilla quick-insert): keep the
    -- partial fill, return the remainder to main. Zero free capacity →
    -- full rollback + cannot insert (same error vocabulary as before).
    if inserted == 0 then
      main.insert({ name = item, count = count })
      return util.err_result("cannot insert")
    end
    local remainder = count - inserted
    if remainder > 0 then
      main.insert({ name = item, count = remainder })
    end
    util.flog(
      "insert name="
        .. ctx.entity.name
        .. " inv="
        .. inv_key
        .. " item="
        .. item
        .. " count="
        .. tostring(inserted)
        .. " remainder="
        .. tostring(remainder)
    )
    return util.ok_result(
      success_payload(ctx.entity, inv_key, item, inserted)
    )
  end
  if inserted < count then
    -- All-or-nothing (#196): undo any partial machine insert, then fully
    -- restore character main to the pre-transfer count.
    if inserted > 0 then
      inv.remove({ name = item, count = inserted })
    end
    main.insert({ name = item, count = count })
    return util.err_result("cannot insert")
  end

  util.flog(
    "insert name="
      .. ctx.entity.name
      .. " inv="
      .. inv_key
      .. " item="
      .. item
      .. " count="
      .. tostring(count)
  )
  return util.ok_result(success_payload(ctx.entity, inv_key, item, count))
end

function entity_inventory.take(args)
  local item = args.item
  local inv_key = args.inventory
  if type(item) ~= "string" or item == "" or type(inv_key) ~= "string" then
    return util.err_result("bad arguments")
  end
  if inv_key ~= "fuel" and inv_key ~= "input" and inv_key ~= "output" then
    return util.err_result("bad arguments")
  end

  -- Omit count → take all available of item in this inventory (#523), capped
  -- at ENTITY_INV_COUNT_MAX. Explicit count keeps all-or-nothing (#196).
  local count, cerr = parse_explicit_count(args)
  if cerr then
    return util.err_result(cerr)
  end

  local ctx, rerr = resolve_character_and_entity(args, true)
  if rerr then
    return util.err_result(rerr)
  end

  local inv = resolve_machine_inventory(ctx.entity, inv_key)
  if not inv then
    return util.err_result("no inventory")
  end

  local available = inv.get_item_count(item)
  if count == nil then
    if available < 1 then
      return util.err_result("missing items")
    end
    count = available
    if count > util.ENTITY_INV_COUNT_MAX then
      count = util.ENTITY_INV_COUNT_MAX
    end
  elseif available < count then
    return util.err_result("missing items")
  end

  local main = ctx.character.get_main_inventory()
  if not main then
    return util.err_result("cannot insert")
  end

  local removed = inv.remove({ name = item, count = count })
  if removed < count then
    if removed > 0 then
      inv.insert({ name = item, count = removed })
    end
    return util.err_result("missing items")
  end

  local inserted = main.insert({ name = item, count = count })
  if inserted < count then
    -- All-or-nothing (#196): undo any partial character insert, then fully
    -- restore the machine inventory to the pre-transfer count.
    if inserted > 0 then
      main.remove({ name = item, count = inserted })
    end
    inv.insert({ name = item, count = count })
    return util.err_result("cannot insert")
  end

  util.flog(
    "take name="
      .. ctx.entity.name
      .. " inv="
      .. inv_key
      .. " item="
      .. item
      .. " count="
      .. tostring(count)
  )
  return util.ok_result(success_payload(ctx.entity, inv_key, item, count))
end

--- Shared inventory read (#771): every present inventory among
--- fuel / input / output / module → completeness object
--- (util.inventory_contents). Empty table when the entity has none
--- (belts / pipes) — callers omit the key. Module is READ-only here;
--- insert/take writes stay fuel/input/output (#163 owns module writes).
function entity_inventory.read_all(entity)
  local inventories = {}
  for _, key in ipairs(READ_KEY_ORDER) do
    local inv = resolve_machine_inventory(entity, key)
    if inv then
      inventories[key] = util.inventory_contents(inv)
    end
  end
  return inventories
end

function entity_inventory.get(args)
  local ctx, rerr = resolve_charted_entity(args)
  if rerr then
    return util.err_result(rerr)
  end

  local inventories = entity_inventory.read_all(ctx.entity)
  if not next(inventories) then
    return util.err_result("no inventory")
  end

  util.flog(
    "get_entity_inventory name="
      .. ctx.entity.name
      .. " unit="
      .. tostring(ctx.entity.unit_number)
  )
  return util.ok_result({
    name = ctx.entity.name,
    position = { x = ctx.entity.position.x, y = ctx.entity.position.y },
    unit_number = ctx.entity.unit_number,
    inventories = inventories,
  })
end

return entity_inventory
