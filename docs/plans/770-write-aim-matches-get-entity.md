# Plan: Write tools resolve the same entity as `get_entity`

**GitHub issue:** [#770](https://github.com/s1rlon/factogent/issues/770)
**After merge:** [#962](https://github.com/s1rlon/factogent/pull/962) @ `ee9f338` on `main` (mod **0.3.109** / MCP **0.3.116**)

## Goal

`insert`, `take`, `set_recipe` and `get_entity_inventory` called without `name` act on the machine `get_entity` returns for the same aim, including when that machine stands on or beside ore. Aims that are really at a pile, an ore tile, a belt or a pole keep failing, and the error now says what was hit.

## Today on `main`

Paths are under `factorio-api/mod/factogent-api/`.

- All four tools use `entity_inventory.find_entity_target` (`entity_inventory.lua:113-149`; callers `:215`, `:252`, `set_recipe.lua:103`). It picks the nearest machine within 1 tile, then returns nil if any "ground collectible" centre is **as near or nearer** (`:145`).
- "Ground collectible" (`:101-111`) means ore, trees and piles, plus every minable entity without a fuel/input/output inventory: belts, poles, ghosts.
- `get_entity` has its own finder (`get_entity.lua:23-68`) that skips ore, trees and piles, so it finds the machine.
- The veto came from [#319](https://github.com/s1rlon/factogent/issues/319): aiming at a pile must not hit a nearby machine and report `missing items`.

The issue's own explanation (exact-point lookup) is wrong. Integer aims work on clear ground, and passing `name` always works.

Ore sits at every tile centre. A 1x1 or 3x3 machine on ore therefore ties at its exact centre and fails, and a 2x2 drill or furnace fails at every tile centre it covers.

## Approach

One shared scan, two readers.

1. Add `entity_inventory.scan_aim(surface, x, y, name_filter)`. It makes the single `find_entities_filtered` call and returns the nearest entity of each class: `target` (what `get_entity` returns today), `machine`, `building` (minable, no inventory, not ore/tree/pile), `pile` (`item-entity`), and `natural` (`resource` or `tree`).
2. `get_entity.find_target` becomes a thin wrapper returning `.target`. **Its results do not change.** Move `SKIP_TYPES` with it.
3. `find_entity_target` returns `machine, nil` or `nil, blocker`, using the rules below.

| Nearest competitor to the machine | Rule | Change from today |
|---|---|---|
| Belt, pole, ghost, other building | Fails if as near or nearer (`<=`) | None |
| Pile | Fails if as near or nearer (`<=`), even inside the machine's footprint | None (#319) |
| Ore or tree | Fails only if **strictly nearer** and the aim is **outside the machine's tile footprint** | **The fix** |
| Not minable and no inventory (stump, corpse) | Ignored | None |

**Tile footprint:** `floor(bounding_box.left_top)` to `ceil(bounding_box.right_bottom)`, edges included. Do not use the raw `bounding_box` or `selection_box`: a 2x2 furnace's corner aim falls outside both.

### Where writes still differ from `get_entity`

These are deliberate. In the first two rows the write fails; it never lands on a different machine.

| Aim | `get_entity` | Write |
|---|---|---|
| On a pile beside or under a machine | Machine | Fails, names `item-on-ground` |
| On an ore tile or tree outside the machine's footprint | Machine | Fails, names the ore or tree |
| A stump nearer than the machine | Stump | Machine, as today |

### Error text

`no entity` becomes `no entity (nearest: <name>)` when a blocker is known, so the caller can retry with `name`. It keeps the `no entity` prefix, and stays bare when nothing was found.

Name the blocker only if `agent.chunk_visibility` for its chunk is `"visible"` (`agent.lua:259-267`); otherwise return bare `no entity`. Without this gate, a far aim would reveal entities under fog. Use one helper for all four tools. `get_entity`'s own errors do not change.

## Evidence

**API (Factorio 2.1.28 `runtime-api.json`):**

- `LuaSurface.find_entities_filtered`: with `area`, returns entities colliding with that area.
- `LuaEntity.bounding_box`: the collision box at the entity's position, "respecting the current entity orientation".
- `BoundingBox`: carries a third member, `orientation`, when non-zero.
- `LuaEntity.get_fuel_inventory` / `get_output_inventory`: optional returns.
- `LuaEntityPrototype.mineable_properties`: non-optional.

**Planning probe (headless 2.1.28, mod 0.3.109):** I ran a Lua copy of these rules through RCON beside the real `get_entity` and `get_entity_inventory`, over about 55 aims.

- The rules gave the outcomes in the tables above, including for a rotated boiler and a lab.
- Every aim that found a machine before still found the same one.
- Footprint equals `tile_width` x `tile_height` for every fuel, crafter, chest and lab prototype except three crash-site wrecks, where it is one tile larger.

This tested the rules, **not** a mod change. No insert, take or recipe write was run with them.

## In scope

One `fix:` PR, roughly 250-350 net lines, mostly the live test.

- **Mod:** `entity_inventory.lua`, `get_entity.lua`, `set_recipe.lua`; patch bump in `info.json`.
- **MCP:** in `mcp_constants.py`, the `insert`, `take`, `set_recipe` and `get_entity_inventory` descriptions, plus a `SERVER_INFO` patch bump. No schema change.
- **Tests:** `test_offline.py`, `live_tests/test_live_production.py`, and a resource-tile fixture in `live_tests/support.py`.
- **Docs:** `docs/factorio-api.md:134,138`; `factorio-mcp/README.md:89,100,101,109`; new `docs/staging-write-aim-resolution.md` with a `docs/memory.md` row for PM backport.

Read both versions from `main` at implement time. The next values today are mod 0.3.110 and MCP 0.3.117.

## Out of scope

- [#573](https://github.com/s1rlon/factogent/issues/573) (items reported lost on insert).
- [#572](https://github.com/s1rlon/factogent/issues/572) (bare `entity inventory error`).
- Changing what `get_entity` returns. It compares centres, so a belt beside a 3x3 assembler can win an aim inside the assembler. Writes keep failing there and now name the belt. Fixing it would change both tools and needs its own Issue.
- The finders in `mine`, `rotate`/`flip` and `trace_network`.
- Two machines at equal distance: the first one returned wins, as today.

## Player skills

Same PR, how-only, no allowlist change:

- `skill-library/coordinates-and-terrain/SKILL.md` (`:42`, `:80`): any aim on the machine's own tiles works over ore; on `no entity (nearest: X)`, retry with `name`.
- `skill-library/setup-mining-drill/SKILL.md` (`:45`, `:52`) and `skill-library/oil-processing-basics/SKILL.md` (`:60`): same recovery in the `no entity` rows.

## Steps

1. Add the live test first and confirm its ore cases fail on unmodified `main`.
2. Add `scan_aim`, then switch `get_entity.find_target` to it with no behavior change.
3. Apply the rules in `find_entity_target`, then add the error helper and use it at all three call sites.
4. Update the offline guards, descriptions, docs, skills and versions.
5. **Restart Factorio** (mods do not hot-reload) and start a fresh MCP process. Confirm the new `mod_version` with `ping`, then run the live tests.

## What the implementor must prove

**Live**, in one table-driven test, `test_write_aim_matches_get_entity`. Build it on a cleared pad with fixture ore and remove that ore afterwards. Raise `LIVE_TEST_COUNT` (`test_offline.py:7798`, now 80) by one. Every call omits `name`.

| Setup | Aim | Expected |
|---|---|---|
| Chest on ore; chest with ore to the west | Exact centre and both integer corners | `insert` and `take` move items; same `unit_number` as `get_entity` |
| Burner drill (2x2) on ore | Centre, a covered tile centre, a corner | Fuel `insert` succeeds |
| Assembler (3x3) on ore | Centre and an off-centre tile | `set_recipe` succeeds |
| Chest on ore | Centre | `get_entity_inventory` returns the chest |
| Chest beside ore | Centre of the ore tile | `no entity (nearest: iron-ore)`, nothing moved |
| Pile beside a chest | The pile | `no entity (nearest: item-on-ground)`, nothing moved |
| Belt diagonal to a chest | Shared corner | `no entity (nearest: transport-belt)`, nothing moved |
| Any blocked case above | Same aim, with `name` | Succeeds |
| Blocker in a chunk that is not visible | On the blocker | Bare `no entity` |

**Offline.** CI has no Lua runtime, so these are source-text guards and do not prove the rules:

- Both `get_entity` and `find_entity_target` go through `scan_aim`.
- The `ground_d2` assertion (`test_offline.py:4196`) is replaced by one for the pile rule.
- The guard that `get_entity` checks fog before lookup (`:1936-1943`) still passes.
- The error helper calls `chunk_visibility`.

## Done when

- [ ] Every row of the live table passes on 2.1.28, and the PR shows the ore cases failing before the fix.
- [ ] The existing live production tests pass, including `test_get_entity_unified_inspect`, `test_machine_inventory_insert_take_read` and `test_set_recipe_assembler_and_furnace_reject`.
- [ ] Offline CI is green.
- [ ] Docs, skills, tool descriptions, staging page and both versions are updated.
- [ ] The PR body carries the restart note.

## Risks / open questions

- **Exact ties.** The fix relies on ore and machine centres giving equal distances. That held in the probe; the live centre cases guard it.
- **Vehicles.** Cars and trains are not tile-aligned, and `bounding_box` may carry an `orientation`. Their footprint is approximate. The worst case is that an aim at ore right beside a vehicle finds the vehicle, which `get_entity` already does.
- **Crowded aims.** If a second machine's centre is nearer than the one under the aim, over ore, the write still fails. That is safer than writing to the neighbour.
- **Exact-match callers.** Anything comparing the error to exactly `no entity` would miss the longer text. I found none outside tests; re-check with `rg` before the PR.
