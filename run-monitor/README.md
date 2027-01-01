# run-monitor

Read-only, zero-dependency local web dashboard for watching Factorio `qa/` `milestone-run` and `player/` sessions in a browser tab — with **zero agent visibility** and zero prompt/token overhead.

## Quickstart

Start the monitor in a separate terminal alongside your local Factorio + `qa/` or `player/` run:

```bash
# Automatic full-ladder mode (zero flags — all milestones, auto-advancing, persistent history)
python3 run-monitor/serve.py

# Optional: pin the tracked window to a target milestone's DAG prerequisite
# closure (#876 — transitive prereqs only, not a linear array prefix)
python3 run-monitor/serve.py --target red-science-start
```

Open `http://127.0.0.1:8765` in your browser. The UI auto-refreshes every `2s`.

- **Automatic milestone selection & visual focus:** without `--target`, `run-monitor` evaluates the full shipped square-1 quest DAG from `factorio-mcp/mcp_milestones.py` via one read-only `milestone_snapshot` RCON round-trip (#813/#814), automatically tracks the next unreached milestone, and advances as gates pass. The ladder renders as quest-DAG groups (#876): **Recommended** (the sticky `recommended_milestone` pin), **Available**, **Achieved** (latest first), and **Locked** — each row carries tier / optional / surface badges, a prerequisite-closure progress bar, missing-item chips, and Requires/Unlocks links. In the browser, click **Focus** on any milestone row to scope the header progress bar and target highlight locally (`localStorage`, strictly read-only — zero write HTTP endpoints), or click **Auto** to return to the full ladder. Clicking a row header still expands/collapses milestone details independently.
- **Production & science rates:** the right column shows a compact production summary (#876) — top flowing items (DAG-tracked first, deterministic sort, capped at 20 rows) with produced/consumed rates, lifetime totals, and optional `#873` peak-latch rates — sourced from the same single `milestone_snapshot` read (zero extra RCON calls).
- **Persistent timing history & world-reset rollover:** every milestone hit is persisted atomically (`os.replace`) to `.cache/run-monitor-history.json` with both wall-clock (`reached_at`, `duration_s`, `elapsed_s`) and Factorio game time (`tick`, `game_time_s`). Up to `50` archived runs are retained newest-first.
  - **Live world reset:** when live Factorio `tick` drops below the run's observed `max_tick` (for example after `reset-qa-world.sh`), `run-monitor` automatically archives the completed run and starts a clean new run without restarting `serve.py`.
  - **Restart resume:** restarting `serve.py` against the same live world resumes the active run and preserves original milestone hit timestamps, splits, and game ticks (even if a transient held-item milestone like `iron-plates-held` was later consumed). Continuity is checked on the first connected poll with an integer `tick` (`tick >= max_tick`, persisted researched technologies still present, and — when milestones beyond `agent-alive` were reached — at least one still passing or non-empty research); if continuity fails, the prior run is archived and a fresh run starts.
- **Run History, Filtering & Diff Runs (`#938`):** click **History (N)** in the header to filter active and archived runs by **`All | Victory | Milestone`** (`run_type`), inspect milestone splits, click **Copy Timing TSV** for chronological ascending TSV matching `qa/instructions.md`, or toggle **Diff Runs** to compare any Baseline (A) vs Candidate (B) run side-by-side (milestone count delta, game-time delta vs 40h pacing, seeds/versions, and per-milestone `Δ Game Time` / `NEW` / `MISSED` badges).
- **Activity crafting queue:** when the agent is hand-crafting (`agent.crafting.size > 0`), the Activity box shows the active head recipe with `%` progress plus up to 10 ordered queued recipes (`recipe ×count`) and a `+N more` overflow chip when more entries are queued.
- **World Viewport (`#934`):** an interactive 2D HTML5 `<canvas>` card renders live player-force buildings (real footprints, direction arrows, status pips), translucent ghosts, macro ore & water patches (best-effort `find_patches`, `max_radius=256`, throttled to every 30s), viewport entities from `factogent.viewport_entities` (±128 tiles, up to 1,500 entities) with an `observe` fallback when that read is missing, Clanker's live position + movement goal + breadcrumb trail (cleared on world reset), drag-pan / wheel-zoom, Follow Clanker, layer toggles, and hover tooltips.
- **Factory chips are player-force only (`#706`):** the factory section lists player-force entities only — ores, trees, rocks, and other forceless ambient rows never appear (the collector passes `force: "player"` on the shared `observe` / `observe_counts` reads). Display-only: milestone evaluation is unchanged.
- **With MCP trace (`#482`):** when `FACTOGENT_TRACE_LOG=1` is enabled on `factorio-mcp`, `run-monitor` tails `.cache/mcp-events.jsonl` incrementally and displays live tool calls, latencies, errors, `THINKING` idle gaps, and `THRASHING` error streaks.
- **Without MCP trace:** if `.cache/mcp-events.jsonl` does not exist yet, `run-monitor` degrades gracefully (`trace.available: false`) and continues polling live Factorio state and the milestone DAG over RCON.

## CLI flags

| Flag | Default | Description |
|---|---|---|
| `--target <id>` | *(all milestones)* | Optional target milestone ID from `factorio-mcp/mcp_milestones.py` (validated at startup); the tracked window is the target's transitive prerequisite closure (#876), not a linear prefix |
| `--mode <mode>` | `auto` | Run type tag (`auto` → `milestone` if `--target` set, else `victory`; or explicit `victory` / `milestone`). Victory runs show a `VICTORY RUN` badge and live 40h Space Age pacing indicator |
| `--host <addr>` | `127.0.0.1` | Bind address (localhost default) |
| `--port <port>` | `8765` | Bind TCP port |
| `--trace <path>` | `<repo>/.cache/mcp-events.jsonl` | Path to `#482` JSONL tool trace file |
| `--store <path>` | `<repo>/.cache/run-monitor-history.json` | Path to persistent atomic JSON run history store (gitignored under `.cache/`) |
| `--no-store` | `false` | Disable reading/writing the persistent history file (in-memory session history only) |
| `--interval <sec>` | `3.0` | RCON + milestone poll interval in seconds |
| `--stall-seconds <sec>` | `300` | No milestone or world-fingerprint change threshold for `STALLED` |
| `--thinking-seconds <sec>` | `30` | Gap since last MCP trace event for `THINKING` |
| `--thrash-streak <n>` | `3` | Consecutive failing calls on the same tool for `THRASHING` |

## HTTP API (read-only)

- `GET` / `HEAD /` — self-contained dashboard UI (`run-monitor/index.html`).
- `GET` / `HEAD /api/snapshot` — live sanitized run state, health status, `run_type` (`"victory" | "milestone"`), `run_id`, `max_tick`, `history_count`, `store_enabled`, milestone rows (with `tick`, `game_time_s`, and additive #876 DAG metadata: `tier`/`optional`/`surface`/`hint`/`prerequisites`/`unlocks`/`dag_status`/`recommended`/`progress`/`missing`), a compact `production` summary (#876), `progress.recommended_id`/`available_count`/`locked_count`, agent/crafting queue, inventory, factory, additive `viewport` (#934: surface, agent pose, bounded entities, macro patches, breadcrumb trail), MCP trace tail, and `connection.seed` / `connection.seed_source` (map seed from the launcher-recorded sidecar via `ping`; `null` when unknown — never invented).
- `GET` / `HEAD /api/history` — sanitized `{active_run, runs, store_enabled}` JSON including `run_type` (`"victory" | "milestone"`, legacy rows inferred from `target`), preformatted `timing_tsv` per run, and per-run `seed` (`int | null`; pre-#705 rows load as `null`).
- `GET` / `HEAD /api/entity?x=<num>&y=<num>[&name=<proto>][&surface=<name>]` — read-only on-demand inventory lookup (`get_entity_inventory`) for a hovered inventory-bearing entity in the World Viewport (assemblers, chests, furnaces, labs, boilers, drills, inserters, turrets, silos, etc.).
- All mutating HTTP methods (`POST`, `PUT`, `DELETE`, `PATCH`, …) return `405 Method Not Allowed` (`Allow: GET, HEAD`).

## Health states (priority order)

Evaluated deterministically in `run-monitor/state.py`:

1. **`DISCONNECTED`** — latest RCON/MCP read failed (including `ping` reporting `rcon: "not connected"` when Factorio is unreachable).
2. **`REACHED`** — `--target` milestone is currently passing (or all shipped milestones pass when `--target` is omitted).
3. **`THRASHING`** — last `--thrash-streak` trace events all failed (`ok == false` or `is_error == true`) on the same tool while the trace is active and recent.
4. **`STALLED`** — no milestone reach and no agent position / inventory / research / entity-count fingerprint change for ≥ `--stall-seconds`.
5. **`THINKING`** — trace is available and time since the last MCP tool event is ≥ `--thinking-seconds` (while not yet `STALLED`).
6. **`ACTIVE`** — connected and progressing.

## Notes & caveats

- **Mid-run attach:** starting `run-monitor` partway through an already-running session (without a matching persisted run) records already-passing milestones at first-observed wall-clock time and current tick (not retroactively from game tick `0`).
- **Offline twin-world reset limitation:** without a Factorio world UUID in the mod, if `serve.py` is stopped, a brand-new world is created, and that new world is played past *both* the prior `max_tick` *and* matching prior reached milestones/researched techs before restarting `serve.py`, the first-poll continuity check treats it as a resumed session. Escape hatch: pass `--no-store` or delete `.cache/run-monitor-history.json` before starting `serve.py`.
- **Reloading an older save:** any strict backward tick drop (`tick < max_tick`) archives the prior run and starts a fresh run entry; no data is lost because the prior run stays in `runs`.
- **Fast read-only polling:** `collector.py` keeps the 5 fast dashboard reads (`get_state`, `get_inventory`, `get_research`, `observe`, `observe_counts`) and adds ONE read-only `milestone_snapshot` RCON round-trip (#813) that the whole square-1 quest DAG is evaluated against in-process (`factorio-mcp/mcp_milestones.py::evaluate_snapshot`) — no per-milestone critic predicates, no `entity_inventories` enrichment gap (#814).

## LAN Compose deployment & remote seed honesty (#752)

- **Co-located LAN Compose (canonical for join-and-watch):** `factorio-api/compose/docker-compose.yml` runs `run-monitor` alongside `factorio` using `python:3.12-slim` (zero LAN host-OS installs), reading `FACTOGENT_RCON_PASSWORD_FILE=/factorio/data/rcon.password` and `FACTOGENT_SEED_FILE=/factorio/run-data/map-seed` read-only so `connection.seed` reports the LAN world's **true seed**. Because `.cache/mcp-events.jsonl` stays on the dev box running `factorio-mcp`, the co-located monitor degrades gracefully (`trace.available: false`). See [`factorio-api/compose/README.md`](../factorio-api/compose/README.md).
- **Remote dev-box fallback (honest unknown seed):** when `serve.py` runs on a dev box against a remote Factorio instance without `FACTOGENT_SEED_FILE`, `read_recorded_seed()` automatically suppresses the dev box's local `.cache/map-seed` whenever `FACTOGENT_RCON_HOST` is non-loopback (`seed: null`). When connecting through a local `127.0.0.1` RCON forwarder, pass `FACTOGENT_DISABLE_LOCAL_SEED=1` so the dev box's local sidecar is never reported for the LAN world.

## Security & isolation

- **Strictly read-only:** serves `GET`/`HEAD` on `/`, `/api/snapshot`, `/api/history`, and `/api/entity` only (`405 Method Not Allowed` on mutating HTTP methods, `404` otherwise). Never sends mutating RCON commands.
- **Localhost by default:** binds `127.0.0.1:8765`.
- **Zero agent visibility:** calls `factorio-mcp/mcp_actions.py` directly in-process, bypassing `server.py`'s trace hook (monitor polls never pollute `.cache/mcp-events.jsonl`) and staying outside `ANNOUNCE_TOOLS` (never emits in-game chat).
- **No secrets or host paths:** `.cache/run-monitor-history.json`, `/api/snapshot`, `/api/history`, and stderr store warnings never include RCON host, port, password, or local filesystem paths. `index.html` renders all dynamic values with `textContent` / safe DOM builders (no `innerHTML`).

## Offline tests

```bash
python3 -m unittest discover -s run-monitor -v
```
