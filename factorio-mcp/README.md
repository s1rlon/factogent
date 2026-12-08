# factorio-mcp

Local-only **Factorio MCP server** over `factorio-api`/RCON. Stdlib Python, stdio transport. Two read-only tools: `ping` and `get_state`.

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

OpenCode exposes them as `factorio_ping` / `factorio_get_state` (`<server>_<tool>`).

| Tool | Result |
|---|---|
| `ping` | text `pong` |
| `get_state` | compact JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`) |

Failures return `isError: true` with a fixed short text (never a JSON-RPC error, never the password or an absolute host path):

| Text | When |
|---|---|
| `rcon unreachable` | `OSError` / `socket.timeout` / connection refused |
| `rcon auth failed` | `RconError` whose message contains `authentication` |
| `rcon error` | any other `RconError` (command rejected, connection closed, unexpected auth id) |
| `rcon password file missing` | `load_password` raises `SystemExit` |
| `empty reply (is factogent-api loaded?)` | empty RCON body after retry |
| `get_state reply was not JSON` | non-JSON `get_state` body |

## Tests

```bash
# offline (no Factorio)
python3 -m unittest discover -s factorio-mcp -v

# live (headless server already up)
FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -v
```

## Wire into a client

Point the client at `python3 <repo>/factorio-mcp/server.py` over stdio. For OpenCode, see [`player/`](../player/).
