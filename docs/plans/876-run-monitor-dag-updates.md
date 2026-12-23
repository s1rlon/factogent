# Plan: #876 Update `run-monitor` for the milestone quest DAG

- **Issue:** #876
- **Base:** `main` (`caf753a`, `run-monitor/` pure Python + static HTML/JS — no mod or MCP server changes)
- **Commit type:** `feat:` — this slice changes `run-monitor` behavior (DAG-aware collector/state/UI). (This plan-file amendment itself is a `docs:` PR.)

## Problem

`run-monitor/` switched its evaluator to `mcp_milestones.evaluate_snapshot` in #814, but its data model, target slicing, and dashboard UI still reflect the retired linear 21-milestone ladder:

1. **Linear target slicing (`collector.py` + `index.html`):** `milestones_for_target(target)` slices `MILESTONES[:idx+1]` and the UI Focus button slices `milestones.slice(0, focusIdx + 1)`. Targeting a branch quest (e.g. `red-science-scaled` or `metallurgic-science`) drags in unrelated parallel quests (`defense`, other Space Age planets) that are not prerequisites.
2. **No DAG status / `recommended` / metadata:** `state.py` marks only the first unreached milestone in array order as `"active"` and dumps all others into `"Upcoming"`, ignoring parallel `available` quests, sticky `recommended`, `locked` prerequisites, `tier` (`T0`–`T5`), `optional`, `surface`, and the new expected-outcome `hint` (#869).
3. **Legacy critic `detail` rendering (`index.html`):** `missing[]` and `progress` are rendered as raw `signal-chip` key/value blobs instead of a progress bar and readable gap lines; `!currently_ok` still shows a stale `"consumed"` chip from the retired held-item critic.
4. **Discarded production rates:** `collector.py` already fetches `milestone_snapshot.production` on every poll (live 1m `produced_per_sec` / `consumed_per_sec`, totals, and optional `peak_*_per_sec` once #873 lands) and throws it away after evaluating milestones.

## Goal

Upgrade `run-monitor/` (`collector.py`, `state.py`, `index.html`, `README.md`, `test_run_monitor.py`) to be first-class DAG-aware with zero extra RCON calls and full backward compatibility with persisted `history.py` runs and TSV exports.

## Design

### 1. Collector (`run-monitor/collector.py`)

- **DAG-accurate `milestones_for_target(target)`:**
  - When `target is None`: return `mcp_milestones.MILESTONES` (full DAG in declaration/topo order).
  - When `target` is specified: return `tuple(MILESTONE_BY_ID[mid] for mid in mcp_milestones.path_to(target, set()))` — the exact transitive prerequisite closure + `target` in topological order (never pulls in unrelated optional or parallel branches).
- **Rich `PollResult` fields:**
  - Add `recommended: str | None = None` and `production: dict[str, Any] | None = None` to `PollResult` (default `None` so existing test fixtures remain compatible).
- **Rich `evaluate_milestones(snapshot, *, target=None)`:**
  - Compute `completed, missing_by_id, progress_by_id = mcp_milestones.evaluate_snapshot(snapshot)`.
  - Compute `available = set(mcp_milestones.available_milestones(completed))` and `recommended = mcp_milestones.recommended_milestone(available, progress_by_id)`.
  - Each check row carries:
    - `check`: `milestone.id`
    - `ok`: `milestone.id in completed`
    - `dag_status`: `mcp_milestones.status_of(milestone.id, completed)` (`"done"` / `"available"` / `"locked"`)
    - `progress`: `round(progress_by_id.get(milestone.id, 0.0), 3)`
    - `missing`: `list(missing_by_id.get(milestone.id, []))`
    - `detail`: keep `{"missing": ..., "progress": ...}` for backward compatibility with existing callers/tests.
  - Pass `production = milestone_snapshot.get("production")` and `recommended = recommended` onto `PollResult` inside `collect_snapshot(...)`.

### 2. State & API snapshot (`run-monitor/state.py`)

- **Per-milestone snapshot row:** enrich every milestone entry emitted by `snapshot()` with DAG metadata directly from `Milestone` + latest poll:
  - `tier`: `milestone.tier`
  - `optional`: `milestone.optional`
  - `surface`: `milestone.surface`
  - `hint`: `milestone.hint`
  - `prerequisites`: `list(milestone.prerequisites)`
  - `unlocks`: `mcp_milestones.unlocks_of(milestone.id)`
  - `dag_status`: `"done"` / `"available"` / `"locked"` (derived from `reached` + prerequisites so a reached milestone stays `"done"` in the run tracker, while unreached milestones accurately reflect `"available"` vs `"locked"`).
  - `recommended`: `bool` (`milestone.id == recommended_id`, computed over unreached available milestones via `mcp_milestones.recommended_milestone`).
  - `progress`: `float` (`0.0..1.0`, `1.0` when `reached`).
  - `missing`: `list[str]` (empty when `reached`).
  - Keep existing `status` (`"reached"` / `"active"` / `"pending"`) mapped cleanly (`"reached"` when `reached`, `"active"` when `recommended` else `"available"` / `"pending"`) and keep `reached`, `currently_ok`, `reached_at`, `duration_s`, `game_time_s`, `tick`, `summary`, `detail` intact so `history.py` and existing consumers do not break.
- **Top-level `progress` summary:** add `recommended_id`, `available_count`, `locked_count`, and keep `active_milestone_id` synced to `recommended_id` (falling back to first unreached).
- **Top-level `production` summary:** extract a compact, sorted list of active/tracked items from `poll.production.get("all")` (prioritizing key plates, circuits, and science packs with non-zero flow or non-zero total, capped at top ~20 rows): `{item, produced_per_sec, consumed_per_sec, produced_total, consumed_total, peak_produced_per_sec?, peak_consumed_per_sec?}` (gracefully reads optional `peak_*` once #873 lands).

### 3. Dashboard UI (`run-monitor/index.html`)

- **DAG-grouped milestone panel (`renderLadder`):** replace the flat `In progress / Achieved / Upcoming` buckets with 4 clear groups:
  1. **Recommended** (single sticky quest, auto-expanded)
  2. **Available (`N`)** (all other currently unlocked parallel quests, with inline mini progress bar `%`)
  3. **Achieved (`N · latest first`)** (with wall-clock split + game tick)
  4. **Locked (`N`)** (collapsed/dimmed, showing unmet prerequisite chips)
- **DAG-accurate Focus button:** clicking **Focus** on any milestone computes the exact transitive prerequisite closure (`prerequisites` graph traversal in JS) rather than `milestones.slice(0, focusIdx + 1)`, and scopes the header progress bar + `Focus next:` banner to that exact chain.
- **Structured milestone row (`buildMilestoneRow`):**
  - Show compact badges: `T0`–`T5` tier pill, `optional` pill (when `ms.optional`), surface pill (when `ms.surface !== "nauvis"`).
  - Replace the stale `"consumed"` chip on `!ms.currently_ok` with `"below target"`.
  - In the expanded detail box:
    - Render a clean horizontal **progress bar** (`Math.round(ms.progress * 100)%`) for incomplete quests.
    - Render `ms.summary` + `ms.hint` (subtle italicized hint line).
    - Render structured **`missing[]` gap chips** (one chip per gap string instead of raw `missing: [...]` JSON).
    - Render **`Requires:`** prerequisite chips (highlighting unmet ones on locked quests) and **`Unlocks:`** chips.
- **Compact Production & Science Rates card:** render live `produced/s` and `consumed/s` (plus `peak/s` when present) from `snap.production` for plates, circuits, and science packs — zero extra RCON calls.

### 4. Docs & tests

- `run-monitor/README.md`: update description of `--target` (DAG prerequisite path, not linear prefix), the 4 DAG groups (`Recommended`, `Available`, `Achieved`, `Locked`), and the Production & Science Rates card.
- `run-monitor/test_run_monitor.py`:
  - Update `milestones_for_target` tests to assert DAG prerequisite closure (e.g. `milestones_for_target("red-science-scaled")` excludes optional `defense` and unrelated quests; `milestones_for_target("metallurgic-science")` excludes `fulgora-*` and `gleba-*`).
  - Test `state.py` emits `dag_status` (`done`/`available`/`locked`), `recommended`, `tier`, `optional`, `surface`, `hint`, `prerequisites`, `unlocks`, `progress`, `missing[]`, and compact `production` summary (both with and without optional `peak_*` fields).
  - Test `history.py` persistence and TSV export remain 100% compatible (`run-monitor/test_history.py`).
  - **History fixture target (amended 2026-12-23 after implementor escalation):** the three history tests that pin target-window behavior (`test_restart_resume_preserves_timestamps_even_when_held_item_consumed`, `test_offline_world_reset_detected_even_when_tick_gte_max_tick`, `test_live_world_reset_rollover_same_second_collision_and_null_tick_ignored`) retarget their `RunState(target=...)` fixtures from `mine-coal` to `steam-power` (5 sites: `test_history.py` :282, :314, :438, :453, :475). Design 1's `path_to("mine-coal", ∅)` shrinks the tracked window from the old linear prefix `{spawn, mine-iron, mine-copper, mine-coal}` to `{spawn, mine-coal}`, dropping `mine-copper` those fixtures assert on. `path_to("steam-power", ∅)` = `{spawn, mine-iron, mine-copper, smelt-iron, smelt-copper, mine-coal, steam-power}` is a **superset** of the old linear window, so every fixture milestone stays tracked and the same resume/rollover/collision code paths are exercised under DAG targeting. Verified: the switch alone keeps `test_history` 16/16 green on clean `main`.

## Files to modify

- `run-monitor/collector.py`
- `run-monitor/state.py`
- `run-monitor/index.html`
- `run-monitor/README.md`
- `run-monitor/test_run_monitor.py`
- `run-monitor/test_history.py` (fixture retarget only — see Design §4 note; no schema/TSV changes)

## Verification plan

1. `PYTHONPATH=run-monitor:factorio-mcp python3 -m unittest run-monitor/test_run_monitor.py run-monitor/test_history.py` — all tests pass.
2. `PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py` — unaffected, all pass.
3. Optional local smoke: `python3 run-monitor/serve.py --port 8766` and verify `/api/snapshot` JSON shape + UI rendering (zero console errors).

## Out of scope

- Modifying `factorio-api` mod Lua or `factorio-mcp` tool schemas.
- Adding a separate chat history tab (tracked separately in #606).
- Changing `history.py` on-disk schema (existing `.cache/run-monitor-history.json` files must load cleanly as-is).
