# Plan: Speed up and stabilize the live test suite (`game.speed` boost, shared `McpSession`, fix `#828`/`#793`/`#794`)

**GitHub issue:** [#831](https://github.com/s1rlon/factogent/issues/831)
**After merge:** [#826](https://github.com/s1rlon/factogent/pull/826) @ `ff72848` on `main` (mod **0.3.82** / MCP **0.3.81**)

> **Queue note:** `P1, parallel`. Pure test-harness / smoke improvement — zero mod Lua or MCP runtime changes (`info.json` and `SERVER_INFO` stay unchanged). Precedes [#832](https://github.com/s1rlon/factogent/issues/832) (splitting `test_live.py` into domain modules).

## Goal

Cut full `FACTOGENT_LIVE=1` runtime from ~5–15+ minutes down to **~1–2 minutes** and eliminate all standing fresh-world failures (`#828`, `#793`, `#794`) so implementors and QA get fast, reliable, deterministic live verification on seed `1111111111`.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Root Causes on `main` (`ff72848`)

1. **Known failures:**
   - **[#828](https://github.com/s1rlon/factogent/issues/828):** `test_ore_patch_details_charted_patch` ([`test_live.py:3240`](../../factorio-mcp/test_live.py) and `3250`) asserts exact key sets `{"ok", "found", "charted", "center"}` without `"tick"` (`#800`/`#821` fallout).
   - **[#793](https://github.com/s1rlon/factogent/issues/793):** `test_tree_mine_default_duration` (`test_live.py:3587`) fails on fresh-world runs of seed `1111111111` (either same-name neighbor inside the radius-2 post-check or targeting/reach mismatch on `dead-tree-desert`).
   - **[#794](https://github.com/s1rlon/factogent/issues/794):** `factorio-mcp/smoke_red_science.py` furnace loop has a walk-onto-tile geometry bug.
2. **1× real-time `game.speed` + 89 `time.sleep(0.3..2.0)` calls:** every walking, hand-mining, smelting, crafting, lab-research, and 30-tick vision wait runs at 1× wall clock with `0.3–0.5s` poll intervals.
3. **52× fresh `McpSession()` subprocess spawns:** every test spawns and tears down a new `python3 server.py` process even when using identical default env.
4. **No per-test timing summary or action cleanup:** slow tests hide in the 52-test wall, and in-flight walk/mine state can bleed into the next test.

## Contract

### 1. Fix the 3 standing test bugs
- **`#828` (`test_live.py:3240, 3250`):** add `"tick"` to both expected key sets (`{"ok", "found", "charted", "center", "tick"}`) and audit all other `.keys()` assertions in `test_live.py` (none others currently fail).
- **`#793` (`test_live.py:3587` `test_tree_mine_default_duration`):**
  - Investigate why `dead-tree-desert` at `(-61.9375, -2.625)` took 0 damage on fresh-world run 1 (verify character reaches within resource reach `~2.7` before mining, and pick an isolated target tree or assert against the exact target entity position `≤0.5` tiles instead of a broad radius-2 same-name count!).
  - Verify passing on **two consecutive fresh-world runs** (`reset-qa-world.sh` + `start-server.sh`) as well as standalone.
- **`#794` (`factorio-mcp/smoke_red_science.py`):** apply the same stand-clear geometry fix as `#792` so the furnace loop never attempts to walk onto an occupied furnace tile.

### 2. `game.speed` boost (`FACTOGENT_LIVE_SPEED`) + tighter poll intervals
- Add `_set_game_speed(speed: float)` helper via `_rcon_exec("/silent-command game.speed = ...")` and a context manager `_game_speed(speed: float)` that always restores the prior speed in `finally`.
- In `TestLive.setUpClass()` / `tearDownClass()`:
  - Read `FACTOGENT_LIVE_SPEED` env var (default `8.0`, clamped to `[1.0, 20.0]`; `1.0` disables speedup for debugging).
  - Set `game.speed = target_speed` in `setUpClass` and **always restore `game.speed = 1`** in `tearDownClass` (and via `addClassCleanup` so even `KeyboardInterrupt` / failure restores `1.0`!).
- Check `test_ping_and_get_state` (`test_live.py:870`): if it asserts `speed == 1` (or `speed > 0`), either assert `speed > 0` or wrap that specific assertion in `_game_speed(1.0)`!
- Tighten poll intervals in `test_live.py` from `0.3–0.5s` → **`0.05–0.1s`** (matching the 8× faster tick rate: at `game.speed = 8`, 30 ticks = `0.0625s` wall time instead of `0.5s`!).
- Replace fixed wall-clock tick-wait sleeps (like `time.sleep(1.2)` for 30-tick vision cadence at line 2306) with a tick-aware helper `_wait_ticks(session, n_ticks)` using `get_state.tick` so tests are both fast at 8× AND immune to CPU hiccups!

### 3. Shared `McpSession` + lightweight `setUp` / `tearDown` + timing report
- Keep one class-level `cls._session = McpSession()` created in `setUpClass` and closed in `tearDownClass` for all default-env tests (tests that pass custom `env=...` continue to open a scoped `McpSession(env=...)`).
- Add `setUp` / `tearDown` recording `time.monotonic()` per test; print a compact **Top-10 slowest tests + total elapsed** summary in `tearDownClass` to `stderr` so speed regressions are immediately visible.
- In `tearDown`, if an in-flight `move`/`mine` is left active by a failed test, cancel cleanly (or ensure `game.speed` is still expected).

## Scope

### In scope
- `factorio-mcp/test_live.py` — fix `#828` and `#793`, add `FACTOGENT_LIVE_SPEED` (default `8.0`, restored to `1.0`), `_wait_ticks`, shared `cls._session`, tightened poll sleeps, and per-test timing summary.
- `factorio-mcp/smoke_red_science.py` — fix `#794` stand-clear furnace geometry.
- `factorio-mcp/README.md` — document `FACTOGENT_LIVE_SPEED` env var (default `8`, set `1` for real-time).
- `docs/staging-live-test-speedup.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.

### Out of scope
- Splitting `test_live.py` into multiple files — tracked in [#832](https://github.com/s1rlon/factogent/issues/832) right after this PR lands so diffs stay focused and reviewable.
- Any mod Lua or MCP runtime code changes (`factorio-api/`, `server.py`, `mcp_actions.py`, `mcp_constants.py` untouched).

## Acceptance & Verification

1. **Offline CI green** (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. **Live verification on fresh QA world (seed `1111111111`):**
   - Full `FACTOGENT_LIVE=1 python3 -m unittest factorio-mcp/test_live.py` passes **52/52 (0 failures, 0 errors)** on a freshly wiped world.
   - `game.speed` is verified back at `1.0` after the suite exits.
   - Record before/after total wall-clock runtime and top-5 slowest tests in the PR body (target: ≥3× speedup, ~1–2 min total).
   - `smoke_red_science.py` passes cleanly.

## Risks & Notes

- **Factorio 2.1 `game.speed` cap / UPS saturation:** on slower VMs, `game.speed = 8` simply runs as fast as the CPU allows without breaking game logic; `test_live.py` timeouts should stay generous enough for 1× fallback (`FACTOGENT_LIVE_SPEED=1`).
- **Tests sensitive to `game.speed == 1`:** grep `test_live.py` for `"speed"` assertions (e.g. `test_ping_and_get_state`) and `move` walk-stuck timing (`WALK_STUCK_TICKS` is tick-based, so `game.speed = 8` preserves exact tick behavior!).
- **Expected diff size:** ~220–420 lines net — clean, focused PR well under the 1,000-line CI gate.
