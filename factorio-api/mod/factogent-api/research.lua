-- Queue research via LuaForce.add_research (no researched=true cheats).

local util = require("util")

local research = {}

function research.set(args)
  local name = args.name
  if type(name) ~= "string" or name == "" then
    return util.err_result("bad arguments")
  end

  local force, ferr = util.resolve_force("player")
  if ferr then
    return util.err_result(ferr)
  end

  local tech = force.technologies[name]
  if not tech then
    return util.err_result("unknown technology")
  end

  if tech.researched or not force.research_enabled then
    return util.err_result("cannot research")
  end

  local queued = force.add_research(name)
  if not queued then
    return util.err_result("cannot research")
  end

  util.flog("set_research name=" .. name)
  return util.ok_result({
    name = name,
    queued = true,
    current_research = force.current_research and force.current_research.name or nil,
    research_progress = force.research_progress,
  })
end

return research
