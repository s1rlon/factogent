-- Filtered, paginated area scan (read-only). Completeness via has_more paging.

local util = require("util")
local common = require("observe_common")

local observe = {}

function observe.run(args)
  local filters, err = common.parse_detail_args(args or {})
  if err then
    return util.err_result(err)
  end

  local ents = common.collect_entities(filters)
  local entity_rows = {}
  for i, ent in ipairs(ents) do
    local vis = common.entity_visibility(ent, filters)
    entity_rows[i] = common.entity_row(ent, vis)
  end
  common.sort_named_rows(entity_rows)

  local page, matched, returned, has_more, next_offset =
    common.page_rows(entity_rows, filters.offset, filters.limit)

  local resource_ents = common.collect_resources(filters)
  local resource_rows = {}
  for i, ent in ipairs(resource_ents) do
    resource_rows[i] = common.resource_row(ent)
  end
  common.sort_named_rows(resource_rows)

  local resources, resource_matched, resource_returned, resource_has_more, resource_next_offset =
    common.page_rows(resource_rows, filters.offset, filters.limit)

  util.flog(
    "observe x="
      .. tostring(filters.x)
      .. " y="
      .. tostring(filters.y)
      .. " r="
      .. tostring(filters.radius)
      .. " matched="
      .. tostring(matched)
      .. " returned="
      .. tostring(returned)
      .. " resources="
      .. tostring(resource_matched)
  )

  local result = {
    center = { x = filters.x, y = filters.y },
    radius = filters.radius,
    matched = matched,
    offset = filters.offset,
    returned = returned,
    has_more = has_more,
    entities = page,
  }
  if next_offset ~= nil then
    result.next_offset = next_offset
  end

  if resource_matched > 0 or filters.resource_name_requested then
    result.resource_matched = resource_matched
    result.resource_offset = filters.offset
    result.resource_returned = resource_returned
    result.resource_has_more = resource_has_more
    result.resources = resources
    if resource_next_offset ~= nil then
      result.resource_next_offset = resource_next_offset
    end
  end

  return util.ok_result(result)
end

return observe
