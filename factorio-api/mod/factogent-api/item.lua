-- Read-only item browser: unlock path + craft/build cost (#258).
-- Never spawns the agent character. Filter booleans use the full producing-recipe
-- set; the per-item recipes[] array is a payload cap only (#264).

local util = require("util")
local placeable_orientation = require("placeable_orientation")
local move_speed_modifiers = require("move_speed_modifiers")
local prototype_stats = require("prototype_stats")

local item = {}

local FILTER_NAMES = {
  unlocked = true,
  locked = true,
  placeable = true,
  ["hand-craftable"] = true,
  fuel = true,
}

local RECIPES_CAP = 8
local LIMIT_DEFAULT = 50
local LIMIT_MAX = 100

local ALLOWED_KEYS = {
  name = true,
  filter = true,
  type = true,
  prefix = true,
  offset = true,
  limit = true,
}

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED_KEYS[key] then
      return false
    end
  end
  return true
end

local function normalize_string_list(raw, allowed_set)
  if raw == nil then
    return nil, nil, nil
  end
  if type(raw) == "string" then
    if raw == "" or (allowed_set and not allowed_set[raw]) then
      return nil, nil, "bad arguments"
    end
    return { [raw] = true }, { raw }, nil
  end
  if type(raw) ~= "table" then
    return nil, nil, "bad arguments"
  end
  local set = {}
  local list = {}
  for _, token in pairs(raw) do
    if type(token) ~= "string" or token == "" or (allowed_set and not allowed_set[token]) then
      return nil, nil, "bad arguments"
    end
    if not set[token] then
      set[token] = true
      list[#list + 1] = token
    end
  end
  if #list == 0 then
    return nil, nil, "bad arguments"
  end
  table.sort(list)
  return set, list, nil
end

local function normalize_filters(raw)
  return normalize_string_list(raw, FILTER_NAMES)
end

local function normalize_types(raw)
  return normalize_string_list(raw, nil)
end

local function has_fluid(entries)
  if not entries then
    return false
  end
  for _, entry in pairs(entries) do
    if entry.type == "fluid" then
      return true
    end
  end
  return false
end

-- Same hand-craft rules as craft.lua, but via default character prototype (#264).
local function is_hand_craftable_recipe(force, recipe_name, proto, char_cats)
  if force.get_hand_crafting_disabled_for_recipe(recipe_name) then
    return false
  end
  if has_fluid(proto.ingredients) or has_fluid(proto.products) then
    return false
  end
  if not char_cats then
    return false
  end
  for cat, _ in pairs(char_cats) do
    if proto.has_category(cat) then
      return true
    end
  end
  return false
end

-- Mirror place.lua place_item_for_entity (items_to_place_this / name fallback).
local function place_cost_for_entity(ename)
  local proto = prototypes.entity[ename]
  if not proto then
    return nil
  end
  local items = proto.items_to_place_this
  if items and #items > 0 and items[1].name then
    return { name = items[1].name, amount = items[1].count or 1 }
  end
  if prototypes.item[ename] then
    return { name = ename, amount = 1 }
  end
  return nil
end

local function deterministic_amount(entry)
  if type(entry.amount) == "number" then
    return entry.amount
  end
  return nil
end

local function named_amounts(entries)
  local out = {}
  if not entries then
    return out
  end
  for _, entry in pairs(entries) do
    local ename = entry.name
    local amount = deterministic_amount(entry)
    if type(ename) == "string" and amount ~= nil then
      out[#out + 1] = { name = ename, amount = amount }
    end
  end
  table.sort(out, function(a, b)
    return a.name < b.name
  end)
  return out
end

local function recipe_produces_item(proto, item_name)
  if not proto.products then
    return false
  end
  for _, prod in pairs(proto.products) do
    if prod.type == "item" and prod.name == item_name then
      return true
    end
  end
  return false
end

local function build_product_index()
  local index = {}
  for rname, proto in pairs(prototypes.recipe) do
    if proto and proto.products then
      for _, prod in pairs(proto.products) do
        if prod.type == "item" and type(prod.name) == "string" then
          local list = index[prod.name]
          if not list then
            list = {}
            index[prod.name] = list
          end
          list[#list + 1] = rname
        end
      end
    end
  end
  return index
end

local function build_unlock_index()
  local index = {}
  for tname, tech in pairs(prototypes.technology) do
    local effects = tech.effects
    if effects then
      for _, effect in pairs(effects) do
        if effect.type == "unlock-recipe" and type(effect.recipe) == "string" then
          local list = index[effect.recipe]
          if not list then
            list = {}
            index[effect.recipe] = list
          end
          list[#list + 1] = tname
        end
      end
    end
  end
  for _, list in pairs(index) do
    table.sort(list)
  end
  return index
end

local function sort_recipe_names(names, item_name)
  table.sort(names, function(a, b)
    local a_eq = a == item_name
    local b_eq = b == item_name
    if a_eq ~= b_eq then
      return a_eq
    end
    return a < b
  end)
end

-- Factorio 2.1: LuaRecipePrototype.category was removed; categories is array[string] (#271).
-- Keep payload key `category` (string): prefer "crafting" via has_category, else lex-first.
local function primary_recipe_category(proto)
  if proto.has_category("crafting") then
    return "crafting"
  end
  local cats = proto.categories
  if not cats or #cats == 0 then
    return nil
  end
  local names = {}
  for i = 1, #cats do
    local cat = cats[i]
    if type(cat) == "string" and cat ~= "" then
      names[#names + 1] = cat
    end
  end
  if #names == 0 then
    return nil
  end
  table.sort(names)
  return names[1]
end

local function recipe_payload_rows(recipe_names, item_name, force, unlock_index)
  local ordered = {}
  for i = 1, #recipe_names do
    ordered[i] = recipe_names[i]
  end
  sort_recipe_names(ordered, item_name)

  local rows = {}
  local n = math.min(#ordered, RECIPES_CAP)
  for i = 1, n do
    local rname = ordered[i]
    local proto = prototypes.recipe[rname]
    if proto then
      local force_recipe = force.recipes[rname]
      local enabled = force_recipe ~= nil and force_recipe.enabled == true
      local unlock_path = unlock_index[rname] or {}
      -- Copy so Lua empty stays a real array after encode helpers.
      local path_copy = {}
      for j = 1, #unlock_path do
        path_copy[j] = unlock_path[j]
      end
      local row = {
        name = rname,
        enabled = enabled,
        category = primary_recipe_category(proto),
        ingredients = named_amounts(proto.ingredients),
        products = named_amounts(proto.products),
        unlock_path = path_copy,
      }
      -- Recipe craft time in seconds at crafting speed 1 (#728).
      local energy = proto.energy
      if type(energy) == "number" then
        row.energy = energy
      end
      rows[#rows + 1] = row
    end
  end
  return rows
end

local function item_flags(recipe_names, force, char_cats)
  local has_any = #recipe_names > 0
  local any_enabled = false
  local any_hand = false
  local all_disabled = has_any
  for i = 1, #recipe_names do
    local rname = recipe_names[i]
    local proto = prototypes.recipe[rname]
    local force_recipe = force.recipes[rname]
    local enabled = force_recipe ~= nil and force_recipe.enabled == true
    if enabled then
      any_enabled = true
      all_disabled = false
    end
    if proto and is_hand_craftable_recipe(force, rname, proto, char_cats) then
      any_hand = true
    end
  end
  return {
    unlocked = any_enabled,
    locked = has_any and all_disabled,
    hand_craftable = any_hand,
  }
end

local function matches_filters(row, filters)
  if filters == nil then
    return true
  end
  if filters.placeable and row.place_result ~= nil then
    return true
  end
  if filters["hand-craftable"] and row.hand_craftable then
    return true
  end
  if filters.unlocked and row.unlocked then
    return true
  end
  if filters.locked and row.locked then
    return true
  end
  if filters.fuel and row.fuel ~= nil then
    return true
  end
  return false
end

-- Sparse fuel catalog (#670): Factorio 2.1 fuel_categories (not 1.1 fuel_category).
local function fuel_categories_list(iproto)
  local cats = iproto.fuel_categories
  if not cats then
    return nil
  end
  local names = {}
  for i = 1, #cats do
    local cat = cats[i]
    if type(cat) == "string" and cat ~= "" then
      names[#names + 1] = cat
    end
  end
  if #names == 0 then
    for cat, enabled in pairs(cats) do
      if type(cat) == "string" and cat ~= "" and enabled then
        names[#names + 1] = cat
      end
    end
  end
  if #names == 0 then
    return nil
  end
  table.sort(names)
  return names
end

local function build_fuel(iproto)
  local value_j = iproto.fuel_value
  if type(value_j) ~= "number" or value_j <= 0 then
    return nil
  end
  local fuel = {
    value_j = value_j,
    value_mj = value_j / 1000000,
  }
  local categories = fuel_categories_list(iproto)
  if categories then
    fuel.categories = categories
  end
  local burnt = iproto.burnt_result
  if burnt and burnt.name then
    fuel.burnt_result = burnt.name
  end
  return fuel
end

local function build_item_row(iname, iproto, force, product_index, unlock_index, char_cats)
  local recipe_names = product_index[iname] or {}
  -- Defensive: only keep recipes that still produce this item.
  local producing = {}
  for i = 1, #recipe_names do
    local rname = recipe_names[i]
    local proto = prototypes.recipe[rname]
    if proto and recipe_produces_item(proto, iname) then
      producing[#producing + 1] = rname
    end
  end

  local flags = item_flags(producing, force, char_cats)
  -- Factorio 2.1: LuaItemPrototype.place_result is LuaEntityPrototype userdata
  -- (not string/table). Peer: force.current_research and force.current_research.name.
  local place_result = iproto.place_result
  local place_result_name = place_result and place_result.name or nil

  local place_cost = nil
  local place_result_type = nil
  local tile_width = nil
  local tile_height = nil
  local collision_box = nil
  local selection_box = nil
  local orientation = nil
  local machine_stats = nil
  if place_result_name then
    place_cost = place_cost_for_entity(place_result_name)
    -- Footprint from place_result entity prototype (#354).
    local eproto = place_result
    if not eproto or eproto.tile_width == nil then
      eproto = prototypes.entity[place_result_name]
    end
    if eproto and type(eproto.type) == "string" then
      place_result_type = eproto.type
    end
    tile_width, tile_height = util.prototype_tile_size(eproto)
    -- Actual box extents for clearance (prototype field names).
    collision_box, selection_box = placeable_orientation.entity_boxes(eproto)
    -- Pre-place ports / inserter / belt travel / poles (#546).
    orientation = placeable_orientation.build(eproto)
    -- Machine throughput / power / module-slot stats (#728); nil for
    -- non-machines (chests, walls, …) — omitted from the row.
    machine_stats = prototype_stats.machine_stats(eproto)
  end

  local row = {
    name = iname,
    type = iproto.type,
    stack_size = iproto.stack_size,
    place_result = place_result_name,
    place_cost = place_cost,
    unlocked = flags.unlocked,
    locked = flags.locked,
    hand_craftable = flags.hand_craftable,
    recipes = recipe_payload_rows(producing, iname, force, unlock_index),
  }
  if place_result_type ~= nil then
    row.place_result_type = place_result_type
  end
  if tile_width ~= nil and tile_height ~= nil then
    row.tile_width = tile_width
    row.tile_height = tile_height
  end
  if collision_box ~= nil then
    row.collision_box = collision_box
  end
  if selection_box ~= nil then
    row.selection_box = selection_box
  end
  if orientation ~= nil then
    row.orientation = orientation
  end
  -- Tile / exo walk-speed modifiers (FAC-301); omit when N/A.
  local move_speed = move_speed_modifiers.from_item_prototype(iproto)
  if move_speed ~= nil then
    row.move_speed = move_speed
  end
  -- Fuel energy (#670); omit whole object for non-fuels.
  local fuel = build_fuel(iproto)
  if fuel ~= nil then
    row.fuel = fuel
  end
  -- Sparse machine stats (#728); omitted for non-machine placeables.
  if machine_stats ~= nil then
    row.machine_stats = machine_stats
  end
  -- Module specs (#728); only type == "module" items.
  local module = prototype_stats.module_stats(iproto)
  if module ~= nil then
    row.module = module
  end
  -- Sparse resource mining metadata (#802); only mined resource items.
  local mining = prototype_stats.resource_mining_for_item(iname)
  if mining ~= nil then
    row.mining = mining
  end
  return row
end

local function page_rows(rows, offset, limit)
  local matched = #rows
  local start_i = offset + 1
  local end_i = math.min(matched, offset + limit)
  local page = {}
  if start_i <= end_i then
    for i = start_i, end_i do
      page[#page + 1] = rows[i]
    end
  end
  local returned = #page
  local has_more = offset + returned < matched
  local next_offset = nil
  if has_more then
    next_offset = offset + returned
  end
  return page, matched, returned, has_more, next_offset
end

function item.get(args)
  args = args or {}
  if not reject_unknown(args) then
    return util.err_result("bad arguments")
  end

  local filters, filter_list, ferr = normalize_filters(args.filter)
  if ferr then
    return util.err_result(ferr)
  end

  local type_set, type_list, terr = normalize_types(args.type)
  if terr then
    return util.err_result(terr)
  end

  local name_filter = args.name
  if name_filter ~= nil then
    if type(name_filter) ~= "string" or name_filter == "" then
      return util.err_result("bad arguments")
    end
  end

  local prefix = args.prefix
  if prefix ~= nil then
    if type(prefix) ~= "string" or prefix == "" then
      return util.err_result("bad arguments")
    end
  end

  local offset = args.offset
  if offset == nil then
    offset = 0
  end
  if type(offset) ~= "number" or offset < 0 or offset ~= math.floor(offset) then
    return util.err_result("bad arguments")
  end

  local limit = args.limit
  if limit == nil then
    limit = LIMIT_DEFAULT
  end
  if type(limit) ~= "number" or limit < 1 or limit ~= math.floor(limit) then
    return util.err_result("bad arguments")
  end
  limit = math.min(limit, LIMIT_MAX)

  if name_filter == nil and filters == nil and type_set == nil and prefix == nil then
    return util.err_result("bad arguments")
  end

  local force, forcerr = util.resolve_force("player")
  if forcerr then
    return util.err_result(forcerr)
  end

  local char_proto = prototypes.entity["character"]
  local char_cats = char_proto and char_proto.crafting_categories or nil

  local product_index = build_product_index()
  local unlock_index = build_unlock_index()

  if name_filter then
    local iproto = prototypes.item[name_filter]
    if not iproto then
      return util.err_result("unknown item")
    end
    local row = build_item_row(
      name_filter,
      iproto,
      force,
      product_index,
      unlock_index,
      char_cats
    )
    local items = {}
    if (type_set == nil or type_set[iproto.type]) and matches_filters(row, filters) then
      if prefix == nil or string.sub(row.name, 1, #prefix) == prefix then
        items[1] = row
      end
    end
    util.flog("get_item name=" .. name_filter .. " matched=" .. tostring(#items))
    return util.ok_result({
      filter = filter_list,
      type = type_list,
      prefix = prefix,
      matched = #items,
      returned = #items,
      has_more = false,
      next_offset = nil,
      items = items,
    })
  end

  local matched_rows = {}
  for iname, iproto in pairs(prototypes.item) do
    if type(iname) == "string" and iproto then
      if
        (prefix == nil or string.sub(iname, 1, #prefix) == prefix)
        and (type_set == nil or type_set[iproto.type])
      then
        local row = build_item_row(iname, iproto, force, product_index, unlock_index, char_cats)
        if matches_filters(row, filters) then
          matched_rows[#matched_rows + 1] = row
        end
      end
    end
  end
  table.sort(matched_rows, function(a, b)
    return a.name < b.name
  end)

  local page, matched, returned, has_more, next_offset = page_rows(matched_rows, offset, limit)
  util.flog(
    "get_item matched="
      .. tostring(matched)
      .. " offset="
      .. tostring(offset)
      .. " returned="
      .. tostring(returned)
  )
  local result = {
    filter = filter_list,
    type = type_list,
    prefix = prefix,
    matched = matched,
    offset = offset,
    returned = returned,
    has_more = has_more,
    next_offset = next_offset,
    items = page,
  }
  return util.ok_result(result)
end

return item
