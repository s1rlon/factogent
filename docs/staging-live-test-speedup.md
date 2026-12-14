# Staging: live test suite speedup + reliability (#831) — decision

**Intended ai-memory path:** `decisions/live-test-speedup.md` (new page;
complements `decisions/qa-baseline-seed.md` and the `tick-on-ok-replies`
envelope notes).
**Origin:** plan [#831](https://github.com/s1rlon/factogent/issues/831) — plan PR
[#833](https://github.com/s1rlon/factogent/pull/833) (`Plan signoff: SIGNOFF`,
merged `a7b6ca3`). Staged by the implementor session for PM backport.

## Decision

The `FACTOGENT_LIVE=1` suite compresses wall time with **real game ticks**,
never by faking progress:

- **`game.speed` boost:** `TestLive.setUpClass` sets `game.speed` from
  `FACTOGENT_LIVE_SPEED` (default `8.0`, clamped `[1.0, 20.0]`, `1.0` disables)
  via `/silent-command game.speed = …` and reads it back. `tearDownClass` +
  `addClassCleanup` **always restore `game.speed = 1.0`** (KeyboardInterrupt-
  safe) — QA-world safety-critical.
- **One shared `McpSession`** for all default-env tests (53× `server.py` spawn
  → 1×). Custom-`env=` tests keep a scoped `McpSession(env=…)`.
- **Tick-aware waits:** `_wait_ticks(session, n)` polls real `get_state.tick`;
  fixed wall-clock sleeps (vision cadence `1.2s`, walk-settle `2.0s`) became
  `_wait_ticks`. Poll intervals tighten to `0.05s` at speed > 1 and keep the
  original cadence at `1×` (debug fallback stays generous).
- **Per-test timing report** (Top-10 slowest + total) printed to `stderr` in
  `tearDownClass` so speed regressions are visible.
- **Reliability fixes (subsumes #828/#793/#794):** `ore_patch_details` key-set
  asserts gain `"tick"` (`util.ok_result` stamps it, #800/#821); tree-mine
  default-duration test picks an **isolated** target, asserts the **exact**
  target position (≤0.5 tiles) instead of a radius-2 same-name count, and
  verifies resource reach (~2.7) before mining; `smoke_red_science` furnace
  loop walks to a **stand-clear** point (#792 family) instead of onto the
  occupied furnace tile.

## Why

- `game.speed` is an RW float (1.0 = 60 UPS, min 0.01) — boosting it runs real
  ticks at compressed wall time, so every wait stays honest (no time-gate
  cheating, no FoW bypass) while the suite drops from ~5–15 min to ~1–2 min.
- Restoring speed to `1.0` in both `tearDownClass` and `addClassCleanup`
  guarantees the shared QA world never stays boosted for a later session.
- Exact-position + isolated-target asserts remove the state-dependent
  fresh-world flakes (#793) without weakening the "tree was actually felled"
  guarantee.

## Consequences

- Live acceptance is now "all **53** discovered tests, 0 failures" (the plan's
  "52" predates #835). Command: `python3 -m unittest discover -s factorio-mcp
  -p 'test_live.py' -v` with `FACTOGENT_LIVE=1` (the dotted/`test_live.py`
  path forms are broken on main — #202 family).
- The shared `McpSession` / `_wait_ticks` / timing-report shapes are what
  #832 will later extract into domain modules — kept in `test_live.py` here to
  keep the diff focused (no pre-split).
- No mod Lua / MCP runtime changes (`info.json`, `SERVER_INFO` untouched);
  version pins stay at mod **0.3.83** / MCP **0.3.82**.