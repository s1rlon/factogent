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
- `.cache/server-settings.json` — private, no public listing, no user verification; template `max_players: 4` so a human can join
- `.cache/saves/agent.zip` — disposable dev save with `factogent-api` loaded (filename is historical); created with [`factorio-api/map-gen-settings.dev.json`](../factorio-api/map-gen-settings.dev.json) (`peaceful_mode: true`)

**Peaceful biters (consultant binding until combat [#97](https://github.com/s1rlon/factogent/issues/97)):** all demos and live tests run in a world with **biters on peaceful** (present, but they do not attack until provoked). `start-server.sh` passes the committed map-gen settings only when **creating** the save. An older non-peaceful `.cache/saves/agent.zip` will not pick this up — **delete the save** (and let the script recreate it) before join-and-watch demos or `FACTOGENT_LIVE=1` smokes. Combat tools / non-peaceful demo worlds are deferred to #97 and a later shoot join-and-watch gate.

**`auto_pause` must be `false` for this container (dev):** with no connected players, `true` freezes the simulation so factories/research/biters do not advance (RCON may still answer while `tick` barely moves). The Linux start-server template sets `false`. The later **remote Linux final-validation host** (SSH + **Docker Compose only**, no packages on the host OS) also defaults to `auto_pause: false` for unattended agent work — schedule that host via a GitHub Issue when ready; local red-science comes first. The script does **not** overwrite an existing settings file — edit or delete `.cache/server-settings.json` after template changes (e.g. old files may still have `max_players: 0`).

Default listen (same-machine join):

- Game UDP `127.0.0.1:34197` (override host with `FACTOGENT_GAME_BIND`, port with `FACTOGENT_GAME_PORT`)
- RCON TCP `127.0.0.1:27015` (**always localhost** — never public; never Cloud-exposed)

Use `--rcon-bind` alone (not together with `--rcon-port`). RCON password appears on the process argv; rotate `.cache/rcon.password` if it leaks into logs. Never put the password in docs, prompts, or demo stdout.

## Join-and-watch demos (capability gates)

**Standing pattern:** whenever a **capability** lands (character can do X), a **join-and-watch demo** is how the consultant **verifies** it — not a one-off show-and-tell. The capability list is **open-ended** (examples: move, mine, build/place, shoot/combat, board a ship, move to another planet, …). New gates get their own GitHub Issues when those milestones exist; do not treat the example list as a closed roadmap.

For each gate:

1. Capability ships on `main` (MCP/mod/tools as needed).
2. A join-and-watch demo slice proves it with a human observer.
3. Reuse this **join recipe** (local/LAN; **RCON private**).
4. A no-LLM MCP demo script drives the **mod-managed AI character**; the human joins on their **own** character and watches (tools never hijack the observer; the AI character stays **visible**).

### Distinct from

| Path | What it is |
|---|---|
| **This path** | Local/LAN Factorio; consultant joins; scripted Factorio MCP demos; human watches |
| **Cloud headless e2e** | In-VM Factorio + `FACTOGENT_LIVE=1` unittest smoke ([`cursor-cloud.md`](cursor-cloud.md#live-mcp-tests-e2e)); no joinable consultant session; Factorio MCP is never a Cloud agent tool |
| **`player/` / OpenCode** | Local LLM play harness ([#50](https://github.com/s1rlon/factogent/issues/50)); different from no-LLM verification demos |

### Join recipe (prefer same-machine first)

1. Ensure `.cache/server-settings.json` allows a second player (`max_players` ≥ 2). New templates use `4`. If an older file still has `0`, edit it or delete the file and re-run `start-server.sh` (the script never clobbers an existing settings file). Keep `visibility.public: false`.
2. Ensure the save is peaceful (see binding above). If unsure, delete `.cache/saves/agent.zip` so `start-server.sh` recreates it with `peaceful_mode: true`.
3. Start the headless server: `factorio-api/scripts/start-server.sh`.
4. On the **same machine**, open a Factorio desktop client → Multiplayer → Direct connect → `127.0.0.1:34197` (or `FACTOGENT_GAME_PORT`). You should see the mod-managed AI character in-world.
5. **Optional LAN join** (trusted LAN only): set `FACTOGENT_GAME_BIND` to the LAN interface (or `0.0.0.0`), set `"visibility": { "public": false, "lan": true }` in server-settings, restart. Connect from another machine to `host:34197`. **Do not** open RCON beyond localhost; **do not** enable public listing.
6. Run the demo (separate shell; RCON stays on the operator machine):

```bash
python3 factorio-mcp/demo_join_watch_move_mine.py
# optional: python3 factorio-mcp/demo_join_watch_move_mine.py --loops 2
```

Stdout is redacted JSON (tick / positions / inventory snippet / loop status). First concrete gates (#93): **move** + **mine** (iron/coal). On a barren map, a watchable `move` plus an explicit `no_ore_nearby` mine failure still counts for this gate. Later capabilities (build, shoot, ship, planet, …) are **follow-up Issues** — not implemented here.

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
