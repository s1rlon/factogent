# Plan: Character tick-loop reliability (stuck walk / dead jobs / stale mine / place reach)

**GitHub issue:** [#198](https://github.com/s1rlon/factogent/issues/198)
**After merge:** [#277](https://github.com/s1rlon/factogent/pull/277) @ `40c67c4` (MCP chat announce / #262). Hygiene @ tip prefers **#266** (loaded mod-version drift) ahead of this reliability bundle; sibling planner owns `docs/plans/266-*`. Item **4** of the original audit (non-colliding spawn + one-time starters) already shipped via [#225](https://github.com/s1rlon/factogent/issues/225) / [#247](https://github.com/s1rlon/factogent/pull/247).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Do not make [#198](https://github.com/s1rlon/factogent/issues/198) the sole `active-plan` while [#266](https://github.com/s1rlon/factogent/issues/266) is the nominated next slice.** Both P1 plans land together; board hygiene prefers **#266 first** (stops false QA on stale Factorio). Keep open `active-plan` empty or on **#266** until that feature PR merges; then PM makes **#198** the sole `active-plan` (Status `Todo`) and clears it from #266.

| Ordered P1 queue | Why separate |
|---|---|
| **#266 first** | Start-sequence must see **loaded mod** version (not only MCP `ping.mcp_version`) — environment honesty for every later live/QA gate |
| **#198 (this plan)** | Tick/job reliability on the agent character after bootstrap is honest — orthogonal files to #266 |
| #253 | `set_recipe` north-star primitive — after reliability / drift honesty, not bundled here |

Auditor may **`SIGNOFF`** this plan while #266 is still open; **implementor must not start coding #198 until #266 has shipped** (or PM explicitly retargets `active-plan` to #198 after dropping #266).

## Goal

Close the **remainder** of [#198](https://github.com/s1rlon/factogent/issues/198): walks that never settle, dead/missing characters that keep tick work + log spam alive, mining that blindly drives `job.position` after the target is gone, and `place` that ignores reach while every peer hand action enforces it. Done means: stuck walks clear with `last_error=stuck`; missing characters clear walk/mine/path jobs (no per-tick flog spin); mine stops early when the target unit is invalid or out of range; `place` returns `out of range` beyond build reach; docs + offline/live gates prove it. **Agents do not merge.**

## Today on `main` (`40c67c4`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.19** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.16** |
| [#198](https://github.com/s1rlon/factogent/issues/198).4 | **Shipped** — `find_non_colliding_position` + `storage.agent_starters_granted` ([`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua)); world-ready bootstrap ([#225](https://github.com/s1rlon/factogent/issues/225)) |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) walk | Advances waypoints with `WALK_WAYPOINT_EPS`; **no** progress/stuck timeout — collision / oscillation keeps `walking_state.walking = true` forever |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) missing character | Early-out only when **no** jobs; with `agent_walk` / `agent_mine` / `agent_path_request_id` set, finds character every tick, clears craft-watch only, **leaves jobs**, and [`find_agent_character`](../../factorio-api/mod/factogent-api/agent.lua) still `flog`s `"agent character missing"` when the stored unit is gone |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) mine | Until `end_tick`, always `update_selected_entity(job.position)` + `mining_state` — **no** `unit_number` / reach re-check |
| [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) | Item cost + `can_place_entity`; **no** reach/build-distance check (unlike `mine` / `insert` / `take` / `get_entity_inventory`) |
| Docs / player | Compose `move` then `place`; architecture rejects teleport-for-reach — place remote still allows far coordinates |

### Root cause (binding)

These are **four residual reliability defects** in the multi-tick job loop and place contract after #225 closed the spawn/starter half. They stall autonomous play (`moving` never settles), burn CPU/logs on a dead body, mine the wrong entity or empty air for up to 30s, and let `place` cheat reach relative to peer tools.

## Contract (binding for implementor)

### 1. Stuck / no-progress walk timeout

In the walk branch of [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) (shared path used by `move` and nested `mine.move`):

| Rule | Detail |
|---|---|
| Detect | Track last progress position (or tick) on `storage.agent_walk`. Progress = character moved ≥ small epsilon **or** waypoint index advanced. |
| Timeout | New constant e.g. `util.WALK_STUCK_TICKS` (**recommend 5×60 = 300 ticks / 5s** without progress). Document in `util.lua` next to `WALK_WAYPOINT_EPS`. |
| On stuck | `move.stop_walking(character)`; clear `storage.agent_walk`; clear `storage.agent_pending_mine` (do not start mine after a stuck approach); set `storage.agent_last_error = "stuck"`; one `flog`. |
| Non-goal | **Do not** auto-repath / retry in this PR (Issue allowed “or retries path” — defer retries; model re-issues `move`). Path `try_again_later` stays as today. |

### 2. Missing / invalid character clears jobs (stop tick spam)

When `find_agent_character` returns nil/invalid **and** any of `agent_walk` / `agent_mine` / `agent_path_request_id` / pending move-mine is set:

1. Clear those job fields the same way [`move.cancel_jobs`](../../factorio-api/mod/factogent-api/move.lua) does (inline clear is fine when character is nil — cancel already tolerates nil character for walking_state).
2. Set `storage.agent_last_error = "no agent character"` (or keep an existing clearer string if one is already documented — prefer this exact phrase to match read errors).
3. Keep craft-watch clear (already present).
4. **Flog at most once** per clear transition — after jobs are nil, the existing early-out must prevent further `find_agent_character` calls (and thus the unit-missing flog inside find).

Do **not** tick-auto-respawn (bootstrap flag stays; #225 contract). Do **not** fold [#248](https://github.com/s1rlon/factogent/issues/248) (silent-command vs mod `storage`) into this PR.

### 3. Stale mine target verification

While `storage.agent_mine` is active and `game.tick < end_tick`:

1. Resolve the target by **`job.unit_number`** on the agent surface (not “whatever is under `job.position`”).
2. If missing/invalid **or** (optional but preferred) `name` mismatch → `mine.stop_mining`, `last_error` = `"no resource"` (or `"target gone"` — pick **one** string, document it, use it in tests).
3. If valid but `not character.can_reach_entity(target)` → stop, `last_error = "out of range"`.
4. Drive mining with the **current** target position / selection of **that** entity — never blind `update_selected_entity` on a stale coordinate that may now hold a drill/chest.
5. Duration completion path unchanged when the target survives.

### 4. `place` reach policy — **enforce** (not docs-only)

Architecture + player instructions already require compose `move` then `place` and reject teleport-for-reach. Peer hand tools already use `can_reach_entity`. **Binding for this slice: enforce reach in `place.lua`.**

| Rule | Detail |
|---|---|
| Check | Before spending items / `create_entity`, require the place tile to be within the character’s **build distance** (prefer `character.prototype.build_distance`, distance from `character.position` to `{x,y}` — there is no target entity for empty-tile place). Reject → `{ok=false, error="out of range"}` with **no** inventory mutation. |
| Docs | `docs/factorio-api.md` `place` paragraph + MCP tool description: same `out of range` / compose-`move` language as mine/insert. Touch `player/instructions.md` / `qa/instructions.md` only if they still imply unbounded place. |
| Non-goal | No nested `place.move`; no teleport. |

### 5. Versions / docs

- Mod `info.json`: **0.3.19 → 0.3.20**.
- MCP `SERVER_INFO`: bump only if Python schema/prose for `place` changes enough to warrant it (tool description mentioning `out of range` is enough reason for a patch bump — follow peer patterns; keep offline pin site single-sourced).
- Docs markers **v0.3.20** on touched agent/place/move paragraphs; note #198 remainder closed (item 4 already credited to #225).

## In scope

- [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) — stuck timeout; missing-character job clear; mine target verify.
- [`util.lua`](../../factorio-api/mod/factogent-api/util.lua) — `WALK_STUCK_TICKS` (and any tiny distance helper if not already shared).
- [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) — build-distance / `out of range` before spend.
- Optional thin helpers in [`move.lua`](../../factorio-api/mod/factogent-api/move.lua) / [`mine.lua`](../../factorio-api/mod/factogent-api/mine.lua) if clearing/verify would otherwise duplicate badly — keep control/tick thin.
- Docs + offline Lua source guards / place error tests; live asserts where map-tolerant.
- Why one PR: one reliability bundle on the existing tick/place surface. Target **≪ 400 lines net**; no new MCP tools.

## Out of scope

- [#198](https://github.com/s1rlon/factogent/issues/198) item 4 (already shipped).
- [#266](https://github.com/s1rlon/factogent/issues/266) mod-version drift / start-sequence (sequenced **before** this feature).
- Auto-repath on stuck; combat death / respawn UX ([#97](https://github.com/s1rlon/factogent/issues/97)).
- [#248](https://github.com/s1rlon/factogent/issues/248) RCON silent-command storage mismatch (live destroy helpers) — separate fix; do not block this plan’s offline gates on it.
- [#253](https://github.com/s1rlon/factogent/issues/253) `set_recipe`, rotate/pickup, minimap visibility [#133](https://github.com/s1rlon/factogent/issues/133).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** **and** PM has made #198 the sole `active-plan` (normally after #266 ships). Do not implement in the planning session.
2. Add stuck-walk progress tracking + `WALK_STUCK_TICKS`; surface `last_error=stuck`.
3. On missing/invalid character with jobs: clear jobs once, set `last_error`, ensure early-out stops find/flog spam.
4. Mine tick: resolve by `unit_number`, stop on gone/unreachable; drive selection from the live entity.
5. `place`: enforce build-distance → `out of range`; docs/schema prose; version **0.3.20**.
6. Offline CI green (source guards + place far-tile error). Live: far `place` → `out of range`; optional destroy-mid-job only if helpers are honest (#248) else map-tolerant skip. Open small `fix:` PR referencing #198. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed; coding starts only with **#198** as sole `active-plan` (after #266 unless PM retargets).
- [ ] Stuck walk (≥ `WALK_STUCK_TICKS` without progress) stops walking, clears walk (+ pending mine), sets `get_state.agent.last_error` to **`stuck`**.
- [ ] Destroyed/missing agent with in-flight walk/mine/path: jobs cleared; no per-tick `"agent character missing"` spam; `last_error` set once.
- [ ] Mine stops early when target unit is gone or out of range; does not mine an unrelated entity at the old coordinate.
- [ ] `place` beyond build reach → `out of range` with no item spend; docs match mine/insert compose-`move` policy.
- [ ] Mod **0.3.20**; Offline CI green for touched suites; live asserts map-tolerant; feature PR ≪ 500 lines net; conventional commits; agents do not merge.

## Risks / open questions

- **Stuck false positives on slow pathing:** 5s should dwarf normal waypoint crawl; if live maps prove chatty, bump constant once — do not add hysteresis complexity in v1.
- **Build-distance vs `can_reach_entity`:** empty-tile place has no entity — prototype `build_distance` is the right Factorio knob; document if diagonal tile math needs `+1` slack (prefer exact prototype value first).
- **#248:** live destroy-mid-walk probes may stay flaky until silent-command helpers talk to mod storage — offline + far-`place` remain the hard gates.
- **Queue discipline:** do not let implementors start #198 while #266 still holds `active-plan`.

## Durable why (staged for PM backport)

- **Decision:** Sequence **#266 then #198**. Close #198 remainder in one reviewable mod PR: stuck timeout, dead-character job clear, mine unit verify, **enforce** place reach (not docs-only). Item 4 stays credited to #225.
- **Why:** Hygiene needs mod-version honesty before more live QA; remaining #198 defects stall/corrupt autonomous sessions even with bootstrap fixed. Place without reach contradicts the headless character-actor binding.
- **Consequences:** Mod bump 0.3.20; `last_error` gains `stuck` (+ missing-character on job clear); place gains `out of range`; #248 stays separate for live helper storage.
