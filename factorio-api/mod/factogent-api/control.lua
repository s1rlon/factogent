-- Minimal remote interface for programmatic agent control over RCON.
-- Keep RCON payloads tiny: logic lives here; callers use remote.call.
-- Logs go to Factorio's log (factorio-current.log / console-log).

local PREFIX = "[factogent-api] "

local function flog(message)
  log(PREFIX .. message)
end

local function json_encode(value)
  return helpers.table_to_json(value)
end

local function register_interface()
  remote.add_interface("factogent", {
    ping = function()
      flog("ping tick=" .. tostring(game.tick))
      return "pong"
    end,

    ---@return string JSON snapshot safe with zero connected players
    get_state = function()
      flog("get_state begin tick=" .. tostring(game.tick))
      local forces = {}
      for _, force in pairs(game.forces) do
        forces[#forces + 1] = {
          name = force.name,
          research_progress = force.research_progress,
          current_research = force.current_research and force.current_research.name or nil,
        }
      end

      local surface_count = 0
      for _ in pairs(game.surfaces) do
        surface_count = surface_count + 1
      end

      local payload = {
        tick = game.tick,
        speed = game.speed,
        surface_count = surface_count,
        player_count = #game.connected_players,
        forces = forces,
      }
      local encoded = json_encode(payload)
      flog(
        "get_state ok surfaces="
          .. tostring(surface_count)
          .. " players="
          .. tostring(payload.player_count)
          .. " bytes="
          .. tostring(#encoded)
      )
      return encoded
    end,
  })
  flog("remote interface 'factogent' registered")
end

script.on_init(function()
  flog("on_init")
  register_interface()
end)

script.on_load(function()
  -- remote interfaces must be re-registered on load
  flog("on_load")
  register_interface()
end)

script.on_configuration_changed(function(event)
  flog("on_configuration_changed")
  if event.mod_changes and event.mod_changes["factogent-api"] then
    local change = event.mod_changes["factogent-api"]
    flog(
      "mod change old="
        .. tostring(change.old_version)
        .. " new="
        .. tostring(change.new_version)
    )
  end
end)
