# Plan: Skip `resource` in place cannot-place occupied reasons

**GitHub issue:** [#655](https://github.com/s1rlon/factogent/issues/655)  
**After merge tip at plan author:** `17b7a48` on `main` (mod **0.3.60** / MCP **0.3.58**; tree mine pin [#654](https://github.com/s1rlon/factogent/pull/654) for [#632](https://github.com/s1rlon/factogent/issues/632)).  
**Related:** [#506](https://github.com/s1rlon/factogent/issues/506) / [#623](https://github.com/s1rlon/factogent/pull/623) cannot-place classifier; [#598](https://github.com/s1rlon/factogent/issues/598) place vacuum (`item-entity` piles — already skipped); store note `internal/place-on-ground-ore.md` (resource alone does not block furnace place).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#655](https://github.com/s1rlon/factogent/issues/655) the sole `active-plan`.** Cleared leftover pin from [#632](https://github.com/s1rlon/factogent/issues/632) (feature on `main` via [#654](https://github.com/s1rlon/factogent/pull/654) — PM close when ready). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#655 (this plan)** | Mislabel `occupied by *-ore` on resource tiles — **sole pin** |
| [#632](https://github.com/s1rlon/factogent/issues/632) | **Shipped** tree selection pin — board hygiene only |
| [#506](https://github.com/s1rlon/factogent/issues/506) | **Shipped** classifier — do **not** reopen; this is a skip-list fix |

## Goal

When MCP/mod **`place`** / charted **`place_preview`** classify an engine reject, **`type=resource`** entities (e.g. `iron-ore`, `copper-ore`, `coal`, `stone`, `crude-oil`) must **not** produce **`cannot place: occupied by <resource>`**. Vanilla buildings may sit on ore; resource collision layers do not share furnace/drill/building layers, so ore is a non-blocker for occupied classification (same spirit as `#506` skips for `item-entity` / ghosts / corpses). Done means: failures on ore pads report the **real** class (character / real occupied / terrain / bare fallback); clear pads **on ore** still place successfully; docs + skills stop teaching agents to clear ore for a false occupied reason. **Agents do not merge.**

## Today on `main` (`17b7a48`)

| Piece | Behavior |
|---|---|
| [`place_cannot_place.lua`](../../factorio-api/mod/factogent-api/place_cannot_place.lua) `OCCUPIED_SKIP_TYPES` | Skips `character`, `item-entity`, `entity-ghost`, `tile-ghost`, `corpse` — **not** `resource` |
| Occupied pass | `find_entities_filtered{area}` → nearest non-skip entity → `occupied by <name>` |
| Engine placeability | `can_place_entity` `manual` **allows** furnaces/drills/etc. on resource tiles (live #598 / store note) |
| Mislabel | Engine rejects for another reason while ore overlaps the predicted footprint → nearest resource wins → **`occupied by iron-ore`** (etc.), hiding character / drill / terrain / bare fallback |
| Live #598 drill-drop control | Asserts only substring `occupied by` — can pass even when the name is wrong (`*-ore` instead of `burner-mining-drill`) |
| Docs / skills | `docs/factorio-api.md` occupied skips omit `resource`; `coordinates-and-terrain` / `ghost-placement` treat `occupied by <name>` as living tree/rock/machine — do not call out “ore is not occupied” |

## Contract (binding)

1. **Skip list:** add **`resource = true`** to `OCCUPIED_SKIP_TYPES` in [`place_cannot_place.lua`](../../factorio-api/mod/factogent-api/place_cannot_place.lua) (or equivalent single source used by `reason` / `place_error`). No other classifier priority changes.
2. **Do not** change `can_place_entity` check type, spend-item / vacuum (#598), or charted preview fog (#468).
3. **Docs:** occupied exclusions in [`docs/factorio-api.md`](../factorio-api.md) + MCP tool prose / README must list **resource / ore patches** alongside item-on-ground / ghosts / corpses.
4. **Versions:** patch-bump `factogent-api` **0.3.60 → 0.3.61** and MCP `SERVER_INFO` **0.3.58 → 0.3.59** (or tip-at-implement +1); follow shared pin convention.
5. **Offline CI:** extend `test_place_cannot_place_reasons_contract` (or sibling) to assert `resource = true` (or `["resource"]`) in the skip table / helper text.
6. **Live / `FACTOGENT_LIVE`** (seed **284042001** preferred):
   - **Control:** character off-pad, clear of machines/trees — `place` stone-furnace (or burner drill) **on a real resource tile** → **ok** (engine already allows; proves we did not invent a resource block).
   - **Mislabel gate:** character **on** furnace footprint that overlaps resource → **`cannot place: character on footprint`** (not `occupied by *-ore`); matching charted `place_preview` `reason` when present.
   - **Real occupied on ore:** drill present + furnace aimed at live `drop_position` (often ore underfoot) → **`occupied by burner-mining-drill`** (or the drill’s prototype name) — **not** `occupied by <ore>`. Tighten the existing #598 control assert if it only checks the substring today.
7. **Size:** one `fix:` PR ≪ 250 lines net after SIGNOFF. This plan PR is docs-only.

## In scope

1. `OCCUPIED_SKIP_TYPES` + docs/README/MCP one-liners + patch bumps.
2. Offline CI skip-list guard; live place-on-ore + character-on-ore-pad + drill-overlap-name asserts.
3. **Player skills** — same implement PR (below).

## Out of scope

- Teaching agents to mine ore patches to “clear” occupied (anti-goal).
- Changing vacuum / pile behavior (#598) or mine-under-cover (#575).
- Fluid-mix / offshore taxonomy beyond bare `cannot place`.
- Closing #632 / Projects Status writes the planner cannot perform — note only.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Errors: `occupied by <name>` is **not** for ground ore / `type=resource` — ore under a pad is normal; do not mine the patch to clear a place fail. Keep real blockers (tree/rock/machine/…). Optional one-liner under clearance that buildings may sit on resource tiles. |
| [`ghost-placement`](../../skill-library/ghost-placement/SKILL.md) | Same occupied exclusion note (resource with ghosts/stumps/piles). |
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) | One-liner if errors mention occupied: drill/furnace place on the patch is expected; false `occupied by *-ore` is a tool bug (this Issue), not “clear the ore first.” |

No allowlist churn. Update `skill-library/README.md` only if a one-liner requires it.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Add `resource` to `OCCUPIED_SKIP_TYPES`; patch-bump mod + MCP; docs/README/tool copy.
3. Offline CI assert; live gates above (tighten drill-overlap name).
4. Update skills listed above.
5. Open small `fix:` PR referencing #655; different-agent review; consultant merges.

## Done when

- [ ] `resource` in occupied skip list; Offline CI asserts it.
- [ ] Live: place on clear ore pad succeeds; character-on-ore-pad → `character on footprint` (not `occupied by *-ore`); drill-overlap on ore → `occupied by <drill>` not ore.
- [ ] Docs + skills teach ore ≠ occupied; unclassified / missing items / out of range unchanged.
- [ ] Issue **#655** sole **`active-plan`**; auditor **`SIGNOFF`** consumed before coding; PR ≪ 250 lines net.

## Risks / open questions

- **Crude-oil / fluid resources:** still `type=resource` — skip them too (same type). Do **not** invent oil-specific occupied strings.
- **Rocks** are usually `simple-entity` / `tree`-adjacent blockers — they must **keep** counting as occupied (do not broaden skip beyond `resource`).
- If live map has no ore near the chosen coords, use seed-stable find / RCON locate a resource tile — map-tolerant, do not invent a hard-coded ore coord without a fallback.
