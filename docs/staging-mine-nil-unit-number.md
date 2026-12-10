# Staging: mine tick identity for nil `unit_number`

**Source:** Consultant / coordinator 2026-12-10; code verify (mine already selects item-on-ground / trees / resources); Issue [#319](https://github.com/s1rlon/factogent/issues/319); plan [`docs/plans/319-mine-nil-unit-number.md`](plans/319-mine-nil-unit-number.md). Related: [#320](https://github.com/s1rlon/factogent/issues/320) mine half; [#254](https://github.com/s1rlon/factogent/issues/254) ground-pickup half; [#283](https://github.com/s1rlon/factogent/pull/283) / [#198](https://github.com/s1rlon/factogent/issues/198) tick verify.

**Target ai-memory page (when local/PM can reach memory):** `decisions/mine-nil-unit-number.md` (create).

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Mine re-resolves nil-`unit_number` targets by name+position

**Decision:** Factorio MCP/mod `mine` must keep driving progressive `mining_state` for mineable entities that expose **`unit_number == nil`** (resources, trees, item-on-ground on Factorio 2.1.25). Per-tick `find_job_target` prefers `unit_number` when present; otherwise falls back to **job name + small area around last known position**. Ground piles and tree wood are collected with the **existing `mine` command** — do not add a separate pickup/collect MCP verb.

**Why:** `#283` / `#198` tick verification correctly refuses blind position mining for stale coords, but early-returning on nil `unit_number` cancels every honest hand-mine ~1 tick after sync `ok`+`mining` (`last_error=no resource`). Selection already finds piles/trees/resources; the gap is identity, not a missing tool. A new pickup verb would duplicate Factorio mining and fragment the player skill surface.

**Consequences:** #319 is the sole `active-plan` delivery for this fix; #320’s mine half is the same bug; #254’s ground-pickup half is superseded (rotate remains). Skills teach no-cover = adjacent ore or `mine` at `drop_position`, never under the drill; `take` stays machine-inventory-only.
