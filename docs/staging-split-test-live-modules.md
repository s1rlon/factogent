# Staging: split `test_live.py` into domain modules (#832) — decision

**Intended ai-memory path:** `decisions/split-test-live-modules.md` (new page;
complements `decisions/live-test-speedup.md` — #832 extracts exactly the
shapes #831 introduced).
**Origin:** Issue
[#832](https://github.com/s1rlon/factogent/issues/832) — plan
[`docs/plans/832-split-test-live-modules.md`](plans/832-split-test-live-modules.md)
refreshed @ `b8fbaff`, merged via plan PR
[#834](https://github.com/s1rlon/factogent/pull/834) @ `1bc0c6e`. Staged by
the implementor session for PM backport.
**Override:** consultant waived the CI PR-size gate for this pure-move split
(2026-12-14, documented in the PR body; same pattern as #836).

## Decision

The 10,322-line `factorio-mcp/test_live.py` monolith (53 tests, one
`TestLive` class) splits into a `factorio-mcp/live_tests/` package as a
**pure move**:

- **`live_tests/support.py`** — all module-level fixtures verbatim
  (`_rcon_exec` persistent connection, `_SharedMcpSession`, `FACTOGENT_LIVE_SPEED`
  boost + guaranteed `game.speed = 1.0` restore, `_wait_ticks`, `_poll`,
  timing report, map-discovery helpers) + `LiveTestCase(unittest.TestCase)`
  (the former `TestLive` `setUpClass`/`tearDownClass`/`setUp`/`tearDown`
  machinery).
- **5 domain modules** subclassing `LiveTestCase`, totaling all 53 tests:
  `test_live_core.py` (7), `test_live_movement.py` (7),
  `test_live_vision.py` (12), `test_live_building.py` (10),
  `test_live_production.py` (17, includes #835's
  `test_get_research_path_to_and_filters`). Test bodies are byte-identical
  moves; assertions unchanged.
- **`test_live.py`** (~55 lines) — `load_tests` compat shim importing
  `live_tests.DOMAIN_MODULES` with a **double-discovery guard**: when the
  `unittest discover` pattern also matches the domain modules
  (`test*.py`, `test_live*.py`), the shim stays silent because
  `live_tests/__init__.py::load_tests` loads them directly in plan order
  (`core` first); narrow patterns (`-p 'test_live.py'`) and direct module
  loads still load the full 53 from the shim. An offline guard
  (`test_offline.py::TestLiveSplitDiscovery`) proves each live test loads
  exactly once and `core` runs first.
- **Single PR under a consultant size-gate waiver:** `check_pr_contract.py`
  counts additions + deletions and fails ≥2000; a pure move is ~10.4k churn.
  The ~10-PR incremental-extraction alternative was rejected; the failing
  size check is the **accepted override state** (disclosed in the PR body),
  and the gate script is untouched.
- **Zero runtime diff:** no mod Lua / MCP `server.py` / `rcon_client.py`
  changes → **no pin bump** (mod stays 0.3.83 / MCP stays 0.3.83).
- Smoke-script fixture imports follow the move: `from test_live import …`
  → `from live_tests.support import …` in `smoke_assembler_place.py`,
  `smoke_lab_research.py`, `test_smoke_burner_plates.py`,
  `test_smoke_red_science.py`.

## Why

- The megafile caused merge conflicts across parallel feature PRs and no way
  to run one domain in ~10–25s during feature work (audit #202 item).
- The 5-domain assignment is the auditor-verified inventory (all 53 names,
  #834 review finding 2); rebalancing would violate it.
- Double-discovery (audit finding 3) is structural: `discover -s factorio-mcp`
  sees both the shim and the package members. The `fnmatch`-on-`pattern`
  guard uses only the public `load_tests` protocol — no private loader
  attributes — and keeps CI's broad form, the documented live form, and the
  historical narrow form all at exactly 53.
- Per-class `setUpClass` (5 `McpSession()` spawns per full-suite run, down
  from 53×) guarantees each domain file works standalone and keeps the
  `game.speed` restore airtight per domain module.

## Consequences

- Per-domain live run: `FACTOGENT_LIVE=1 python3 -m unittest discover -s
  factorio-mcp -p 'test_live_vision.py' -v` or
  `cd factorio-mcp && FACTOGENT_LIVE=1 python3 -m unittest
  live_tests.test_live_vision`. Full suite: `discover -s factorio-mcp -v`.
- `python3 -m unittest factorio-mcp/test_live.py` (dotted/path form) remains
  broken (#202 family, hyphenated dir) — README documents the discover forms;
  the shim's narrow-pattern form still works for anyone using it.
- The 53-count invariant is now enforced offline
  (`TestLiveSplitDiscovery.LIVE_TEST_COUNT = 53`); adding/dropping a live
  test must update it with the change.
- Domain line counts (production 3,605 / vision 2,621) exceed the plan's
  1,200–2,500 aspiration — the fixed per-domain assignment is binding; noted
  here, not rebalanced.

## Review fixes (#838 REQUEST CHANGES, consultant 2026-12-14)

Live gates surfaced two order-dependent failures that the consultant review
root-caused; fixes applied per the review's directive:

- **Pickup settle check (`test_live_building.py::test_pickup_items_ground_piles`).**
  The old loop checked `(agent.get("moving") or {}).get("pathing")` — but
  `moving_snippet` only sets `pathing` during async pathfinding; once
  `storage.agent_walk` starts there is no `pathing` key, so the loop exited
  on poll 1 mid-walk and the ground spills landed behind the moving agent
  (`2 != 7`). The dead pre-spawn `_teleport_agent_to_spawn()` (always
  `'nochar'` right after `_force_recreate_agent_character()`) was removed,
  the settle condition now matches the belt tests + `tearDown`
  (`if not agent.get("moving"):`), the poll budget rose `range(10)` →
  `range(30)`, and the test asserts the agent actually stopped before
  reading `cx, cy`.
- **Plan-order discovery (`live_tests/__init__.py::load_tests`).**
  Alphabetical discovery loaded `building` before `core`, so TestBuilding's
  character recreation + starter-item consumption broke TestCore's
  fresh-world bootstrap assertions. The canonical `DOMAIN_MODULES` tuple +
  `load_tests` now live in `live_tests/__init__.py` (unittest calls a
  package's `load_tests` and does not recurse alphabetically), enforcing
  plan order (`core` first) under every discover form; `test_live.py`
  imports `DOMAIN_MODULES` instead of duplicating it and keeps the
  broad-pattern silence guard. Offline order assertions
  (`TestLiveSplitDiscovery`) pin core-first + the 12-test vision narrow
  form.
- **Nit:** `LiveTestCase.setUpClass` sets `cls._restored = False`
  explicitly — a subclass would otherwise inherit a parent's
  `_restored = True` and skip its own `game.speed` restore.
- **Out of scope (per review):** the 10 other pre-existing
  `.get("pathing")` poll sites are untouched in this PR.