-- Bounded area scan (read-only).

local util = require("util")

local observe = {}

function observe.run(args)
  local x = args.x
  local y = args.y
  if type(x) ~= "number" or type(y) ~= "number" then
    return util.err_result("bad arguments")
  end
  local radius = args.radius or 16
  if type(radius) ~= "number" then
    return util.err_result("bad arguments")
  end
  radius = math.min(math.max(radius, 1), 64)

  local surface, serr = util.resolve_surface(args.surface)
  if serr then
    return util.err_result(serr)
  end

  local area = {
    { x - radius, y - radius },
    { x + radius, y + radius },
  }

  local entities = surface.find_entities(area)
  local counts = {}
  local rows = {}
  for _, ent in pairs(entities) do
    local name = ent.name
    counts[name] = (counts[name] or 0) + 1
    rows[#rows + 1] = {
      name = name,
      position = { x = ent.position.x, y = ent.position.y },
    }
  end

  table.sort(rows, function(a, b)
    return (counts[a.name] or 0) > (counts[b.name] or 0)
  end)
  local top = {}
  for i = 1, math.min(#rows, 25) do
    top[i] = rows[i]
  end

  local resource_ents = surface.find_entities_filtered({ area = area, type = "resource" })
  local resource_rows = {}
  for _, ent in pairs(resource_ents) do
    resource_rows[#resource_rows + 1] = {
      name = ent.name,
      position = { x = ent.position.x, y = ent.position.y },
      amount = ent.amount,
    }
  end
  table.sort(resource_rows, function(a, b)
    return (a.amount or 0) > (b.amount or 0)
  end)
  local resources = {}
  for i = 1, math.min(#resource_rows, 25) do
    resources[i] = resource_rows[i]
  end

  local total = #entities
  local resource_count = #resources
  util.flog(
    "observe x="
      .. tostring(x)
      .. " y="
      .. tostring(y)
      .. " r="
      .. tostring(radius)
      .. " entities="
      .. tostring(total)
      .. " resources="
      .. tostring(resource_count)
  )
  local result = {
    center = { x = x, y = y },
    radius = radius,
    entity_count = total,
    counts = counts,
    entities = top,
  }
  if resource_count > 0 then
    result.resources = resources
  end
  return util.ok_result(result)
end

return observe
