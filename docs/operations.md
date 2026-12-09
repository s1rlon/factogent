# Operations

Paths below are relative to the repo root. Do not put personal home directories or account names into docs or commits.

## Factorio install (dev)

1. Download the **Linux x64 headless** build from factorio.com (operator provides the tarball).
2. Place it under `.cache/` (gitignored) and extract so the binary is:

   `.cache/factorio/bin/x64/factorio`

3. Current verified build: **2.1.25** headless with official expansion data.

## Dependencies (host)

- Factorio headless binary (see above)
- `python3` (RCON client)
- Password generation: `openssl` **or** `/dev/urandom` via `od` (script falls back)

## Dev server

```bash
factorio-api/scripts/start-server.sh
```

Creates (as needed):

- `.cache/rcon.password` — random secret, mode `600`
- `.cache/server-settings.json` — private, no public listing, no user verification
- `.cache/saves/agent.zip` — disposable dev save with `factogent-api` loaded (filename is historical)

**`auto_pause` must be `false` for this container (dev):** with no connected players, `true` freezes the simulation so factories/research/biters do not advance (RCON may still answer while `tick` barely moves). The Linux start-server template sets `false`. The later **remote Linux final-validation host** (SSH + **Docker Compose only**, no packages on the host OS) also defaults to `auto_pause: false` for unattended agent work — schedule that host via a GitHub Issue when ready; local red-science comes first. The script does **not** overwrite an existing settings file — edit or delete `.cache/server-settings.json` after template changes.

Listens on **localhost only**:

- Game UDP `127.0.0.1:34197`
- RCON TCP `127.0.0.1:27015`

Use `--rcon-bind` alone (not together with `--rcon-port`). RCON password appears on the process argv; rotate `.cache/rcon.password` if it leaks into logs.

## Smoke test

With the server running:

```bash
python3 factorio-api/rcon_client.py --ping   # expect pong, exit 0
python3 factorio-api/rcon_client.py --state  # expect JSON, exit 0
```

`--ping` / `--state` **must** return a non-empty body. On empty output the client retries once (Factorio often swallows the first Lua/`/silent-command` reply on a save when it prints the achievements warning), then exits **2** if still empty. Do not treat a blank successful exit as a pass.

Optional env overrides: `FACTOGENT_RCON_HOST`, `FACTOGENT_RCON_PORT`, `FACTOGENT_RCON_PASSWORD`, `FACTOGENT_LOG_LEVEL` (`DEBUG`/`INFO`/…).

Debug client traffic:

```bash
python3 factorio-api/rcon_client.py -vv --state
```

Mod-side lines contain `[factogent-api]` in `.cache/factorio-server.log` (and Factorio’s own log under `.cache/factorio/`).

## Player harness (local)

Planned in #11 ([`plans/11-player-scaffold.md`](plans/11-player-scaffold.md)). Run `factorio-mcp/` and `player/` sessions only on the machine or LAN that hosts the private RCON server. Never expose RCON to Cursor Cloud or the public internet.

- **Factorio MCP server:** `python3 factorio-mcp/server.py` over stdio (Python 3 stdlib only), launched by the MCP client, not by hand. It reads the password from `.cache/rcon.password` and honors `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT`.
- **Client (OpenCode):** start the dev server above, then `cd player && opencode`. `player/opencode.jsonc` starts the MCP server and selects the `player` agent. Prefer a live `factorio_ping` / `factorio_get_state` to confirm the link; `opencode mcp list` is helpful but on some builds (e.g. 2.4.5) can show empty while MCP still works ([#56](https://github.com/s1rlon/factogent/issues/56)).
- **Model host (preference):** Qwen4-35B-A3B, self-hosted on the **local model host**. Expect about **128k context** and about **90 tok/s**; these are planning numbers, not gates. Keep the provider endpoint and any keys in your global OpenCode config or local env, never in git.
- #11 (shipped) ran no model turns: verified with `factorio-mcp` unit tests and live `ping`/`get_state` against the dev server.

## Cursor Cloud

Cloud Agent environment config (`.cursor/`), clone/branch/`gh`, secrets injection, `repo-location`/cwd, and the **no ai-memory** operating rules live in [`cursor-cloud.md`](cursor-cloud.md). Binary path, `start-server.sh`, and `--ping` / `--state` smoke above are the same contract on Cloud when the Build has prepared `.cache/factorio`. For **live MCP e2e** (`FACTOGENT_LIVE=1`) on Cloud — background start, readiness, stop — see [Live MCP tests (e2e)](cursor-cloud.md#live-mcp-tests-e2e).
