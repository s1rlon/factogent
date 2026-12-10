-- Credit force item production stats when agent hand-crafts complete (#235).
-- Factorio 2.1 craft-item research_triggers read these stats; begin_crafting on a
-- headless mod character does not increment them on its own.

local util = require("util")

local craft_stats = {}

local function product_amount(prod)
  if type(prod.amount) == "number" then
    return prod.amount
  end
  -- Probabilistic products: credit the guaranteed floor so triggers stay honest.
  if type(prod.amount_min) == "number" then
    return prod.amount_min
  end
  return 0
end

local function main_item_counts(character)
  local counts = {}
  local inv = character.get_main_inventory()
  if not inv then
    return counts
  end
  local contents = inv.get_contents()
  if not contents then
    return counts
  end
  for _, stack in pairs(contents) do
    if type(stack) == "table" and stack.name then
      counts[stack.name] = (counts[stack.name] or 0) + (stack.count or 0)
    end
  end
  return counts
end

local function item_stat_counts(force, surface, recipe_names)
  local out = {}
  local stats = force.get_item_production_statistics(surface)
  if not stats then
    return out
  end
  for recipe_name, _ in pairs(recipe_names) do
    local proto = prototypes.recipe[recipe_name]
    if proto and proto.products then
      for _, prod in pairs(proto.products) do
        if prod.type == "item" and type(prod.name) == "string" then
          out[prod.name] = stats.get_input_count(prod.name) or 0
        end
      end
    end
  end
  return out
end

--- Snapshot the crafting queue as ordered {recipe, count} rows.
function craft_stats.snapshot_queue(character)
  local rows = {}
  local queue = character.crafting_queue
  if not queue then
    return rows
  end
  for i = 1, #queue do
    local q = queue[i]
    rows[i] = { recipe = q.recipe, count = q.count or 0 }
  end
  return rows
end

local function total_count(rows)
  local n = 0
  for i = 1, #rows do
    n = n + (rows[i].count or 0)
  end
  return n
end

local function queue_recipe_set(rows)
  local set = {}
  for i = 1, #rows do
    if rows[i].recipe then
      set[rows[i].recipe] = true
    end
  end
  return set
end

--- Credit item products for `units` completions of `recipe_name` (skip fluids).
--- Guard: if engine input count already advanced since last snapshot, only credit the gap.
function craft_stats.credit_recipe(force, surface, recipe_name, units, prev_stats)
  if not force or not surface or type(recipe_name) ~= "string" or not units or units < 1 then
    return
  end
  local proto = prototypes.recipe[recipe_name]
  if not proto or not proto.products then
    return
  end
  local stats = force.get_item_production_statistics(surface)
  if not stats then
    return
  end
  prev_stats = prev_stats or {}
  for _, prod in pairs(proto.products) do
    if prod.type == "item" and type(prod.name) == "string" then
      local per = product_amount(prod)
      if per > 0 then
        local want = per * units
        local before = stats.get_input_count(prod.name) or 0
        local seen = prev_stats[prod.name]
        if seen ~= nil and before > seen then
          -- Engine already moved stats for this completion — credit only the shortfall.
          want = want - (before - seen)
        end
        if want > 0 then
          stats.on_flow(prod.name, want)
          util.flog(
            "craft_stats on_flow item="
              .. prod.name
              .. " amount="
              .. tostring(want)
              .. " recipe="
              .. recipe_name
              .. " before="
              .. tostring(before)
              .. " after="
              .. tostring(stats.get_input_count(prod.name) or 0)
          )
        end
      end
    end
  end
end

local function looks_like_completion(prev_progress, curr_progress, inv_gain, head_still_same_recipe)
  -- Near-done progress, progress reset while same recipe continues, inventory gain,
  -- or head advanced after progress had started (intermediates may be consumed same-tick).
  if inv_gain then
    return true
  end
  if prev_progress >= 0.98 then
    return true
  end
  if head_still_same_recipe and curr_progress + 0.001 < prev_progress then
    return true
  end
  if (not head_still_same_recipe) and prev_progress > 0.05 then
    return true
  end
  return false
end

local function product_inventory_gain(prev_inv, curr_inv, recipe_name)
  local proto = prototypes.recipe[recipe_name]
  if not proto or not proto.products then
    return false
  end
  for _, prod in pairs(proto.products) do
    if prod.type == "item" and type(prod.name) == "string" then
      local before = prev_inv[prod.name] or 0
      local after = curr_inv[prod.name] or 0
      if after > before then
        return true
      end
    end
  end
  return false
end

--- Arm the on_tick craft watch after begin_crafting queues work.
function craft_stats.arm(character, force, surface)
  if not character or not character.valid then
    return
  end
  local queue = craft_stats.snapshot_queue(character)
  local stats_snap = {}
  if force and surface then
    stats_snap = item_stat_counts(force, surface, queue_recipe_set(queue))
  end
  storage.agent_craft_watch = {
    queue = queue,
    progress = character.crafting_queue_progress or 0,
    inv = main_item_counts(character),
    stats = stats_snap,
  }
end

--- Clear watch (idle / missing character). Avoids on_tick spin (#198 caution).
function craft_stats.clear()
  storage.agent_craft_watch = nil
end

function craft_stats.is_armed()
  return storage.agent_craft_watch ~= nil
end

--- Per-tick: detect head-of-queue craft completions and credit production stats.
function craft_stats.tick(character, force, surface)
  if not character or not character.valid or not force or not surface then
    craft_stats.clear()
    return
  end

  local watch = storage.agent_craft_watch
  if not watch then
    -- Self-arm if a queue appeared without craft.lua (e.g. save/load mid-craft).
    local queue = character.crafting_queue
    if queue and #queue > 0 then
      craft_stats.arm(character, force, surface)
    end
    return
  end

  local prev_queue = watch.queue or {}
  local prev_progress = watch.progress or 0
  local prev_inv = watch.inv or {}
  local prev_stats = watch.stats or {}
  local curr_queue = craft_stats.snapshot_queue(character)
  local curr_progress = character.crafting_queue_progress or 0
  local curr_inv = main_item_counts(character)

  local prev_head = prev_queue[1]
  local curr_head = curr_queue[1]

  if prev_head and prev_head.recipe then
    local finished = 0
    local same_recipe = curr_head and curr_head.recipe == prev_head.recipe
    if same_recipe then
      finished = math.max(0, (prev_head.count or 0) - (curr_head.count or 0))
    else
      -- Head recipe changed or queue emptied: remaining prev head units left the queue.
      finished = prev_head.count or 0
    end

    if finished > 0 then
      local inv_gain = product_inventory_gain(prev_inv, curr_inv, prev_head.recipe)
      if looks_like_completion(prev_progress, curr_progress, inv_gain, same_recipe) then
        craft_stats.credit_recipe(force, surface, prev_head.recipe, finished, prev_stats)
      else
        util.flog(
          "craft_stats skip non-complete recipe="
            .. tostring(prev_head.recipe)
            .. " finished="
            .. tostring(finished)
            .. " progress="
            .. tostring(prev_progress)
            .. "->"
            .. tostring(curr_progress)
        )
      end
    end
  end

  if total_count(curr_queue) < 1 then
    craft_stats.clear()
    return
  end

  storage.agent_craft_watch = {
    queue = curr_queue,
    progress = curr_progress,
    inv = curr_inv,
    stats = item_stat_counts(force, surface, queue_recipe_set(curr_queue)),
  }
end

return craft_stats
