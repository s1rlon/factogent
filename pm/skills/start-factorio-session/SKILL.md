---
name: start-factorio-session
description: Coordinator / PM only — exact startup checklist for QA milestone-run vs live-observe (join-and-watch) Factorio sessions, including Factorio server, run-monitor, MCP trace/announce env, MCP respawn after checkout updates, and worker dispatch.
---

# Start Factorio Session (Coordinator / PM)

Coordinator-only runbook for bringing up the right services, env flags, and monitors before launching a **QA `milestone-run`** or a **live-observe (join-and-watch)** session. Do **not** load this from `player/` or `qa/`.

## Pick the session type first

| Session type | Factorio server | World baseline | Human monitor (`run-monitor/`) | MCP env | Who plays |
|---|---|---|---|---|---|
| **A. QA `milestone-run`** (**LAN host only — never Cloud**) | LAN host Factorio (`factorio-api/scripts/start-server.sh`) | **Fresh wipe mandatory** at run start (default seed `1111111111`) unless mission explicitly reuses a save; subsequent steps in the same run pass `resume_world: true` | **Start `run-monitor/serve.py --mode milestone --target <macro_target>`** | **`FACTOGENT_TRACE_LOG=1`** (`FACTOGENT_ANNOUNCE=1` optional) | **Coordinator-led loop** dispatching a fresh LAN `qa` worker per milestone (OpenCode `qa` / Local Grok CLI / Local Codex) |
| **B. Live observe / join-and-watch** | **Dedicated LAN Linux host via Docker Compose only** (`factorio-api/compose/`) — *never* LXC `start-server.sh` | Fresh volume wipe if clean baseline needed; else resume | **Co-located Compose `run-monitor`** (SSH tunnel or `RUN_MONITOR_BIND`; dev-box fallback uses `FACTOGENT_DISABLE_LOCAL_SEED=1`) | **`FACTOGENT_ANNOUNCE=1`** + **`FACTOGENT_TRACE_LOG=1`** | No-LLM demo script, local `qa`, or human-launched `player/` |
| **C. QA `per-feature`** *(contrast)* | Local `start-server.sh` or in-VM Cloud | Fresh wipe unless mission opts into fixture save (fixture RCON OK) | Optional | `FACTOGENT_TRACE_LOG=1` optional | `qa` worker (mode `per-feature`; local or Cloud) |
| **D. Player `victory-run` + RSI loop** (**LAN host only — never Cloud**) | LAN host Factorio (`start-server.sh` or LAN Compose) | **Fresh wipe + random seed** per run (`FACTOGENT_PLAY=1` on `start-server.sh`, or random `FACTOGENT_MAP_GEN_SEED` on Compose) unless resuming a prior run | **Start `run-monitor/serve.py --mode victory`** (full victory ladder, 40h pacing, World Viewport, Diff Runs) | **`FACTOGENT_TRACE_LOG=1`** (`FACTOGENT_ANNOUNCE=1` optional) | **Coordinator-dispatched `player` subagent** (`.opencode/agents/player.md`) running continuously toward `victory` inside the two-tier RSI loop |

## Common preflight (both modes)

1. **Checkout & version pins:** confirm repo tip is current. Note checkout pins:
   - MCP version: `SERVER_INFO.version` in `factorio-mcp/mcp_constants.py`
   - Mod version: `version` in `factorio-api/mod/factogent-api/info.json`
   - Factorio version: `FACTORIO_VERSION` in `factorio-api/compose/.env.example`
2. **Stale trace hygiene:** before a brand-new run, optionally clear or archive stale `.cache/mcp-events.jsonl` so `run-monitor` starts with a clean tool feed.
3. **Never leak secrets/PII:** never print, paste, or commit `FACTOGENT_RCON_PASSWORD`, `.cache/rcon.password`, or private LAN hostnames into chat, Issues, PRs, or prompts.

---

## Mode A — QA `milestone-run` (**LAN host only — never Cloud**)

