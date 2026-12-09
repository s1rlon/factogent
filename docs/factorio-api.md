# factorio-api

Bridge between Factorio and its local clients: the Factorio MCP server (`factorio-mcp/`, the player's game interface; exists v0) and dev scripts. Primary in-repo consumer of `rcon_client.py` is `factorio-mcp/server.py`.

## Pieces

| Path | Role |
|---|---|
| `factorio-api/mod/factogent-api/` | Factorio mod; `remote` interface name `factogent` (domain modules: `control.lua` entry + `util`/`agent`/`observe`/`place`/`mine`/`craft`/`tick`) |
| `factorio-api/mod/mod-list.json` | Enables official mods + `factogent-api` (Factorio may rewrite whitespace on server start — content matters, formatting does not) |
| `factorio-api/rcon_client.py` | Stdlib Source-RCON client |
| `factorio-api/scripts/start-server.sh` | Local headless server + RCON on localhost |

## Remote API (v0.3.1)

### Zero-argument calls

| Function | Returns |
|---|---|
| `factogent.ping` | `"pong"` |
| `factogent.get_state` | JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`, optional capped `agent`) |

Call pattern over RCON:

```text
/silent-command rcon.print(remote.call("factogent", "ping"))
```

**`get_state` `agent` (v0.3.1):** present only when the mod-managed agent character already exists. Includes `unit_number`, `position`, capped `inventory` (top 20 by count), capped `crafting_queue` (`size`, `progress`, up to 10 items), optional `mining` (progressive job: `remaining_ticks`, name, position), optional `moving` (path/walk), and `last_error` when an async walk/mine step failed. `get_state` does **not** spawn the character — it is the SoT for polling multi-tick mine/move.

### Argument-carrying calls (v0.3.1)

Actions take a **single Lua table** (decoded from a JSON string) and return a JSON `{ok, ...}` / `{ok=false, error}` envelope.

| Function | Key args | Returns |
|---|---|---|
| `factogent.observe` | `x`, `y` (required), `radius` (default 16, max 64), `surface` (default `nauvis`) | `{ok=true, center, radius, entity_count, counts, entities}` plus optional `resources` |
| `factogent.place` | `name`, `x`, `y` (required), `direction`, `surface`, `force` | `{ok=true, name, position, inventory}` or `{ok=false, error}` |
| `factogent.mine` | `x`, `y` (required); optional `name`, `surface`, `duration` (seconds, default 1, max 30), `move` `{x,y}` | `{ok=true, status, name, position, …}` or `{ok=false, error}` |
| `factogent.craft` | `recipe` (required), optional `count` (queue depth, default 1, max 50), `surface` | `{ok=true, recipe, queued, inventory, crafting_queue}` or `{ok=false, error}` |

**Agent character (v0.3.1):** create-if-missing **visible** `character` entity on force `player`, stored in Factorio 2.x `storage` (unit number + surface + position). Tools always target this character; they **never** assign or drive a connected human’s `LuaPlayer.character`. A joining human must be able to **see** the AI character in-world.

**`mine` (binding [#77](https://github.com/s1rlon/factogent/issues/77)):** finds a real mineable entity within ≤1 tile of `(x, y)` (optional `name` filter). Starts progressive **`mining_state`** for **`duration` seconds** (default 1, max 30 → ticks via ×60); returns promptly (`status=mining` or `moving`). **Do not** block RCON for the full duration — poll **`get_state.agent.mining`** (`remaining_ticks`, position, name). **No `amount` argument**; never invents loot or edits `entity.amount`; never teleports.

- **Reach:** without `move`, requires `can_reach_entity` else `{ok=false, error="out of range"}`.
- **Optional `move` `{x,y}`:** minimal in-mod **AAI-style** walk — `surface.request_path` + per-tick `walking_state` (no AAI mod dependency, no teleport). Factorio 2.1 path requests use an **origin-centered** collision box, explicit player/train/`is_object` layers, and `entity_to_ignore` = the agent (`mine.request_walk`); `try_again_later` is re-issued with a small retry cap. After arrival, mines only if in range; path failure → `unreachable` (surfaced on later `get_state.agent.last_error` when async).

Errors: `no resource`, `out of range`, `bad arguments`, `unreachable` (async).

**`craft`:** calls `character.begin_crafting` so ingredients leave inventory and crafts take game time / queue deps. `count` is queue depth, not free items. Errors: `unknown recipe`, `missing ingredients`, `bad arguments`. Poll `get_state.agent.crafting_queue` (or craft result) across ticks.

**`place`:** requires the place-result item in the agent character inventory, removes it, then places (or fails `missing items` / rolls back on place failure). Keeps `can_place_entity` / `unknown entity` / `cannot place`. Agent character is always force `player`; `force` arg only owns the placed entity.

**`observe` `resources`:** optional, read-only list of resource patches in the scanned box. Each row is `{name, position={x,y}, amount}` (remaining richness). Capped to the top 25 by `amount`; omitted when empty. Never creates or mutates resources. Find ore with `observe` → `world-state` helpers, then `mine` (optionally with `move` near the patch) + `get_state` poll.

Call pattern — the JSON arg is single-quoted (JSON only uses double quotes) so it cannot break out of the console command:

```text
/silent-command rcon.print(remote.call("factogent", "observe", helpers.json_to_table('{"x":0,"y":0,"radius":16}')))
```

**Result envelope:** every argument-carrying call returns either `{ok=true, ...}` on success or `{ok=false, error="<short>"}` on failure. The mod wraps calls in `pcall`; a bad argument returns `{ok=false, error="bad arguments"}` rather than throwing across RCON.

**Injection safety (MCP server side):** the MCP server rejects any argument JSON that contains a single quote or exceeds a small byte cap (`invalid arguments`), so the console command string can never be broken out of.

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
