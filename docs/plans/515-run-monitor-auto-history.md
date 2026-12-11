# Plan: Automatic milestone selection, world-reset detection, and persistent milestone timing history (`run-monitor/`)

**GitHub issue:** [#515](https://github.com/s1rlon/factogent/issues/515)  
**After merge tip at plan author:** [#507](https://github.com/s1rlon/factogent/pull/507) @ `092f9c9` on `main`  
**Builds on:** [#483](https://github.com/s1rlon/factogent/issues/483) (`run-monitor/` shipped in `#496`)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Keep label **`parallel`** on `#515` (and set Issue Status **`Todo`** while awaiting auditor signoff). Do **not** displace any play-loop critical-path `active-plan` slice.
- Scoped strictly inside `run-monitor/` — zero overlap with `factorio-mcp/`, `factorio-api/`, `goal-stack/`, `critic/`, `world-state/`, `qa/`, `player/`, or `skill-library/`.

## Goal

Upgrade [`run-monitor/`](../../run-monitor/) so operators can launch `python3 run-monitor/serve.py` once with **zero `--target` flags** and get automatic full-ladder milestone tracking, automatic new-run rollover when Factorio's world resets, durable local persistence of every milestone hit time (both wall clock and Factorio game tick/time) that survives monitor restarts, and a browser **Run History** view with click-to-focus visual target and one-click Timing TSV copy. **Agents do not merge.**

## Persistent store contract (`run-monitor/history.py`)

- **Default path:** `<repo-root>/.cache/run-monitor-history.json` (gitignored under `.cache/`; overridable via `--store <path>`; disableable via `--no-store`).
- **Write discipline:** atomic sibling temp-file write + `os.replace`, auto-creating parent directory when needed. Persist on every newly hit milestone, on initial run creation (once first connected poll arrives), and on world-reset archival. Catch `OSError` / `json.JSONDecodeError` cleanly, emit a path-free warning to `stderr`, and never crash polling or HTTP serving.
- **Schema (`schema_version: 1`):**
  ```json
  {
    "schema_version": 1,
    "active_run": {
      "run_id": "2026-12-11T10:42:00Z",
      "started_at": "2026-12-11T10:42:00Z",
      "started_epoch": 1796985720.0,
      "updated_at": "2026-12-11T10:47:15Z",
      "ended_at": null,
      "target": null,
      "mcp_version": "0.3.33",
      "mod_version": "0.3.39",
      "max_tick": 18900,
      "last_reach_epoch": 1796986035.0,
      "researched": ["automation"],
      "milestones": {
        "agent-alive": {
          "id": "agent-alive",
          "reached_at": "2026-12-11T10:42:03Z",
          "duration_s": 3.0,
          "elapsed_s": 3.0,
          "tick": 180,
          "game_time_s": 3.0
        }
      }
    },
    "runs": []
  }
  ```
- **Retention:** newest-first `runs` list capped at `MAX_HISTORY_RUNS = 50` archived runs.
- **Privacy / hygiene:** never persist RCON host/port/password or local filesystem paths in the store file, `/api/snapshot`, or `/api/history`.

## Automatic milestone selection & run lifecycle semantics

1. **Zero-flag automatic mode (`--target` optional):**
   - Running `python3 run-monitor/serve.py` with no `--target` evaluates the full shipped ladder from `goal-stack/milestones.py`, automatically focuses the first unreached milestone (`active_milestone_id`), and advances automatically as each gate passes.
   - Explicit `--target <id>` remains supported for backwards compatibility and CLI-pinned runs.
2. **Restart resume vs. world-reset rollover (`tick` + first-poll continuity check):**
   - Persist `researched` (sorted list of researched tech names from `get_research`) on `active_run` alongside `max_tick` and `milestones`.
   - On the first connected poll with a non-null integer `tick`, decide resume vs. rollover against a persisted `active_run`:
     - **Rollover (archive prior `active_run` with `ended_at = updated_at`, start fresh at `ts_now` / `tick`)** if **any** of:
       1. `tick < active_run.max_tick` (strict backward tick drop, e.g. fresh save via `reset-qa-world.sh`);
       2. any tech in persisted `active_run.researched` is missing from live `research.researched` (researched techs are strictly monotonic on the same world); **or**
       3. `active_run` recorded ≥ 1 reached milestone beyond `agent-alive`, yet on the first live poll **none** of those persisted milestones (beyond `agent-alive`) are `currently_ok` **and** live `research.researched` is empty (catches an offline wipe that ran past prior `max_tick` without rebuilding, while avoiding false rollovers when an agent legitimately consumes hand-held `iron-plate`s while drills/furnaces/research remain intact).
     - **Resume (same world):** otherwise, hydrate `run_id`, `started_at`/`started_epoch`, `last_reach_epoch`, `max_tick`, `researched`, and all persisted `milestones` entries into `RunState` **before** recording newly passing milestones, preserving exact earlier hit timestamps and game ticks.
   - During steady-state polling, if a connected poll observes `tick is not None` and `self._max_tick is not None` and `tick < self._max_tick`:
     - Archive the current run (preserving all reached milestones), clear milestone records and stall fingerprint, reset `started_at` and `last_reach_at` to `ts_now`, and start a fresh `active_run` automatically.
   - Ignore `tick is None` for reset comparison so transient/missing fields never trigger spurious rollovers.
3. **Client-side visual target focus (zero write endpoints):**
   - In `run-monitor/index.html`, clicking any milestone row sets/clears a browser-local visual target (`localStorage`, defaulting to `Auto — full ladder` unless CLI `--target` is pinned).
   - Scopes the header progress bar (`reached / N`) and target highlight visually in the browser while keeping the server 100% read-only (`GET`/`HEAD` only).

## In scope

- **`run-monitor/history.py`** (new domain module):
  - `RunHistoryStore` with `load()`, `save_active(...)`, `archive_active(...)`, `list_runs()`, atomic write (`os.replace`), `MAX_HISTORY_RUNS = 50`, and safe fallback on missing/corrupt/unwritable paths.
  - Pure helper `format_timing_tsv(run_record)` matching `qa/instructions.md` Timing TSV columns (`milestone_id\treached_at_iso\tduration_s_from_prior\tnote`), where `note` is `f"tick={tick} game={game_time_s}s"` when `tick` is present (e.g. `tick=180 game=3.0s`) and empty string `""` when `tick` is `None`.
- **`run-monitor/state.py`**:
  - Integrate optional `history: RunHistoryStore | None = None`.
  - Record `reached_tick` (`tick`) and `game_time_s` (`round(tick / 60.0, 1)` when `tick is not None`, else `None`) on every newly hit milestone.
  - Implement restart-resume hydration with the first-poll world-continuity check (persisted `researched` monotonicity + regression guard) and live world-reset rollover (`tick < max_tick`).
  - Expose `run_id`, `max_tick`, `history_count`, `store_enabled`, and per-milestone `tick` / `game_time_s` in `/api/snapshot` (no filesystem paths), plus `history_snapshot()` for `GET /api/history`.
  - Raise `_extract_agent` `crafting.items` cap from `6` to `10` (matching `factogent-api`'s `util.QUEUE_CAP = 10`; zero extra RCON calls).
- **`run-monitor/serve.py`**:
  - Add `--store <path>` (default `<repo-root>/.cache/run-monitor-history.json`) and `--no-store` CLI flags.
  - Add read-only `GET`/`HEAD /api/history` endpoint returning sanitized `{active_run, runs, store_enabled}` JSON (keep `405` on mutating methods).
- **`run-monitor/index.html`**:
  - Show both wall hit time (`reached_at` / `+split`) and game time (`game_time_s` / `tick`) on each reached milestone.
  - **Achieved milestones ordered latest-on-top:** in both the live **Milestone Ladder** (achieved section/group, cleanly separated from `Active` / `Upcoming` next-up milestones) and the **Run History** milestone table, sort achieved (`reached`) milestones by hit time descending — latest on top (`reached_at` descending, tie-breaking by `tick` descending then reverse ladder order when multiple milestones hit on the same poll). Keep `format_timing_tsv` chronological ascending (earliest first) to stay compatible with `qa/instructions.md`'s Timing TSV format.
  - **Activity box crafting queue:** when `agent.crafting.size > 0`, render the full crafting queue inside the Activity box (active head recipe with `%` progress plus ordered queued items `recipe ×count`, and a `+N more` overflow chip when `size > items.length`) instead of only `items[0]`.
  - Add click-to-focus visual target toggle on milestone rows (+ "Auto" reset pill) backed by `localStorage`.
  - Add a **Run History** panel/drawer reading `/api/history` with run selector, milestone hit-time table (latest-on-top), and a one-click **Copy Timing TSV** button (all DOM updates via `textContent`/`createElement`, zero `innerHTML`).
- **`run-monitor/test_history.py`** (new dedicated offline unittest file — avoids bloating `test_run_monitor.py`):
  - Atomic save/load round-trip, retention cap (`MAX_HISTORY_RUNS`), corrupt/missing/unwritable store resilience.
  - Restart resume (`tick >= max_tick` with continuity intact, including when an inventory-held milestone like `iron-plates-held` was consumed while drills/research remain) preserves original `reached_at` / `duration_s` / `tick` / `game_time_s`.
  - Offline world-reset detection when `tick >= max_tick` fails continuity (persisted researched tech missing, or zero persisted milestones beyond `agent-alive` still passing with empty research) archives prior run and starts fresh instead of hydrating stale timestamps.
  - Live world-reset rollover (`tick < max_tick`) archives prior run and resets live milestone state cleanly.
  - `tick is None` never triggers false rollover.
  - `GET /api/history` (and `HEAD`, `405` on `POST`) returns sanitized data with zero host paths or secrets.
  - `format_timing_tsv` output check (verifying chronological ascending order, exact `tick=<N> game=<M>s` note, and empty `""` note when `tick` is `None`).
- **`run-monitor/README.md`**:
  - Update Quickstart (lead with zero-flag `python3 run-monitor/serve.py`), CLI flags (`--store`, `--no-store`), automatic world-reset rollover, restart resume + offline-reset caveat/escape (`--no-store` or deleting `.cache/run-monitor-history.json`), `GET /api/history`, and Run History UI.
- **Module shape:** new `run-monitor/history.py` + `run-monitor/test_history.py` keep Python modules cleanly split by domain (no kitchen-sink megafile); Offline CI already discovers `run-monitor/`.

## Out of scope

- Any mutating HTTP endpoints (`POST`/`PUT`/`DELETE`) or server-side target switching.
- Writing run history to ai-memory or git-committed files (`.cache/` local disposable JSON only).
- Changes to `factorio-mcp/`, `factorio-api/`, `goal-stack/`, `critic/`, `qa/`, `player/`, or `skill-library/`.
- Merging (agents do not merge).

## Player skills

- **N/A** — human-only local monitor persistence and UI. Adds no MCP tools, modifies no game/mod behavior, and is completely invisible to `player/` and `qa/` agents.

## Steps

1. Wait for auditor **`Plan signoff: SIGNOFF`** on `#515`.
2. Create `run-monitor/history.py` implementing `RunHistoryStore` (atomic JSON persistence, retention cap, error resilience, `format_timing_tsv` with `tick=<N> game=<M>s` / `""` note column).
3. Update `run-monitor/state.py` to record `tick` / `game_time_s` and `researched`, hydrate on restart resume with the first-poll continuity check, roll over on world reset (`tick < max_tick` or continuity mismatch), raise `crafting.items` cap to `10`, and expose `history_snapshot()`.
4. Update `run-monitor/serve.py` with `--store` / `--no-store` flags and read-only `GET`/`HEAD /api/history`.
5. Update `run-monitor/index.html` with wall + game hit times, achieved milestones sorted latest-on-top (in both live Milestone Ladder and Run History), full crafting queue display inside the Activity box when crafting is active, click-to-focus client-side visual target, and the Run History panel + Copy Timing TSV button (`node --check` on inline JS).
6. Add `run-monitor/test_history.py` and update `run-monitor/README.md`.
7. Open a `feat(run-monitor):` PR referencing `#515`, this plan, and the auditor signoff Issue; verify Offline CI green; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#515`.
- [ ] `python3 run-monitor/serve.py` (no `--target`) automatically tracks the full ladder and persists every milestone hit (`reached_at`, `duration_s`, `elapsed_s`, `tick`, `game_time_s`) atomically to `.cache/run-monitor-history.json`.
- [ ] Restarting `serve.py` on the same world preserves prior hit times (even if a transient held-item milestone was consumed); resetting Factorio's world (`tick` drop, or offline reset failing first-poll continuity) archives the previous run and starts fresh.
- [ ] `GET /api/history` and `/api/snapshot` remain strictly read-only (`405` on mutating methods) and expose zero RCON credentials or host filesystem paths.
- [ ] UI renders wall + game hit times, achieved milestones ordered by hit time latest-on-top (live ladder + Run History), full crafting queue inside the Activity box when crafting is active, click-to-focus visual target, and Run History + Copy Timing TSV (chronological ascending, `tick=<N> game=<M>s` / `""` note) using safe DOM builders (no `innerHTML`).
- [ ] Offline CI green (`.github/workflows/ci.yml`, including `run-monitor` suite); `node --check` passes on inline JS; agents do not merge.

## Risks / open questions

- **Offline reset played past prior `max_tick` *and* matching prior milestones:** without a Factorio world-UUID in the mod (explicitly out of scope to keep `factorio-api/` untouched), if the monitor is stopped, a new world is created, and that new world is played past *both* the prior `max_tick` *and* the same reached milestones/research before restarting `serve.py`, the first-poll continuity check cannot distinguish it from the same world. Accepted v0 limitation — operator escape hatch is `--no-store` or deleting `.cache/run-monitor-history.json` (documented in `run-monitor/README.md`).
- **Reloading an older save with a lower tick:** a strict `tick < max_tick` drop treats any backward tick jump (including loading an earlier save) as a new run and archives the prior one — desirable for fresh QA runs (`reset-qa-world.sh` starts near tick `0`) and non-destructive since the prior run stays in `runs`.
- **Two runs starting on the exact same second:** suffix `run_id` deterministically if a collision ever occurs in tests or fast resets.
- **Line budget:** Python changes (`history.py`, `state.py`, `serve.py`, `test_history.py`) stay compact and cleanly split; UI additions in `index.html` should stay focused and readable.
