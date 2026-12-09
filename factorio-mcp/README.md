# factorio-mcp

Local-only **Factorio MCP server** over `factorio-api`/RCON. Stdlib Python, stdio transport. Four tools: `ping`, `get_state` (read-only), `observe` (read-only area scan), and `place` (write).

**Local only.** RCON is private (localhost/LAN). Cloud delivery agents never get this MCP. The RCON password stays in `.cache/rcon.password` (or `FACTOGENT_RCON_PASSWORD`); it is never a tool argument or tool output.

## Run

From any MCP client that speaks stdio + legacy MCP:

```bash
python3 <repo>/factorio-mcp/server.py
```

Env (same as `factorio-api`):

| Variable | Default |
|---|---|
| `FACTOGENT_RCON_HOST` | `127.0.0.1` |
| `FACTOGENT_RCON_PORT` | `27015` |
| `FACTOGENT_RCON_PASSWORD` | (else `.cache/rcon.password`) |
| `FACTOGENT_LOG_LEVEL` | `WARNING` (logs → stderr only) |

Stdout is JSON-RPC only. Logs go to stderr.

## Tools

OpenCode exposes them as `factorio_<tool>` (`<server>_<tool>`).

| Tool | Input | Result |
|---|---|---|
| `ping` | — | text `pong` |
| `get_state` | — | compact JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`) |
| `observe` | `x`, `y` (required), `radius` (default 16, max 64), `surface` (default `nauvis`) | compact JSON: `center`, `radius`, `entity_count`, `counts` (name→count), `entities` (top-25 rows), optional `resources` (top-25 by amount: `{name, position, amount}`) |
| `place` | `name`, `x`, `y` (required), `direction` (0/2/4/6, default 0), `surface` (default `nauvis`), `force` (default `player`) | compact JSON `{ok, name, position}` or `isError` |

`observe` has `readOnlyHint: true`. `place` does not (it mutates the world).

**`resources`:** read-only richness data from the mod (`factogent-api` v0.2.1+). Capped like `entities` (top 25 by `amount`); omitted when empty. The MCP `observe` `inputSchema` and `server.py` are unchanged — the field is a pure pass-through of the mod JSON.

**v0 limitation:** `place` creates the entity directly (force-owned) and does not deduct items from any inventory. There is no headless actor/inventory model yet (#53). `mine` and `craft` are deferred to the follow-up Issue that resolves #53.

Output caps: `observe` returns at most 25 entity rows and at most 25 resource rows, and clamps radius to 64. This keeps output bounded for the ~128k player context window.

Failures return `isError: true` with a fixed short text (never a JSON-RPC error, never the password or an absolute host path):

| Text | When |
|---|---|
| `rcon unreachable` | `OSError` / `socket.timeout` / connection refused |
| `rcon auth failed` | `RconError` whose message contains `authentication` |
| `rcon error` | any other `RconError` (command rejected, connection closed, unexpected auth id) |
| `rcon password file missing` | `load_password` raises `SystemExit` |
| `empty reply (is factogent-api loaded?)` | empty RCON body after retry |
| `get_state reply was not JSON` | non-JSON `get_state` body |
| `invalid arguments` | arg string contains a single quote or exceeds the size cap |
| `action reply was not JSON` | action returned non-JSON or missing `ok` field |
| `action error` | mod returned `{ok=false}` with no error string |
| `<short mod error>` | mod returned `{ok=false, error="<text>"}` (clamped to 120 chars) |

## Tests

```bash
# offline (no Factorio)
python3 -m unittest discover -s factorio-mcp -v

# live (headless server already up)
FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -v
```

Live tests need the local headless stack (`factorio-api/scripts/start-server.sh` + RCON). Cloud Agents may run that recipe **inside their own VM** for e2e smoke; they still must not attach this MCP as a Cloud agent tool. Full Cloud start/stop recipe: [`docs/cursor-cloud.md`](../docs/cursor-cloud.md#live-mcp-tests-e2e).

## Wire into a client

Point the client at `python3 <repo>/factorio-mcp/server.py` over stdio. For OpenCode, see [`player/`](../player/).
