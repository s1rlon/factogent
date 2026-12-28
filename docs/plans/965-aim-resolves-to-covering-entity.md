# Plan: An aim on a building's tiles resolves to that building

**GitHub issue:** [#965](https://github.com/s1rlon/factogent/issues/965)
**After merge:** [#969](https://github.com/s1rlon/factogent/pull/969) @ `402b748` on `main` (mod **0.3.110** / MCP **0.3.117**)

## Goal

An aim on the tiles of one building resolves to that building in `get_entity`, `get_entity_inventory`, `insert`, `take` and `set_recipe`, even when a neighbour's centre is nearer. Aims on no building's tiles, and aims already on the tiles of the entity they resolve to, keep today's result. The exceptions are exact ties and a nearer vehicle, robot or rock, both covered below.

## Today on `main`

Paths are under `factorio-api/mod/factogent-api/`.

- All five tools share `entity_inventory.scan_aim` (`entity_inventory.lua:129-160`). It returns the nearest entity of each class by **centre distance** and never checks whose tiles the aim is on.
- `get_entity` returns `target` (`get_entity.lua:33-36`). The other four go through `find_entity_target` (`entity_inventory.lua:207-226`), which applies the #770 vetoes to `machine`.
- For an assembler at (0.5, 0.5) and a chest at (2.5, 1.5), an aim at (1.5, 1.5) is on the assembler, but the chest is nearer (1 tile against 1.41). `insert` puts the items in the chest.

## The rule

> Find the nearest entity as today. If the aim is not on its tiles but is on a building's tiles, use that building instead.

Details:

- **Building** means the `machine` and `building` classes from #770: anything with a fuel/input/output inventory, or minable. This includes ghosts. Ore, trees and piles are not buildings.
- **Its tiles** means `position` ± half of `LuaEntity.tile_width` / `tile_height`, edges included. Do not use the rounded `bounding_box` here: an offshore pump's box pokes into neighbouring tiles.
- **No known tiles:** entities with the `placeable-off-grid` flag, and entities turned to a diagonal (`bounding_box.orientation` is not a multiple of 0.25). They never count as covering the aim. See "What still wins".
- **No class** (stump, corpse, biter, spidertron leg): if one is nearest and a building covers the aim, the building wins.
- **Once a building covers the aim, buildings with known tiles that do not cover it are out.** They cannot win, tie or veto.

| Aim | Result |
|---|---|
| On one building's tiles | That building |
| On an edge or corner shared by several buildings | The one with the nearer centre, as today |
| The same, a machine and a building without an inventory exactly tied | The machine if it owns the tile `(floor x, floor y)`, **otherwise the building without an inventory**. Writes do this since #770; `get_entity` now does too, instead of using engine order |
| The same, two of the same class exactly tied | Engine order, as today. All five tools give the same answer |
| On no building's tiles | As today |

"Otherwise" covers a corner where the tied buildings touch diagonally and neither owns the tile. With a chest at (0.5, 1.5) and an inserter at (1.5, 0.5), an aim at (1, 1) gives the inserter in all five tools, in either build order.

### What still wins over the building under the aim

These win when nearer, as today. Passing `name` avoids every case except the last.

| Case | `get_entity` | Writes and `get_entity_inventory` |
|---|---|---|
| Nearer car, tank, spidertron, locomotive or wagon with an inventory | The vehicle | **Use the vehicle** |
| Nearer logistic or construction robot, land mine, rock, ruin, wreck, crop, or fluid wagon | That entity | `no entity (nearest: <it>)`, or use it if it has an inventory |
| Nearer rail or turret turned to a diagonal | That entity | The same |
| Pile as near or nearer | The building | `no entity (nearest: item-on-ground)` |
| The building has no fuel/input/output inventory | The building | `no entity (nearest: <building>)` |

"Nearer" means the entity's centre is nearer than every other candidate's. One change: if a building that is not under the aim is exactly as near, the building under the aim now wins. Otherwise a locomotive could take a write aimed beside it, because its own rail shares its centre.

### Writes and the #319 vetoes

The vetoes in `BLOCKS` do not change. They run on whichever machine the rule picked:

- **Pile:** still blocks when as near or nearer than the machine, even on the machine's own tiles.
- **Ore or tree:** still blocks only when strictly nearer and the aim is outside the machine's footprint.
- **Building without an inventory:** if the rule picks one, the write fails and names it. An aim at an electric drill's corner no longer writes to the chest beside it.

One text change: if ore or a tree would be named but a building covers the aim, name what `get_entity` returns. An aim at an electric drill on ore then says `no entity (nearest: electric-mining-drill)`, not `iron-ore`. The live-vision check in `no_entity_error` stays.

### Calls with `name`

The same rule, applied only to entities with that name. It matters only when two of the same multi-tile prototype stand offset from each other: with assemblers at (0.5, 0.5) and (3.5, 2.5), an aim at (1.9, 1.9) is on the first but finds the second today. Naming a machine the aim is not on still finds the nearest one, so the `no entity (nearest: X)` recovery keeps working.

### Which aims change for callers

A fix without retargeting is impossible: the bug is that some aims succeed on the wrong entity. The rule limits the change. **A changed aim always moves to a building whose tiles it is on**, or, in `get_entity` only, from a rail to the train standing on it (an exact tie, where writes already use the train).

| Unnamed aim on a multi-tile building's outer tiles | Today | After |
|---|---|---|
| Neighbour with an inventory is nearer (chest, burner inserter, furnace) | Writes to the neighbour | Writes to the aimed machine |
| Same, but the aimed building has no inventory (electric drill, big pole, tank) | Writes to the neighbour | `no entity (nearest: <aimed building>)` |
| Same, and a pile is nearer than the aimed machine's centre | Writes to the neighbour | `no entity (nearest: item-on-ground)` |
| Belt, pole, pipe or electric inserter is nearer, or exactly as near at the machine's edge | `no entity (nearest: <neighbour>)` | Writes to the aimed machine |
| Ore or a tree is nearer than both, and a neighbour with an inventory is nearer than the aimed machine | `no entity (nearest: <ore or tree>)` | Writes to the aimed machine |
| Same, but the aimed building has no inventory | `no entity (nearest: <ore or tree>)` | `no entity (nearest: <aimed building>)` |
| Neighbour with an inventory is nearer, and the aimed building is a ghost | Writes to the neighbour | `no entity (nearest: entity-ghost)` |
| Same, and the aimed machine belongs to another force | Writes to the neighbour | `wrong force` |
| Aim on a rail with a train on it, and an off-aim building is exactly as near as the train | Can write to the train | `no entity (nearest: <rail>)` |
| Any of these, `get_entity` | Neighbour | Aimed building |
| Exact tie between a machine and a building without an inventory, `get_entity` | Engine order | The one the write tools pick |

Rejected alternatives:

- **Fail when the covering building is not the nearest:** nothing would be retargeted, but the Issue asks for the aimed machine, and correct aims would start failing.
- **Give every shared edge to one tile's owner:** this moves aims that already resolve to a building they touch.

## Evidence

**API (Factorio 2.1.28 `runtime-api.json`):**

- `LuaEntity.tile_width` / `tile_height`: the tiling size; "Uses the current direction of the entity."
- `LuaEntityPrototype.has_flag(flag)`; `placeable-off-grid`: "Determines whether the entity needs to be aligned with the invisible grid".
- `BoundingBox`: "the third member `orientation` is present if it is non-zero". East-facing rails report 0.25, so test for diagonals, not for presence.
- `LuaSurface.find_entities_filtered` with `area`: returns entities colliding with that area, so a building under the aim is always in the scan.

**Prototype check (headless 2.1.28):** I created every minable on-grid prototype and its ghost in five directions. These tiles match the rounded box except for diagonal or curved rails, a diagonal railgun turret, `offshore-pump`, `rail-ramp` and `landing-pad-unloading-bay`.

**Rule sweep:** I put the rule in a scratch copy of the mod and compared it with today's code over random layouts of 22 building types. Tiles were checked against a separate size table. After the audit I refined the tie rule and re-ran both sweeps, adding robots, rocks, land mines, spidertrons and trains on rails to the mixed one.

| Check | Buildings only | Mixed: also ghosts, ore, piles, trees, stumps, cars, and the above |
|---|---|---|
| Aims | 319,740 | 439,740 |
| Strictly inside one building, `get_entity` returns it: before | 74,773 of 80,822 | 104,135 of 120,470 |
| The same: after | **80,822 of 80,822** | 114,287 of 120,470 |
| Misses not listed in "What still wins" | 0 | 0 of 6,183 |
| Aims on a building where `get_entity` and the write finder disagree (piles aside): before | 1,334 of 125,667 | 4,261 of 165,981 |
| The same: after | **0** | **0** |
| Changed aims that land on something they are not on | 0 | 0 |
| Changed aims on no building's tiles | 0 of 194,073 | 0 of 273,759 |
| Writes that get past a #319 veto (pile, ore, tree) | none in these layouts | 0 |
| Writes that move to another machine | 2,181 | 1,675 |
| Writes that now fail | 1,483 | 1,430 |
| Writes that now work | 2,749 | 3,430 |

The 6,183 misses are locomotives (1,501), cars (1,291), robots (1,217), land mines (1,012), rocks (983) and spidertrons (179). The layouts are dense, so real factories will see smaller shares.

**Trial of the test rows below:** all 64 aims in the table (old and new rows) pass on the scratch mod, and 24 fail on `main`, exactly where marked. The production module passes on a fresh world with the two known #967 skips. No implementation is in this PR.

## In scope

One `fix:` PR, about 250 net lines.

- **Mod:** `entity_inventory.lua` (`scan_aim`, one line of blocker naming), the comment at `get_entity.lua:30-32`, `info.json` patch bump.
- **MCP:** `mcp_constants.py` text for the five tools and a `SERVER_INFO` patch bump. No schema change. Add one shared sentence: "A nearer vehicle, robot, rock, land mine or pile can still win or block: pass `name`, and check `name` in the reply."
- **Tests:** `live_tests/test_live_production.py`, `live_tests/support.py`, `test_offline.py`.
- **Docs:**
  - `docs/factorio-api.md:82,134,138` and `factorio-mcp/README.md:88,89,100`: the rule. `docs/factorio-api.md:134` also lists what still wins. Replace "A nearer second machine still wins" at `docs/factorio-api.md:134`.
  - `factorio-mcp/README.md:100` (`insert` row): "belt/pole/inserter" becomes "belt/pole/**electric inserter**". A burner inserter holds fuel, so it counts as a machine. This is from the #969 review.
  - `docs/factorio-api.md:134`: add the fog note below.
  - `docs/staging-write-aim-resolution.md`: extend the #770 decision with this rule and fix its #965 consequence. Update its row at `docs/memory.md:327`.

**Fog note to record** (behaviour since #969, not changed here): an unnamed aim at a machine standing on ore under fog used to return `no entity`. It now returns `out of range` from `insert` / `take` / `set_recipe`, and `uncharted` (or `not visible` in charted fog) from `get_entity_inventory`, as a machine on clear ground already did. Link [#966](https://github.com/s1rlon/factogent/issues/966), which owns the fix.

Next versions today are mod **0.3.111** and MCP **0.3.118**. Read both from `main` at implement time.

## Out of scope

- [#966](https://github.com/s1rlon/factogent/issues/966): errors that reveal machines under fog. This rule adds no new kind of leak, but more aims reach that one: an aim in an explored chunk can now resolve to another force's machine centred in an uncharted chunk and return `wrong force`.
- `mine`, `rotate` / `flip` and `trace_network`. Each has its own nearest-centre finder (`mine.lua:97`, `rotate_flip.lua:21`, `trace_network.lua:71`) with the same weakness. [#971](https://github.com/s1rlon/factogent/issues/971) owns them.
- Changing what still wins over the building under the aim (vehicles, robots, rocks and the rest of that table).
- [#967](https://github.com/s1rlon/factogent/issues/967) (skipping tests) and [#267](https://github.com/s1rlon/factogent/issues/267).

## Player skills

Same PR, how-only, no allowlist change.

- `skill-library/coordinates-and-terrain/SKILL.md:80`: replace the sentence "Other tiles of a large machine can still resolve to a neighbour…" with:

  > Its other tiles work too, unless a vehicle, robot, rock, land mine or pile is nearer: that can win or block. Pass **`name`** when anything is close, and check the entity named in the reply. Aim inside a tile (`.5`), not at a shared edge. `mine` and `rotate` / `flip` still pick the nearest centre ([#971](https://github.com/s1rlon/factogent/issues/971)).

  Keep the `no entity (nearest: X)` advice that follows it. It already tells callers that a building without an inventory cannot be written to.
- `:42`: no change beyond keeping the pointer to item 6 correct.
- `setup-mining-drill` and `oil-processing-basics`: N/A. Their `no entity` rows stay true.

## Steps

1. Add the live rows and run them on the unmodified mod. Keep the failing output for the PR.
2. In `scan_aim`, add a `covers(ent, x, y)` helper and apply the rule. Keep the single `find_entities_filtered` call and leave `BLOCKS` alone. For that to work, `scan_aim` must drop the buildings and machines that lost from every class it returns. Otherwise the belt at (2.5, 0.5) still vetoes the assembler.
3. Add the `get_entity` tie rule and the blocker naming change.
4. Update offline guards, tool text, docs, skill and versions.
5. **Restart Factorio** (mods do not hot-reload) and start a fresh MCP process. Confirm both versions with `ping`, then run the live tests.

## What the implementor must prove

**Live.** Extend the table in `test_write_aim_matches_get_entity` (`LIVE_TEST_COUNT` stays 81). Coordinates are pad offsets; the assembler and electric drill are 3x3 at (0.5, 0.5). Each row already runs the write tools and checks both inventories.

| Layout | Aim | Expected | On `main` |
|---|---|---|---|
| Assembler, chest at (2.5, 1.5) | (1.5, 1.5), (1.9, 1.9) | Assembler; chest unchanged | **Fails** |
| Same | (2.5, 1.5), (2.1, 1.5), shared edge (2, 1.5) | Chest | Passes |
| Assembler, pole at (2.5, 1.5) | (1.5, 1.5) | Assembler | **Fails** |
| Assembler, belt at (2.5, 0.5) | (1.6, 0.5) | Assembler | **Fails** |
| Assembler, burner inserter at (-1.5, 0.5), both build orders | (-0.5, 0.5) | Assembler | **Fails**, both |
| Electric drill, chest at (2.5, 1.5), on clear ground and on ore | (1.5, 1.5) | `no entity (nearest: electric-mining-drill)`; chest unchanged | **Fails**, both |
| Two assemblers, second at (3.5, 2.5) | (1.9, 1.9), with and without `name` | First assembler | **Fails** |
| Assembler, chest at (2.5, 1.5), pile at (0.4, 1.5) | (1.5, 1.5) | `no entity (nearest: item-on-ground)`; chest unchanged | **Fails** |
| Chest at (0.5, 1.5), inserter at (1.5, 0.5), then a lab at (2.5, 2.5) | (1, 1) | `no entity (nearest: inserter)`; `get_entity` returns the inserter | Passes |
| Same, inserter built first | (1, 1) | The same | **Fails** (`get_entity`) |
| Burner drill at (1, 1), belt at (2.5, 2.5), both build orders | Drill's edge (2, 1.5) | Burner drill | **Fails**, both |
| Assembler, chest at (2.5, 1.5), ore at (1.5, 1.5) | (1.5, 1.5) | Assembler | **Fails** |
| Assembler, chest at (2.5, 1.5), tree at (2.1, 2.3) | (1.9, 1.9) | Assembler | **Fails** |
| Assembler ghost, chest at (2.5, 1.5) | (1.5, 1.5) | `no entity (nearest: entity-ghost)`; chest unchanged | **Fails** |
| Enemy-force assembler, chest at (2.5, 1.5) | (1.5, 1.5) | `wrong force`; chest unchanged | **Fails** |
| Assembler, stump at (1.4, 1.4) | (1.5, 1.5) | Assembler | **Fails** (`get_entity`) |
| Assembler, car at (2.5, 1.5) | (1.5, 1.5) | Car | Passes |
| Assembler, `big-rock` or `land-mine` at (2.5, 1.5) | (1.5, 1.5) | `no entity (nearest: <it>)` | Passes, both |
| Locomotive at (1, 1) on rails | (1, 1), (1.4, 1.6) | Locomotive | Passes |
| Chest alone | (1.5, 0.5), (1.4, 1.4), off its tiles | Chest, as today | Passes |

Also change the `get_entity` check, which covers only the ore rows today, to cover every row:

- **Row without a blocker:** `get_entity` returns the machine, with and without `name`.
- **Row blocked by a building, ghost, rock or land mine, or by `wrong force`:** `get_entity` returns that entity.
- **Row blocked by ore, a tree or a pile:** no `get_entity` check.

With that check, these existing rows must also fail on `main`: "belt north-west", "belt east", and the assembler tiles of "inserter north" and "inserter west" (both orders). Every other existing row must pass there.

`_fixture_pad` needs a way to create ghosts and enemy-force entities. It must also run its wipe twice, because rails under a locomotive cannot be destroyed until it is gone.

**Sweep.** Repeat the random comparison with the shipped Lua against `402b748` and put the table in the PR. Include robots, rocks, land mines, spidertrons and trains on rails, and wipe twice between layouts. Required zeros: changed aims that land on something they are not on, changed aims on no building's tiles, veto violations, and aims on a building where `get_entity` and the write finder disagree (piles aside). Count a train by its own box.

**Offline.** CI has no Lua, so these are source-text guards only:

- `test_write_aim_shares_get_entity_scan_contract` still passes with one `find_entities_filtered`.
- `scan_aim` uses `covers`, and `covers` uses `tile_width`, `tile_height` and `placeable-off-grid`.
- The README `insert` row says "electric inserter".

## Done when

- [ ] Every live row passes on 2.1.28, and the PR shows each row failing or passing on `main` as marked.
- [ ] `test_write_aim_matches_get_entity`, `test_machine_inventory_insert_take_read`, `test_get_entity_unified_inspect` and `test_set_recipe_assembler_and_furnace_reject` run on a fresh default QA world with no skips.
- [ ] The production live module passes with only the two #967 skips. Call `ping` first on a fresh world (#969 review, nit 3).
- [ ] The sweep meets its four zeros.
- [ ] Offline CI is green.
- [ ] Docs, fog note, README fix, skill, tool text, staging page and both versions are updated.
- [ ] The PR body has the restart note and the "Which aims change" table.

## Risks / open questions

- **Callers that relied on the neighbour.** An agent that fed a chest by aiming at the machine next to it will now feed the machine or get an error. The reply names the entity used.
- **Electric drills and other buildings without an inventory.** Some writes that succeed today will fail, because the aim is on the drill and writing to a chest beside it is the bug in the Issue. The auditor confirmed this reading. The chest's own tile, the drill's `drop_position` and `name=<chest>` still reach the chest.
- **Overlaps.** A tile ghost under a machine, or an elevated rail above one, also covers the aim. The nearer centre wins between them, as today.
- **Ties off every building.** On an empty tile exactly between a machine and a building without an inventory, `get_entity` keeps engine order and writes keep naming the building. No building is under the aim, so both stay as today.
