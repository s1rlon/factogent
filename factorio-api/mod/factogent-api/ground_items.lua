-- Shared item-on-ground collect (#582 pickup_items / #598 place vacuum).
-- Insert into character main; inventory-full leaves remainder — never free-delete.

local ground_items = {}

function ground_items.collect_pile(main, ent, picked_map)
  if not ent.valid or ent.type ~= "item-entity" then
    return
  end
  local stack = ent.stack
  if not stack or not stack.valid_for_read then
    return
  end
  local name = stack.name
  local count = stack.count
  if type(name) ~= "string" or type(count) ~= "number" or count <= 0 then
    return
  end
  local inserted = main.insert({ name = name, count = count }) or 0
  if inserted <= 0 then
    return
  end
  if picked_map then
    picked_map[name] = (picked_map[name] or 0) + inserted
  end
  if inserted >= count then
    if ent.valid then
      ent.destroy()
    end
  else
    -- Leave uninserted remainder on the pile; never free-delete.
    stack.count = count - inserted
  end
end

function ground_items.sorted_picked(picked_map)
  local names = {}
  for name, _ in pairs(picked_map or {}) do
    names[#names + 1] = name
  end
  table.sort(names)
  local picked = {}
  for _, name in ipairs(names) do
    picked[#picked + 1] = { name = name, count = picked_map[name] }
  end
  return picked
end

-- Collect item-entity piles whose positions intersect `area` (engine bounding box).
function ground_items.collect_in_area(surface, main, area, picked_map)
  picked_map = picked_map or {}
  if not surface or not main or not area then
    return picked_map
  end
  local ents = surface.find_entities_filtered({
    area = area,
    type = "item-entity",
  })
  for _, ent in pairs(ents) do
    ground_items.collect_pile(main, ent, picked_map)
  end
  return picked_map
end

return ground_items
