---
name: coordinates-and-terrain
description: How to read Factorio coordinates, surfaces, terrain, place-as-center (not NW), odd/even .5 snaps, footprints, collision_box, reach distances, character move speed (+ modifiers), drop_position vs entity position, and endless-map charting/FoW (walk vision / starting chart / radars) via Factorio MCP — for place / move / observe / mine / interact; compose ghost-placement; no goals.
---

# Coordinates and terrain

Shared map geometry: coordinates, surfaces, footprints, ports, reach, move speed, walkability, charting/fog on a practically endless world. Surface-agnostic; planet-unique tiles stay in surface skills. Act only through Factorio MCP.

**Parameters:** `x`,`y` (for `place`, **entity-center aim**, never NW/SW corner; odd buildings prefer `n.5`). Optional `surface` (default `nauvis`; pass `surface` when not on the default; confirm via `get_state`). Optional `name` for footprints.

## When

Need tile aim, clearance, port vs body, stand-off, walk time, walkability, or charted-vs-fog honesty before `place`, `place_tiles`, `move`, `observe`, `inspect_terrain`, `place_preview`, `find_nearest`, `find_patches`, `mine`, `set_recipe`, or machine inventory tools.

## Workflow

### Reach (vanilla character)

Too far → `out of range`; `move` closer, still **off** a place footprint.

| Path | Distance |
|---|---|
| `place` (Euclidean to **center aim**, `build_distance`) | **10** |
| `mine` ore / **trees, rocks** (`resource_reach_distance`) | **≈2.7** |
| `mine` piles / buildings (`reach_distance`) | **10** |
| `pickup_items` (`item_pickup_distance`, no aim) | **≈1** |
| `insert`/`take`/`set_recipe`/`rotate`/`flip` | **10** on the entity surface |
| `get_entity` | 3-tier FoW: `uncharted` fail-closed; charted → static `visibility: "charted"`; visible → full. No hand-reach |
| `get_entity_inventory` (Deprecated) | live-visible only; deny `uncharted` / `not visible` |

Ore/trees/rocks need ≈2.7 to the collision box. Piles: `move` within ≈1 then `pickup_items` (not mine’s 10-tile reach). Aim-within-1 only **picks** the entity; writes still need reach. Aim inside a tile (`.5`). Unnamed `mine`, `rotate` / `flip`, and `trace_network` use the building whose tiles the aim is on, same as `get_entity`. Pass `name` when anything is close. Remote `get_entity` works live-visible; `insert`/`take` still need ≈10. `place_preview` ignores `build_distance`. Multi-tile reach uses the body. Do not invent armor reach. Live `get_state.agent.stats` (`reach_distance` / `resource_reach_distance` / `running_speed_tiles_per_sec`) supersedes the table when present.

### Move speed

`move` pathfinds (no travel teleport). Mid-walk retarget: cancel, ≤2-tile **micro-unstick** to a **pathable start**, re-path. Do not treat mid-walk cancel as a permanent brick.

Base `running_speed` **0.15 tiles/tick** ≈ **9 tiles/s** at 60 UPS (quantize ~8.9). Seconds ≈ tiles/9. Treating 0.15 as tiles/s overestimates ~60×. Settle with `wait(until="move")`. Prefer live `running_speed_tiles_per_sec` when `stats` is present. Mine duration is a mine gate, not walk ETA.

Path tiles: stone brick +30%; **concrete / hazard concrete +40%**; refined +50%. SoT: `get_item` → `move_speed.walking_speed_modifier`. Lay with `place_tiles`. **Exoskeleton**: each powered `exoskeleton-equipment` +30% of base (`move_speed.movement_bonus` 0.3). `move` has no speed arg. Compose `concrete-and-engines`.

### Coordinates and `.5` centers

Map is a **practically endless** grid. Integer lines are tile corners; tile SW `(n,m)` has center `(n+0.5,m+0.5)`. +x east, +y south.

**`place` `x,y` is the entity-center aim**, not the NW/SW corner. Re-read snapped success/`observe` `position`. `place_preview` charted `valid[].x,y` / `snapped_position` are snapped centers — pass them to `place`.

