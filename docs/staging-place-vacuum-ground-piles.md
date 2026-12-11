# Staging: place vacuum item-on-ground into inventory

**Source:** Issue [#598](https://github.com/s1rlon/factogent/issues/598); FAC-322 live root cause (coordinator store `internal/place-on-ground-ore.md`); plan [`docs/plans/598-place-vacuum-ground-piles.md`](plans/598-place-vacuum-ground-piles.md). Related: [#582](https://github.com/s1rlon/factogent/issues/582) `pickup_items`; [#575](https://github.com/s1rlon/factogent/issues/575) cover-reject; FAC-321 / [#597](https://github.com/s1rlon/factogent/pull/597) deferred vacuum skill claim; [#472](https://github.com/s1rlon/factogent/issues/472) `can_place` → `place_preview`.

**Target ai-memory page (when local/PM can reach memory):** `decisions/place-vacuum-ground-piles.md` (create). Cross-link `decisions/ground-item-pickup.md` (F-pickup remains; place vacuum is a separate write-side parity path).

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Place vacuums footprint piles into character main

**Decision:** On successful MCP/mod **`place`** (`create_entity` after `can_place_entity` with `build_check_type.manual`), collect every **`item-entity` / item-on-ground** whose position falls inside the new entity’s **engine collision** into the orphan character **main** inventory — vanilla hand-place vacuum spirit. Inventory-full leaves remainder on the ground; never free-delete. Do **not** treat piles as place blockers. **`place_preview`** stays placeability-only (product name from retired `can_place` — #472); vacuum is write-side only. Reuse the same stack-insert / remainder rules as **`pickup_items`** (#582). Skills may reclaim the place-on-pile vacuum claim after this ships; F-pickup remains for intentional collect and leftovers.

**Why:** Live tip (Factorio 2.1.25) shows piles are non-blocking for `manual` placeability, but bare `create_entity` leaves them under the building. Agents then hit #575 `blocked by entity` on `mine` and must dance `move` + `pickup_items` for piles they just stamped over. Vanilla players get inventory vacuum (or displacement) when building over items. The orphan character cannot use `LuaPlayer.build_from_cursor`, so the mod must implement vacuum on the place path. QA “furnace at drill drop cannot place” was misattributed to ore piles — that case is drill footprint overlap, not a false pile block.

**Consequences:** `place` gains a post-create vacuum step; `place_preview` docs must keep green ≠ vacuum. Skills (#597 softened lines) flip back to teach vacuum on place success while still composing `pickup_items` for uncovered / leftover piles. Docs that touch place/preview keep product name **`place_preview`** and mention **`can_place` only as the retired MCP name**. Fast-replace / walk-over auto-pickup stay out of scope.