> **Why LAN-only & coordinator-led:** `milestone-run` requires both the LAN Factorio server and LAN `ai-memory` (`qa` / `session1`) — never run `milestone-run` in Cloud environments (Cloud QA is `per-feature` only). Instead of handing a single QA worker a long macro goal (where it loses context and drops friction), the **coordinator owns the macro target** and dispatches a **fresh QA worker for one next available milestone at a time**, recording progress and looping until the macro target is `done`.

Start every component in this order:

### 1. Confirm macro target milestone
Require a concrete `macro_target` ID from the human, matching the square-1 quest DAG (`factorio-mcp/mcp_milestones.py`, readable via MCP `get_milestones`) / `docs/milestones.md` (e.g. `red-science-scaled`, `green-science-scaled`, `blue-science-scaled`, `rocket-silo` — never retired `*-automated` ids). If missing or ambiguous, ask the consultant before starting.

### 2. Fresh Factorio world (operator / coordinator owned — once at run start)
Stop any running local Factorio first (`kill -TERM <pid>` — both wipe helpers refuse while RCON answers), then recreate cleanly:

```bash
# Option 1: cold wipe + start in one step (creates fresh save with default seed 1111111111)
FACTOGENT_FRESH_SAVE=1 factorio-api/scripts/start-server.sh

# Option 2: explicit wipe, then start
factorio-api/scripts/reset-qa-world.sh
factorio-api/scripts/start-server.sh
```

Verify RCON is up:

```bash
python3 factorio-api/rcon_client.py --ping   # expect pong, exit 0
```

### 3. Start human run monitor (`run-monitor/`)
Launch in a background terminal/pane so the consultant can watch progress, timings, world state, the 2D World Viewport, and live MCP calls in a browser tab (read-only, zero agent visibility, never pollutes `.cache/mcp-events.jsonl`):

```bash
# Scoped to the macro target milestone and tagged as a milestone run
python3 run-monitor/serve.py --mode milestone --target <macro_target>
```

Give the consultant the dashboard URL (`http://127.0.0.1:8765`, or `http://<host>:<port>` if `--host` / `--port` was overridden on trusted LAN).

### 4. Verify MCP + mod + Factorio versions (before dispatching `qa`)
Run `factorio_ping` (or check the `run-monitor` header):
- `mod_version` mismatch or `null` → **restart Factorio** (Factorio does not hot-reload mods).
- `factorio_version` mismatch or `null` → **rebuild/restart Factorio** so the running game matches the `FACTORIO_VERSION` pin in `factorio-api/compose/.env.example`. A `mod_version`/`mcp_version` pass is not enough.
- `mcp_version` mismatch → **respawn the MCP** (§4b) so `factorio-mcp/server.py` reloads from the current checkout. No Factorio restart needed, and no TUI required.

### 4b. Respawn the MCP without restarting Factorio (no TUI needed)

The `factorio` MCP is a **local stdio child of the OpenCode background service** (`python3 factorio-mcp/server.py`, declared in root `opencode.jsonc`). After `git pull` moves `factorio-mcp/`, the already-running child keeps the old code — a checkout pin bump does **not** reach it on its own.

The OpenCode service exposes the same connect/disconnect the TUI `/mcps` screen drives, so the **coordinator can respawn it from the shell** (works when the consultant is on mobile and cannot run slash commands):

```bash
# location[directory] is required — the API is per-directory, and without it the
# call targets a different directory where `factorio` is not configured at all.
LOC="/api/experimental/mcp/factorio"
DIR="<abs-path-to-checkout>"          # directory the MCP is declared for

opencode api get "/api/mcp?location[directory]=$DIR"                    # expect factorio: connected
opencode api post "$LOC/disconnect?location[directory]=$DIR"
opencode api post "$LOC/connect?location[directory]=$DIR"
```

Then verify all three before trusting the run:

1. **New child PID** — `ps -eo pid,etime,cmd | grep factorio-mcp/server.py`; `etime` should be seconds, not hours.
2. **Fresh connect in the service log** — `~/.local/share/opencode/log/opencode.log` gains `mcp connected server=factorio … connectionID=<new>` (the session also receives an updated `<server name="factorio">` instruction block, which is the live signal the tool catalog was re-registered).
3. **Version matches the checkout pin** — `factorio_ping` → `mcp_version` equals `SERVER_INFO.version` in `factorio-mcp/mcp_constants.py`.

