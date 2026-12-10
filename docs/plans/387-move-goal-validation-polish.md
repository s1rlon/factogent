# Plan: Tighten `move` goal accept (water / short / occupied)

**GitHub issue:** [#387](https://github.com/s1rlon/factogent/issues/387) (primary)  
**Same-slice sibling (closes with this PR):** [#389](https://github.com/s1rlon/factogent/issues/389)  
**After merge tip at plan write:** `410e79a` on `main` (`fix: tree-safe mine default duration` [#390](https://github.com/s1rlon/factogent/issues/390) / [#395](https://github.com/s1rlon/factogent/pull/395)). Prior sync reject: [#321](https://github.com/s1rlon/factogent/issues/321) shipped `move.validate_goal` — **this** slice hardens that helper, not a second pathfinder.  
**QA reproduce:** Cloud in-VM Factorio 2.1.25, seed **284042001**, MCP **0.3.22** / mod **0.3.26** — water goals `(-27|-28|-29,-46)` → `move` `status=moving` while `place` → `cannot place`; sub-1-tile goals → `moving` + **0** net movement; furnace footprint goal → sync `moving` then async `last_error=unreachable`. See store `internal/qa-repro-390-387-389.md`.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| **#387 (this plan)** | **Sole `active-plan`.** Shared `move.validate_goal` / `move.run` polish. Hold implement until SIGNOFF. |
| [#389](https://github.com/s1rlon/factogent/issues/389) | **In this same feature PR** (short/already-there + sync-vs-async occupied). Not a second plan / not a second `active-plan`. Cross-link + close with #387. |
| [#390](https://github.com/s1rlon/factogent/issues/390) | **Shipped** via [#395](https://github.com/s1rlon/factogent/pull/395) — clear leftover `active-plan` if any; do **not** fold mine work here. |
| [#358](https://github.com/s1rlon/factogent/issues/358) | **Shipped** `inspect_terrain` — agents can see water; this slice still must make `move` refuse water goals that `place` rejects. |

## Goal

Make `move` **honest on sync accept**: water / non-standable exact goals that only have land within the loose path-arrival radius fail sync with `invalid destination` (aligned with `place` / player intent); goals the character is already close enough to return a distinct sync **`arrived`** (no fake `moving` / no poll); goals that only “pass” because a standable offset exists within the loose path radius but the requested point is entity-blocked fail sync the same way — so callers do not see sync `moving` then async `unreachable`. Keep async `unreachable` / `stuck` for goals that still pass the tightened check. **Agents do not merge.**

## Today on `main` (`410e79a`)

| Piece | Behavior |
|---|---|
| [`move.validate_goal`](../../factorio-api/mod/factogent-api/move.lua) | Chunk generated + `find_non_colliding_position("character", goal, PATH_GOAL_RADIUS=1.5, 0.5)`. **Any** standable footprint within **1.5** → accept. Water near shore passes when land is ≤1.5 away. |
| Same helper, near-self branch | If character already within 1.5 of goal and tile is not `tile_blocks_player`, accept (self-collision workaround). |
| [`move.request_walk`](../../factorio-api/mod/factogent-api/move.lua) | `request_path` `radius=1.5` (arrival slack) — **keep**. |
| [`move.run`](../../factorio-api/mod/factogent-api/move.lua) | Validate → cancel jobs → `begin_walk` → always `{ok, status:"moving"}`. No already-there short-circuit. |
| Nested `mine.move` | Shares `validate_goal` (#321). |
| `place` / `can_place` | Exact-tile engine check — water / blocked → `cannot place` / not placeable. |
| Docs / MCP | Sync `invalid destination`; async `unreachable` / `stuck`. No `arrived`. |

**Root cause (both Issues):** sync accept radius === path arrival radius (`1.5`). That answers “is there *somewhere* to stand near this point?” — not “is *this* goal a standable destination / worth pathing?” QA confirmed water (#387) and occupied machine (#389 limb 2) both exploit the loose probe; short deltas (#389 limb 1) start a walk that never moves.

## Contract (binding)

### 1. Split validate radius from path arrival (#387 + #389 limb 2)

1. Keep **`move.PATH_GOAL_RADIUS = 1.5`** for `request_path` / arrival only.
2. Add a tighter sync probe constant — **binding name/value:** `move.VALIDATE_STAND_RADIUS = 0.5` (same order as `util.WALK_WAYPOINT_EPS`; auditor may nudge slightly, must stay **≪ 1.5**).
3. In `validate_goal`:
   - Fail closed on ungenerated chunk (unchanged).
   - **Exact tile gate:** `get_tile(goal)` + `tile_blocks_player` → **reject** (water/cliff/void) even if land exists farther in the path radius. This is the #387 belt.
   - Standable footprint: `find_non_colliding_position(..., VALIDATE_STAND_RADIUS, …)` — **not** `PATH_GOAL_RADIUS`. If no stand within the tight radius → **reject**.
   - Near-self fallback (character already occupying the only spot): use the **same tight radius** + tile gate; do not re-widen to 1.5.
4. Sync error stays the fixed short string **`invalid destination`** (no new water/occupied taxonomy in this slice).
5. Shared path: standalone `move` **and** nested `mine.move` keep calling the same helper — both get the tighter rules.

### 2. Already-there short goals (#389 limb 1)

1. In `move.run` (after `validate_goal` passes): if character distance to goal ≤ **`move.ALREADY_THERE_RADIUS`** — **binding default `1.0`** (QA: +0.3 / +0.7 / +1.0 were silent no-ops; must cover ≤1.0; do **not** use the full 1.5 path radius unless live proves needed) — then:
   - Apply the same **cancel_jobs** policy as a fresh `move` (command owns the character).
   - **Do not** `begin_walk` / `request_path`.
   - Return sync **`{ok:true, status:"arrived", move:goal, …}`** (inventory / moving snippet as today; `moving` snippet should show no active walk).
2. Do **not** treat already-there as `invalid destination` or `isError`.
3. Nested `mine.move`: if walk_goal is already-there, skip path and proceed to in-range mine start (same spirit — no fake walk). Implement via a small shared helper (e.g. `move.is_already_there(character, goal)` + `move.finish_arrived(...)`) so both entry points agree.
4. Docs + MCP `move` description: list sync **`arrived`** beside `moving`; keep async `unreachable` / `stuck` for post-accept failures.

### Non-goals for retarget

- Do **not** auto-snap water goals to nearest land (caller picks land / uses `inspect_terrain` + `can_place`).
- Do **not** teleport; do **not** retune stuck / try-again except as needed for the above.
- Do **not** invent per-tile error strings (`on water`, `blocked by entity`, …) in this PR.

## In scope

1. **Mod (`move.lua`, bump `factogent-api` patch):** `VALIDATE_STAND_RADIUS`, exact-tile gate, tightened `find_non_colliding_position`, `ALREADY_THERE_RADIUS` + `arrived` short-circuit; shared with nested mine walk.
2. **MCP:** tool description / constants notes for `arrived` + clarified `invalid destination` (water/occupied exact goals); version pin per repo convention if descriptions change.
3. **Docs:** `docs/factorio-api.md`, `factorio-mcp/README.md`; one-line player/qa tip if they still imply “probe move to find water” as the primary signal (prefer `inspect_terrain`; move must still reject).
4. **Tests:** Offline CI green (Lua guards for new constants + `arrived` / validate-before-path order; docs/MCP strings). Live / `FACTOGENT_LIVE` on seed **284042001**:
   - Water coords from QA (`-27/-28/-29,-46`) → sync **`invalid destination`** (not `moving`).
   - Nearby land goal → still `moving` and makes progress (no teleport).
   - Sub-1.0 tile goal from current position → sync **`arrived`**, position unchanged, no `last_error`.
   - Goal on occupied furnace footprint (place furnace, move to its position) → sync **`invalid destination`** (not async `unreachable` after `moving`).
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Replacing / redesigning `inspect_terrain` or `can_place`.
- Changing `place` error text or build checks.
- Pathfinder / stuck retunes beyond what the tightened accept requires.
- Mine duration / tree stump (#390 — shipped).
- Skills megadump / steam-island skills (#375).
- Second plan file for #389.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Implement radius split + exact-tile gate + `arrived` short-circuit in `move.lua`; wire nested mine; bump mod (+ MCP if needed).
3. Update docs / MCP description; offline guards; live gates on seed **284042001**.
4. Open small `fix:` PR referencing **#387** and **#389**; different-agent review; consultant merges; close both Issues.

## Done when

- [ ] QA water goals → sync `invalid destination`; no `status=moving`; `place` still `cannot place` on those tiles (expected).
- [ ] Valid land goals unchanged (`moving` → walk; no teleport).
- [ ] Goals ≤ `ALREADY_THERE_RADIUS` → sync `status=arrived`; no path; no async error from that call.
- [ ] Occupied machine-footprint goals that previously sync-passed then async-`unreachable` → sync `invalid destination`.
- [ ] Nested `mine.move` shares validate + already-there behavior.
- [ ] Docs/MCP list `arrived` + clarified invalid destination; Offline CI green; live/smoke recorded.
- [ ] One reviewable PR; Issue **#387** sole **`active-plan`**; #389 closes with the same feature PR.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **`VALIDATE_STAND_RADIUS` vs arrival:** Tight sync accept + loose path radius is intentional; if live finds false rejects on land tile centers (entity bbox quirks), nudge probe to ≤**0.75** before widening back toward 1.5.
- **`ALREADY_THERE_RADIUS`:** Binding **1.0** from QA; if +1.0 still path-no-ops on live tip mod, raise slightly (still ≤ path radius) rather than returning `moving`.
- **`arrived` vs error:** Success status avoids agents treating proximity as failure; auditor may prefer a different fixed string — keep it short and sync.
- **Board:** PM sets #387 Status **`Todo`** if Projects write fails; do **not** put `active-plan` on #389.

## Related

- [#387](https://github.com/s1rlon/factogent/issues/387), [#389](https://github.com/s1rlon/factogent/issues/389); prior [#321](https://github.com/s1rlon/factogent/issues/321); terrain read [#358](https://github.com/s1rlon/factogent/issues/358); place preview [#369](https://github.com/s1rlon/factogent/issues/369); stuck [#198](https://github.com/s1rlon/factogent/issues/198).

## Durable why (staged for PM backport)

See [`docs/staging-move-goal-validation-polish.md`](../staging-move-goal-validation-polish.md).
