# Staging: live test suite speedup + reliability (#831) — decision

**Intended ai-memory path:** `decisions/live-test-speedup.md` (new page;
complements `decisions/qa-baseline-seed.md` and the
`tick-on-ok-replies` envelope notes).
**Origin:** plan [#831](https://github.com/s1rlon/factogent/issues/831) — plan PR
[#833](https://github.com/s1rlon/factogent/pull/833) (`Plan signoff: SIGNOFF`,
merged `a7b6ca3`). Staged by the implementor session for PM backport.
**Update:** consultant REQUEST CHANGES on PR #836 (2026-12-14) — runtime
target `<100s`; Steps 1–4 landed (RCON drain gate, persistent connections,
trimmed probes, speed/poll bump). Numbers below are MEASURED.

## Decision

The `FACTOGENT_LIVE=1` suite compresses wall time with **real game ticks**,
never by faking progress:

- **RCON drain gate (#831 review step 1 — primary lever):**
  `rcon_client.py` no longer waits a 200ms continuation-drain timeout on
  every call. Factorio sends no trailing empty `SERVERDATA_RESPONSE_VALUE`,
  so the old unconditional drain stalled ~950–1,050 calls × 0.2s ≈ 190–210s
  (80–85% of the 247s runtime). Drain now runs only when the first packet is
  near the 4 KiB Source-RCON ceiling (`>= 3800` bytes), with a 0.02s
  fallback; multi-packet continuation correctness is covered by offline
  units (`test_rcon_client.py`) + the live paging tests.
- **Persistent RCON connection (step 2):** one TCP + auth connection per
  process (`mcp_rcon.py`, `test_live.py::_rcon_exec`) with one auto-reconnect
  on OSError/RconError; `_set_game_speed` set+readback merged into one
  console call. Kills ~1,000 handshakes.
- **Trimmed probes (step 3):** `collect_observe` radius 64→32 / limit
  25→50; enrichment test batches item inserts into one call, probes
  empty-ground + spiral chest tiles in single Lua loops, skips re-walks to
  the same stand point, and `tearDown` settles only for tests that invoked
  move/mine.
- **`game.speed` boost:** `TestLive.setUpClass` sets `game.speed` from
  `FACTOGENT_LIVE_SPEED` (default `12.0`, clamped `[1.0, 20.0]`, `1.0`
  disables) via `/silent-command` and reads it back. `tearDownClass` +
  `addClassCleanup` **restore `game.speed = 1.0`** on normal exit and test
  failures; a mid-run Ctrl-C/SIGKILL bypasses both cleanups — the
  fresh-world reset is the backstop. QA-world safety-critical.
- **One shared `McpSession`** for all default-env tests (53× `server.py`
  spawn → 1×). Custom-`env=` tests keep a scoped `McpSession(env=…)`.
- **Tick-aware waits:** `_wait_ticks(session, n)` polls real `get_state.tick`;
  fixed wall-clock sleeps (vision cadence `1.2s`, walk-settle `2.0s`) became
  `_wait_ticks`. Poll intervals tighten to `0.02s` at speed > 1 and keep the
  original cadence at `1×` (debug fallback stays generous).
- **Per-test timing report** (Top-10 slowest + total) printed to `stderr` in
  `tearDownClass` so speed regressions are visible.
- **Reliability fixes (subsumes #828/#793/#794):** `ore_patch_details` key-set
  asserts gain `"tick"` (`util.ok_result` stamps it, #800/#821); tree-mine
  default-duration test picks an **isolated** target, asserts the **exact**
  target position (≤0.5 tiles) instead of a radius-2 same-name count, and
  verifies resource reach (~2.7) before mining; `smoke_red_science` furnace
  loop walks to a **stand-clear** point (#792 family, now with an offline
  geometry mirror test) instead of onto the occupied furnace tile.

## Why

- `game.speed` is an RW float (1.0 = 60 UPS, min 0.01) — boosting it runs real
  ticks at compressed wall time, so every wait stays honest (no time-gate
  cheating, no FoW bypass).
- The RCON drain gate removes the dominant per-call stall (~0.2s × ~1,000
  calls); measured suite wall time: **392s → 26s** (fresh-world runs;
  247s at the interim head `6a968bf`).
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
- `rcon_client.py` is an MCP-runtime import → **MCP pin bumped
  SERVER_INFO 0.3.82 → 0.3.83** (rule 9). No mod changes (mod pin stays
  **0.3.83**); Factorio does not need a mod restart for a client-side change,
  but the fresh-world reset convention still applies for live runs.
- The craft-queue test's `_game_speed(1.0)` wrap was **removed** after the
  step-4 re-check: without the 0.2s/call stall, 30 crafts enqueue faster
  than the queue drains at any clamped speed (entries 29–30 at 12×, 3
  consecutive runs).
