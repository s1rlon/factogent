-- Compact read-only viewport entity projection for run-monitor.
-- Not exposed as an LLM MCP tool (keeps agent observe bounded at 64/100
-- while letting the dashboard draw large belt/factory bases in one call).
-- Read-only and find-only — never spawns the agent character.

local util = require("util")
local observe_common = require("observe_common")

local viewport_entities = {}

viewport_entities.RADIUS_DEFAULT = 128
viewport_entities.RADIUS_MAX = 256
viewport_entities.LIMIT_DEFAULT = 1500
viewport_entities.LIMIT_MAX = 3000

local SKIP_NAMES = {
  ["character"] = true,
  ["item-on-ground"] = true,
}

local BELT_TYPES = {
  ["transport-belt"] = true,
  ["underground-belt"] = true,
  ["splitter"] = true,
  ["loader"] = true,
  ["loader-1x1"] = true,
  ["linked-belt"] = true,
}

local function round2(v)
  return math.floor(v * 100 + 0.5) / 100
end

local function pcall_read(fn)
  local ok, val = pcall(fn)
  if ok then
    return val
  end
  return nil
end

-- Compact { total = [{ name, count }, ...] } summary for non-empty belt-family
-- entities (matches run-monitor/viewport.py:_extract_belt_contents). Omitted
-- when the belt is empty so empty belts add zero payload bytes.
local function belt_contents_total(ent)
  local max_idx = pcall_read(function()
    return ent.get_max_transport_line_index()
  end)
  if type(max_idx) ~= "number" or max_idx < 1 then
    return nil
  end
  local totals = {}
  for idx = 1, max_idx do
    local line = pcall_read(function()
      return ent.get_transport_line(idx)
    end)
    if line then
      local contents = pcall_read(function()
        return line.get_contents()
      end)
      if type(contents) == "table" then
        for _, stack in pairs(contents) do
          if type(stack) == "table" and type(stack.name) == "string" and stack.name ~= "" then
            local cnt = tonumber(stack.count) or 0
            if cnt > 0 then
              totals[stack.name] = (totals[stack.name] or 0) + cnt
            end
          end
        end
      end
    end
  end
  if next(totals) == nil then
    return nil
  end
  local list = {}
  for name, count in pairs(totals) do
    list[#list + 1] = { name = name, count = count }
  end
  table.sort(list, function(a, b)
    if a.count ~= b.count then
      return a.count > b.count
    end
    return a.name < b.name
  end)
  return { total = list }
end

function viewport_entities.run(args)
  if type(args) ~= "table" then
    return util.err_result("bad arguments")
  end
  local cx = args.x
  local cy = args.y
  if type(cx) ~= "number" or type(cy) ~= "number" then
    return util.err_result("bad arguments")
  end

  local radius = args.radius
  if radius == nil then
    radius = viewport_entities.RADIUS_DEFAULT
  elseif type(radius) ~= "number" then
    return util.err_result("bad arguments")
  end
  radius = math.min(math.max(math.floor(radius), 1), viewport_entities.RADIUS_MAX)

  local limit = args.limit
  if limit == nil then
    limit = viewport_entities.LIMIT_DEFAULT
  elseif type(limit) ~= "number" then
    return util.err_result("bad arguments")
  end
  limit = math.min(math.max(math.floor(limit), 1), viewport_entities.LIMIT_MAX)

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  local force, ferr = util.resolve_force(args.force or "player")
  if ferr then
    return util.err_result(ferr)
  end

  local ents = surface.find_entities_filtered({
    area = {
      { cx - radius, cy - radius },
      { cx + radius, cy + radius },
    },
    force = force,
  }) or {}

  local candidates = {}
  for i = 1, #ents do
    local ent = ents[i]
    if ent and ent.valid and not SKIP_NAMES[ent.name] then
      local pos = ent.position
      local dx = pos.x - cx
      local dy = pos.y - cy
      candidates[#candidates + 1] = { ent = ent, d2 = dx * dx + dy * dy }
    end
  end

  local total = #candidates
  if total > limit then
    table.sort(candidates, function(a, b)
      return a.d2 < b.d2
    end)
  end

  local count = math.min(total, limit)
  local rows = {}
  for i = 1, count do
    local ent = candidates[i].ent
    local is_ghost = observe_common.is_ghost(ent)
    local proto = is_ghost
      and pcall_read(function()
        return ent.ghost_prototype
      end)
      or pcall_read(function()
        return ent.prototype
      end)

    -- Prefer live rotated entity dimensions; fall back to prototype dimensions.
    local tw = pcall_read(function()
      return ent.tile_width
    end) or (proto and pcall_read(function()
      return proto.tile_width
    end))
    local th = pcall_read(function()
      return ent.tile_height
    end) or (proto and pcall_read(function()
      return proto.tile_height
    end))
    local ent_type = (is_ghost and proto and pcall_read(function()
      return proto.type
    end)) or ent.type

    local row = {
      name = ent.name,
      type = ent_type,
      position = {
        x = round2(ent.position.x),
        y = round2(ent.position.y),
      },
    }
    if type(tw) == "number" and tw > 0 and type(th) == "number" and th > 0 then
      row.tile_width = tw
      row.tile_height = th
    end

    local dir = pcall_read(function()
      return ent.direction
    end)
    if type(dir) == "number" then
      row.direction = dir
    end

    if is_ghost then
      row.ghost = true
      local gname = pcall_read(function()
        return ent.ghost_name
      end)
      if type(gname) == "string" and gname ~= "" then
        row.ghost_name = gname
      end
    else
      local st = pcall_read(function()
        return observe_common.status_name(ent)
      end)
      if type(st) == "string" and st ~= "" then
        row.status = st
      end
      local recipe = pcall_read(function()
        local r = ent.get_recipe()
        return r and r.name or nil
      end)
      if type(recipe) == "string" and recipe ~= "" then
        row.recipe = recipe
      end
      if BELT_TYPES[ent_type] then
        local bc = belt_contents_total(ent)
        if bc ~= nil then
          row.belt_contents = bc
        end
      end
    end

    local unit_no = ent.unit_number
    if type(unit_no) == "number" then
      row.unit_number = unit_no
    end

    rows[#rows + 1] = row
  end

  return util.ok_result({
    entities = rows,
    total = total,
    truncated = total > count,
    radius = radius,
  })
end

return viewport_entities
