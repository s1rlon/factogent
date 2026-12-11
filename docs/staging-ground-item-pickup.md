# Staging: MCP F-like ground item pickup

**Source:** Issue [#582](https://github.com/s1rlon/factogent/issues/582); consultant product ask; Cloud scoping `internal/ground-item-pickup.md`; plan [`docs/plans/582-ground-item-pickup.md`](plans/582-ground-item-pickup.md). Related: [#575](https://github.com/s1rlon/factogent/issues/575) cover-reject (separate tool; OOS new pickup verb). Historical superseded for loose items: [#319](https://github.com/s1rlon/factogent/issues/319) / [#334](https://github.com/s1rlon/factogent/pull/334) “piles via mine / no separate pickup”; [#254](https://github.com/s1rlon/factogent/issues/254) ground-pickup half.

**Target ai-memory page (when local/PM can reach memory):** `decisions/ground-item-pickup.md` (create). Also patch `decisions/mine-nil-unit-number.md` / any “no new pickup verb” page to note **supersession for loose ground items** (building pickup via `mine` remains).

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Dedicated F-like `pickup_items` for ground piles

**Decision:** Add a separate MCP/mod tool **`pickup_items`** that collects **`item-entity` / item-on-ground** piles in a **character-centered** radius equal to vanilla **`item_pickup_distance`** (default **1** tile). Sync insert into character main; no progressive `mining_state`; no aim coords. Buildings, resources, and trees stay on **`mine`**. Prefer this tool for all loose piles; after #575 cover-reject, piles under machine footprints that return `blocked by entity` on `mine` are cleared by walking into range and calling `pickup_items`. Do not fold into the #575 feature PR.

**Why:** Tip `mine` is one progressive job on the nearest minable within aim radius — the same path that hand-mines buildings and that #575 must cover-reject when a pile sits under a footprint. Teaching agents to clear drill drops and spills via `mine` forces aim math, duration polling, and selection hazards. Vanilla F is a different knob (`item_pickup_distance` 1, not `reach_distance` 10). A dedicated sync area collect matches player muscle memory, enables safe under-footprint pile clear without touching cover-reject, and lets skills stop saying “no separate pickup” for ground items while keeping building deconstruct on `mine`.

**Consequences:** #319/#254 “no new pickup verb” is superseded **for loose items only**. Offline CI flips those guards. Skills (`coordinates-and-terrain`, `pickup-placed-entities`, `setup-mining-drill`, burner plate skills) teach piles → `pickup_items`. Radius must not grow past vanilla without a new Issue. Auto walk-over pickup and pile `take` stay out of scope.
