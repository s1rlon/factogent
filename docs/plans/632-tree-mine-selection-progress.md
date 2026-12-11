# Plan: Tree mine must select the intended entity (zero-progress fix)

**GitHub issue:** [#632](https://github.com/s1rlon/factogent/issues/632)  
**After merge tip at plan write:** `5949712` on `main` (mod **0.3.59** / MCP **0.3.57**; water `find_nearest` [#646](https://github.com/s1rlon/factogent/pull/646) @ `c35deca`; belt-skill docs [#647](https://github.com/s1rlon/factogent/pull/647) @ `5949712`).  
**QA evidence:** #632 body (seed **284042001**, Factorio **2.1.25**, orphan unit 9) — `mine` on `dry-hairy-tree` accepted in range; job ran 10–30s; `health_ratio` stayed 1; wood unchanged; coal OK.  
**Live verify (this plan):** Cloud in-VM tip repro — **code bug confirmed** (not skill-only). Dense forest + `update_selected_entity(target.position)` selects a **neighbor** tree; progressive `mining_state` then deals **zero** damage to the named target for the full duration gate. Assigning `character.selected = target` fells the same tree in ~1s.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / wave recommendation

**Make [#632](https://github.com/s1rlon/factogent/issues/632) the sole `active-plan`.** Board had **no** open `active-plan` at plan time (post-#570 water). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#632 (this plan)** | Play-blocking tree chop zero-progress — **sole pin** |
| [#556](https://github.com/s1rlon/factogent/issues/556) | Nested `mine.move` out-of-range silent no-op — **same wave, different surface**; leave **unpinned** (no plan on `main` yet). When planned, label **`parallel`** or retarget after #632 — **do not** fold into this PR |
| [#390](https://github.com/s1rlon/factogent/issues/390) / [#474](https://github.com/s1rlon/factogent/issues/474) | Tree **duration** / quiet deplete — **shipped**; do not reopen |

## Goal

Hand-`mine` on a living tree that `can_reach_entity` accepts must actually **fell that tree** (wood into character main; living prototype gone or stump) within the duration gate — including dense forests and edge-of-reach stands. Docs/skills must stop teaching tree reach as **`reach_distance` ≈10**. **Agents do not merge.**

## Why (root cause — verified)

Today on tip `5949712`:

| Piece | Behavior |
|---|---|
| [`mine.start_mining_job`](../../factorio-api/mod/factogent-api/mine.lua) / [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) | `character.update_selected_entity(target.position)` then `mining_state = { mining=true, position }` |
| Engine selection | In crowded tree stands, **position pick selects a neighbor** (`tree-04` / `tree-05`) even when `find_mine_target` / job identity named `dry-hairy-tree` |
| Progressive mine | Engine mines **`character.selected`**. Wrong selection → **`character_mining_progress` stays 0**, target `health`/`health_ratio` unchanged, wood flat; job timer still runs to `end_tick` then quiet-stops |
| Fix probe (live) | Same stand + tree: `character.selected = target` then `mining_state` → fell in ~1s, wood up |
| Reach (secondary) | Vanilla **trees/rocks/ore** use **`resource_reach_distance` ≈2.7** (to collision box). QA `out of range` at ~4.0 center on a 2×2 hairy tree is **WAI**. Skills/docs that say tree mine reach ≈10 (`reach_distance`) are **wrong** and cause agents to stand too far before the selection bug even matters |

```
find dry-hairy → can_reach true @ ~2.5–2.7 center
update_selected_entity(center) → selects neighbor tree-NN
mining_state runs / clears → dry-hairy untouched → wood unchanged
```

**Not:** #390/#474 duration/stump thrash (already shipped). **Not:** “health_ratio stuck” alone — when mining works, HP often stays 1 until the fell; teach inventory / entity presence, not HP polling. **Not:** #556 nested-move shim.

## Contract (binding)

### Primary — select the job target entity

1. When starting and each tick while a mine job runs, set selection from the **resolved `LuaEntity`**, not only a bare map position.
2. Prefer **`character.selected = target`** (entity reference) after `find_mine_target` / `find_job_target`. Keep `mining_state.position` aligned with that entity’s position.
3. If `selected` write is unavailable/fails live, fall back must still guarantee the intended entity is what the engine mines (auditor may accept a proven alternative — e.g. re-aim that cannot pick a different name when `job.name` is set).
4. Keep #77 progressive time-gated mine — **no** one-shot `mine_entity` deplete-as-done as primary UX; **no** amount loot knob.
5. Preserve #319 nil-`unit_number` re-resolve, #474 quiet deplete, #575 cover-reject, tree duration floor.

### Secondary — reach docs/skills (same PR)

1. Correct player how-skill SoT [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md): **trees / rocks** use **`resource_reach_distance` ≈2.7** (collision-box distance), same family as ore — **not** `reach_distance` 10.
2. Update [`skill-library/chop-tree/SKILL.md`](../../skill-library/chop-tree/SKILL.md): walk to **≈2.7 resource reach** (beside the trunk), not ≈10; keep few-second fell + inventory verify; note dense stands are OK after the selection fix.
3. Align one-liners in `docs/factorio-api.md`, `factorio-mcp/mcp_constants.py` / README mine reach blurb, and any qa/player tips that repeat the ≈10 tree claim.
4. Buildings / insert-take / rotate remain **`reach_distance` 10**.

## In scope

1. **Mod:** selection fix in `mine.start_mining_job` + tick mine drive; patch bump `factogent-api`.
2. **MCP:** version pin bump if required by repo convention; offline string/guards for `character.selected` (or chosen API) in mine/tick Lua.
3. **Docs + skills** as above (reach correction + brief “engine mines selected entity” note).
4. **Tests:** Offline CI green. Live / `FACTOGENT_LIVE` on seed **284042001**:
   - Dense `dry-hairy-tree` (neighbor trees within ~2 tiles) from a reachable stand → wood gain + living target gone within default gate.
   - Control: bare `tree-NN` / coal resource still mine.
   - Optional: assert post-start `selected` name matches mine target when `name=` was passed.
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Nested `mine.move` silent no-op (**#556**) — separate plan/PR.
- Making stump corpses minable; changing default duration / tree floor (#390/#474).
- New chop MCP verb; teleport-for-reach; one-shot deplete-as-done UX.
- Broad observe/`health_ratio` redesign (do not teach HP as mine progress SoT).

## Player skills

| Path | Change |
|---|---|
| [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md) | Tree/rock mine reach → **resource_reach ≈2.7**; buildings stay 10 |
| [`skill-library/chop-tree/SKILL.md`](../../skill-library/chop-tree/SKILL.md) | Move-within ≈2.7 (not ≈10); success = wood delta / living name gone; dense forest OK after fix |
| Allowlist / README | No new skill IDs — edit existing how-only skills in the **same** implement PR |

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Change mine start + tick drive to assign **`character.selected = target`** (or auditor-approved equivalent); keep position in `mining_state`; bump mod patch.
3. Correct reach docs/skills/MCP blurbs (trees → resource reach).
4. Offline CI green; live dense `dry-hairy-tree` gate on seed **284042001**.
5. Open small `fix:` PR referencing #632; different-agent review; consultant merges.

## Done when

- [ ] Dense reachable `dry-hairy-tree` (neighbors present): `mine` with prototype `name` → sync `ok`+`mining`, **wood increases**, living target gone (stump OK) inside the duration gate.
- [ ] Edge-of-reach stands that pass `can_reach_entity` no longer spin the full gate at `health_ratio=1` / zero wood because a neighbor was selected.
- [ ] Isolated tree + coal resource mine not regressed; #474 quiet deplete / #319 identity / #575 cover-reject preserved.
- [ ] Skills/docs no longer claim tree mine reach ≈10; chop-tree teaches ≈2.7 resource reach.
- [ ] Offline CI green; live gate recorded; PR reviewably small; Issue **#632** sole **`active-plan`**.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **`selected` write on orphan:** live probe on tip succeeded; if a Factorio build rejects the write, implementor must document and use the fallback that still pins the entity.
- **health_ratio:** do not treat “stays 1” as the Done-when signal — use wood + living entity presence (`character_mining_progress` is the engine progress knob when needed).
- **#556:** still P1 shim hygiene — plan separately; do not steal this pin without PM retarget.

## Durable why (staged for PM backport)

See [`docs/staging-tree-mine-selection.md`](../staging-tree-mine-selection.md).
