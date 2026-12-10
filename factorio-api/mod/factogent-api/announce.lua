-- Thin chat announce for co-present humans (#262).
-- MCP calls this before action remotes when FACTOGENT_ANNOUNCE=1.

local util = require("util")

local announce = {}

announce.MESSAGE_MAX = 120

function announce.run(args)
  args = args or {}
  for key, _ in pairs(args) do
    if key ~= "message" then
      return util.err_result("bad arguments")
    end
  end

  local message = args.message
  if type(message) ~= "string" or message == "" then
    return util.err_result("bad arguments")
  end

  if #message > announce.MESSAGE_MAX then
    message = string.sub(message, 1, announce.MESSAGE_MAX)
  end

  -- Factorio 2.1 LuaGameScript.print → chat console for all players.
  game.print(message)
  return util.ok_result({})
end

return announce
