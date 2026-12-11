# Plan: Place vacuum item-on-ground into inventory

**GitHub issue:** [#598](https://github.com/s1rlon/factogent/issues/598)  
**After merge tip at plan author:** `2c4438e` on `main` (mod **0.3.51** / MCP **0.3.50**; FAC-321 skills #597 + FoW explore #600).  
**Root cause (binding):** coordinator store `internal/place-on-ground-ore.md` (FAC-322) — live Factorio **2.1.25**, seed **284042001**.  
**Related:** [#582](https://github.com/s1rlon/factogent/issues/582) / PR [#587](https://github.com/s1rlon/factogent/pull/587) `pickup_items` (F-like; does **not** replace place vacuum); [#575](https://github.com/s1rlon/factogent/issues/575) / PR [#586](https://github.com/s1rlon/factogent/pull/586) cover-reject; FAC-321 / PR [#597](https://github.com/s1rlon/factogent/pull/597) vacuum skill claim deferred pending this slice; [#472](https://github.com/s1rlon/factogent/issues/472) product rename `can_place` → `place_preview`.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#598](https://github.com/s1rlon/factogent/issues/598) the sole `active-plan`.** Clear `active-plan` from [#575](https://github.com/s1rlon/factogent/issues/575) (feature PR [#586](https://github.com/s1rlon/factogent/pull/586) already merged — board hygiene for PM). Set Issue Status **`Todo`**. Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#598 (this plan)** | Vanilla place-on-pile vacuum into character main |
| [#582](https://github.com/s1rlon/factogent/issues/582) | **Shipped** `pickup_items` — reuse collect spirit; do **not** re-litigate F-radius |
| [#575](https://github.com/s1rlon/factogent/issues/575) | **Shipped** cover-reject — unchanged; vacuum reduces under-footprint leftovers after place |
| QA furnace-at-drill-drop `cannot place` | **Misattribution** in root cause — drill footprint overlap, **not** this slice |

## Goal

On successful MCP/mod **`place`**, collect every loose **`item-entity` / item-on-ground** whose position falls inside the new building’s collision into the orphan character **main** inventory — vanilla hand-place vacuum spirit — instead of leaving piles under the footprint (then `#575` `blocked by entity` / forced `pickup_items`). Done means: clear-pad + pile → `place` ok, inventory gains the pile stacks, pile gone (or inventory-full remainder left on ground — never free-delete); `place_preview` stays a placeability dry-run (green over piles remains correct); docs/skills reclaim the vacuum claim without resurrecting product name `can_place`. **Agents do not merge.**

## Today on `main` (`2c4438e`)

| Piece | Behavior |
|---|---|
| [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) | `can_place_entity` `manual` → spend item → `create_entity` — **no** pile collect |
| [`place_preview.lua`](../../factorio-api/mod/factogent-api/place_preview.lua) | Same `manual` gate; piles non-blocking → `placeable: true` (correct) |
| [`pickup_items.lua`](../../factorio-api/mod/factogent-api/pickup_items.lua) | Character-centered F collect; stack insert + destroy / leave remainder |
| Live FAC-322 | Clear pad + iron-ore pile → place furnace **ok**, iron in main **0**, pile still under furnace |
| Skills / docs (#597) | Explicitly teach “place does **not** vacuum — use `pickup_items`” |
| Product preview name | **`place_preview`** (#472); retired product name **`can_place`** (hard rename, no alias) |

## Contract (binding)

### 1. Vacuum on successful `place` (required)

After `create_entity` succeeds (entity valid):

1. Find **`type == "item-entity"`** piles whose **positions** fall inside the new entity’s **engine collision** (prefer `find_entities_filtered` with `area = entity.bounding_box` and/or position-in-cover queries — same spirit as #575 engine truth; **not** hand-rolled relative-box math that drifts).
2. For each pile: insert `LuaEntity.stack` into character **main** (reuse / extract the `pickup_items` collect helper — do **not** fork divergent remainder rules).
3. Inventory-full → insert what fits; leave uninserted count on the pile (or a new pile at that position) — **never** free-delete.
4. Vacuum **only** on the successful place path. Failed `cannot place` / `missing items` / `out of range` / rollback paths must **not** collect piles.
5. Do **not** change `can_place_entity` / treat piles as blockers. Preview green over piles stays correct.

Optional success payload field `vacuumed[{name,count}]` (aggregated like `pickup_items.picked`): **nice-to-have** if cheap; else rely on capped `inventory` + post-`observe`. Prefer keep place response stable unless the field is one small additive.

### 2. `place_preview` honesty (required — no behavior change)

- Preview remains **placeability-only** (charted-only + `manual`). Do **not** invent vacuum simulation / inventory deltas on preview.
- Docs/skills may say: piles are usually non-blockers for preview/`place`; **vacuum happens on `place` success**, not on preview.

### 3. Docs consistency: `can_place` → `place_preview` (required)

When touching place/preview docs in this slice:

| Surface | Rule |
|---|---|
| Product MCP/mod name | Always **`place_preview`** |
| Retired name | Mention **`can_place` only as migration** (“retired product name / hard rename #472”) — no alias, no new call sites |
| Engine API | `surface.can_place_entity` (Factorio) is fine in prose — do not confuse with the retired MCP tool |
| Vacuum vs green | Keep separate sentences: green = placeable; vacuum = write-side `place` only |

Sweep the files this PR edits (`docs/factorio-api.md`, `factorio-mcp/README.md`, touched skills) so no stale product-name `can_place` call site reappears. Do **not** rewrite historical `docs/plans/369-*.md` / old staging for this Issue.

### 4. Wiring / versions

- Prefer a shared Lua helper (e.g. extract from `pickup_items` into a tiny `ground_items.lua` / local shared function) used by both `pickup_items` and `place` — remainder + destroy rules stay one SoT.
- Patch-bump `factogent-api` + `factorio-mcp` from **tip at implement time** (expect `0.3.51` / `0.3.50` → next patch; follow shared pin convention — no per-test version sprinkles).
- Docs: flip “place does not vacuum” in [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) + MCP tool/server copy as needed.

## In scope

1. Mod `place` vacuum after successful create + shared collect helper with `pickup_items`; patch bumps.
2. Docs/README/`can_place`→`place_preview` consistency on touched surfaces; offline guards for vacuum prose / Lua contract (place calls collect; preview does not invent vacuum).
3. Live / `FACTOGENT_LIVE` (seed **284042001**):
   - Clear pad + iron-ore (or plate) pile at place center → `place` furnace (or similar) **ok**; character main gains pile stacks; pile gone when inventory had room.
   - Control: place on clear pad without pile — unchanged.
   - Inventory-full partial: leave remainder on ground (if fixture cheap).
   - Control: furnace aimed at **burner-drill `drop_position` with drill still present** still `cannot place` (footprint overlap — not vacuum’s job).
4. **Player skills** — re-add vacuum claim in the **same** implement PR (below).
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Treating piles as hard place blockers / changing `place_preview` placeability.
- Teaching “furnace center = drill `drop_position`” when footprints overlap (coords/clearance — separate).
- Expanding `pickup_items` radius or replacing F-pickup with place vacuum (both remain).
- Auto walk-over pickup; `LuaPlayer.build_from_cursor` (orphan has no player).
- Fast-replace / ghost revive vacuum variants.
- Closing / retargeting unrelated Issues beyond `active-plan` hygiene notes for PM.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). **Re-add the place-on-pile vacuum claim** that #597 correctly dropped pending FAC-322. No new skill ID.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Flip “place does not vacuum” → successful **`place`** vacuums piles inside the new footprint into **main** (inventory-full leaves remainder). Keep `pickup_items` for intentional F-collect and leftovers / piles outside the stamp. Preview green over piles remains placeability-only. |
| [`ghost-placement`](../../skill-library/ghost-placement/SKILL.md) | Same flip for the bare-`create_entity` / no-vacuum line; product placeability SoT stays **`place_preview`** (not retired `can_place`). |
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) / burner plate skills | One-liner only if they imply place-over-drop always needs pre-`pickup_items` for the **covered** pad — after vacuum, placing a cover **on** the drop pile may collect it; still use `pickup_items` for piles you are **not** covering with this place, and for cover-reject under existing machines. |

Update `skill-library/README.md` one-liners only if wording requires it. No allowlist churn.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Extract/share pile collect helper with `pickup_items`; call it from `place` after successful `create_entity` using the new entity’s collision area.
3. Patch-bump mod + MCP; flip docs/README “no vacuum” prose; keep `can_place`→`place_preview` naming consistent on touched pages.
4. Offline CI: Lua/docs guards (place vacuum path present; preview remains dry-run; no product-name `can_place` regression in touched files).
5. Re-add vacuum claims in the skills listed above.
6. Live/smoke on seed **284042001** (place-over-pile vacuum + drill-overlap control).
7. Open small `fix:` PR referencing #598; different-agent review; consultant merges.

## Done when

- [ ] Successful `place` over loose `item-on-ground` inside the new collision → stacks in character **main**; pile gone when inventory had room.
- [ ] Inventory-full leaves remainder; never free-delete; failed place paths do not vacuum.
- [ ] `place_preview` behavior unchanged (green over piles still placeability-only).
- [ ] Touched docs use product name **`place_preview`**; retired `can_place` only as migration; vacuum vs green not conflated.
- [ ] Skills reclaim place-on-pile vacuum; `pickup_items` still taught for F-collect / leftovers / under existing cover.
- [ ] Offline CI green; live/smoke recorded; PR ≪ 400 lines net; Issue **#598** sole **`active-plan`**.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Footprint query:** Prefer engine `bounding_box` / area filter after create so multi-tile / rotated entities match collision truth; too-narrow → leftover under pad; too-wide → vacuum piles beside (not under) the building — prefer “inside collision” over “any pile near center.”
- **Order vs `create_entity`:** Binding is after successful create using the live entity box. Collecting *before* create with a predicted box is acceptable only if live proves equivalent and remainder rules stay identical — default after-create.
- **Shared helper vs copy:** Prefer extract shared collect; if extract churns `pickup_items` tests too much, a tiny duplicated insert/destroy block is OK once with identical remainder rules — auditor may insist on one SoT.
- **Issue Status / board:** Cloud often lacks Projects Status write — **PM/consultant** set Status `Todo`, clear stale `active-plan` from #575, close shipped #575/#582 when ready.
- **QA drill-drop myth:** Do not “fix” furnace-at-drop-with-drill in this PR beyond documenting it remains `cannot place` for footprint reasons.

## Durable why (staged for PM backport)

See [`docs/staging-place-vacuum-ground-piles.md`](../staging-place-vacuum-ground-piles.md).
