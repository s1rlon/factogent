"""Generated Lua probe for the dump command (#745).

The probe is self-contained (small bounded JSON writer + sanitizer), single
console line, every member read `pcall`-wrapped, and verify-only by
construction (see api_docs.whitelist). Call styles below were verified live
on 2.1.25 during the #745 smoke:

- runtime-chain (LuaEntity -> LuaControl) getters: dynamic colon equivalent
  `ent[g](ent)` — the binding consumes the receiver as its first argument.
- prototype-chain (LuaEntityPrototype -> LuaPrototypeBase) getters: DOT
  `proto[g]()` — their only optional param is `quality`, so passing the
  receiver shifts it into `quality` (#744 gotcha).
- table-argument surface search: DOT `surf.find_entities_filtered{…}` —
  the binding takes the filter table without a receiver; a colon-call adds
  self as a 2nd argument and fails Factorio's arity check ("Expected 1
  argument but 2 were given").
"""

from __future__ import annotations

import re

from api_docs.cache import DocsError

# Dump probe bounds (#745 risks: keep the RCON reply small enough to drain).
# The depth/entry caps guard NESTED data values (san applies them); the
# top-level result tables are whitelist-bounded and must not truncate.
PROBE_RADIUS = 8
PROBE_LIMIT = 256
MAX_DEPTH = 4
MAX_TABLE_ENTRIES = 64
MAX_STRING_LEN = 200
MAX_USERDATA_LEN = 96

_LUA_PROBE = r"""
do
local function jesc(s)
  local o={} for i=1,#s do local c=s:sub(i,i) local b=c:byte()
    if c=='"' then o[#o+1]='\\"' elseif c=='\\' then o[#o+1]='\\\\'
    elseif b<32 then o[#o+1]=string.format('\\u%04x',b)
    else o[#o+1]=c end end
  return table.concat(o)
end
local function jnum(v)
  if v~=v or v==math.huge or v==-math.huge then return 'null' end
  return string.format('%.14g',v)
end
local function jenc(v,d)
  if d>5 then return '"<max-depth>"' end
  local t=type(v)
  if t=='nil' then return 'null' end
  if t=='boolean' then return v and 'true' or 'false' end
  if t=='number' then return jnum(v) end
  if t=='string' then return '"'..jesc(v)..'"' end
  if t~='table' then return '"'..jesc(tostring(v))..'"' end
  local n,arr=0,true
  for k in pairs(v) do
    if type(k)~='number' or k%1~=0 or k<1 then arr=false break end
    if k>n then n=k end
  end
  if arr then for i=1,n do if v[i]==nil then arr=false break end end end
  local o={}
  if arr and n>0 then
    for i=1,n do o[#o+1]=jenc(v[i],d+1) end
    return '['..table.concat(o,',')..']'
  end
  local m=0
  for k,val in pairs(v) do
    m=m+1 if d>=2 and m>__ENTRIES__ then break end
    o[#o+1]=jenc(tostring(k),0)..':'..jenc(val,d+1)
  end
  return '{'..table.concat(o,',')..'}'
end
local function san(v,d)
  if d>__DEPTH__ then return '<max-depth>' end
  local t=type(v)
  if t=='userdata' then
    local ok,s=pcall(tostring,v)
    if ok and type(s)=='string' then
      if #s>__UDLEN__ then s=s:sub(1,__UDLEN_M3__)..'...' end
      return s
    end
    return '<userdata>'
  end
  if t=='function' then return '<function>' end
  if t=='string' then
    if #v>__STRLEN__ then v=v:sub(1,__STRLEN_M3__)..'...' end
    return v
  end
  if t~='table' then return v end
  local o={} local m=0
  for k,val in pairs(v) do
    m=m+1 if m>__ENTRIES__ then break end
    o[k]=san(val,d+1)
  end
  return o
end
local ok,err=pcall(function()
  local out={runtime={},prototype={}}
  local surf=game.surfaces[__SURF__]
  if not surf then rcon.print('{"error":"surface not found: __SURF_TXT__"}') return end
  local found=surf.find_entities_filtered{name=__ENAME__,position={x=__X__,y=__Y__},radius=__RADIUS__,limit=__LIMIT__}
  local ent
  if __UNIT__ then
    for _,e in ipairs(found or {}) do
      if e.unit_number==__UNIT__ then ent=e break end
    end
    if not ent then rcon.print('{"error":"no __ENAME_TXT__ with unit_number __UNIT__ near __POS__"}') return end
  else
    ent=(found or {})[1]
    if not ent then rcon.print('{"error":"no __ENAME_TXT__ near __POS__ (radius __RADIUS__)"}') return end
  end
  local proto=ent.prototype
  for _,k in ipairs(__RATTRS__) do
    local o1,v=pcall(function() return ent[k] end)
    if o1 and v~=nil then out.runtime[k]=san(v,0) end
  end
  for _,g in ipairs(__RGETS__) do
    local o2,v=pcall(function() return ent[g](ent) end)
    if o2 and v~=nil then out.runtime[g]=san(v,0) end
  end
  for _,k in ipairs(__PATTRS__) do
    local o3,v=pcall(function() return proto[k] end)
    if o3 and v~=nil then out.prototype[k]=san(v,0) end
  end
  for _,g in ipairs(__PGETS__) do
    local o4,v=pcall(function() return proto[g]() end)
    if o4 and v~=nil then out.prototype[g]=san(v,0) end
  end
  rcon.print(jenc(out,0))
end)
if not ok then rcon.print('{"error":'..jesc(tostring(err))..'}') end
end
"""


