# Plan: Mine pile under machine + observe pile stack

**GitHub issue:** [#575](https://github.com/s1rlon/factogent/issues/575)  
**After merge tip at plan write:** `3593c6c` on `main` (mod **0.3.48**).  
**Root cause (binding):** Cloud QA live repro — pile `item-on-ground` inside an `assembling-machine-1` footprint; sync `mine` names the pile, then progressive `update_selected_entity` / `mining_state` also hand-mines the covering machine (loot mixes pile + AM1). Observe lists piles **without** `stack` `{name,count}`, so post-mine inventory looks like “pile held AM1 + packs” (false conservation / duplication story). Same selection family as closed [#470](https://github.com/s1rlon/factogent/issues/470) / [#319](https://github.com/s1rlon/factogent/issues/319) under-drill triage — **not** fixed for assembler/machine footprints. Rotate “double-commit” in the Issue body was **not** live-isolated; do not treat it as this slice.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#575](https://github.com/s1rlon/factogent/issues/575) the sole `active-plan`.** Clear `active-plan` from every other Issue if any remain. Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#575 (this plan)** | Play-blocking: vision gap + mine selection hazard destroys machines mid-run |
| [#470](https://github.com/s1rlon/factogent/issues/470) | Closed `not_planned` (under-drill ore) — **do not reopen**; this slice generalizes cover-reject + pile stack |
| [#319](https://github.com/s1rlon/factogent/issues/319) / [#334](https://github.com/s1rlon/factogent/pull/334) | **Closed** nil-`unit_number` path — leave closed; cover-reject was explicitly OOS there |
| [#577](https://github.com/s1rlon/factogent/issues/577) | Docs/process: milestone-run must run `critic-check` before claiming done — **out of this PR** |

## Goal

Stop agents from **accidentally deconstructing a covering machine** when they `mine` an `item-on-ground` (or resource) whose position sits inside another player-force building’s collision, and stop **false item-conservation math** by exposing pile stack identity on `observe` before any mine. Done means: sync reject with a stable short error when the find target is a pile/resource under a covering building; intentional machine pickup still works via `name=<machine prototype>` / aim that selects the building; `observe` detail rows for item entities carry `stack: {name, count}` (quality optional); skills teach the check; live fixture on seed **284042001** proves both halves. **Agents do not merge.**

## Today on `main` (`3593c6c`)

| Piece | Behavior |
|---|---|
| [`mine.find_mine_target`](../../factorio-api/mod/factogent-api/mine.lua) | Nearest minable / resource within `MINE_RADIUS` — pile wins when nearer than machine center |
| [`mine.start_mining_job`](../../factorio-api/mod/factogent-api/mine.lua) + [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) | `update_selected_entity(pile_pos)` + `mining_state` — Factorio selection often mines the **covering building** as well |
| Sync mine response | Honest about **find** (`name=item-on-ground`), not about per-tick selection |
| [`observe_entity_detail.enrich`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | Orientation / relative `collision_box` / ports — **no** item-entity `stack` |
| `get_entity_inventory` on pile | Sync `no entity` by design (#319) — piles are not machine inventories |
| Skills | Drill-centric “never mine under drill footprint”; **weak** on piles inside assembler / other machine boxes |
| Live repro (root cause) | AM1 @ `(-18.5,-43.5)` + pile packs×3 @ `(-17.7,-43.5)` → mine duration → AM1 gone + inventory gains packs **and** `assembling-machine-1` |

## Contract (binding)

### 1. Observe — pile stack (required)

On **detail** `observe` entity rows where `type` is item-entity / name is `item-on-ground` (engine: `ent.type == "item-entity"`):

| Field | Rule |
|---|---|
| `stack` | `{ name: string, count: number }` from `LuaEntity.stack` when `valid_for_read` |
| `quality` | Optional string on `stack` when Factorio exposes quality and it is cheap — omit rather than invent |

Omit `stack` when unreadable. Do **not** invent contents. Do **not** widen `get_entity_inventory` / `take` to piles (still `mine`).

Optional `world-state` `EntityRef.stack` + parse/tests for the new optional key (same spirit as other optional observe fields).

### 2. Mine — cover reject (required)

After `find_mine_target` returns a target whose type is **`item-entity` or `resource`**, before starting walk/mine:

1. Detect a **covering** player-force building whose **world** collision / bounding box contains the **target position** (prefer engine `bounding_box` / position-at-entity queries — not hand-rolled relative-box math that drifts from Factorio).
2. Covering = placed building-ish entity on force `player`: **not** the mine target, **not** `character`, **not** another `item-entity` / `resource` / `tree` / unminable `corpse`. Belts/chests/assemblers/drills/inserters/poles/pipes that collide at the point count.
3. If covered → sync error, preferred text **`blocked by entity`** (≤120 chars; may append covering `name` if cheap, e.g. `blocked by entity (assembling-machine-1)` — pick one stable form and document it).
4. **Do not** start `mining_state` / pending-mine on that path.
5. **Escape hatch for intentional pickup:** if optional `name` filter selects a **placed building** (find target is that building, not the pile/resource), proceed as today — `pickup-placed-entities` stays valid.
6. Uncovered piles / bare resources / trees: unchanged (#319 identity + #390 duration still apply).

Apply the same guard on the **pending-mine after walk** path (`try_start_pending_mine`) so nest-`move` cannot bypass sync reject.

### 3. Docs / MCP

- `docs/factorio-api.md` + `factorio-mcp/README.md`: observe pile `stack`; mine cover-reject + intentional `name=<building>` pickup.
- Patch-bump `factogent-api` (`0.3.48` → `0.3.49`); follow repo MCP/mod version pin convention (shared constants — do not sprinkle per-test version strings).

## In scope

1. Mod observe enrichment + mine cover-reject + pending-mine path; patch bump.
2. MCP docs/schema notes; `world-state` optional `stack` parse/tests if EntityRef is kept in sync with observe.
3. Offline CI green for string/docs/parser touches.
4. Live / `FACTOGENT_LIVE` (or smoke) on seed **284042001**:
   - Fixture: player-force AM1 (or burner drill) + `item-on-ground` with known stack **inside** the machine collision → `observe` shows `stack`; `mine` at pile (optional `name=item-on-ground`) → **`blocked by entity`**; machine still present; inventory does **not** gain the place-result machine item from that call.
   - Control: uncovered pile → `mine` still collects the stack item.
   - Control: `mine` with `name=<machine>` (or aim that selects the building) still picks up the machine (pickup path).
5. **Player skills** (same feature PR) — see below.
6. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Rewriting relative `collision_box` to world-absolute corners on every observe row (agents already have center + relative box; skills teach the check). Optional overlap flag is **not** required if cover-reject + stack land.
- New pickup / collect MCP verbs.
- Making `take` / `get_entity_inventory` work on piles.
- Inserter **rotate** conservation / “phantom packs” hypothesis from #575 (not live-isolated; tip `rotate_flip.lua` only sets direction). File a separate Issue only if a later live isolation proves rotate double-commit.
- Reopening #470 / #319 identity design.
- [#577](https://github.com/s1rlon/factogent/issues/577) critic-check milestone-run docs.
- Changing `MINE_RADIUS`, tree duration floors, or nil-`unit_number` re-resolve rules except as needed to call the cover helper.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic):

| Skill | Update |
|---|---|
| [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md) | Before `mine` on a ground pile: read pile `stack` from `observe`; compute whether pile `position` falls inside any nearby machine’s absolute collision (center + relative `collision_box` / tile footprint). If yes → **do not** mine the pile; clear differently or intentionally pick up the machine via **`pickup-placed-entities`** (`name=<machine>`). |
| [`skill-library/pickup-placed-entities/SKILL.md`](../../skill-library/pickup-placed-entities/SKILL.md) | Extend “intentional vs accidental” beyond drill: pile **inside assembler / machine** footprint → accidental deconstruct risk; expect sync **`blocked by entity`** after this slice; intentional pickup uses machine `name` / body aim. |
| [`skill-library/setup-mining-drill/SKILL.md`](../../skill-library/setup-mining-drill/SKILL.md) | Keep drill no-cover wording; add one line that **`blocked by entity`** is the sync signal when a pile/resource sits under a covering building (not only drills). |
| Errors tables | Document `blocked by entity` → re-`observe`; do not invent a second pickup tool. |

No new skill ID. No allowlist churn unless README index lines need a one-liner. Do **not** teach goals/strategy or “AM1 was duplicated on the pile” — teach vision + cover check; the duplication claim was **misattribution**.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Add observe `stack` enrichment for item-entities; bump mod patch.
3. Add mine cover-reject helper; wire `mine.run` + `try_start_pending_mine`; stable error string.
4. MCP/docs + optional `world-state` `stack`; offline assertions.
5. Update the three skills above.
6. Live/smoke gate on seed **284042001** (fixture pile-under-AM1 + uncovered control + intentional machine pickup).
7. Open small `fix:` PR referencing #575; different-agent review; consultant merges.

## Done when

- [ ] `observe` on `item-on-ground` includes `stack: {name, count}` matching the live pile (quality optional).
- [ ] `mine` aimed at a pile/resource **inside** a player-force building collision returns sync **`blocked by entity`** (or the chosen stable variant); covering machine remains; no accidental place-result loot from that call.
- [ ] Uncovered pile `mine` still collects the stack item for the duration window (#319 not regressed).
- [ ] Intentional machine pickup via `name=<building>` / building find still works (`pickup-placed-entities`).
- [ ] Pending-mine-after-walk cannot bypass the cover reject.
- [ ] Skills + docs updated; Offline CI green; live/smoke gate recorded; PR ≪ 400 lines net; Issue **#575** sole **`active-plan`**.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Engine selection vs our reject:** Cover check must use Factorio collision/bounding truth; a too-narrow check leaves the footgun, a too-wide check blocks legitimate adjacent piles next to (not inside) machines — prefer “point-in-covering-bbox” over “any building within N tiles.”
- **Error string churn:** Prefer one fixed prefix `blocked by entity` so skills/errors tables stay stable even if a parenthetical name is appended.
- **Issue Status `Todo`:** Planner labeled `#575` **`active-plan`**. Cloud often lacks Projects Status write — **PM/consultant** set Project Status to `Todo` if UI still shows Backlog.
- **Misattribution close-out:** After the feature ships, PM comment on #575 that “AM1 + packs on the pile” was post-mine loot mix + missing observe stack — not a proven rotate duplicator — then close #575 with the feature PR.

## Durable why (staged for PM backport)

See [`docs/staging-mine-pile-under-machine.md`](../staging-mine-pile-under-machine.md).
