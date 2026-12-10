# Staging: tighten move goal accept (water / short / occupied)

**Source:** Issues [#387](https://github.com/s1rlon/factogent/issues/387) + [#389](https://github.com/s1rlon/factogent/issues/389); QA confirm `internal/qa-repro-390-387-389.md` (Cloud, seed 284042001); plan [`docs/plans/387-move-goal-validation-polish.md`](plans/387-move-goal-validation-polish.md). Prior decision: [`docs/staging-move-destination-validation.md`](staging-move-destination-validation.md) (#321).

**Target ai-memory page (when local/PM can reach memory):** `decisions/move-goal-validation-polish.md` (create; cross-link #321 page).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Move sync accept is exact-goal standable; already-there is arrived

**Decision:** `move.validate_goal` must **not** treat “standable footprint somewhere within path arrival radius (1.5)” as proof the requested `(x,y)` is an acceptable destination. Sync accept uses a **tighter** standable probe (`VALIDATE_STAND_RADIUS` ≈ 0.5) plus an **exact-tile** `tile_blocks_player` gate so water/cliff goals that `place` rejects also fail `move` with sync `invalid destination`. Path `request_path` **keeps** arrival `radius=1.5`. Goals already within `ALREADY_THERE_RADIUS` (≈ 1.0) return sync `status=arrived` without starting a walk. Occupied footprints that only passed via the loose 1.5 probe fail sync the same `invalid destination` path. Async `unreachable` / `stuck` remain only after a goal passes the tightened check.

**Why:** Matching validate radius to path arrival made shore water and machine tiles look valid, then wasted walks or surfaced async `unreachable`; sub-tile goals returned `moving` with zero motion. Callers need sync honesty aligned with `place` / compose loops.

**Consequences:** One feature PR closes #387 and #389; nested `mine.move` shares the helper; docs list `arrived`; no auto-snap-to-land; no new per-tile error taxonomy in this slice.