def lua_str(s: str) -> str:
    """Lua string literal (LuaJIT-safe: no \\u escapes; UTF-8 passes through)."""
    out = ['"']
    for ch in s:
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif ord(ch) < 32:
            out.append('\\%d' % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def lua_raw_text(s: str) -> str:
    """Escape for embedding in a single-quoted Lua string (error messages)."""
    return s.replace("\\", "\\\\").replace("'", "\\'")


def lua_list(names: list[str]) -> str:
    return "{" + ",".join(lua_str(n) for n in names) + "}"


def lua_num(v: float) -> str:
    return repr(float(v))


def build_probe_script(plan: dict, name: str, x: float, y: float,
                       surface: str | None, unit_number: int | None) -> str:
    surf_expr = "1" if surface is None else lua_str(surface)
    surf_name = "game.surfaces[1]" if surface is None else surface
    script = _LUA_PROBE
    repl = {
        "__SURF__": surf_expr,
        "__SURF_TXT__": lua_raw_text(surf_name),
        "__ENAME__": lua_str(name),
        "__ENAME_TXT__": lua_raw_text(name),
        "__X__": lua_num(x),
        "__Y__": lua_num(y),
        "__RADIUS__": str(PROBE_RADIUS),
        "__LIMIT__": str(PROBE_LIMIT),
        "__UNIT__": str(int(unit_number)) if unit_number is not None
        else "nil",
        "__POS__": f"{x:g},{y:g}",
        "__RATTRS__": lua_list(plan["runtime_attrs"]),
        "__RGETS__": lua_list(plan["runtime_getters"]),
        "__PATTRS__": lua_list(plan["proto_attrs"]),
        "__PGETS__": lua_list(plan["proto_getters"]),
        "__DEPTH__": str(MAX_DEPTH),
        "__ENTRIES__": str(MAX_TABLE_ENTRIES),
        "__STRLEN__": str(MAX_STRING_LEN),
        "__STRLEN_M3__": str(MAX_STRING_LEN - 3),
        "__UDLEN__": str(MAX_USERDATA_LEN),
        "__UDLEN_M3__": str(MAX_USERDATA_LEN - 3),
    }
    for token, value in repl.items():
        script = script.replace(token, value)
    leftover = re.findall(r"__[A-Z0-9_]+__", script)
    if leftover:
        raise DocsError("probe template tokens left unsubstituted: "
                        f"{sorted(set(leftover))}")
    # One console line: Lua is whitespace-insensitive here (no `--` comments
    # in the template), so joining lines keeps /silent-command unambiguous.
    return " ".join(script.split())