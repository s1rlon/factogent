-- Read-only item browser: unlock path + craft/build cost (#258); search &
-- filtering rework (#731): case-insensitive plain-substring `query`, AND
-- `filter` (+ mineable/module), batch `name`, entity_type/group/ingredient
-- selectors, compact browse rows vs full exact-lookup rows. Fluid support
-- (#807): prototypes.fluid rows index alongside items (dual product index,
-- `filter`/`type` "fluid", ingredient reverse lookup both directions).
-- Recipe rows carry a sparse crafted_in crafter list (#842). Never spawns
-- the agent character. Filter booleans use the full producing-recipe set;
-- the per-item recipes[] array is a payload cap only (#264).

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
  mineable = true,
  module = true,
  fluid = true,
}

local RECIPES_CAP = 8
local LIMIT_DEFAULT = 50
local LIMIT_MAX = 100
-- Batch exact-lookup cap (#731): name may be one string or a short array.
local NAME_BATCH_MAX = 10

local ALLOWED_KEYS = {
  name = true,
  query = true,
  filter = true,
  type = true,
  entity_type = true,
  group = true,
  ingredient = true,
  detail = true,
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

-- Batch exact-lookup names (#731): one string OR a non-empty array of
-- unique non-empty strings (max NAME_BATCH_MAX). Ordered list in requested
-- order (no sort — the caller maps rows to its input); duplicates are bad
-- arguments per the plan's "unique" contract.
local function normalize_name_list(raw)
  if raw == nil then
    return nil, nil
  end
  if type(raw) == "string" then
    if raw == "" then
      return nil, "bad arguments"
    end
    return { raw }, nil
  end
  if type(raw) ~= "table" then
    return nil, "bad arguments"
  end
  local seen = {}
  local list = {}
  for _, token in ipairs(raw) do
    if type(token) ~= "string" or token == "" or seen[token] then
      return nil, "bad arguments"
    end
    seen[token] = true
    list[#list + 1] = token
  end
  if #list == 0 or #list > NAME_BATCH_MAX then
    return nil, "bad arguments"
  end
  return list, nil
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

-- #807: dual-namespace product match — kind is "item" or "fluid".
local function recipe_produces(proto, kind, name)
  if not proto.products then
    return false
  end
  for _, prod in pairs(proto.products) do
    if prod.type == kind and prod.name == name then
      return true
    end
  end
  return false
end

-- #807: dual-namespace producing-recipe index — item and fluid product
-- names live in separate tables so the namespaces can never collide even
-- if a mod defines both.
local function build_product_index()
  local item_index = {}
  local fluid_index = {}
  for rname, proto in pairs(prototypes.recipe) do
    if proto and proto.products then
      for _, prod in pairs(proto.products) do
        local index = nil
        if prod.type == "item" then
          index = item_index
        elseif prod.type == "fluid" then
          index = fluid_index
        end
        if index and type(prod.name) == "string" then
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
  return item_index, fluid_index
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
      -- Sorted crafter entity names for this recipe (#842, Factoriopedia
      -- "Made in" parity). Sparse — omitted when empty; attaches to full
      -- rows only (compact rows carry recipe_count, no recipes[]), and
      -- fluid full rows inherit it through this same shared builder.
      local crafted_in = prototype_stats.crafters_for_recipe(proto)
      if crafted_in ~= nil then
        row.crafted_in = crafted_in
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

-- #731: direct resource type check — NOT the #893 mining helper
-- (resource_mining_for_item returns nil for resources without a positive
-- mining_time or with minable == false, which would silently shrink the
-- mineable filter; vanilla ores satisfy both checks).
local function is_mineable(iname)
  local eproto = prototypes.entity[iname]
  return eproto ~= nil and eproto.type == "resource"
end

-- #731/#807: Factorio 2.x LuaObject .group is a LuaItemGroup userdata (on
-- LuaPrototypeBase — items AND fluids) and the __index raises for absent
-- fields instead of returning nil — read under pcall (#721 pattern;
-- attribute reads only, no colon calls).
local function prototype_group_name(proto)
  local ok, gname = pcall(function()
    local group = proto.group
    if not group then
      return nil
    end
    return group.name
  end)
  if ok and type(gname) == "string" then
    return gname
  end
  return nil
end

-- #731/#807: reverse recipe lookup — items AND fluids produced by at least
-- one recipe whose ingredients contain the target name (item AND fluid
-- ingredient entries both carry .name; IngredientPrototype union per
-- official 2.1 docs). Fluid products join the match set (#807) so
-- ingredient="crude-oil" returns petroleum-gas / light-oil / heavy-oil.
-- Dual match sets (#807 review nit-1) mirror build_product_index — item
-- and fluid product namespaces never conflate on a shared name.
local function build_ingredient_index(target)
  local item_matched = {}
  local fluid_matched = {}
  for _, proto in pairs(prototypes.recipe) do
    if proto and proto.ingredients then
      local has_target = false
      for _, entry in pairs(proto.ingredients) do
        if entry.name == target then
          has_target = true
          break
        end
      end
      if has_target and proto.products then
        for _, prod in pairs(proto.products) do
          if type(prod.name) == "string" then
            if prod.type == "item" then
              item_matched[prod.name] = true
            elseif prod.type == "fluid" then
              fluid_matched[prod.name] = true
            end
          end
        end
      end
    end
  end
  return item_matched, fluid_matched
end

-- #731: filter array is AND (intersection) across all requested tokens.
-- #807: module + fluid checks read row.type (fluid rows carry the literal
-- "fluid"; their prototype .type is never read here).
local function matches_filters(iname, row, filters)
  if filters == nil then
    return true
  end
  if filters.unlocked and not row.unlocked then
    return false
  end
  if filters.locked and not row.locked then
    return false
  end
  if filters.placeable and row.place_result == nil then
    return false
  end
  if filters["hand-craftable"] and not row.hand_craftable then
    return false
  end
  if filters.fuel and row.fuel == nil then
    return false
  end
  if filters.mineable and not is_mineable(iname) then
    return false
  end
  if filters.module and row.type ~= "module" then
    return false
  end
  if filters.fluid and row.type ~= "fluid" then
    return false
  end
  return true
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

local function build_item_row(
  iname,
  iproto,
  force,
  product_index,
  unlock_index,
  char_cats,
  compact
)
  local recipe_names = product_index[iname] or {}
  -- Defensive: only keep recipes that still produce this item.
  local producing = {}
  for i = 1, #recipe_names do
    local rname = recipe_names[i]
    local proto = prototypes.recipe[rname]
    if proto and recipe_produces(proto, "item", iname) then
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
    if not compact then
      place_cost = place_cost_for_entity(place_result_name)
    end
    -- Footprint from place_result entity prototype (#354).
    local eproto = place_result
    if not eproto or eproto.tile_width == nil then
      eproto = prototypes.entity[place_result_name]
    end
    if eproto and type(eproto.type) == "string" then
      place_result_type = eproto.type
    end
    tile_width, tile_height = util.prototype_tile_size(eproto)
    if not compact then
      -- Actual box extents for clearance (prototype field names).
      collision_box, selection_box = placeable_orientation.entity_boxes(eproto)
      -- Pre-place ports / inserter / belt travel / poles (#546).
      orientation = placeable_orientation.build(eproto)
    end
    -- Machine throughput / power / module-slot stats (#728); nil for
    -- non-machines (chests, walls, …) — omitted from the row. Kept on
    -- compact rows (already sparse).
    machine_stats = prototype_stats.machine_stats(eproto)
  end

  local row = {
    name = iname,
    type = iproto.type,
    stack_size = iproto.stack_size,
    place_result = place_result_name,
    unlocked = flags.unlocked,
    locked = flags.locked,
    hand_craftable = flags.hand_craftable,
  }
  if compact then
    -- #731 compact browse row: no place_cost / recipes[] / boxes /
    -- orientation / move_speed. recipe_count tells the agent whether
    -- producing recipes exist before a detail=true lookup.
    row.recipe_count = #producing
  else
    row.place_cost = place_cost
    row.recipes = recipe_payload_rows(producing, iname, force, unlock_index)
  end
  -- Item group (#731; both row shapes — additive, omitted when absent).
  local group_name = prototype_group_name(iproto)
  if group_name ~= nil then
    row.group = group_name
  end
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
  -- Tile / exo walk-speed modifiers (FAC-301); omit when N/A. Compact
  -- rows drop move_speed (exact-name full rows keep it).
  if not compact then
    local move_speed = move_speed_modifiers.from_item_prototype(iproto)
    if move_speed ~= nil then
      row.move_speed = move_speed
    end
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

-- #807: pcall-guarded numeric read for fluid prototypes (Factorio 2.1
-- LuaObject __index raises for absent fields; #721/#891 dot-call discipline
-- — attribute reads only, never colon calls).
local function fluid_number(fproto, field)
  local ok, value = pcall(function()
    return fproto[field]
  end)
  if ok and type(value) == "number" then
    return value
  end
  return nil
end

-- #807: fluid row builder — sparse additive fields; never stack_size /
-- place_result / tile_width / collision_box / orientation / machine_stats /
-- module. hand_craftable is always false (fluids are never hand-crafted).
local function build_fluid_row(
  fname,
  fproto,
  force,
  fluid_products,
  unlock_index,
  compact
)
  local recipe_names = fluid_products[fname] or {}
  -- Defensive: only keep recipes that still produce this fluid.
  local producing = {}
  for i = 1, #recipe_names do
    local rname = recipe_names[i]
    local proto = prototypes.recipe[rname]
    if proto and recipe_produces(proto, "fluid", fname) then
      producing[#producing + 1] = rname
    end
  end

  -- nil char_cats => is_hand_craftable_recipe never fires; hand_craftable
  -- stays false for fluid rows (#807).
  local flags = item_flags(producing, force, nil)

  local row = {
    name = fname,
    type = "fluid",
    unlocked = flags.unlocked,
    locked = flags.locked,
    hand_craftable = false,
  }
  if compact then
    -- #807 compact browse row: recipe_count only, no recipes[].
    row.recipe_count = #producing
  else
    row.recipes = recipe_payload_rows(producing, fname, force, unlock_index)
  end
  -- Fluid group (LuaItemGroup via LuaPrototypeBase; omitted when absent).
  local group_name = prototype_group_name(fproto)
  if group_name ~= nil then
    row.group = group_name
  end
  -- Temperatures (°C). default_temperature is mandatory on real fluid
  -- prototypes (guard anyway); max_temperature defaults to it engine-side
  -- — omit when equal (no extra information).
  local default_temp = fluid_number(fproto, "default_temperature")
  if default_temp ~= nil then
    row.default_temperature = default_temp
  end
  local max_temp = fluid_number(fproto, "max_temperature")
  if max_temp ~= nil and (default_temp == nil or max_temp ~= default_temp) then
    row.max_temperature = max_temp
  end
  -- Fuel energy (#670 shape, fluid variant): Joules -> value_j + value_mj.
  -- Sparse — vanilla fluids carry no fuel_value > 0, so this is omitted in
  -- practice (#807).
  local fuel_value = fluid_number(fproto, "fuel_value")
  if fuel_value ~= nil and fuel_value > 0 then
    row.fuel = {
      value_j = fuel_value,
      value_mj = fuel_value / 1000000,
    }
  end
  -- Sparse resource mining metadata (#802 helper; #807 indexes fluid
  -- products too): crude-oil -> {category "basic-fluid", mining_time 1.0};
  -- nil for non-mined fluids.
  local mining = prototype_stats.resource_mining_for_fluid(fname)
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

  local entity_type_set, entity_type_list, eter =
    normalize_types(args.entity_type)
  if eter then
    return util.err_result(eter)
  end

  local group_set, group_list, gerr = normalize_types(args.group)
  if gerr then
    return util.err_result(gerr)
  end

  local name_list, nerr = normalize_name_list(args.name)
  if nerr then
    return util.err_result(nerr)
  end

  -- #731: case-insensitive plain substring query (fourth-arg `true` so
  -- hyphens in "iron-ore" are never Lua pattern modifiers).
  local query = args.query
  if query ~= nil then
    if type(query) ~= "string" or query == "" then
      return util.err_result("bad arguments")
    end
  end
  local query_lower = query and string.lower(query) or nil

  local ingredient = args.ingredient
  if ingredient ~= nil then
    if type(ingredient) ~= "string" or ingredient == "" then
      return util.err_result("bad arguments")
    end
  end

  -- #731: exact name lookups default to full rows; browse/search to compact.
  local detail = args.detail
  if detail == nil then
    detail = name_list ~= nil
  elseif type(detail) ~= "boolean" then
    return util.err_result("bad arguments")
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

  -- At least one selector required (no unfiltered full-catalog dump).
  if
    name_list == nil
    and query == nil
    and filters == nil
    and type_set == nil
    and entity_type_set == nil
    and group_set == nil
    and ingredient == nil
  then
    return util.err_result("bad arguments")
  end

  local force, forcerr = util.resolve_force("player")
  if forcerr then
    return util.err_result(forcerr)
  end

  local char_proto = prototypes.entity["character"]
  local char_cats = char_proto and char_proto.crafting_categories or nil

  local product_index, fluid_product_index = build_product_index()
  local unlock_index = build_unlock_index()
  local ingredient_set = nil
  local fluid_ingredient_set = nil
  if ingredient ~= nil then
    ingredient_set, fluid_ingredient_set = build_ingredient_index(ingredient)
  end

  -- Row-independent selectors (cheap — run before building any row).
  local function cheap_passes(iname, iproto)
    if
      query_lower ~= nil
      and string.find(string.lower(iname), query_lower, 1, true) == nil
    then
      return false
    end
    if type_set ~= nil and not type_set[iproto.type] then
      return false
    end
    if ingredient_set ~= nil and not ingredient_set[iname] then
      return false
    end
    if group_set ~= nil then
      local gname = prototype_group_name(iproto)
      if gname == nil or not group_set[gname] then
        return false
      end
    end
    return true
  end

  -- #807: fluid counterpart of cheap_passes (row type is the literal
  -- "fluid"; same query / type / ingredient / group selectors).
  local function fluid_cheap_passes(fname, fproto)
    if
      query_lower ~= nil
      and string.find(string.lower(fname), query_lower, 1, true) == nil
    then
      return false
    end
    if type_set ~= nil and not type_set["fluid"] then
      return false
    end
    if fluid_ingredient_set ~= nil and not fluid_ingredient_set[fname] then
      return false
    end
    if group_set ~= nil then
      local gname = prototype_group_name(fproto)
      if gname == nil or not group_set[gname] then
        return false
      end
    end
    return true
  end

  -- Row-dependent selectors (entity_type via place_result_type; AND filters).
  local function row_passes(iname, row)
    if
      entity_type_set ~= nil
      and (
        row.place_result_type == nil
        or not entity_type_set[row.place_result_type]
      )
    then
      return false
    end
    return matches_filters(iname, row, filters)
  end

  if name_list then
    local items = {}
    local missing = {}
    for _, iname in ipairs(name_list) do
      -- #807: item namespace first, fluid fallback; unknown in both.
      local iproto = prototypes.item[iname]
      local fproto = nil
      if not iproto then
        fproto = prototypes.fluid[iname]
      end
      if not iproto and not fproto then
        missing[#missing + 1] = iname
      elseif iproto and cheap_passes(iname, iproto) then
        local row = build_item_row(
          iname,
          iproto,
          force,
          product_index,
          unlock_index,
          char_cats,
          not detail
        )
        if row_passes(iname, row) then
          items[#items + 1] = row
        end
      elseif fproto and fluid_cheap_passes(iname, fproto) then
        local row = build_fluid_row(
          iname,
          fproto,
          force,
          fluid_product_index,
          unlock_index,
          not detail
        )
        if row_passes(iname, row) then
          items[#items + 1] = row
        end
      end
    end
    if #items == 0 and #missing == #name_list then
      -- Single-string miss keeps the old contract; a batch errs only when
      -- ALL requested names are missing.
      return util.err_result("unknown item")
    end
    util.flog(
      "get_item names="
        .. #name_list
        .. " matched="
        .. tostring(#items)
        .. " missing="
        .. tostring(#missing)
    )
    local name_result = {
      filter = filter_list,
      type = type_list,
      entity_type = entity_type_list,
      group = group_list,
      query = query,
      ingredient = ingredient,
      detail = detail,
      matched = #items,
      returned = #items,
      has_more = false,
      next_offset = nil,
      items = items,
    }
    if #missing > 0 then
      name_result.missing = missing
    end
    return util.ok_result(name_result)
  end

  local matched_rows = {}
  -- #807: filter="fluid" selects fluid rows only — skip the item loop
  -- (type={"fluid"} is already cheap-rejected per item row).
  local skip_items = filters ~= nil and filters.fluid == true
  if not skip_items then
    for iname, iproto in pairs(prototypes.item) do
      if type(iname) == "string" and iproto and cheap_passes(iname, iproto) then
        local row = build_item_row(
          iname,
          iproto,
          force,
          product_index,
          unlock_index,
          char_cats,
          not detail
        )
        if row_passes(iname, row) then
          matched_rows[#matched_rows + 1] = row
        end
      end
    end
  end
  -- #807: fluid rows join the browse — skipped when a filter can never
  -- match a fluid row (placeable / hand-craftable / module) or when an
  -- entity_type selector is set (fluid rows have no place_result_type).
  local fluid_excluded =
    filters ~= nil
    and (filters.placeable or filters["hand-craftable"] or filters.module)
  if not fluid_excluded and entity_type_set == nil then
    for fname, fproto in pairs(prototypes.fluid) do
      if
        type(fname) == "string" and fproto and fluid_cheap_passes(fname, fproto)
      then
        local row = build_fluid_row(
          fname,
          fproto,
          force,
          fluid_product_index,
          unlock_index,
          not detail
        )
        if row_passes(fname, row) then
          matched_rows[#matched_rows + 1] = row
        end
      end
    end
  end
  table.sort(matched_rows, function(a, b)
    if a.name ~= b.name then
      return a.name < b.name
    end
    -- #807: deterministic tie-break if an item and fluid ever share a
    -- name — item before fluid.
    local a_fluid = a.type == "fluid"
    local b_fluid = b.type == "fluid"
    if a_fluid ~= b_fluid then
      return not a_fluid
    end
    return false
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
    entity_type = entity_type_list,
    group = group_list,
    query = query,
    ingredient = ingredient,
    detail = detail,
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