**Odd** dims → prefer **`n.5`** (integer aim typically snaps `+0.5`). **Even** dims → prefer **integer** aims. Character positions are continuous. Aim insert/take/`get_entity` near live `position` or the port; a nearer vehicle/robot/rock/pile can win — pass `name`.

### Surfaces

One `surface` per call (default `nauvis`). Same `(x,y)` elsewhere is a different place. Pass `surface` when not on the default; confirm the agent **is** on that surface via `get_state` / move/place echoes before treating coords as local. Unique terrain → `*-unique-properties` / `space-platform-basics`.

### Footprints and clearance

`get_item` / `observe` (ghosts via `ghost_name`): `tile_width`/`tile_height`, `collision_box`/`selection_box`. Boxes rotate for **cardinal** `direction` only. Never assume 3×3. Occupied tiles from snapped center: `floor(cx-tw/2)..+tw-1`. World NW is clearance-only — **never** the `place` arg. Collision is usually tighter than the tile square; placeability SoT is `place_preview`/`place` (`ghost-placement`).

Clear **every** footprint tile of blocking entities. Ground `type=resource` and `*-stump` are **not** blockers. Remove owned blockers with `mine` (`pickup-placed-entities`). Stand **outside** (`cannot place: character on footprint`). Loose piles usually do not block; successful `place` **vacuums** covered piles into **main**. Preview is placeability-only. `pickup_items` piles you are not covering. Preview green ≠ inventory or reach; ports omitted on fog.

### `drop_position` vs entity `position`

Entity `position` is the snapped body center — not the dump, inserter handoff, or pipe abut.

Mining drills: live `drop_position` is the output port. Three cases, in order:
1. **ground** — drops **one ore** (not a stack), then blocks (`waiting_for_space_in_destination`) until cleared. A **resource tile with no receiver is still this ground case**.
2. **belt** — the belt moves ore off the drop tile so mining continues.
3. **entity** on the drop location (chest, furnace, burner miner) — accepts only with a **free slot**; a **full slot** stalls the source in `waiting_for_space_in_destination`.

`place_preview` `would_drop_on: "ground"` means no catchable receiver; it does **not** prove the tile is free of ore, a pile, or a ghost. After `drop_position` / `would_drop_on`, read sparse charted mining-drill `drop_tile_resource` `{name, amount}` — present means the chute tile is ore. Prefer a resource-free drop tile or cover `drop_position`. Re-read the live port; do not invent offsets from facing (`direction`+`mirroring`). Compose `setup-mining-drill`.

Inserters: `pickup_position` → `drop_position`. Fluids: connection `position` is often inside the footprint; place pipes on `target_position`. Piles: read `stack: {name,count}`. If pile `position` is inside a machine collision → `blocked by entity (<name>)` — `pickup_items` within ≈1, or mine the machine. A cover place may vacuum the drop pile.

### Spatial reads by scale

| Scale | Tools |
|---|---|
| Macro | `find_patches`, `find_nearest`, `ore_patch_details`, `get_factory_overview` |
| Local 2D | `observe_map` (default): `tile_counts`, `~~` water, `##` cliffs, `TT` trees, `RR` rocks, `@@`, `oo` drops, `??` fog. Prefer over deprecated `inspect_terrain` |
| Structured | `observe_counts`, `observe` |
| Entity | `get_entity` (`get_entity_inventory` deprecated) |
| Pre-build | `place_preview` |

### Terrain

Long-range water: `find_nearest` **`water=true`** and/or **`tile=`**. Do **not** use `type=water`. Hit is a water tile, not a pump green. Local: `observe_map` (omit x/y → Clanker; radius default 10 max 16). `inspect_terrain` `walkable` is tile-only. Cliffs are entities (`type=cliff`, usually neutral) — not `name=cliff` / `force=player`. Empty cliffs / no `##` is not a pocket-escape oracle.

