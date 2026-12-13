-- Aggregate-only area scan (read-only). No entity/resource row dump.

local util = require("util")
local common = require("observe_common")

local observe_counts = {}

function observe_counts.run(args)
  local filters, err = common.parse_counts_args(args or {})
  if err then
    return util.err_result(err)
  end

  local ents = common.collect_entities(filters)
  local counts = {}
  local status_counts = {}
  local ghost_counts = {}
  local ghost_seen = false

  for _, ent in ipairs(ents) do
    local name = ent.name
    counts[name] = (counts[name] or 0) + 1

    if common.entity_visibility(ent, filters) == "visible" then
      local st = common.status_name(ent)
      if st ~= nil then
        status_counts[st] = (status_counts[st] or 0) + 1
      end
    end

    if common.is_ghost(ent) then
      ghost_seen = true
      local gn = ent.ghost_name
      if gn then
        ghost_counts[gn] = (ghost_counts[gn] or 0) + 1
      end
    end
  end

  local resources = common.collect_resources(filters)
  local resource_counts = {}
  local resource_amounts = {}
  for _, ent in ipairs(resources) do
    local name = ent.name
    resource_counts[name] = (resource_counts[name] or 0) + 1
    resource_amounts[name] = (resource_amounts[name] or 0) + (ent.amount or 0)
  end

  local matched = #ents
  local resource_matched = #resources
  local include_ghost_counts = ghost_seen
    or filters.ghost ~= nil
    or filters.ghost_name_set ~= nil

  util.flog(
    "observe_counts x="
      .. tostring(filters.x)
      .. " y="
      .. tostring(filters.y)
      .. " r="
      .. tostring(filters.radius)
      .. " matched="
      .. tostring(matched)
      .. " resources="
      .. tostring(resource_matched)
  )

  local result = {
    center = { x = filters.x, y = filters.y },
    radius = filters.radius,
    matched = matched,
    counts = counts,
    status_counts = status_counts,
  }

  if include_ghost_counts then
    result.ghost_counts = ghost_counts
  end

  if resource_matched > 0 or filters.resource_name_requested then
    result.resource_matched = resource_matched
    result.resource_counts = resource_counts
    result.resource_amounts = resource_amounts
  end

  return util.ok_result(result)
end

return observe_counts
