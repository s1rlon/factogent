# factorio-api

Bridge between Factorio and its local clients: the Factorio MCP server (`factorio-mcp/`, the player's game interface; exists v0) and dev scripts. Primary in-repo consumer of `rcon_client.py` is `factorio-mcp/server.py`.

## Pieces

| Path | Role |
|---|---|
| `factorio-api/mod/factogent-api/` | Factorio mod; `remote` interface name `factogent` |
| `factorio-api/mod/mod-list.json` | Enables official mods + `factogent-api` (Factorio may rewrite whitespace on server start — content matters, formatting does not) |
| `factorio-api/rcon_client.py` | Stdlib Source-RCON client |
| `factorio-api/scripts/start-server.sh` | Local headless server + RCON on localhost |

## Remote API (v0.2.1)

### Zero-argument calls

| Function | Returns |
|---|---|
| `factogent.ping` | `"pong"` |
| `factogent.get_state` | JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`) |

Call pattern over RCON:

```text
/silent-command rcon.print(remote.call("factogent", "ping"))
```

### Argument-carrying calls (v0.2.1)

New actions take a **single Lua table** (decoded from a JSON string) and return a JSON `{ok, ...}` / `{ok=false, error}` envelope.

| Function | Key args | Returns |
|---|---|---|
| `factogent.observe` | `x`, `y` (required), `radius` (default 16, max 64), `surface` (default `nauvis`) | `{ok=true, center, radius, entity_count, counts, entities}` plus optional `resources` |
| `factogent.place` | `name`, `x`, `y` (required), `direction`, `surface`, `force` | `{ok=true, name, position}` or `{ok=false, error}` |

**`observe` `resources` (v0.2.1):** optional, read-only list of resource patches in the scanned box. Each row is `{name, position={x,y}, amount}` (the resource entity's remaining richness). Capped to the top 25 by `amount` (same bound as `entities`); omitted when empty. Never creates or mutates resources.

Call pattern — the JSON arg is single-quoted (JSON only uses double quotes) so it cannot break out of the console command:

```text
/silent-command rcon.print(remote.call("factogent", "observe", helpers.json_to_table('{"x":0,"y":0,"radius":16}')))
```

**Result envelope:** every argument-carrying call returns either `{ok=true, ...}` on success or `{ok=false, error="<short>"}` on failure. The mod wraps calls in `pcall`; a bad argument returns `{ok=false, error="bad arguments"}` rather than throwing across RCON.

**Injection safety (MCP server side):** the MCP server rejects any argument JSON that contains a single quote or exceeds a small byte cap (`invalid arguments`), so the console command string can never be broken out of.

**v0.2 limitations:**
- `place` creates entities directly (force-owned) without deducting items from any inventory. The headless actor/inventory model (#53) is unresolved; item cost belongs to the follow-up Issue.
- `mine` and `craft` are hand/character actions not yet implemented (deferred to the #53 follow-up).

## Design rules

- Logic lives in the mod; RCON only triggers `remote.call` and prints JSON.
- Prefer programmatic factory primitives as the surface grows.
- Do not commit Factorio binaries, saves, or RCON passwords.

## Logging

| Component | How |
|---|---|
| `rcon_client.py` | stderr via stdlib logging: `-v` (INFO), `-vv` (DEBUG), or `FACTOGENT_LOG_LEVEL`. Never logs the RCON password. |
| `factogent-api` mod | Factorio `log()` lines prefixed `[factogent-api]` → server console-log / `factorio-current.log` |
| `start-server.sh` | Progress on stderr; does not print the password |

```bash
python3 factorio-api/rcon_client.py -vv --ping
```

`--ping` / `--state` retry once on an empty body, then exit non-zero — so a silent first-Lua-command swallow cannot look like success.
