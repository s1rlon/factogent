-- Minimal remote interface for programmatic agent control over RCON.
-- Keep RCON payloads tiny: logic lives in domain modules; callers use remote.call.
-- Logs go to Factorio's log (factorio-current.log / console-log).

local util = require("util")
local agent = require("agent")
local announce = require("announce")
local observe = require("observe")
local observe_counts = require("observe_counts")
local observe_map = require("observe_map")
local place = require("place")
local place_line = require("place_line")
local place_tiles = require("place_tiles")
local blueprint = require("blueprint")
local move = require("move")
local mine = require("mine")
local pickup_items = require("pickup_items")
local craft = require("craft")
local craft_queue = require("craft_queue")
local inventory = require("inventory")
local entity_inventory = require("entity_inventory")
local get_entity = require("get_entity")
local research = require("research")
local set_recipe = require("set_recipe")
local rotate_flip = require("rotate_flip")
local inspect_terrain = require("inspect_terrain")
local find_nearest = require("find_nearest")
local find_patches = require("find_patches")
local factory_overview = require("factory_overview")
local map_tag = require("map_tag")
local ore_patch_details = require("ore_patch_details")
-- #863: find_nearest resource hits reuse the ore_patch_details flood-fill.
find_nearest.set_patch_summarizer(ore_patch_details.summarize_seed)
local trace_network = require("trace_network")
local place_preview = require("place_preview")
local item = require("item")
local production_stats = require("production_stats")
local milestone_snapshot = require("milestone_snapshot")
local viewport_entities = require("viewport_entities")
local tick = require("tick")
local prototype_stats = require("prototype_stats")