Scope of a respawn:

- **Factorio and the world are untouched** — the MCP reconnects over RCON, so a held/blocked run's save survives.
- **Mods are *not* updated** — `factogent-api` loads inside Factorio at world start, so a mod-side fix still needs a Factorio restart (§2). Respawn only refreshes MCP-side code.
- Tools briefly disappear mid-restart; finish in-flight MCP calls first.

Dead ends worth recording (each cost real time — don't re-derive):

- **Editing `opencode.jsonc` does not hot-reload the MCP in this setup.** A whitespace-only save produced zero watcher/reload log events and left the child PID untouched. Config-save is *not* a respawn mechanism here; use the API (or TUI `/mcps` → disconnect → connect, or `/reload`).
- **Never `kill` the MCP child PID.** Undocumented path; the service may leave the server marked errored instead of respawning it.
- **`opencode service restart` is a last resort**, not a respawn tool — the docs scope it to stuck/unhealthy services, and it disrupts every session the service owns.
- `opencode mcp` has **no restart subcommand** (`list` / `add` / `auth` / `logout` only), so the experimental API above is the scripted path.

### 5. Coordinator-led milestone loop (dispatch fresh `qa` worker per milestone)
Initialize the run's `milestone-runs/YYYY-MM-DDThhmmZ-<macro_target>.md` recap in `qa` / `session1` ai-memory (recording `started_at`, `macro_target`, `seed`, `git_sha`, and version pins), then repeat until `macro_target` is `status == "done"` (or hard-blocked):

1. **Dispatch a fresh `qa` worker** on the LAN host with explicit step mission text:

```text
mode: milestone-run
macro_target: <macro-milestone-id>
run_page: milestone-runs/YYYY-MM-DDThhmmZ-<macro-milestone-id>.md
fresh_world: true   # Step 1 ONLY; Steps 2+ pass `resume_world: true`
# Instructions: call get_milestones(path_to=<macro_target>) / filter=available,
# choose ONE next available milestone (prefer recommended on the path), complete it
# honestly via MCP, file friction Issues + qa/session1 friction/layouts/learnings,
# verify status=="done" via get_milestones(id=<chosen>), then stop and report back.
```

- **LAN OpenCode (`qa`):** root `opencode.jsonc` and `qa/opencode.jsonc` already set `FACTOGENT_ANNOUNCE=1` and `FACTOGENT_TRACE_LOG=1` and reach LAN `ai-memory` (`qa` / `session1`).
- **LAN Local Grok CLI:** `cd qa`, attach MCP with `FACTOGENT_TRACE_LOG=1` (e.g. `grok mcp add factorio -- env FACTOGENT_TRACE_LOG=1 python3 ../factorio-mcp/server.py`), load `instructions.md`.
- **Cloud Grok:** **do not use for `milestone-run`** (Cloud QA is `per-feature` only).

2. **Record the completed step:** when the `qa` worker returns, append its completed milestone row (ID, UTC timestamp, duration, friction Issues, `friction/`/`layouts/`/`learnings/` notes, prior-friction re-check) to the coordinator-owned `milestone-runs/` page in `qa` / `session1`.
3. **Check macro completion & loop:** if `macro_target` is not yet `status == "done"` and the run is not hard-blocked, dispatch a **fresh `qa` worker** with `resume_world: true` to choose and complete the next available milestone.

### 6. After the macro target completes (or hard-blocks)
- Finalize the `milestone-runs/` page in `qa` / `session1` (`ended_at`, `wall_time_s`, `outcome: reached | blocked | abandoned`, `target_critic_pass: true|false`, total timings, Issue links) and report the summary to the consultant.
- Stop `run-monitor/serve.py` when done watching (or leave it running for the next run).

---

## Mode B — Live observe / join-and-watch session

Use this whenever the consultant will **Direct-connect in desktop Factorio** and watch the AI live (capability demo, live-watched QA, or local completion play).

### 1. Start Factorio on the dedicated LAN Compose host
- **Hard rule:** dedicated LAN Linux host via **Docker Compose only** (`factorio-api/compose/`, no host OS installs, `RCON_BIND` set to trusted LAN IP — **never `0.0.0.0`**). Concrete hostname comes from operator / local ai-memory (never git).
- Bring up (or rebuild after mod changes):

```bash
cd factorio-api/compose
docker compose up -d --build
```

- For a clean fresh map: **save-only wipe** per ai-memory `procedures/lan-compose-fresh-save-wipe.md` (`docker compose down` → delete only `/data/saves/agent.zip` + `_autosave*.zip` inside the named volume → `up -d`). Never `docker volume rm` — the entrypoint rotates `rcon.password` on fresh volume init and silently breaks MCP auth.
- Read RCON password out-of-band on the host (`docker compose exec factorio cat /factorio/data/rcon.password` — never paste in chat/docs/git).

### 2. Confirm desktop observer client prep
Remind the consultant if anything changed since last session:
- Desktop Factorio version matches server `FACTORIO_VERSION` (default `2.1.28`) with Space Age DLC mods enabled (`elevated-rails`, `quality`, `recycler`, `space-age`).
- Desktop `factogent-api` mod matches server `info.json` version (GitHub Releases zip or Windows `factorio-api/scripts/install-factogent-api-mod.cmd`).
- Direct-connect to `<demo-host>:34197` on the consultant's own character (AI controls the orphan **Clanker** character; map chart tag `Clanker`).

### 2b. Point MCP at the LAN stack (RCON forwarder) & verify co-located `run-monitor`

The root `opencode.jsonc` is tracked and the LAN hostname/IP must never go into git, so the `factorio` MCP cannot be configured with the LAN RCON target. The standard path is the **demo-only forwarder** `.cache/rcon-forward.py` (gitignored; forwards `127.0.0.1:27015` → `FACTOGENT_RCON_TARGET`, default the LAN host's published RCON):

1. **Fresh LAN world:** save-only wipe per ai-memory `procedures/lan-compose-fresh-save-wipe.md` (keeps `rcon.password` + `server-settings.json` in the volume; do NOT `docker volume rm` — the entrypoint rotates the password and silently breaks MCP auth).
2. **Sync the password out-of-band** to the dev box: on the LAN host `docker compose exec -T factorio cat /factorio/data/rcon.password` → dev-box `.cache/rcon.password` (mode 600). MCP and `rcon_client.py` read that file by default; never print it.
3. **Start the forwarder** (port 27015 must be free — stop any local `start-server.sh` first): `setsid nohup python3 .cache/rcon-forward.py &`.
4. **Respawn the MCP** per §4b (API disconnect/connect) so the child reconnects via the forwarder and reloads the checkout's code.
5. **Human dashboard (`run-monitor`):** **prefer the co-located Compose `run-monitor` service (§3)** — it already runs on `<demo-host>` alongside `factorio` and reports the LAN world's **true seed** via `FACTOGENT_SEED_FILE`. Only if you need a dev-box fallback through the `127.0.0.1` forwarder (e.g. to inspect live `.cache/mcp-events.jsonl` trace alongside RCON), launch with `FACTOGENT_DISABLE_LOCAL_SEED=1`:
   ```bash
   FACTOGENT_DISABLE_LOCAL_SEED=1 python3 run-monitor/serve.py --target <milestone-id>
   ```
   That suppresses the dev box's local `.cache/map-seed` so `seed` stays honestly `null` instead of showing a stale local save's seed.
6. **Verify:** `factorio_ping` → `mcp_version`/`mod_version`/`factorio_version` match the checkout pins (`FACTORIO_VERSION` in `factorio-api/compose/.env.example`); a `factorio_version` mismatch or `null` → rebuild/restart Factorio. Co-located `run-monitor` `/api/snapshot` reports `ACTIVE`, the LAN world's true `connection.seed` (`seed_source: "launcher-recorded"`), and `trace.available: false`.

### 3. Open the co-located `run-monitor` dashboard (canonical LAN path)
`docker compose up -d` in `factorio-api/compose/` starts `run-monitor` alongside `factorio` (zero host-OS installs; reads `/factorio/data/rcon.password` and `/factorio/run-data/map-seed` read-only). `.cache/mcp-events.jsonl` stays on the dev box — do **not** ship or sync it to `<demo-host>` (`trace.available: false` is expected and graceful).

- **Default (`RUN_MONITOR_BIND=127.0.0.1`):** tunnel from the operator machine:
  ```bash
  ssh -L 8765:127.0.0.1:8765 <demo-host>
  ```
  Share `http://127.0.0.1:8765`.
- **Direct trusted-LAN browse:** if `.env` on `<demo-host>` sets `RUN_MONITOR_BIND=<host-LAN-IP>`, share `http://<demo-host>:8765`.
- **Direct-LAN dev-box fallback (optional):** running `run-monitor/serve.py` remotely with `FACTOGENT_RCON_HOST=<demo-host>` automatically suppresses the dev box's local `.cache/map-seed` (`seed: null`) unless `FACTOGENT_SEED_FILE` is explicitly provided.

### 4. Start the live actor (with chat + trace enabled)
Ensure **`FACTOGENT_ANNOUNCE=1`** (in-game `[factogent] …` write-tool stream) and **`FACTOGENT_TRACE_LOG=1`** (dashboard live tool feed):

- **No-LLM capability demo:**
  ```bash
  FACTOGENT_RCON_HOST=<demo-host> \
  FACTOGENT_RCON_PORT=27015 \
  FACTOGENT_RCON_PASSWORD=<LAN-private-secret> \
  FACTOGENT_ANNOUNCE=1 \
  python3 factorio-mcp/demo_join_watch_move_mine.py
  ```
- **Live-watched QA run:** dispatch local `qa` (Grok CLI / OpenCode) with the LAN `FACTOGENT_RCON_*` env + `FACTOGENT_ANNOUNCE=1` + `FACTOGENT_TRACE_LOG=1`. **Never** run Cloud QA against private LAN RCON.
- **Completion `player/` (human primary):** `cd player && opencode` with LAN `FACTOGENT_RCON_*` env (`player/opencode.jsonc` already sets `FACTOGENT_ANNOUNCE=1` and `FACTOGENT_TRACE_LOG=1`). For coordinator-dispatched LAN **`victory-run`** sessions, see **Mode D** below.

---

## Mode D — Player `victory-run` + Two-Tier RSI Loop (**LAN host only — never Cloud**)

Use this when the consultant asks to start a **`victory-run`** — an autonomous `player` run targeting **`victory`** (with the 40-hour Space Age soft pacing target) on a **random world seed** that continuously improves both the player's own layouts and the repo's tools/skills:

1. **Fresh LAN world with a random seed (mandatory for new runs):**
   - **Local LAN host (`start-server.sh`):** stop any running server first, then launch with **`FACTOGENT_PLAY=1`** (generates a random seed in `[2, 2^31-1]` and writes it to `.cache/map-seed`, rather than the fixed QA seed `1111111111`):
     ```bash
     FACTOGENT_FRESH_SAVE=1 FACTOGENT_PLAY=1 factorio-api/scripts/start-server.sh
     ```
   - **LAN Compose (`factorio-api/compose/`):** `entrypoint.sh` ignores `FACTOGENT_PLAY=1`, so pass an explicit random seed after a save-only wipe:
     ```bash
     FACTOGENT_MAP_GEN_SEED="$(shuf -i 2-2147483647 -n 1)" docker compose up -d
     ```
   - Verify RCON (`python3 factorio-api/rcon_client.py --ping`), start `python3 run-monitor/serve.py --mode victory` (full victory ladder, `VICTORY RUN` badge, live 40h pacing indicator, 2D World Viewport, and `run_type: "victory"` history tagging), and verify `factorio_ping` `mcp_version`, `mod_version`, `factorio_version` (vs `FACTORIO_VERSION` in `factorio-api/compose/.env.example`; mismatch or `null` → rebuild/restart Factorio), and recorded random `seed`.
2. **Dispatch `player` subagent in bounded context shifts** (`.opencode/agents/player.md`, **LAN host only — never Cloud**):
   - **Why bounded shifts:** a single multi-hour child session accumulates hundreds of `observe`/`observe_map`/`place_preview` tool outputs until lossy compaction degrades play. Split the macro run budget (default **4h**) into **bounded context shifts** (default **30–45 min** wall time per child `player` session, or ~3–4 milestones) on the **same running save/seed** — never wipe between shifts.
   - Mission (`mode: victory-run`, include the recorded `seed`, `git_sha`, `shift_index`, and `fresh_world: true` on Shift 1 / `resume_world: true` on Shifts 2+): play continuously toward `victory` via Factorio MCP (`player/instructions.md`), pinning all `ai-memory_*` calls to `workspace: "player"`, `project: "session1"`.
   - Frame every shift explicitly as a **shift on an ongoing map** that the next shift will continue immediately — **not** an end-of-world wipe — so the player invests in durable automation instead of dry-grid or hand-craft sprints.
   - **Primary success metric:** sustained **consumed Science Per Minute (SPM)** across unlocked pack tiers (`get_production_stats` `consumed_per_sec * 60`) with **research running 24/7**. Milestones are progress checkpoints, not the scoreboard.
   - **Inner RSI loop (self-directed, zero coordinator involvement):** before building major blocks/layouts, `player` writes `plans/<slug>.md` with expected throughput/MW/build-time metrics, builds, measures actual live effectiveness (`get_production_stats`, `get_factory_overview`/`get_entity`/`trace_network`, `tick` delta), and appends a `1–5` rating + `keep` (→ `layouts/`) / `revise` / `retire` verdict.
   - File `player-feedback` Issues only on real tool/skill bugs; before shift cutoff, leave research queued and labs fed, write/update `handoffs/latest.md` in `player` / `session1` (seed, tick-at-stop, consumed SPM by pack tier, active tech/highest milestone, key zone coords, active `plans/` status, bottlenecks, recommended next step), and return the summary.
   - **Shift-cutoff injection & fresh-session rotation (coordinator):** schedule a one-shot timer at `T_shift + shift_budget` (default **35 min**) and inject *"time's up for this context shift — leave research queued, update `handoffs/latest.md` in `player`/`session1` (seed, tick-at-stop, consumed SPM by pack tier, active tech/highest milestone, key zone coords, active plan/layout ratings, next step) and return the summary"* into the child session. Wall clock is authoritative; the player does not reliably count it itself. When the child returns (or exits early on compaction) and macro budget remains (and `victory` is not yet reached), immediately dispatch a **fresh `player`** session (`resume_world: true`) on the **same save/seed** so it starts with a clean 0-turn context, reads `handoffs/latest.md` + live `get_factory_overview` + `get_milestones`, and continues seamlessly.
3. **Outer RSI loop (coordinator-led, between macro runs):**
   - **Measure:** inspect sustained **consumed SPM by pack tier** and **research uptime** (`get_production_stats` / `get_research`), `get_milestones`, `run-monitor` timings/traces (**History → Victory runs → Diff Runs**), newly filed `player-feedback` Issues, and `player`'s rated `plans/`/`layouts/` in `player` / `session1`.
   - **Improve:** triage real bugs/gaps into GitHub Issues and drive the standard delivery loop (`planner` → `auditor` → `implementor` → `reviewer` → consultant merge); sweep stale/retired `player` / `session1` pages (especially any anti-automation workarounds).
   - **Continue or Replay:** either resume the **same save/seed** for more shifts, or (after major fixes land — respawn MCP / restart Factorio if mod changed) wipe cleanly with a **new random seed** and compare sustained consumed SPM and milestone pacing via `run-monitor` **Diff Runs**.

---

## Hard rules (never do)

- Never run join-and-watch on the LXC dev `start-server.sh` path (not joinable from desktop) or install packages on the LAN Compose host OS.
- Never publish RCON on `0.0.0.0` or tunnel private LAN RCON / LAN ai-memory to Cloud.
- Never dispatch `player` `victory-run` or QA `milestone-run` in Cloud environments.
- Never start a `milestone-run` or fresh `victory-run` on a dirty save unless the mission explicitly opts into save reuse (and always use a **random seed** for fresh `victory-run` worlds, never the fixed QA seed `1111111111`).
- Never ignore `mcp_version` / `mod_version` / `factorio_version` drift from `ping`.
- Never merge PRs or expose RCON passwords / PII.
