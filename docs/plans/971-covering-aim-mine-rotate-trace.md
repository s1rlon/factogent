# Plan: Unnamed mine, rotate/flip, and trace_network use the covering-entity aim

**GitHub issue:** [#971](https://github.com/s1rlon/factogent/issues/971)
**After merge:** [#1013](https://github.com/s1rlon/factogent/pull/1013) @ `64d85c2` on `main` (mod **0.3.116** / MCP **0.3.124**)
**Related:** [#965](https://github.com/s1rlon/factogent/issues/965) covering aim; [#575](https://github.com/s1rlon/factogent/issues/575) mine cover-reject; [#1000](https://github.com/s1rlon/factogent/issues/1000) slim prompt budgets.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#971](https://github.com/s1rlon/factogent/issues/971) the sole `active-plan`.** Closed [#965](https://github.com/s1rlon/factogent/issues/965) still carries that label; clear it. Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

## Goal

An unnamed aim on a 3x3 building’s tiles makes `mine`, `rotate`, `flip`, and `trace_network` use that building, even when a neighbour’s centre is nearer. Named lookups stay. `get_entity` already returns that building for the same aim via `entity_inventory.scan_aim` / `covers` (#965). Mine still reaches uncovered ore, trees, and piles, and still returns `blocked by entity (<name>)` when the find is a pile or resource under a covering building.

## Today on `main`

Verified on `64d85c2` (mod **0.3.116** / Factorio **2.1.28**). Paths are under `factorio-api/mod/factogent-api/`.

- `get_entity.find_target` returns `entity_inventory.scan_aim(...).target`. `scan_aim` (`entity_inventory.lua:199-267`) uses local `covers()` (`:170-184`): aim on `position` ± half of `tile_width` / `tile_height`, edges included. `placeable-off-grid` and diagonal `bounding_box.orientation` have no known tiles.
- These finders still pick the nearest centre in a `util.MINE_RADIUS` (1) box and never call `scan_aim` / `covers`:
  - `mine.find_mine_target` (`mine.lua:97-125`) — nearest minable or `resource`
  - `rotate_flip.find_orient_target` (`rotate_flip.lua:21-45`) — nearest non-character that is not ore, tree, or pile; `flip` shares it
  - `trace_network.find_seed` (`trace_network.lua:71-103`) — nearest charted/visible non-character
- `mine.covering_building` (`mine.lua:140-161`) is the #575 guard. It runs only after a pile or resource is already chosen. It does not retarget a 3x3 corner aim.
- Live repro (pad `(0, 0)`, 3x3 at `(0.5, 0.5)`, neighbour at `(2.5, 1.5)`, unnamed aim `(1.5, 1.5)`): `get_entity` returned the 3x3; `mine` mined the wooden chest; `rotate` / `flip` turned the belt, inserter, or underground-belt; `trace_network` seeded the pipe, or returned `not a network entity` for a wooden chest beside a storage tank. Named lookups and centre aims still hit the 3x3.

## The rule

Reuse the #965 covering rule. Do not copy a second tile-math helper.

> Find today’s candidate as each tool does. If the aim is not on that entity’s tiles but is on a building’s tiles, use that building instead.

**Building** and **its tiles** are the #965 definitions already in `covers()`. Shared edges keep the nearer centre. A nearer vehicle, robot, rock, land mine, or diagonal rail/turret can still win, as on `get_entity`. Pass `name` when anything is close, and check `name` in the reply.

### `rotate` / `flip`

`find_orient_target` calls `entity_inventory.scan_aim(surface, x, y, name_filter)` and returns `near.target`, unless that entity is a `resource`, `tree`, or `item-entity` (today’s ground-collectible skip; `scan_aim` can return those when `name` asks). Unnamed aims then match `get_entity`. Named lookups keep the `name` filter. Existing `wrong force` / `out of range` / `cannot rotate` / `cannot flip` checks stay.

### `trace_network`

`find_seed` picks `scan_aim(...).target` instead of nearest centre. Keep the seed-chunk `uncharted` fail-closed **before** the lookup. After the pick, re-gate on the seed entity’s own chunk, as `get_entity` does: if that chunk is `uncharted`, return `uncharted` (do not fall back to a charted neighbour). Named lookups stay. Belt vs fluid dispatch, `not a network entity`, and FoW on the BFS stay.

Unnamed aim on an ore/tree/pile tile: `scan_aim` skips those unless `name` is set, so the seed becomes what `get_entity` returns. Named ore still seeds the ore, then `not a network entity`.

### `mine`

`scan_aim.target` is the wrong return for `mine`: unnamed `get_entity` skips ore, trees, and piles, and `mine` must still hit them.

1. Keep today’s minable-or-`resource` candidate set and the optional `name` filter.
2. If the nearest candidate is `item-entity` or `resource`, keep it. `#575` `covering_building` then runs unchanged.
3. Otherwise, if `scan_aim` reports a building under the aim (`covered`) and the nearest candidate does not cover the aim, return `scan_aim(...).target` when that entity is minable. That is the same entity `get_entity` returns, so a nearer rock still wins when `get_entity` would return the rock.
4. Otherwise keep today’s nearest centre.

Export `entity_inventory.covers` (today local) so `mine` can ask whether the nearest candidate covers the aim. Do not reimplement `tile_width` math in `mine.lua`.

`mine.find_job_target` stays an in-flight identity re-resolve (unit_number, or name + last `job.position`). Nested `mine.move` still calls `find_mine_target` after the walk, so it gets this fix.

### Named lookups

Keep optional `name` on all four tools. `scan_aim` already applies covering among entities of that name (#965). Named `mine` of a different prototype neighbour still hits the named 3x3, as today.

### Which unnamed aims change

A changed aim always moves to a building whose tiles it is on, or to the same entity `get_entity` already returns.

| Unnamed aim on a 3x3 outer tile, neighbour centre nearer | Today | After |
|---|---|---|
| `mine`, neighbour chest / belt / inserter | Mines the neighbour | Mines the 3x3 |
| `rotate` / `flip`, neighbour belt / inserter / underground | Turns the neighbour | Turns the 3x3 |
| `trace_network`, neighbour pipe | Seeds the pipe | Seeds the tank / machine |
| `trace_network`, neighbour wooden chest | `not a network entity` | Seeds the tank |
| Aim on the neighbour’s own tile, shared edge, or 3x3 centre | Neighbour or 3x3 as today | Same |
| Pile or ore under the 3x3, aim at that pile/ore | `blocked by entity (<name>)` | Same |
| Uncovered ore, tree, or pile | Mines it | Same |

Rejected: document nearest-centre as intended. Callers that `get_entity` then `mine` / `rotate` / `trace_network` the same aim currently get two answers, and `mine` / `rotate` mutate the wrong building before the reply `name` can be checked.

## Evidence

**API (Factorio 2.1 `LuaEntity` / `LuaEntityPrototype` / `BoundingBox`):**

- `LuaEntity.tile_width` / `tile_height`: tiling size; “Uses the current direction of the entity.”
- `LuaEntityPrototype.has_flag(flag)`; `placeable-off-grid` entities have no known tiles in `covers()`.
- `BoundingBox.orientation` is present when non-zero. #965 tests for a diagonal (`% 0.25 ~= 0`), not for presence.

`covers()` already implements this. This slice reuses it.

## In scope

One `fix:` PR, about 250–400 net lines.

- **Mod:** export `entity_inventory.covers`; `mine.lua` (`find_mine_target`); `rotate_flip.lua` (`find_orient_target`); `trace_network.lua` (`find_seed` + seed-chunk re-gate); `info.json` patch bump.
- **MCP:** `SERVER_INFO` patch bump. Schema **names/types stay**. If any `TOOLS` description gains the covering sentence, stay inside #1000: `len(json.dumps(TOOLS)) <= 44_000`. On this `main`, that dump is **43,997 B** (3 B headroom), so any added covering clause must replace equal-or-longer existing prose in `TOOLS`. Prefer one short clause: `Aim on a building's tiles picks that building.` on `mine`, `rotate`, `flip`, and `trace_network`. `SERVER_INSTRUCTIONS` stays ≤ 4,000 B (1,340 B today).
- **Tests:** new live method (see below); `LIVE_TEST_COUNT` **89 → 90**; offline source guards; `test_live_production.test_mine_pile_under_machine_cover_reject` still passes.
- **Docs:** `docs/factorio-api.md` `mine` / `rotate` / `flip` / `trace_network` rows; matching `factorio-mcp/README.md` rows; `docs/staging-write-aim-resolution.md` (drop the “still use centre distance: #971” consequence); `docs/memory.md` staging row if the summary text changes.

Next versions today are mod **0.3.117** and MCP **0.3.125**. Read both from `main` at implement time.

## Out of scope

- Changing `get_entity` / `insert` / `take` / `set_recipe` / `get_entity_inventory` aim (#965 already shipped).
- Changing what still wins over the building under the aim (vehicles, robots, rocks, and the rest of the #965 table).
- Changing `#575` collision / `blocked by entity` except keeping it on the pile/resource path.
- `mine.find_job_target` identity re-resolve.
- [#966](https://github.com/s1rlon/factogent/issues/966) fog leaks.
- Raising any #1000 byte ceiling.
- Documenting nearest-centre as the intended caller rule.

## Player skills

Same implement PR, how-only, surface-agnostic, no allowlist change.

- `skill-library/coordinates-and-terrain/SKILL.md` (11,201 B / 14,000 B): one short line that unnamed `mine`, `rotate` / `flip`, and `trace_network` use the building whose tiles the aim is on, same as `get_entity`. Pass `name` when anything is close. Stay ≤ 14,000 B.
- `skill-library/pickup-placed-entities/SKILL.md`: unnamed aim on the building’s tiles mines that building; still prefer `name=` when close; keep the #575 `blocked by entity` row.
- `skill-library/fluid-pipe-networks/SKILL.md` and `skill-library/belt-lanes-and-splitters/SKILL.md`: one line that an unnamed `trace_network` seed on a building’s tiles is that building.
- `setup-mining-drill` / `chop-tree`: N/A if their uncovered-ore / tree rows stay true after the live ore and tree checks.

## Steps

1. Add the live rows and run them on the unmodified mod. Keep the failing output for the PR.
2. Export `entity_inventory.covers`. Point `find_orient_target` and `find_seed` at `scan_aim`. Apply the mine overlay in `find_mine_target`. Add the trace seed-chunk re-gate.
3. Update offline guards, docs, skills, and versions. If `TOOLS` prose changes, re-measure `TestStaticPromptBudgets`.
4. **Restart Factorio** (mods do not hot-reload) and start a fresh MCP process. Confirm both versions with `ping`, then run the live tests.

## What the implementor must prove

**Live.** New method `test_covering_aim_mine_rotate_trace` on a clear pad (reuse `_fixture_pad`). Coordinates are pad offsets. 3x3 at `(0.5, 0.5)`, neighbour at `(2.5, 1.5)`, unnamed aim `(1.5, 1.5)`. `get_entity` at that aim must return the 3x3 on every layout. For `mine`, use a short duration and stop so the 3x3 stays; assert the reply `name` / `position`.

| Layout | Call | Expected | On `main` |
|---|---|---|---|
| Assembler + wooden chest | unnamed `mine` `(1.5, 1.5)` | starts mining `assembling-machine-1`; chest stays | **Fails** |
| Same | `mine` `name=assembling-machine-1` | assembler | Passes |
| Same | unnamed `mine` `(0.5, 0.5)` | assembler | Passes |
| Chemical plant + belt | unnamed `rotate` | plant turns; belt stays | **Fails** |
| Chemical plant + inserter | unnamed `rotate` `direction=east` | plant faces east; inserter stays | **Fails** |
| Chemical plant + underground-belt | unnamed `flip` `horizontal=true` | plant flips; underground stays | **Fails** |
| Storage tank + pipe | unnamed `trace_network` | seed `storage-tank` | **Fails** |
| Storage tank + wooden chest | unnamed `trace_network` | seed `storage-tank` | **Fails** |
| Same tank layouts | `trace_network` `name=storage-tank` | seed tank | Passes |
| Assembler + pile under it | unnamed `mine` at the pile | `blocked by entity (assembling-machine-1)` | Passes |
| Uncovered `iron-ore` | unnamed `mine` | ore | Passes |
| Uncovered `tree-01` | unnamed `mine` | tree | Passes |

Also run `test_write_aim_matches_get_entity`, `test_rotate_flip_orientation`, `test_trace_network_fluid_segment`, `test_trace_network_belt_section`, and `test_mine_pile_under_machine_cover_reject`.

**Offline.** CI has no Lua, so these are source-text guards:

- `rotate_flip.lua` and `trace_network.lua` call `entity_inventory.scan_aim(`.
- `mine.lua` calls `entity_inventory.covers` or `entity_inventory.scan_aim`, and still contains `covering_building` / `blocked by entity`.
- `covers` still uses `tile_width`, `tile_height`, and `placeable-off-grid`.
- `TestStaticPromptBudgets` stays green.

## Done when

- [ ] Every live row in the table passes on 2.1.28, and the PR shows each row failing or passing on `main` as marked.
- [ ] Unnamed corner aim: `mine`, `rotate`, `flip`, and `trace_network` use the 3x3; named and centre-aim controls still hit the 3x3.
- [ ] `mine` still reaches uncovered ore, trees, and piles; pile/resource under a building still returns `blocked by entity (<name>)`.
- [ ] `test_write_aim_matches_get_entity`, `test_rotate_flip_orientation`, both `trace_network` live tests, and `test_mine_pile_under_machine_cover_reject` pass on a fresh default QA world.
- [ ] Offline CI is green, including `TestStaticPromptBudgets`.
- [ ] Docs, skills, staging page, and both versions are updated. `TOOLS` / skill / `SERVER_INSTRUCTIONS` stay inside the #1000 ceilings.
- [ ] The PR body has the restart note.

## Risks / open questions

- **Callers that relied on the neighbour.** An unnamed `mine` or `rotate` aimed at a 3x3 corner that today hits the chest or belt will hit the 3x3. The reply names the entity used.
- **Unnamed `trace_network` on ore.** Today that seed can be the ore (`not a network entity`). After, the seed is what `get_entity` returns. Named ore is unchanged.
- **Trace FoW at a chunk edge.** After covering, a seed whose own chunk is uncharted fails closed instead of falling back to a charted neighbour. That matches `get_entity`.
- **Prompt budget.** `TOOLS` has 3 B of headroom. Adding the covering sentence without a compensating trim will fail `TestStaticPromptBudgets`.
- **Cloud durable why.** This extends the existing #770 / #965 covering-aim decision; it is not a new tool boundary. Implementor updates `docs/staging-write-aim-resolution.md` for PM backport into `decisions/write-aim-resolution.md`. Cloud stays git + Issues only.

## Staging (cloud → PM)

Decision: unnamed `mine`, `rotate` / `flip`, and `trace_network` use the same covering-entity aim as `get_entity`.  
Why: nearest-centre finders pick a neighbour when the aim is on a 3x3 corner; inspect-then-act currently disagrees with `get_entity`.  
Consequences: those four tools share `scan_aim` / `covers`; mine keeps ore/tree/pile and #575; named lookups stay.