local function register_interface()
  remote.add_interface("factogent", {
    ping = function()
      util.flog("ping tick=" .. tostring(game.tick))
      -- Loaded mod + engine identity for QA drift checks (#266 / #673);
      -- MCP attaches mcp_version.
      return util.json_encode({
        ok = "pong",
        mod_version = script.active_mods["factogent-api"] or nil,
        factorio_version = script.active_mods["base"] or nil,
        tick = game.tick,
      })
    end,

    announce = function(args)
      local ok, result = pcall(announce.run, args or {})
      if not ok then
        util.flog("announce pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    ---@return string JSON snapshot safe with zero connected players
    get_state = function()
      util.flog("get_state begin tick=" .. tostring(game.tick))
      local forces = {}
      for _, force in pairs(game.forces) do
        forces[#forces + 1] = {
          name = force.name,
          research_progress = force.research_progress,
          current_research = force.current_research and force.current_research.name or nil,
        }
      end

      -- Every surface + its player-force building count (#822): O(1)
      -- engine count, zero FoW leak, never spawns the character. Sorted
      -- by name; surface_count stays #surfaces (back-compat).
      local surfaces = {}
      for name, surf in pairs(game.surfaces) do
        surfaces[#surfaces + 1] = {
          name = name,
          player_entities = surf.count_entities_filtered({ force = "player" }),
        }
      end
      table.sort(surfaces, function(a, b)
        return a.name < b.name
      end)
      local surface_count = #surfaces

      local payload = {
        tick = game.tick,
        speed = game.speed,
        surface_count = surface_count,
        surfaces = surfaces,
        player_count = #game.connected_players,
        forces = forces,
      }

      -- Optional agent status when character already exists (get_state does not spawn).
      local surface = game.surfaces["nauvis"] or game.surfaces[1]
      local force = game.forces["player"]
      if surface and force then
        local character = agent.find_agent_character(surface, force)
        if character and character.valid then
          local agent_payload = {
            unit_number = character.unit_number,
            position = { x = character.position.x, y = character.position.y },
            inventory = agent.inventory_slot_summary(character),
            crafting_queue = agent.craft_queue_snippet(character),
            mining = agent.mining_snippet(character),
            moving = agent.moving_snippet(),
          }
          if storage.agent_last_error then
            agent_payload.last_error = storage.agent_last_error
          end
          -- Live effective character stats (#805): sparse/additive; the
          -- helper is read-only and never spawns (find-only preserved).
          local stats = prototype_stats.character_stats(character, force)
          if stats ~= nil then
            agent_payload.stats = stats
          end
          payload.agent = agent_payload
        end
      end

      local encoded = util.json_encode(payload)
      util.flog(
        "get_state ok surfaces="
          .. tostring(surface_count)
          .. " players="
          .. tostring(payload.player_count)
          .. " bytes="
          .. tostring(#encoded)
      )
      return encoded
    end,

    observe = function(args)
      local ok, result = pcall(observe.run, args or {})
      if not ok then
        util.flog("observe pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    observe_counts = function(args)
      local ok, result = pcall(observe_counts.run, args or {})
      if not ok then
        util.flog("observe_counts pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    observe_map = function(args)
      local ok, result = pcall(observe_map.run, args or {})
      if not ok then
        util.flog("observe_map pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    place = function(args)
      local ok, result = pcall(place.run, args or {})
      if not ok then
        util.flog("place pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    place_line = function(args)
      local ok, result = pcall(place_line.run, args or {})
      if not ok then
        util.flog("place_line pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    place_tiles = function(args)
      local ok, result = pcall(place_tiles.run, args or {})
      if not ok then
        util.flog("place_tiles pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    capture_blueprint = function(args)
      local ok, result = pcall(blueprint.capture, args or {})
      if not ok then
        util.flog("capture_blueprint pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    place_blueprint = function(args)
      local ok, result = pcall(blueprint.place, args or {})
      if not ok then
        util.flog("place_blueprint pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    build_ghosts = function(args)
      local ok, result = pcall(blueprint.build_ghosts, args or {})
      if not ok then
        util.flog("build_ghosts pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    move = function(args)
      local ok, result = pcall(move.run, args or {})
      if not ok then
        util.flog("move pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    mine = function(args)
      local ok, result = pcall(mine.run, args or {})
      if not ok then
        util.flog("mine pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    pickup_items = function(args)
      local ok, result = pcall(pickup_items.run, args or {})
      if not ok then
        util.flog("pickup_items pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    craft = function(args)
      local ok, result = pcall(craft.run, args or {})
      if not ok then
        util.flog("craft pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    get_craft_queue = function()
      local ok, result = pcall(craft_queue.run)
      if not ok then
        util.flog("get_craft_queue pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    get_inventory = function()
      local ok, result = pcall(inventory.run)
      if not ok then
        util.flog("get_inventory pcall error: " .. tostring(result))
        return util.err_result("inventory error")
      end
      return result
    end,

    insert = function(args)
      local ok, result = pcall(entity_inventory.insert, args or {})
      if not ok then
        util.flog("insert pcall error: " .. tostring(result))
        return util.err_result("entity inventory error")
      end
      return result
    end,

    take = function(args)
      local ok, result = pcall(entity_inventory.take, args or {})
      if not ok then
        util.flog("take pcall error: " .. tostring(result))
        return util.err_result("entity inventory error")
      end
      return result
    end,

    get_entity_inventory = function(args)
      local ok, result = pcall(entity_inventory.get, args or {})
      if not ok then
        util.flog("get_entity_inventory pcall error: " .. tostring(result))
        return util.err_result("entity inventory error")
      end
      return result
    end,

    get_entity = function(args)
      local ok, result = pcall(get_entity.run, args or {})
      if not ok then
        util.flog("get_entity pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    get_research = function(args)
      local ok, result = pcall(research.get, args or {})
      if not ok then
        util.flog("get_research pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    get_item = function(args)
      local ok, result = pcall(item.get, args or {})
      if not ok then
        util.flog("get_item pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    get_production_stats = function(args)
      local ok, result = pcall(production_stats.get, args or {})
      if not ok then
        util.flog("get_production_stats pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    milestone_snapshot = function(args)
      local ok, result = pcall(milestone_snapshot.get, args or {})
      if not ok then
        util.flog("milestone_snapshot pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    viewport_entities = function(args)
      local ok, result = pcall(viewport_entities.run, args or {})
      if not ok then
        util.flog("viewport_entities pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    set_research = function(args)
      local ok, result = pcall(research.set, args or {})
      if not ok then
        util.flog("set_research pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    set_recipe = function(args)
      local ok, result = pcall(set_recipe.run, args or {})
      if not ok then
        util.flog("set_recipe pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    rotate = function(args)
      local ok, result = pcall(rotate_flip.rotate, args or {})
      if not ok then
        util.flog("rotate pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    flip = function(args)
      local ok, result = pcall(rotate_flip.flip, args or {})
      if not ok then
        util.flog("flip pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    inspect_terrain = function(args)
      local ok, result = pcall(inspect_terrain.run, args or {})
      if not ok then
        util.flog("inspect_terrain pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    find_nearest = function(args)
      local ok, result = pcall(find_nearest.run, args or {})
      if not ok then
        util.flog("find_nearest pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    find_patches = function(args)
      local ok, result = pcall(find_patches.run, args or {})
      if not ok then
        util.flog("find_patches pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    get_factory_overview = function(args)
      local ok, result = pcall(factory_overview.run, args or {})
      if not ok then
        util.flog("get_factory_overview pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    map_tag = function(args)
      local ok, result = pcall(map_tag.run, args or {})
      if not ok then
        util.flog("map_tag pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    ore_patch_details = function(args)
      local ok, result = pcall(ore_patch_details.run, args or {})
      if not ok then
        util.flog("ore_patch_details pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    trace_network = function(args)
      local ok, result = pcall(trace_network.run, args or {})
      if not ok then
        util.flog("trace_network pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,

    place_preview = function(args)
      local ok, result = pcall(place_preview.run, args or {})
      if not ok then
        util.flog("place_preview pcall error: " .. tostring(result))
        return util.err_result("bad arguments")
      end
      return result
    end,
  })
  util.flog("remote interface 'factogent' registered")
end

script.on_init(function()
  util.flog("on_init")
  storage.agent_character_unit_number = storage.agent_character_unit_number or nil
  -- World-ready bootstrap (#225 / #341): spawn orphan character if missing (headless-safe).
  local surface = game.surfaces["nauvis"] or game.surfaces[1]
  local force = game.forces["player"]
  agent.bootstrap_if_needed(surface, force)
  register_interface()
end)

script.on_load(function()
  -- remote interfaces must be re-registered on load
  util.flog("on_load")
  register_interface()
end)

script.on_configuration_changed(function(event)
  util.flog("on_configuration_changed")
  if event.mod_changes and event.mod_changes["factogent-api"] then
    local change = event.mod_changes["factogent-api"]
    util.flog(
      "mod change old="
        .. tostring(change.old_version)
        .. " new="
        .. tostring(change.new_version)
    )
  end
end)

tick.register()
