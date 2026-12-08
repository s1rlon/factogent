# factorio-api

Bridge between Factorio and its local clients: the Factorio MCP server (`factorio-mcp/`, the player's game interface; exists v0) and dev scripts. Primary in-repo consumer of `rcon_client.py` is `factorio-mcp/server.py`.

## Pieces

| Path | Role |
|---|---|
| `factorio-api/mod/factogent-api/` | Factorio mod; `remote` interface name `factogent` |
| `factorio-api/mod/mod-list.json` | Enables official mods + `factogent-api` (Factorio may rewrite whitespace on server start — content matters, formatting does not) |
| `factorio-api/rcon_client.py` | Stdlib Source-RCON client |
| `factorio-api/scripts/start-server.sh` | Local headless server + RCON on localhost |

## Remote API (v0)

- `factogent.ping` → `"pong"`
- `factogent.get_state` → JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`)

Call pattern over RCON:

```text
/silent-command rcon.print(remote.call("factogent", "ping"))
```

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
