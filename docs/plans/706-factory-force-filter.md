# Plan: run-monitor factory shows player-force machines only

**GitHub issue:** #706
**After merge:** [#702](https://github.com/s1rlon/factogent/pull/702) @ `0b3ca97`

## Goal

The dashboard factory section ("N placed nearby (r=64)" + entity chips) lists **player-force entities only** — ores, trees, rocks, and other forceless ambient entities never appear; count + chips reflect the filtered set, consistent with the existing empty-state string "No player machines detected nearby". Display-only: milestone/critic predicates and all `factorio-mcp` / mod surfaces are unchanged.

## Mechanism (plan picks one, with justification)

**Server-side `force: "player"` on the collector's `observe` + `observe_counts` calls** — not a client-side filter in `state.py` (the Issue's tentative direction). The Issue delegates "fix direction (plan decides)"; this plan commits to the collector.

- Both tools **already accept** a `force` string param (shared `_OBSERVE_FILTER_PROPERTIES`, `factorio-mcp/mcp_constants.py`); Lua validates it against `game.forces` (`observe_common.lua:169-177`) and pushes it into `find_entities_filtered` (`observe_common.lua:284-286`). Live-verified shape: `factorio-mcp/test_live.py:1807-1827` already exercises `force: "player"` on `observe_counts`. **No MCP/mod change.**
- Root cause: `collect_entities` runs `find_entities_filtered` with **no force filter**, so forceless entities (ores — resources are entities in the unfiltered scan, trees, rocks, cliffs) land in `observe_counts.counts`, which `state.py::_extract_factory` renders as chips. `force=player` excludes them at the engine query; the post-filter (`observe_common.lua:268`) is belt-and-suspenders for other forces.
- **Why not `state.py`:** `observe_counts.counts` has **no per-row force field**, so the primary (counts) path cannot be force-filtered client-side. The collector filter fixes both the counts path and the observe-entities fallback path at once.
- **Bonus correctness:** the collector fetches one page (`limit=100`); on a fresh world `matched≈1011` entity rows — trees/rocks can crowd machines off the page, weakening critic `entity_present` (the `counts_name` fallback still catches them). `force=player` makes the page machines-only.
- **Critic safety (verified):** `entity_present` already requires player force (`critic/entities.py::_force_ok`, missing→player); ore sight uses `resource_present` / `resource_counts_name` over the **separate** resource lists, which `collect_resources` builds **without** any force filter (`observe_common.lua:315-334`) — unaffected; every `counts_name` name in `critic/` is a player-force machine (drill/furnace/lab/assembler/boiler/pole/inserter/belt/pump). `critic/` untouched.
- `state.py` untouched: `_is_ambient_entity` (tree-/rock prefixes, `character` exact) stays as defense-in-depth for the fallback path and keeps excluding the agent character row (force=player) from chips. `index.html` untouched: empty-state branch (`entities.length === 0`, ~L1557) already says "No player machines detected nearby". `serve.py` / `history.py` untouched (history persists milestone timings, not counts).

## In scope

| File | Change |
|---|---|
| `run-monitor/collector.py` | `OBSERVE_FORCE = "player"` constant; add `"force": OBSERVE_FORCE` to the shared `obs_args` (covers both `observe` and `observe_counts`). ~3-line diff. |
| `run-monitor/test_run_monitor.py` | Update exact-args assertions in `test_collect_connected_evaluates_milestones_and_read_args` (add `"force": "player"` to both expected dicts); add factory force-filter tests (below). |
| `run-monitor/README.md` | One bullet: factory section shows player-force entities only (ores/trees/rocks excluded server-side). |

One reviewable PR: 3 files, well under 100 net lines. Offline CI (`unittest discover -s run-monitor`) covers the suite; no `factorio-mcp` / `world-state` / `critic` changes.

## Out of scope

- `critic/` predicates, milestone logic, `factorio-mcp` tools, mod Lua (the `force` param already exists and is live-verified).
- Enemy entities (biters/worms) disappearing from chips — **intended** ("player-force entities only" per Issue Expected).
- Ghost names counting under the inner prototype name (pre-existing `counts` behavior; unchanged).
- #705 (map seed display + history) — separate queued slice, separate plan.

## Player skills

**N/A** — no gameplay behavior, MCP tool schema, mod API, or player-harness change; run-monitor is a local read-only dashboard consuming existing read tools. No `skill-library/` update.

## Steps

1. **`collector.py`:** add `OBSERVE_FORCE = "player"` next to `OBSERVE_RADIUS`/`OBSERVE_LIMIT`; include `"force": OBSERVE_FORCE` in `obs_args` (both calls share it).
2. **`test_run_monitor.py`:**
   - Update `test_collect_connected_evaluates_milestones_and_read_args` expected observe/observe_counts args to include `"force": "player"` (force-filter passthrough).
   - New factory test (FakeActions payloads shaped as the server returns under `force=player`): machines included (`burner-mining-drill`, `stone-furnace` chips), no `tree-*` / `big-rock` / ore entries, `total_entities` = machine sum; `resource_counts` never feeds `entity_counts`.
   - Empty-case consistency: empty `counts` → `entity_counts == []` and `total_entities == 0` (drives the existing "No player machines detected nearby" branch; string itself unchanged). Keep the existing ambient-filter test green (defense-in-depth).
3. **`run-monitor/README.md`:** one bullet under the feature list.
4. **Verify:** `python3 -m unittest discover -s run-monitor -v` offline (CI runs the same); live gate below; PR referencing #706.

## Done when

- [ ] Offline: run-monitor suite green — force passthrough asserted on both calls; ores/trees excluded, machines included, empty counts → `[]`/`0`; existing ambient + secrets tests still pass. Offline CI green on the PR.
- [ ] `critic/` tests unchanged and green (no critic edits); `factorio-mcp` suites untouched.
- [ ] Live gate (read-only, scratch `FACTOGENT_CACHE` only): start a scratch server (`FACTOGENT_CACHE=<tmpdir>` + non-default `FACTOGENT_RCON_PORT`, fresh world) and point run-monitor at it (`FACTOGENT_RCON_PORT`/`FACTOGENT_RCON_PASSWORD` from the scratch cache, `--no-store` or `--store` inside the tmpdir). Confirm `/api/snapshot` factory section: no tree/rock/ore chips; fresh scratch world (agent character only) → `entity_counts == []` → "No player machines detected nearby". **No console commands anywhere; never touch the live server.lan play world (no SSH/RCON); local dev Factorio server (default cache/port) untouched.** Machine-inclusion is covered offline (read-only gate on a machine-less fresh world).
- [ ] PR reviewed by a different agent; **agents do not merge**.

## Risks / open questions

- **Parallel work (#705 adjacency):** #705 (map seed display + history persistence) is queued next and will touch `collector.py` / `serve.py` / `history.py` + the index.html seed area. #706's diff is one constant + two arg additions in `collector.py` and one test block — section-scoped to minimize conflict; whoever lands second rebases.
- `force` must name a real force (Lua errors `unknown force` otherwise); `"player"` is fixed by the orphan-character architecture (agent always on force `player`), so the constant is safe. Comment it in the code.
- STALLED fingerprint `_all_counts_tuple` becomes player-only — it is a change detector only; excluding ambient/enemy rows makes it slightly *more* stable (fewer false STALLED from biters passing through). No action.
- No new ai-memory `decisions/` page needed: the filter-point choice is recorded here + on Issue #706 (which delegated it); existing `decisions/observe-counts-and-pages.md` is unaffected. PM may file one if desired.