Cliff pocket: `unreachable (cliffs)` → at most one **walk escape** to open grass; then re-aim. Bare `unreachable` differs. `move` rejects bad exact goals with sync `invalid destination` (water/cliff/void or living tree/rock/machine centers) — stand **beside** trees/rocks. Long `move` **generates a chunk corridor** (generate, not chart). 1-tile floor: `<1` → `arrived` + `already_there`; `≥1` must path (`PATH_GOAL_RADIUS=0.5`). Displacement: aim ≥1 (often ≥2). After `move`, `wait(until="move")`.

`find_patches` (`kind=resources|water|factory`; omit x/y → character; radius default 256 max 512) compares charted clusters. `find_nearest` is the single hit. Nearby factory clusters → `find_patches(kind=factory)`; whole-surface stalls → `get_factory_overview`. Empty/fog → `move`; never invent terrain.

### Charting / FoW

Uncharted fog is not a map. **Walk vision** ≈ 5×5 chunks (charts and generates; not camera/radar). **Starting chart** ±200 once per save. Later **`radar`** / **`roboport`** chart more.

**3-tier FoW:** `uncharted` — observe empty, map `??`, `get_entity` / `get_entity_inventory` / `insert` / `take` / `set_recipe` deny `uncharted` (including empty tiles). `charted` — static tools work; observe shows static rows with `visibility: "charted"` and omits live status/`belt_contents`/piles/moving units; `get_entity_inventory` → **`not visible`**. `visible` — full live detail. Corridor generate does not chart mid-ray. Chunks 32×32.

**`map_tag`:** in-save bookmarks. `set` needs an **engine-charted** chunk; headless `set` fails `uncharted`; `list`/`delete` work headless. Always-create: move/rename = delete then set. Agent blip protected.

### Compose

Read `get_state` → `observe_map` → `place_preview` + `get_item` → `observe` ports. Move ≥1 when displacing, then `wait`. Place off-pad within ≈10, center aim, re-`observe`. Mine ore ≈2.7; piles/buildings ≈10. Cross-link `setup-mining-drill`, `inserter-mechanics`, `power-poles-and-steam`, `ghost-placement`.

## Errors

| Text | Do |
|---|---|
| `invalid destination` | Water/cliff or blocked stand — `observe_map`+`observe`; stand beside trees/rocks |
| `arrived`+`already_there` | Goal `<1`; re-aim ≥1 if displacing |
| `character on footprint` | `move` off the pad |
| `occupied by <name>` | Blocker overlap — mine owned blockers. **Not** ground ore/`type=resource` |
| `no resource in mining area` | Drill off ore — re-aim onto the patch; do not clear the pad |
| `cannot place: water`/`cliff`/`terrain` / bare | Re-aim; never invent NW-corner aims |
| `out of range` | `move` to ≈2.7 (resource) or ≈10 (place/pile/building); stay off the pad |
| `uncharted` / `not visible` | Explore or bring 5×5 live vision |
| preview green, `place` fails | Preview ignores items, reach, character body |
| empty / no `hit` / no cliffs | Fog or nothing charted — explore |
| `name=cliff` misses | Use `type=cliff` |
| `unreachable (cliffs)` | One walk escape; re-aim open grass. ≠ `stuck (cliffs)` |
| `wedged near <entity>` | Mine the named building or pick an open stand |
| `stuck (tree)` | `mine` the living tree (`chop-tree`) |
| `stuck (rock)` | Detour; no auto-path around rocks |
| `stuck (cliffs)` / `stuck (<prototype>)` | Re-aim / clear that prototype |
| `unreachable` / bare `stuck` | New standable goal. Do **not** treat fog crawl as a 15–30× slow walk — open-leg ≈9 tiles/s |
| ports miss | Re-`observe`; `rotate`/`flip`. Read `get_item` `orientation` before place |
| `blocked by entity` | `pickup_items` ≈1 or mine the covering machine |

No Lua/shell/RCON. No goals.

## Memory

Optional fog-edge notes in `player`/`session1`. Re-read live tools; never trust stored coords. Never write delivery `factogent`.

## Out of scope

Goals. Full machine loops. Ghost/preview deep dive. Surface-unique tiles. Radar craft loops. Armor MCP. Per-entity mine duration.
