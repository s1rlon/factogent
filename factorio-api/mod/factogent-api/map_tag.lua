-- Persistent in-save chart tags (#823): set / delete / list player chart
-- tags through the native Factorio chart-tag API (force.add_chart_tag /
-- force.find_chart_tags / tag.destroy). Stored in the save itself — never
-- drifts across saves/resets; `list`/`delete` are save reads (find_chart_tags
-- has no charted requirement per the official docs — they work headless);
-- `set` requires an engine-charted chunk.
-- FoW-honest: `set` gates on the engine charted predicate
-- (force.is_chunk_charted — official add_chart_tag rule: "The chunk must be
-- charted for a tag to be valid at that location") and never charts fog.
-- Headless forces with zero players never complete the engine chart scan
-- (#468 / Rseding), so headless `set` fails closed `uncharted` — set needs
-- a connected client (join-and-watch) or a verified engine-charted path.
-- The mod-managed agent position pin (storage.agent_chart_tag_number) is
-- protected: filtered from `list`, refused by `delete`. Never spawns the
-- agent character.

local util = require("util")

local map_tag = {}

-- Returned tag rows cap (list); truncated=true when the cap is reached
-- (#904 / observe-pagination precedent — truncation never hidden).
local TAGS_CAP = 100
-- Tag text max length in UTF-8 bytes (#text; trimmed before the check;
-- chat #293 "≤120 UTF-8 bytes" precedent — fail-closed superset of chars).
local TEXT_MAX = 80
-- Factorio chunks are 32x32 tiles (FoW gate chunk math).
local CHUNK_SIZE = 32

local ACTIONS = { set = true, delete = true, list = true }

local ALLOWED_KEYS = {
  action = true,
  surface = true,
  x = true,
  y = true,
  text = true,
  icon = true,
  tag_number = true,
}

local function reject_unknown(args)
  for key, _ in pairs(args) do
    if type(key) == "string" and not ALLOWED_KEYS[key] then
      return false
    end
  end
  return true
end

local function is_finite_number(v)
  return type(v) == "number"
    and v == v
    and v ~= math.huge
    and v ~= -math.huge
end

-- Optional icon: string prototype name -> SignalID {type, name} resolved
-- against prototypes.item / prototypes.fluid / prototypes.virtual_signal
-- (official 2.1.28 ChartTagSpec.icon = SignalID; item/virtual/fluid types).
-- Prototype reads are pcall-guarded (strict userdata indexing); unknown ->
-- nil so the caller can return `unknown icon`.
local function resolve_icon(name)
  if type(name) ~= "string" or name == "" then
    return nil
  end
  local item_ok, item_proto = pcall(function()
    return prototypes.item[name]
  end)
  if item_ok and item_proto then
    return { type = "item", name = name }
  end
  local fluid_ok, fluid_proto = pcall(function()
    return prototypes.fluid[name]
  end)
  if fluid_ok and fluid_proto then
    return { type = "fluid", name = name }
  end
  local virtual_ok, virtual_proto = pcall(function()
    return prototypes.virtual_signal[name]
  end)
  if virtual_ok and virtual_proto then
    return { type = "virtual", name = name }
  end
  return nil
end

-- Compact SignalID copy {type?, name?, quality?} for a tag row icon — same
-- shape as #904 get_factory_overview tag rows (per the official SignalID
-- docs `icon.type` reads nil for item signals — the icon itself is a
-- table; copy present fields only). Omitted when unreadable.
local function icon_copy(tag)
  local icon_ok, icon = pcall(function()
    return tag.icon
  end)
  if not icon_ok or type(icon) ~= "table" then
    return nil
  end
  local row = {}
  local itype_ok, icon_type = pcall(function()
    return icon.type
  end)
  if itype_ok and icon_type ~= nil then
    row.type = icon_type
  end
  local iname_ok, icon_name = pcall(function()
    return icon.name
  end)
  if iname_ok and type(icon_name) == "string" then
    row.name = icon_name
  end
  local iquality_ok, icon_quality = pcall(function()
    return icon.quality
  end)
  if iquality_ok and icon_quality ~= nil then
    row.quality = icon_quality
  end
  if next(row) ~= nil then
    return row
  end
  return nil
end

-- One list row {tag_number, position, text, icon?} from a valid tag; nil
-- when unreadable (invalid/unreadable tags are skipped, never fatal — #904).
local function tag_row(tag, agent_tag)
  local number_ok, tag_number = pcall(function()
    return tag.tag_number
  end)
  local position_ok, position = pcall(function()
    return tag.position
  end)
  local text_ok, text = pcall(function()
    return tag.text
  end)
  -- Row shape {tag_number, position, text, icon?} agrees with #904
  -- factory_overview: a tag whose text is unreadable is skipped (text is
  -- non-optional in the engine, so this stays defensive).
  if
    not number_ok
    or not position_ok
    or not text_ok
    or type(text) ~= "string"
  then
    return nil
  end
  local row = {
    tag_number = tag_number,
    position = { x = position.x, y = position.y },
    text = text,
  }
  local icon = icon_copy(tag)
  if icon ~= nil then
    row.icon = icon
  end
  if agent_tag ~= nil and tag_number == agent_tag then
    return nil
  end
  return row
end

local function list_action(force, surface)
  local agent_tag = storage.agent_chart_tag_number
  local ok, tags = pcall(function()
    return force.find_chart_tags(surface)
  end)
  if not ok or tags == nil then
    return util.ok_result({
      surface = surface.name,
      count = 0,
      tags = {},
    })
  end
  local rows = {}
  for _, tag in pairs(tags) do
    local valid_ok, valid = pcall(function()
      return tag.valid
    end)
    if valid_ok and valid then
      local row = tag_row(tag, agent_tag)
      if row ~= nil then
        rows[#rows + 1] = row
      end
    end
  end
  table.sort(rows, function(a, b)
    return a.tag_number < b.tag_number
  end)
  local truncated = false
  if #rows > TAGS_CAP then
    truncated = true
    local kept = {}
    for i = 1, TAGS_CAP do
      kept[#kept + 1] = rows[i]
    end
    rows = kept
  end
  local result = {
    surface = surface.name,
    count = #rows,
    tags = rows,
  }
  if truncated then
    result.truncated = true
  end
  return util.ok_result(result)
end

local function set_action(force, surface, args)
  if not is_finite_number(args.x) or not is_finite_number(args.y) then
    return util.err_result("bad arguments")
  end
  if type(args.text) ~= "string" then
    return util.err_result("bad arguments")
  end
  local text = args.text:gsub("^%s+", ""):gsub("%s+$", "")
  if text == "" or #text > TEXT_MAX then
    return util.err_result("bad arguments")
  end
  local icon = nil
  if args.icon ~= nil then
    icon = resolve_icon(args.icon)
    if icon == nil then
      return util.err_result("unknown icon")
    end
  end
  -- FoW gate (engine SoT): add_chart_tag succeeds only on a truly
  -- engine-charted chunk (official 2.1.28: "The chunk must be charted for
  -- a tag to be valid at that location"). Deliberate divergence from the
  -- read-tool convention (agent.is_chunk_explored = engine OR vision
  -- bookkeeping): bookkeeping can never make the engine accept a tag, so
  -- gating on it would convert the engine nil into a misleading pass and
  -- a confusing `tag not created`. Headless zero-player forces never
  -- complete the chart scan (#468 / Rseding) → headless `set` fails
  -- closed `uncharted` here (the honest error); reads stay alive headless
  -- via bookkeeping (#468 decision). Never charts fog.
  local chunk = {
    x = math.floor(args.x / CHUNK_SIZE),
    y = math.floor(args.y / CHUNK_SIZE),
  }
  if not force.is_chunk_charted(surface, chunk) then
    return util.err_result("uncharted")
  end
  local spec = {
    position = { x = args.x, y = args.y },
    text = text,
  }
  if icon ~= nil then
    spec.icon = icon
  end
  local add_ok, tag = pcall(function()
    return force.add_chart_tag(surface, spec)
  end)
  if not add_ok or tag == nil then
    return util.err_result("tag not created")
  end
  local valid_ok, valid = pcall(function()
    return tag.valid
  end)
  if not valid_ok or not valid then
    return util.err_result("tag not created")
  end
  local row = tag_row(tag, nil)
  if row == nil then
    return util.err_result("tag not created")
  end
  return util.ok_result({
    surface = surface.name,
    tag = row,
  })
end

local function delete_action(force, surface, args)
  local tag_number = args.tag_number
  if
    not is_finite_number(tag_number)
    or tag_number <= 0
    or tag_number ~= math.floor(tag_number)
  then
    return util.err_result("bad arguments")
  end
  -- Protect the mod-managed agent position pin (#341 blip).
  if tag_number == storage.agent_chart_tag_number then
    return util.err_result("cannot delete agent tag")
  end
  local ok, tags = pcall(function()
    return force.find_chart_tags(surface)
  end)
  if not ok or tags == nil then
    return util.err_result("unknown tag")
  end
  for _, tag in pairs(tags) do
    local number_ok, found = pcall(function()
      return tag.tag_number
    end)
    if number_ok and found == tag_number then
      local valid_ok, valid = pcall(function()
        return tag.valid
      end)
      if valid_ok and valid then
        tag.destroy()
        return util.ok_result({
          surface = surface.name,
          deleted = tag_number,
        })
      end
      return util.err_result("unknown tag")
    end
  end
  return util.err_result("unknown tag")
end

function map_tag.run(args)
  if type(args) ~= "table" or not reject_unknown(args) then
    return util.err_result("bad arguments")
  end
  -- action is required — explicit set/delete/list only (no default action,
  -- no accidental writes).
  local action = args.action
  if type(action) ~= "string" or not ACTIONS[action] then
    return util.err_result("bad arguments")
  end
  local surface, surf_err = util.resolve_surface(args.surface)
  if not surface then
    return util.err_result(surf_err or "unknown surface")
  end
  local force = game.forces["player"]
  if not force then
    return util.err_result("unknown force")
  end
  if action == "list" then
    return list_action(force, surface)
  elseif action == "set" then
    return set_action(force, surface, args)
  end
  return delete_action(force, surface, args)
end

return map_tag