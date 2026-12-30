-- Queued upgrade fulfillment for build_ghosts (#988).
-- Scans to_be_upgraded() entities, spends real items, apply_upgrade.

local util = require("util")
local place = require("place")
local ground_items = require("ground_items")

local upgrade_apply = {}

local function pcall_bool(fn)
  local ok, val = pcall(fn)
  return ok and val == true
end

local function still_marked(ent)
  if not ent or not ent.valid then
    return false
  end
  return pcall_bool(function()
    return ent.to_be_upgraded()
  end)
end

local function quality_name_of(proto)
  if proto and type(proto.name) == "string" then
    return proto.name
  end
  return "normal"
end

local function stack_id(name, count, quality)
  if quality and quality ~= "normal" then
    return { name = name, count = count, quality = quality }
  end
  return { name = name, count = count }
end

local function inv_count(inv, name, quality)
  if quality and quality ~= "normal" then
    return inv.get_item_count({ name = name, quality = quality })
  end
  return inv.get_item_count(name)
end

local function items_to_place(proto, fallback_name)
  if proto and proto.items_to_place_this
    and #proto.items_to_place_this > 0 then
    local first = proto.items_to_place_this[1]
    if first and first.name then
      return first.name, first.count or 1
    end
  end
  if fallback_name then
    return place.place_item_for_entity(fallback_name)
  end
  return nil
end

-- Spend 2 whenever a valid underground partner exists so a pair
-- upgrade cannot grant a free second belt (SIGNOFF nit / #988).
local function pair_partner(ent)
  if ent.type ~= "underground-belt" then
    return nil
  end
  local ok, partner = pcall(function()
    return ent.underground_belt_neighbour
  end)
  if ok and partner and partner.valid then
    return partner
  end
  return nil
end

local function refund_old_if_short(
  inv, old_name, old_count, old_quality, before
)
  if not old_name or not inv then
    return
  end
  local have = inv_count(inv, old_name, old_quality)
  local expect = before + old_count
  if have < expect then
    inv.insert(stack_id(old_name, expect - have, old_quality))
  end
end

local function old_quality_name(ent)
  local ok, q = pcall(function()
    return ent.quality
  end)
  if ok and q and type(q.name) == "string" then
    return q.name
  end
  return "normal"
end

function upgrade_apply.run(opts)
  local surface = opts.surface
  local character = opts.character
  local inv = opts.inv
  local center = opts.center
  local radius = opts.radius
  local name_filter = opts.name_filter
  local place_force = opts.place_force
  local remaining_slots = opts.remaining_slots or 0
  local missing_items = opts.missing_items
  local missing_items_count = opts.missing_items_count or 0
  local out_of_range_count = opts.out_of_range_count or 0
  local blocked_count = opts.blocked_count or 0
  local built_count = opts.built_count or 0

  local upgraded_count = 0
  local upgraded = {}
  local build_distance = character.prototype.build_distance or 0

  local query = {
    force = place_force,
    position = center,
    radius = radius,
    to_be_upgraded = true,
  }
  local found = surface.find_entities_filtered(query)
  local candidates = {}
  for _, ent in ipairs(found) do
    if still_marked(ent) then
      candidates[#candidates + 1] = {
        ent = ent,
        d2 = util.dist2(character.position, ent.position),
        name = ent.name or "",
      }
    end
  end
  table.sort(candidates, function(a, b)
    if a.d2 ~= b.d2 then
      return a.d2 < b.d2
    end
    if a.ent.position.x ~= b.ent.position.x then
      return a.ent.position.x < b.ent.position.x
    end
    if a.ent.position.y ~= b.ent.position.y then
      return a.ent.position.y < b.ent.position.y
    end
    return a.name < b.name
  end)

  local processed = 0
  for _, cand in ipairs(candidates) do
    if processed >= remaining_slots then
      break
    end
    local ent = cand.ent
    -- Skip invalidated / already-upgraded (paired underground partner).
    if still_marked(ent) then
      local tok, target_proto, target_quality = pcall(function()
        return ent.get_upgrade_target()
      end)
      local skip_filter = name_filter ~= nil
        and (
          not tok
          or not target_proto
          or target_proto.name ~= name_filter
        )
      if not skip_filter then
        processed = processed + 1
        if util.dist2(character.position, ent.position)
          > build_distance * build_distance then
          out_of_range_count = out_of_range_count + 1
        elseif not tok or not target_proto then
          blocked_count = blocked_count + 1
        else
          local target_name = target_proto.name
          local item_name, item_count =
            items_to_place(target_proto, target_name)
          if not item_name then
            blocked_count = blocked_count + 1
          else
            local qname = quality_name_of(target_quality)
            local partner = pair_partner(ent)
            local is_paired_ug = partner ~= nil
            local needed_count =
              (is_paired_ug and 2 or 1) * item_count

            if not inv
              or inv_count(inv, item_name, qname)
                < needed_count then
              missing_items[item_name] =
                (missing_items[item_name] or 0) + needed_count
              missing_items_count = missing_items_count + 1
            else
              local old_name, old_count =
                items_to_place(nil, ent.name)
              old_count = old_count or 1
              local old_q = old_quality_name(ent)
              local partner_old_name, partner_old_count
              local partner_old_q = "normal"
              local old_before = 0
              local partner_before = 0
              if old_name then
                old_before = inv_count(inv, old_name, old_q)
              end
              if is_paired_ug and partner then
                partner_old_name, partner_old_count =
                  items_to_place(nil, partner.name)
                partner_old_count = partner_old_count or 1
                partner_old_q = old_quality_name(partner)
                if partner_old_name then
                  partner_before = inv_count(
                    inv, partner_old_name, partner_old_q
                  )
                end
              end

              local removed = inv.remove(
                stack_id(item_name, needed_count, qname)
              )
              if removed ~= needed_count then
                if removed > 0 then
                  inv.insert(stack_id(item_name, removed, qname))
                end
                blocked_count = blocked_count + 1
              else
                -- Positional apply_upgrade(nil, inv); takes_table=false.
                local aok, upgraded_1, upgraded_2 = pcall(function()
                  return ent.apply_upgrade(nil, inv)
                end)
                if not aok or upgraded_1 == nil then
                  inv.insert(stack_id(
                    item_name, needed_count, qname
                  ))
                  blocked_count = blocked_count + 1
                else
                  if is_paired_ug and upgraded_2 == nil then
                    inv.insert(stack_id(
                      item_name, item_count, qname
                    ))
                  end
                  local ends = 1
                  if upgraded_2 ~= nil then
                    ends = 2
                  end
                  upgraded_count = upgraded_count + ends
                  built_count = built_count + ends
                  upgraded[target_name] =
                    (upgraded[target_name] or 0) + ends
                  -- Vacuum before refund so spilled old items
                  -- cannot be collected after a shortfall insert.
                  if upgraded_1.valid then
                    ground_items.collect_in_area(
                      surface, inv, upgraded_1.bounding_box
                    )
                  end
                  if upgraded_2 and upgraded_2.valid then
                    ground_items.collect_in_area(
                      surface, inv, upgraded_2.bounding_box
                    )
                  end
                  if old_name then
                    refund_old_if_short(
                      inv, old_name, old_count * ends, old_q,
                      old_before
                    )
                  end
                  if ends == 2 and partner_old_name
                    and partner_old_name ~= old_name then
                    refund_old_if_short(
                      inv, partner_old_name,
                      partner_old_count, partner_old_q,
                      partner_before
                    )
                  end
                end
              end
            end
          end
        end
      end
    end
  end

  local remaining_upgrades = 0
  for _, ent in ipairs(surface.find_entities_filtered(query)) do
    if still_marked(ent) then
      local include = true
      if name_filter ~= nil then
        local tok, target_proto = pcall(function()
          return ent.get_upgrade_target()
        end)
        include = tok and target_proto
          and target_proto.name == name_filter
      end
      if include then
        remaining_upgrades = remaining_upgrades + 1
      end
    end
  end

  return {
    upgraded_count = upgraded_count,
    upgraded = upgraded,
    remaining_upgrades = remaining_upgrades,
    missing_items_count = missing_items_count,
    out_of_range_count = out_of_range_count,
    blocked_count = blocked_count,
    built_count = built_count,
  }
end

return upgrade_apply
