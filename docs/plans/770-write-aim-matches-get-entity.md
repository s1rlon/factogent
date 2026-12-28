# Plan: Write tools resolve the same entity as `get_entity`

**GitHub issue:** [#770](https://github.com/s1rlon/factogent/issues/770)
**After merge:** [#962](https://github.com/s1rlon/factogent/pull/962) @ `ee9f338` on `main` (mod **0.3.109** / MCP **0.3.116**)

## Goal

Called without `name`, `insert`, `take`, `set_recipe` and `get_entity_inventory` find the machine you aim at in two cases that fail today:

- The machine stands on or beside ore.
- A belt, inserter, pole or pipe next to it is exactly as near, and the aim is on the machine's own tile.

`get_entity` already finds the machine in the first case, and in the second depending on engine order. Aims that are really at a pile, an ore tile, a belt or a pole keep failing, and the error now says what was hit.

## Today on `main`

Paths are under `factorio-api/mod/factogent-api/`.

- All four tools use `entity_inventory.find_entity_target` (`entity_inventory.lua:113-149`; callers `:215`, `:252`, `set_recipe.lua:103`). It picks the nearest machine within 1 tile, then returns nil if any "ground collectible" centre is **as near or nearer** (`:145`).
- "Ground collectible" (`:101-111`) means ore, trees and piles, plus every minable entity without a fuel/input/output inventory: belts, poles, ghosts.
- `get_entity` has its own finder (`get_entity.lua:23-68`) that skips ore, trees and piles, so it finds the machine.
- The veto came from [#319](https://github.com/s1rlon/factogent/issues/319): aiming at a pile must not hit a nearby machine and report `missing items`.

The issue's own explanation (exact-point lookup) is wrong. Integer aims work on clear ground, and passing `name` always works.

Ore sits at every tile centre. A 1x1 or 3x3 machine on ore therefore ties at its exact centre and fails, and a 2x2 drill or furnace fails at every tile centre it covers.

A 3x3 machine has a similar tie without ore. Its middle side tile is 1 tile from its own centre and 1 tile from an adjacent inserter's, so the inserter blocks the write.

## Approach

One shared scan, two readers.

1. Add `entity_inventory.scan_aim(surface, x, y, name_filter)`. It makes the single `find_entities_filtered` call and returns the nearest entity of each class: `target` (what `get_entity` returns today), `machine`, `building` (minable, no inventory, not ore/tree/pile), `pile` (`item-entity`), and `natural` (`resource` or `tree`).
2. `get_entity.find_target` becomes a thin wrapper returning `.target`. **Its results do not change.** Move `SKIP_TYPES` with it.
3. `find_entity_target` returns `machine, nil` or `nil, blocker`, using the rules below.

| Nearest competitor to the machine | Rule | Change from today |
|---|---|---|
| Belt, inserter, pole, pipe, ghost, other building without an inventory | Fails if **strictly nearer**. On an exact tie, the machine wins only if the aim is on one of **its own tiles** | **Ties on the machine's own tile now work** |
| Pile | Fails if as near or nearer (`<=`), even inside the machine's footprint | None (#319) |
| Ore or tree | Fails only if **strictly nearer** and the aim is **outside the machine's tile footprint** | **Ore no longer blocks** |
| Not minable and no inventory (stump, corpse) | Ignored | None |

**Tile footprint:** `floor(bounding_box.left_top)` to `ceil(bounding_box.right_bottom)`. Do not use the raw `bounding_box` or `selection_box`: a 2x2 furnace's corner aim falls outside both. The two rules read its edges differently:

- **Ore or tree:** all four edges count as the machine.
- **Tie with a building:** the aim belongs to one tile, `(floor(x), floor(y))`, and that tile must be the machine's. So a shared corner or edge goes to whichever entity owns the tile to its south-east. If that is the building, or neither of them, the write fails. For a chest at (0.5, 0.5), an aim at (0, 0) finds the chest even with a belt to the north-west. An aim at (1, 0) with a belt to the east fails and names the belt.

**Which blocker is named:** the nearest one. If several are equally near, the order is building, pile, then ore or tree.

### Where writes still differ from `get_entity`

These are deliberate.

| Aim | `get_entity` | Write |
|---|---|---|
| On a pile beside or under a machine | Machine | Fails, names `item-on-ground` |
| On an ore tile or tree outside the machine's footprint | Machine | Fails, names the ore or tree |
| On the machine's own tile, exactly as near to a building | Either one, by engine order | Machine |
| A stump nearer than the machine | Stump | Machine, as today |

### Error text

`no entity` becomes `no entity (nearest: <name>)` when a blocker is known, so the caller can correct the call. It keeps the `no entity` prefix, and stays bare when nothing was found.

Name the blocker only if `agent.chunk_visibility` for its chunk is `"visible"` (`agent.lua:259-267`); otherwise return bare `no entity`. Without this gate, a far aim would reveal entities under fog. Use one helper for all four tools. `get_entity`'s own errors do not change.

### Caller guidance

Use this wording in all four tool descriptions and in the skills:

> On `no entity (nearest: X)`, retry with `name` set to the machine you want, not X. If X is what you were aiming at, it has no fuel/input/output inventory, so a retry cannot help.

Electric drills, pumpjacks, pipes and electric inserters are all in that second group today, even with `name`. For a pile, the recovery stays `pickup_items`.

## Evidence

**API (Factorio 2.1.28 `runtime-api.json`):**

- `LuaSurface.find_entities_filtered`: with `area`, returns entities colliding with that area.
- `LuaEntity.bounding_box`: the collision box at the entity's position, "respecting the current entity orientation".
- `BoundingBox`: carries a third member, `orientation`, when non-zero.
- `LuaEntity.get_fuel_inventory` / `get_output_inventory`: optional returns.
- `LuaEntityPrototype.mineable_properties`: non-optional.

**Planning probe (headless 2.1.28, mod 0.3.109):** I ran a Lua copy of these rules through RCON beside the real tools.

- **Named cases:** the earlier aims, an assembler with each of five neighbours on four sides in both build orders, shared corners and edges, and the examples in #965. All match the tables above. With an electric inserter, belt, pole or pipe, all 32 aims at the assembler's middle side tile now find it. With a burner inserter, 4 of 8 still find the inserter, as today.
- **Random sweep:** 144,060 aims over 60 mixed layouts.

| Sweep check | Result |
|---|---|
| Aims that find a machine today | 26,372, all still find the same one |
| Aims that newly find a machine | 24,875 |
| New finds where `get_entity` returns a different machine | 0 |
| Finds despite a pile as near or nearer | 0 |
| Finds despite nearer ore or a tree, aim outside the footprint | 0 |

On about 4,800 of those aims I also called the real `get_entity_inventory`. It agreed with my copy of today's rule every time.

An earlier check found the footprint equals `tile_width` x `tile_height` for every fuel, crafter, chest and lab prototype except three crash-site wrecks, where it is one tile larger.

This tested the rules, **not** a mod change. No insert, take or recipe write was run with them.

## In scope

One `fix:` PR, roughly 300-400 net lines, mostly live tests.

- **Mod:** `entity_inventory.lua`, `get_entity.lua`, `set_recipe.lua`; patch bump in `info.json`.
- **MCP:** in `mcp_constants.py`, the `insert`, `take`, `set_recipe` and `get_entity_inventory` descriptions, plus a `SERVER_INFO` patch bump. No schema change.
- **Tests:** `test_offline.py`, `live_tests/test_live_production.py`, and a resource-tile fixture in `live_tests/support.py`. This includes the repair of `test_machine_inventory_insert_take_read` described below.
- **Docs:** `docs/factorio-api.md:134,138`; `factorio-mcp/README.md:89,100,101,109,160,213`; new `docs/staging-write-aim-resolution.md` with a `docs/memory.md` row for PM backport.

Read both versions from `main` at implement time. The next values today are mod 0.3.110 and MCP 0.3.117.

## Out of scope

- [#573](https://github.com/s1rlon/factogent/issues/573) (items reported lost on insert).
- [#572](https://github.com/s1rlon/factogent/issues/572) (bare `entity inventory error`).
- The rest of [#965](https://github.com/s1rlon/factogent/issues/965) (an aim inside a multi-tile machine can resolve to its neighbour):
  - **Fixed here:** for the four tools above, an exact tie with a neighbour that has no inventory, when the aim is on the machine's own tile.
  - **Stays with #965:** a neighbour whose centre is nearer, which is common at a 3x3 machine's corner tiles; any neighbour that is itself a machine, including on a tie; and everything `get_entity` returns.
  - **None of the three examples in #965 is fixed**, because the neighbour is nearer in each. Writes can still land in a neighbouring chest. They can also still land in a **burner inserter**, which counts as a machine because it holds fuel.
- [#966](https://github.com/s1rlon/factogent/issues/966) (existing errors that reveal machines under fog).
- The other two skipping tests in [#967](https://github.com/s1rlon/factogent/issues/967).
- [#267](https://github.com/s1rlon/factogent/issues/267) (a burner drill's `output` is its fuel slot).
- The finders in `mine`, `rotate`/`flip` and `trace_network`.

## Player skills

Same PR, how-only, no allowlist change:

- `skill-library/coordinates-and-terrain/SKILL.md` (`:42`, `:80`): prefer the machine's centre (`position` from `observe`), which works over ore and beside belts and inserters. Other tiles of a large machine can still resolve to a nearer neighbour, so pass `name` there. Add the caller guidance above.
- `skill-library/setup-mining-drill/SKILL.md:45` (`take` at a pile): keep **`pickup_items`** as the recovery. Only mention that the error may now name `item-on-ground`.
- `skill-library/setup-mining-drill/SKILL.md:52` and `skill-library/oil-processing-basics/SKILL.md:60`: add the caller guidance to the general `no entity` rows.

## Steps

1. Repair `test_machine_inventory_insert_take_read` and get it passing on the unmodified mod. Then add the new live test and confirm its ore and tie cases fail there.
2. Add `scan_aim`, then switch `get_entity.find_target` to it with no behavior change.
3. Apply the rules in `find_entity_target`, then add the error helper and use it at all three call sites.
4. Update the offline guards, descriptions, docs, skills and versions.
5. **Restart Factorio** (mods do not hot-reload) and start a fresh MCP process. Confirm the new `mod_version` with `ping`, then run the live tests.

## What the implementor must prove

**Live**, in one table-driven test, `test_write_aim_matches_get_entity`. Build it on a cleared pad with fixture ore and remove that ore afterwards. Raise `LIVE_TEST_COUNT` (`test_offline.py:7798`, now 80) by one. Every call omits `name` unless the row says otherwise.

| Setup | Aim | Expected |
|---|---|---|
| Chest on ore; chest with ore to the west | Exact centre and both integer corners | `insert` and `take` move items; same `unit_number` as `get_entity` |
| Burner drill (2x2) on ore | Centre, a covered tile centre, a corner | Fuel `insert` succeeds |
| Assembler (3x3) on ore | Centre and an off-centre tile | `set_recipe` succeeds |
| Chest on ore | Centre | `get_entity_inventory` returns the chest |
| Chest beside ore | Centre of the ore tile | `no entity (nearest: iron-ore)`, nothing moved |
| Pile beside a chest | The pile | `no entity (nearest: item-on-ground)`, nothing moved |
| Assembler with an electric `inserter` beside it, on each of the four sides | The assembler's middle tile on that side | `set_recipe` and `insert` act on the assembler |
| The same assembler | The inserter's tile centre | `no entity (nearest: inserter)`, nothing moved |
| Chest with a belt to the north-west | Shared corner (the chest's tile) | `insert` moves items into the chest |
| Chest with a belt to the east | Shared north corner (the belt's tile) | `no entity (nearest: transport-belt)`, nothing moved |
| Each blocked case above | Same aim, with `name` set to the machine | Succeeds |
| Blocker in a chunk that is not visible | On the blocker | Bare `no entity` |

**No skips.** These four must run and pass on a fresh default QA world (seed 1111111111): the new test, `test_machine_inventory_insert_take_read`, `test_get_entity_unified_inspect` and `test_set_recipe_assembler_and_furnace_reject`. The last two already do. The new test uses assertions for its setup, never `skipTest`.

`test_machine_inventory_insert_take_read` always skips today (#967), so later parts of it have gone stale. Repair it in this PR, tests only:

1. Give the character a `stone-furnace` and a `burner-mining-drill`.
2. Place the drill on ore from `_nearest_placeable_ore()`, moving the character there with `_teleport_agent_near`. Today's fixed spots near spawn have no ore, so adding the items alone still skips.
3. Set `disabled_by_script = true` on the furnace, so smelting cannot change the counts at the test's 12x speed.
4. Expect `module` to have 0 slots instead of being absent. 2.1.28 returns an empty module inventory for both machines.
5. Drop the two checks that the drill has no `output` (the coal insert and the key's absence), and let the ore `take` accept `missing items`. On 2.1.28 `get_output_inventory()` returns the drill's fuel slot; that belongs to #267.
6. Replace its `skipTest` with assertions.

I tried this in a scratch checkout with the mod unmodified: the three existing tests ran 20 times in a row with no skips or failures. The full production module then reported `OK (skipped=2)`, the two tests that stay with #967.

**Offline.** CI has no Lua runtime, so these are source-text guards and do not prove the rules:

- Both `get_entity` and `find_entity_target` go through `scan_aim`.
- The assertions on this function's source (`test_offline.py:4193-4196`) are updated to match the new rules, including one for piles.
- The guard that `get_entity` checks fog before lookup (`:1936-1943`) still passes.
- The error helper calls `chunk_visibility`.

## Done when

- [ ] Every row of the live table passes on 2.1.28, and the PR shows the ore and tie cases failing before the fix.
- [ ] The four live tests named above run on a fresh default QA world with no skips. The PR includes their verbose output.
- [ ] The rest of the live production module passes, with only the two remaining #967 tests skipped.
- [ ] Offline CI is green.
- [ ] Docs, skills, tool descriptions, staging page and both versions are updated.
- [ ] The PR body carries the restart note.

## Risks / open questions

- **Exact ties.** Both rules rely on tile-aligned centres giving exactly equal distances. That held in the probe; the live centre and inserter cases guard it.
- **Vehicles.** Cars and trains are not tile-aligned, and `bounding_box` may carry an `orientation`. Their footprint is approximate. The worst case is that an aim at ore right beside a vehicle finds the vehicle, which `get_entity` already does.
- **Exact-match callers.** Anything comparing the error to exactly `no entity` would miss the longer text. I found none outside tests; re-check with `rg` before the PR.
