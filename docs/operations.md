# Operations

Paths below are relative to the repo root. Do not put personal home directories or account names into docs or commits.

## Factorio install (dev)

1. Download the **Linux x64 headless** build from factorio.com (operator provides the tarball).
2. Place it under `.cache/` (gitignored) and extract so the binary is:

   `.cache/factorio/bin/x64/factorio`

3. Current verified build: **2.1.28** headless with official expansion data.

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
- `.cache/server-settings.json` — private, no public listing, no user verification; local start-server template `max_players: 4` so a human can join (Compose demo template is `2` — observer only; no Clanker client slot)
- `.cache/saves/agent.zip` — disposable dev save with `factogent-api` loaded (filename is historical); created with [`factorio-api/map-gen-settings.dev.json`](../factorio-api/map-gen-settings.dev.json) (`peaceful_mode: true`, **`seed`: `1111111111`** — recognizable all-1s default) — except play mode (`FACTOGENT_PLAY=1`), which creates with a **random seed** at fresh create only (#698)

**Peaceful biters (consultant binding until combat [#97](https://github.com/s1rlon/factogent/issues/97)):** all demos and live tests run in a world with **biters on peaceful** (present, but they do not attack until provoked). `start-server.sh` passes the committed map-gen settings only when **creating** the save. An older non-peaceful `.cache/saves/agent.zip` will not pick this up — **delete the save** (and let the script recreate it) before join-and-watch demos or `FACTOGENT_LIVE=1` smokes. Combat tools / non-peaceful demo worlds are deferred to #97 and a later shoot join-and-watch gate.

**QA mandatory fresh baseline ([#284](https://github.com/s1rlon/factogent/issues/284)):** coordinator-dispatched `qa` must not resume a dirty prior map (research / factories / mid-campaign inventory). Sequence: **stop Factorio** (`kill -TERM`) → wipe with [`factorio-api/scripts/reset-qa-world.sh`](../factorio-api/scripts/reset-qa-world.sh) **or** cold `FACTOGENT_FRESH_SAVE=1 factorio-api/scripts/start-server.sh` → wait for RCON → QA Start probes. Both wipe paths **refuse** (non-zero, no delete) while RCON on the configured port answers. Recreate uses the fixed default **`seed` `1111111111`** (JSON + `--map-gen-seed`) so wipe+recreate maps match across wipes. This is the **single QA baseline seed** — coordinate-stable scripted tests (`FACTOGENT_LIVE`, demos) are seed-agnostic (#767): they discover positions on the live world instead of pinning a legacy seed. No separate baseline pin is used; create the world with the default (or `FACTOGENT_MAP_GEN_SEED=1111111111`). Completion `player` may still resume a durable local save; QA defaults to fresh. Offline wipe smoke: `factorio-api/scripts/test_fresh_save_offline.sh`.

**Play sessions / random worlds ([#698](https://github.com/s1rlon/factogent/issues/698)):** **want a random world?** This is the path — consultant-joinable `player/` launches start the server with `FACTOGENT_PLAY=1 factorio-api/scripts/start-server.sh` — **random seed at `--create` only** (logged to stderr for bug reports; resume of an existing save never reseeds; explicit `FACTOGENT_MAP_GEN_SEED` still wins). The dev default is the all-1s `1111111111` — the **single QA baseline**; scripted runs are seed-agnostic against it (#767). **Compose/LAN has no play mode by design** (fixed-seed only — `test_entrypoint_offline.sh` case D guards the boundary); for a random LAN world set `FACTOGENT_MAP_GEN_SEED` in `.env` or the shell env — the compose `environment:` passthrough (#941) forwards it at save create; the default stays the QA baseline. Offline seed-mode test: `factorio-api/scripts/test_start_server_offline.sh`.

**`auto_pause` must be `false` for this container (dev):** with no connected players, `true` freezes the simulation so factories/research/biters do not advance (RCON may still answer while `tick` barely moves). The Linux start-server template sets `false`. The **LAN Linux demo/validation host** (SSH + **Docker Compose only**, no packages on the host OS) also defaults to `auto_pause: false` for unattended agent work — see [Join-and-watch demos](#join-and-watch-demos-capability-gates). The script does **not** overwrite an existing settings file — edit or delete `.cache/server-settings.json` after template changes (e.g. old files may still have `max_players: 0`).

Default listen (same-machine join):

- Game UDP `127.0.0.1:34197` (override host with `FACTOGENT_GAME_BIND`, port with `FACTOGENT_GAME_PORT`)
- RCON TCP `127.0.0.1:27015` (**always localhost** — never public; never Cloud-exposed)

Use `--rcon-bind` alone (not together with `--rcon-port`). RCON password appears on the process argv; rotate `.cache/rcon.password` if it leaks into logs. Never put the password in docs, prompts, or demo stdout.

## Join-and-watch demos (capability gates)

**Standing pattern:** whenever a **capability** lands (character can do X), a **join-and-watch demo** is how the consultant **verifies** it — not a one-off show-and-tell. The capability list is **open-ended** (examples: move, mine, build/place, shoot/combat, board a ship, move to another planet, …). New gates get their own GitHub Issues when those milestones exist; do not treat the example list as a closed roadmap.

### Where demos run

**Host:** a dedicated **LAN Linux** box (SSH-reachable; concrete hostname stays **out of git** — ask the consultant or use local ai-memory). The consultant’s Factorio desktop client Direct-connects to that host’s game port and watches the visible AI character.

**Hard constraint:** on that host, **Docker Compose only** — **do not** install Factorio, mods, Python tooling, or other packages on the host OS. Headless Factorio, mods, saves, and RCON live in Compose services/volumes. Agent/demo scripts talk to RCON from a machine that can reach the published RCON port (or from another Compose service on that host); never expose RCON beyond the trusted LAN, and never to Cloud/public internet.

**Not demo hosts:**

- **Isolated LXC/container dev env** (`/code/factogent` agent coding host): headless Factorio may run there for RCON/MCP smoke via `start-server.sh`, but the game port is **not** reachable from outside — a human cannot join and watch.
- **Cursor Cloud VMs:** headless e2e only (`FACTOGENT_LIVE=1`) — never a joinable demo ([`cursor-cloud.md`](cursor-cloud.md#live-mcp-tests-e2e)).

**Compose stack (shipped):** [`factorio-api/compose/`](../factorio-api/compose/) — Dockerfile downloads the pinned public headless build; bind-mounts `mod/` + peaceful `map-gen-settings.dev.json`; named volume for save/config/`rcon.password`; co-located `run-monitor` service (`python:3.12-slim`, zero host-OS installs, default `127.0.0.1:8765` publish via `RUN_MONITOR_BIND`) reads `FACTOGENT_RCON_PASSWORD_FILE` and `FACTOGENT_SEED_FILE` inside the stack (#752). Host publish uses required `RCON_BIND` (trusted-LAN IP; never `0.0.0.0` — Docker-published ports bypass `ufw`). Save create records the map seed to the bind-mounted run-data dir (`${RUN_DATA_DIR}/map-seed`, #703), so the co-located `run-monitor` reports the LAN world's true seed (with graceful `trace.available: false` since `.cache/mcp-events.jsonl` stays on the dev box), while any dev-box remote fallback without `FACTOGENT_SEED_FILE` honestly reports `seed: null`. Deploy notes: [`factorio-api/compose/README.md`](../factorio-api/compose/README.md). Do **not** treat the LXC `start-server.sh` path as a substitute for consultant observation.

For each gate:

1. Capability ships on `main` (MCP/mod/tools as needed).
2. A join-and-watch demo slice proves it with a human observer on the **LAN Compose host**.
3. Reuse this **join recipe** (Compose on that host; **RCON private to the LAN**).
4. A no-LLM MCP demo script drives the **orphan AI character** (product name **Clanker**); the human joins on their **own** character and watches (tools never hijack the observer; map may show a **Clanker** chart tag).

### Distinct from

| Path | What it is |
|---|---|
| **GitHub Actions offline CI** | PR / `main` workflow [`.github/workflows/ci.yml`](../.github/workflows/ci.yml): `unittest discover` for `factorio-mcp` + `world-state` + `run-monitor` + `factorio-api` only; no Factorio, RCON, Compose, or `FACTOGENT_LIVE` |
| **Join-and-watch demos** | Dedicated LAN Linux host via **Docker Compose only**; consultant joins; scripted Factorio MCP demos; human watches |
| **Dev env (LXC/container)** | Agent coding host; `start-server.sh` smoke/RCON only — game port **not** joinable from outside |
| **Cloud headless e2e** | In-VM Factorio + `FACTOGENT_LIVE=1` unittest smoke ([`cursor-cloud.md`](cursor-cloud.md#live-mcp-tests-e2e)); no joinable consultant session; Factorio MCP is not a generic Cloud delivery tool |
| **`player/` completion** | **Human-launched primary** play harness and LAN-host-only coordinator-dispatched **`victory-run`** subagent ([#50](https://github.com/s1rlon/factogent/issues/50); **never Cloud**); different from no-LLM verification demos |
| **`qa/`** | **Coordinator-dispatched playtest** dir (#185/#216; not full-game e2e): **`per-feature`** (local or Cloud) or LAN-only **`milestone-run`**; Cloud/Grok on [`.cursor/environment.json`](../.cursor/environment.json) is **`per-feature` only** with **in-VM localhost RCON** ([`cursor-cloud.md`](cursor-cloud.md#qa-cloud)); never private LAN RCON |

### Offline CI vs live

- **Actions = offline only.** Green Offline CI means the stdlib unit suites passed with `FACTOGENT_LIVE` unset — not that mod/RCON/Compose behavior works.
- **Reviewers / implementors:** treat green Offline CI as the offline `unittest discover` proof for `factorio-mcp` / `world-state` / `run-monitor` / `factorio-api` — do not re-run those suites by hand when the check passed (`review/AGENTS.md`, `implement/AGENTS.md`). CI does not replace a different-agent Verdict or consultant merge.
- **Live MCP e2e** stays Cloud/LXC with `FACTOGENT_LIVE=1` ([`cursor-cloud.md`](cursor-cloud.md#live-mcp-tests-e2e)).
- **Join-and-watch** stays LAN Compose ([Join-and-watch demos](#join-and-watch-demos-capability-gates)).
- Completion **`player/`** is the **human-launched primary** play harness and a LAN-host-only **`victory-run`** subagent (**never Cloud**) — separate from CI and no-LLM demos. **`qa`** is a **coordinator-dispatched playtest** worker (separate dir; **`per-feature`** or LAN-only **`milestone-run`**; not full-game e2e). Cloud QA on `.cursor/environment.json` stays **`per-feature` only** with in-VM RCON ([`qa/README.md`](../qa/README.md)).

### Join recipe (LAN Compose host)

1. On the LAN demo host, from a repo checkout: `cd factorio-api/compose`, copy `.env.example` → `.env`, set **`RCON_BIND`** to the host’s trusted-LAN IP (**never** `0.0.0.0`), then `docker compose up -d --build`. Stack: headless + mods + peaceful save; `max_players` ≥ **2** (observer + spare; template default — no Clanker client slot required); `visibility.public: false`; LAN visibility for Direct-connect; `auto_pause: false`. **No host OS installs.** See [`factorio-api/compose/README.md`](../factorio-api/compose/README.md). Existing `.cache` / volume `server-settings.json` is **not** overwritten — bump `max_players` by hand or recreate the settings file after template changes.
2. Keep **RCON on the trusted LAN only** — published on `RCON_BIND` (not public; not Cloud; Docker publish bypasses `ufw`). Read the generated password out-of-band (`docker compose exec factorio cat /factorio/data/rcon.password`). Password stays out of docs, prompts, and demo stdout.
3. **AI actor (orphan character + optional chart-tag, [#341](https://github.com/s1rlon/factogent/issues/341)):** MCP/mod writes drive a **mod-owned orphan `character`**. No second Factorio client is required for play or QA. Map/minimap may show a force chart tag text **`Clanker`** (soft-fail blip-less if the chunk is not charted yet). [`factorio-api/scripts/start-clanker-client.sh`](../factorio-api/scripts/start-clanker-client.sh) remains as **optional curiosity only** — tools ignore a connected player named Clanker and never destroy the orphan when one joins.
4. **Observer client prep** (consultant desktop) before Direct-connect (human watcher):
   - **Primary:** download `factogent-api_<version>.zip` from [GitHub Releases](https://github.com/s1rlon/factogent/releases) (tag `factogent-api-v*`) and drop the inner `factogent-api_<version>/` folder into desktop Factorio `mods/`. **Windows one-shot:** [`factorio-api/scripts/install-factogent-api-mod.cmd`](../factorio-api/scripts/install-factogent-api-mod.cmd) (double-click or cmd; wraps [`install-factogent-api-mod.ps1`](../factorio-api/scripts/install-factogent-api-mod.ps1) and passes `-ExecutionPolicy Bypass` so the default policy doesn't block it) resolves the latest release by version, verifies sha256, and installs into `%APPDATA%\Factorio\mods`; `-Version` to pin, `-Force` to reinstall, `-ModsDir` to override. The mod is **not** on the Factorio mod portal — “sync mods with server” cannot fetch it. Match the version on the demo host (Compose bind-mount / that tree’s `info.json`), not a hard-coded patch. See root [`README.md`](../README.md#install-factogent-api-desktop). Release CI (`.github/workflows/release-factogent-api.yml`, [#132](https://github.com/s1rlon/factogent/issues/132)) publishes a new zip when `info.json` version bumps on `main`, or when the version is unchanged but tag `factogent-api-v<version>` is still missing (failed-build recovery / workflow fix). Existing tags stay idempotent (skip). Manual fallback: Actions → **Release factogent-api** → **Run workflow** (`workflow_dispatch`) while the tag is absent — same gate, no version bump required.
   - **Fallback** (operators with a full checkout): copy `factorio-api/mod/factogent-api` into `mods/` instead of the Release zip. The **server/Compose** source of truth remains the checkout bind-mount under `factorio-api/mod/`.
   - Desktop Factorio version must **equal** `FACTORIO_VERSION` in the host `.env` (default **2.1.28**). Pin the desktop or bump/rebuild the server image together.
   - Own **Space Age**; enable `elevated-rails`, `quality`, `recycler`, and `space-age` (same set as `factorio-api/mod/mod-list.json`).
5. On the consultant’s desktop, open Factorio → Multiplayer → Direct connect → `<demo-host>:34197` (or the published game port; hostname from local ops knowledge, not from git). You watch on your **own** character; the AI body is visible in-world and may appear on the map as a **Clanker** chart tag (not a vanilla player circle).
6. From a machine that can reach `RCON_BIND:RCON_PORT` (operator laptop — not the LXC-only loopback), run:

```bash
FACTOGENT_RCON_HOST=<demo-host> \
FACTOGENT_RCON_PORT=27015 \
FACTOGENT_RCON_PASSWORD=<LAN-private secret from host> \
FACTOGENT_ANNOUNCE=1 \
python3 factorio-mcp/demo_join_watch_move_mine.py
# optional: … demo_join_watch_move_mine.py --loops 2
```

Include `FACTOGENT_RCON_PORT` whenever the published port is not `27015`. `FACTOGENT_RCON_PASSWORD` env wins over `.cache/rcon.password`.

**Chat visibility (#262 / [#356](https://github.com/s1rlon/factogent/issues/356)):** write tools print `[factogent] …` into Factorio chat only when the **MCP process** has `FACTOGENT_ANNOUNCE=1`. Python / Offline CI default remains **off**. Local OpenCode configs (`opencode.jsonc`, `player/opencode.jsonc`, `qa/opencode.jsonc`) set `environment.FACTOGENT_ANNOUNCE=1` so player/QA/coordinator MCP children announce without a manual export — **respawn the MCP** after pulling that change (verified no-TUI procedure: [`pm/skills/start-factorio-session/SKILL.md`](../pm/skills/start-factorio-session/SKILL.md) §4b; note that editing config does *not* hot-reload the MCP in this setup). Bare scripts (e.g. join-and-watch demo above) still need the env on the command. High-frequency reads (`ping` / `get_state` / `observe*`) and heavy inventory/research/item reads stay silent. Primary remotes use `/silent-command` + `rcon.print` (not in-game); only `factogent.announce` → `game.print` is human-visible. Announce is best-effort and never fails the primary tool.

**Intentional dialogue (#293 / [#601](https://github.com/s1rlon/factogent/issues/601)):** MCP tool `chat` posts `[Clanker] …` via the same `factogent.announce` remote and works with `FACTOGENT_ANNOUNCE` unset. Use it for player-authored status/answers — not a substitute for the automatic tool stream. Messages ≤120 UTF-8 bytes (Unicode OK; longer lines truncate with `…`). RCON args are JSON embedded in Lua single quotes; MCP doubles backslashes so JSON `\u` / `\n` escapes survive `helpers.json_to_table` (apostrophes still fail closed).

Stdout is redacted JSON (tick / positions / inventory snippet / loop status). First concrete gates (#93): **move** + **mine** (iron/coal). On a barren map, a watchable `move` plus an explicit `no_ore_nearby` mine failure still counts for this gate. Later capabilities (build, shoot, ship, planet, …) are **follow-up Issues** — not implemented here.

**Cloud / in-VM live (`FACTOGENT_LIVE=1`):** headless Cloud/QA works again against the orphan actor — no Clanker GUI client required ([#341](https://github.com/s1rlon/factogent/issues/341)). Live write smokes (`move` / `get_state`) should succeed after world-ready bootstrap.

**Dev-env note:** `factorio-api/scripts/start-server.sh` remains the **LXC/dev smoke** path (localhost bind). It is **not** the join-and-watch demo host. Headless live does **not** need a Clanker client.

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

Planned in #11 ([`plans/11-player-scaffold.md`](plans/11-player-scaffold.md)); per-feature playtest dir in #185 ([`plans/185-qa-opencode-player.md`](plans/185-qa-opencode-player.md)); OpenCode role registration in #216. **Launch ownership:** **`player/`** = **human-launched primary** completion harness (sole human primary play harness) **and** LAN-host-only coordinator-dispatched **`victory-run`** subagent (`mode: all`; random world seed targeting `victory`; **never Cloud**). **`qa`** = **coordinator-dispatched** playtest subagent (registered with delivery roles under `.opencode/agents/`; **`per-feature`** verify + break one tool/skill/feature, local or Cloud; or LAN-only **`milestone-run`**, **never Cloud**; not full-game e2e; not a peer primary of `player`). Prefer `qa/` cwd for instructions, allowlist SoT, and memory pin. Run local sessions against the machine or LAN that hosts private RCON. **Never** expose private LAN RCON to Cursor Cloud or the public internet. Cloud **`qa`** is the documented exception: **`per-feature` only**, in-VM localhost RCON on [`.cursor/environment.json`](../.cursor/environment.json) — see [`cursor-cloud.md`](cursor-cloud.md#qa-cloud) and [`qa/README.md`](../qa/README.md).

- **Factorio MCP server:** `python3 factorio-mcp/server.py` over stdio (Python 3 stdlib only), launched by the MCP client, not by hand. `FACTOGENT_RCON_PASSWORD` env wins over `.cache/rcon.password` (Compose demo path); also honors `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT`.
- **Completion client (OpenCode, human primary):** start the dev server above, then **`cd player && opencode`** (nearest-marker → `player/.ai-memory.toml` → `player` / `session1`). `player/opencode.jsonc`: `default_agent` `player` (deny-`*` then `factorio_*` + `memory_*` + eight skill IDs + narrow `gh issue create --repo s1rlon/factogent *` for #184). Prefer a live `factorio_ping` / `factorio_get_state`; `opencode mcp list` can show empty on some builds while MCP still works ([#56](https://github.com/s1rlon/factogent/issues/56)). See [`player/README.md`](../player/README.md).
- **LAN-host `victory-run` (`player`, coordinator-dispatched — never Cloud):** the LAN-host coordinator may dispatch the registered **`player`** subagent for continuous **`victory-run`** sessions on a random world seed targeting `victory`. Cloud sessions must not dispatch `player`. Recipes: [`pm/skills/start-factorio-session/SKILL.md`](../pm/skills/start-factorio-session/SKILL.md).
- **Playtest (`qa`, coordinator-dispatched):** Prefer **`cd qa`** (never `cd player` for QA) for memory pin. Modes: **`per-feature`** (verify + break one slice; fixture RCON OK; local or Cloud) or **`milestone-run`** (**LAN host only — never Cloud**; coordinator-led one-milestone-per-dispatch; RCON verify-only). OpenCode: root-registered **`qa`** subagent (`.opencode/agents/qa.md`) or cwd entrypoint; allowlist SoT `qa/opencode.jsonc` (identical to root wrapper `.opencode/agents/qa.md`, `mode: all`; superset `skill` `*` + narrow `read` for `qa/*`, `skill-library/**` how-skills, and version pins + `gh auth`/`--version` + create/comment/list/view `gh` for labels `qa` / `player-feedback` + fixture-only `rcon_client.py`; pin `qa` / `session1`). Contract load uses OpenCode **`read`**, not `cat` ([#228](https://github.com/s1rlon/factogent/issues/228) / [#270](https://github.com/s1rlon/factogent/issues/270)). In **`per-feature`**, fixture setup may spawn/give via RCON; the slice under test still uses real MCP put/take/place/…. Local Grok ~80% of QA runtime — `grok --system-prompt-override "$(cat instructions.md)"`. Cloud QA is **`per-feature` only**: [`cursor-cloud.md`](cursor-cloud.md#qa-cloud). Full recipes: [`qa/README.md`](../qa/README.md).
- **Model host (preference):** completion OpenCode play prefers Qwen4-35B-A3B on the **local model host**. QA prefers Grok (local CLI or Cloud); OpenCode/Qwen4 when the PM wants a Qwen4 check. Expect about **128k context** and about **90 tok/s** for the local OpenCode path; planning numbers, not gates. Keep provider endpoints and keys out of git. ai-memory [LLM Providers](https://github.com/akitaonrails/ai-memory/blob/main/docs/llm-providers.md) for consolidation/explore stay in the operator’s local instance config — also out of git.
- #11 (shipped) ran no model turns: verified with `factorio-mcp` unit tests and live `ping`/`get_state` against the dev server.

## Cursor Cloud

Cloud Agent environment config (`.cursor/`), clone/branch/`gh`, secrets injection, `repo-location`/cwd, and the **no ai-memory** operating rules live in [`cursor-cloud.md`](cursor-cloud.md). Binary path, `start-server.sh`, and `--ping` / `--state` smoke above are the same contract on Cloud when the Build has prepared `.cache/factorio`. For **live MCP e2e** (`FACTOGENT_LIVE=1`) on Cloud — background start, readiness, stop — see [Live MCP tests (e2e)](cursor-cloud.md#live-mcp-tests-e2e).
