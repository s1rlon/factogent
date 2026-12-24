---
name: coordinates-and-terrain
description: How to read Factorio coordinates, surfaces, terrain, place-as-center (not NW), odd/even .5 snaps, footprints, collision_box, reach distances, character move speed (+ modifiers), drop_position vs entity position, and endless-map charting/FoW (walk vision / starting chart / radars) via Factorio MCP — for place / move / observe / mine / interact; compose ghost-placement; no goals.
---

# Coordinates and terrain

Shared **map geometry** how for Factorio MCP: coordinates, surfaces, tiles vs entities, footprints, ports, **reach distances**, **character move speed**, terrain walkability, and charting/fog on a **practically endless** world. Compose before or beside place/move/observe/mine/interact workflows in other skills. Surface-agnostic mechanics; planet-unique tiles stay in surface skills. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `x`, `y` | World coordinates for focus / goal / **`place` entity-center aim** (never footprint NW/SW corner; numbers; odd buildings prefer `n.5`). |
| `surface` | Optional surface name (MCP default `nauvis`). Confirm live via **`get_state`** / tool echoes — never invent planet ids. |
| `name` | Optional entity / place-result id when reading footprint (`get_item` / `observe`). |

## When

Need correct tile aim, clearance, port vs body position, **how far to stand** for `place` / `mine` / interact, **how fast walks take**, walkability, or charted-vs-fog honesty before **`place`**, **`place_tiles`**, **`move`**, **`observe`**, **`inspect_terrain`**, **`place_preview`**, **`find_nearest`**, **`find_patches`**, **`mine`**, **`set_recipe`**, or machine inventory tools.

## Workflow

### Reach distances (vanilla character)

Orphan Clanker is a vanilla **`character`** prototype. Hand actions fail with **`out of range`** when too far — compose **`move`** closer (still **off** a place footprint). Same agent-facing string for every path; different engine knobs:

| Tool / path | Check | Vanilla distance (tiles) |
|---|---|---|
| **`place`** | Euclidean to place aim vs **`build_distance`** (no entity for empty-tile place) | **10** |
| **`mine`** resources (ore / coal / stone / …), trees, rocks | `can_reach_entity` → **`resource_reach_distance`** | **≈2.7** |
| **`mine`** item-on-ground piles, placed buildings | `can_reach_entity` → **`reach_distance`** | **10** |
| **`pickup_items`** (loose ground piles) | Character-centered **`item_pickup_distance`** (no aim; stand next to piles) | **≈1** |
| **`insert`** / **`take`** / **`set_recipe`** / **`rotate`** / **`flip`** | `can_reach_entity` → **`reach_distance`** on the **entity’s surface** | **10** |
| **`get_entity`** | **3-tier FoW (`agent.chunk_visibility`, find-only)** — uncharted → **`uncharted`** (fail closed, checked before the lookup); charted fog → static row only (`visibility: "charted"`); visible → full live payload. **No** hand-reach; **never** spawns; cross-surface OK when visible | live-visible range (deny **`uncharted`** / charted-fog static only) |
| **`get_entity_inventory`** (deprecated — use **`get_entity`**, #771) | **3-tier FoW (`visible` only)** — 5×5 character chunk window or engine live vision; **no** hand-reach; **cross-surface OK** when visible | live-visible range (deny **`uncharted`** / **`not visible`**) |

Notes:

1. **Ore / trees / rocks are short-reach.** Standing ~5–8 tiles from a patch or trunk is fine for **`place`** / **`set_recipe`**, but **`mine`** on `iron-ore` / living trees / rocks still needs **≈2.7** to the collision box — walk next to the tile/trunk (compose **`chop-tree`** for fells).
2. **Ground piles prefer `pickup_items`.** Compose **`move`** so the character is within **≈1** tile (`item_pickup_distance`), then call **`pickup_items`** — do **not** treat mine’s building/pile **`reach_distance` 10** as the F-pickup radius. Prefer this over aiming **`mine`** at piles.
3. **Aim radius ≠ reach (writes).** Tools that resolve “nearest within ≤1 tile” of `(x,y)` (`mine`, `insert`, `take`, `set_recipe`, `rotate`/`flip`, `get_entity`) use that box only to **pick** the entity — writes must still be within the reach row above on that surface. **`get_entity`** uses the same aim box with 3-tier FoW (`uncharted` → **`uncharted`** fail-closed before the lookup; charted fog → static row only; visible → full payload). **`get_entity_inventory`** uses the same aim box but needs the entity’s chunk **live-visible** (`uncharted` → **`uncharted`**, charted fog → **`not visible`**).
4. **Remote read vs walk-to write.** Poll one machine’s full state (layout + live runtime + inventories incl. `module`) with **`get_entity`** anywhere inside live vision (5×5 character window or live engine vision, any surface); poll inventories-only with the deprecated **`get_entity_inventory`**; **`insert`** / **`take`** still need **`move`** into ≈10 on the **entity’s surface**. If **`get_entity_inventory`** returns **`not visible`**, the chunk is charted but fogged — bring live vision (walk into its 5×5 window or illuminate it) rather than assuming the machine vanished.
5. **`place_preview`** does **not** enforce `build_distance` — green ≠ in range.
6. Multi-tile machines: `can_reach_entity` uses the entity body; stand beside the footprint edge, not necessarily within N of the center alone. For **`place`**, distance is to the **center aim**.
7. Do **not** invent armor/research reach bonuses — if live play differs, re-check with **`move`** + retry; these numbers are the unmodded baseline.
8. **Live effective stats (#805) supersede the table when present.** `get_state.agent.stats` carries the agent's live effective `reach_distance` / `resource_reach_distance` / `running_speed_tiles_per_sec` (plus `mining_speed` / `crafting_speed`) — equipment, path tiles, stickers, and force/character modifiers are already composed in. When `stats` is present, gate place/mine/interact stand-off and walk ETAs on those live numbers instead of the vanilla table values; the table stays the fallback when `stats` is absent (no character yet).

### Character move speed

`move` drives the vanilla character with per-tick **`walking_state`** (pathfind + walk; **no travel teleport**). Mid-walk retarget is supported: after cancel the mod ensures a pathable start (≤2-tile **micro-unstick**, not travel). factogent does **not** apply a custom speed multiplier.

| Fact | Value / rule |
|---|---|
| Prototype base | `running_speed` **0.15 tiles/tick** |
| At 60 UPS | **≈ 9 tiles/s** (0.15 × 60). Engine positions quantize to 1/256 tile → effective straight-line ≈ **0.1484375** tiles/tick (~**8.9** tiles/s) |
| Rule of thumb | Straight-line seconds ≈ **euclidean_tiles / 9** (path detours + path accept latency extra). Example: ~45 tiles ≈ **~5 s**, not minutes |
| Live effective speed (#805) | When `get_state.agent.stats` is present, `running_speed_tiles_per_sec` is the **effective** tiles/s (exoskeletons / current tile `walking_speed_modifier` / stickers already composed) — prefer `euclidean_tiles / running_speed_tiles_per_sec` over the ≈9 thumb whenever `stats` is present; the thumb stays the fallback when it is absent |
| Common mistake | Treating **0.15 as tiles/second** overestimates walk time by **~60×** — that is tiles/**tick**, not tiles/s |
| Polling | Always **poll `get_state.agent.position` / `moving` / `last_error`** until settled. Do **not** invent long ETAs. Mine `duration` / `duration_ticks` / `remaining_ticks` are **mine gates**, not walk ETA |

**What multiplies / changes walk speed** (vanilla; stack with the base):

| Modifier | Effect |
|---|---|
| **Path tiles** (`walking_speed_modifier`) | **Stone brick +30%**; **concrete / hazard concrete +40%**; **refined concrete / refined hazard +50%**. Natural dirt/grass ≈ baseline (modifier 1). Live prototype SoT: **`get_item` → `move_speed.walking_speed_modifier`** (tile items) / **`observe` tile-ghost `move_speed`**; live floor names via **`inspect_terrain`** — do not invent planet tile speeds. Lay walkways with **`place_tiles`** (tile rectangle ≤100 within build reach; #914). |
| **Exoskeleton** equipment | Each powered **`exoskeleton-equipment`** in armor adds **+30% of base** (stackable). Needs armor equipment grid + electricity in that grid; unpowered / drained → no bonus. Catalog: **`get_item` → `move_speed.movement_bonus`** (vanilla `0.3`). |
| Other engine effects | Force/character running-speed bonuses, combat/shooting slowdowns, stickers, vehicles (different entity) — do **not** invent MCP-only knobs. |
| Not a speed tool | **`move`** has no speed arg; there is **no** MCP “equip armor / toggle exo” surface yet — craft path tiles via item skills and lay them with **`place_tiles`** (#914); do not invent equip tools. |

Compose **`concrete-and-engines`** to craft `concrete` items; lay walkways and **`landfill`** water crossings with **`place_tiles`** (tile rectangle, ≤100 tiles, within build reach — #914). Prefer poll-until-arrived over forecasting exo/path combinations.

### Coordinates and `.5` centers

1. The map is a **tile grid** that is **practically endless** (no playable hard edge; chunks generate outward as needed). Integer lines are tile **corners**; the center of the tile whose southwest corner is `(n, m)` is **`(n + 0.5, m + 0.5)`**.
2. **`place` `x,y` is the entity-center aim** (pre-snap). It is **not** the footprint’s NW/SW corner and not “south-west tile of the pad.” Guessing a corner as the place arg puts the **body** on that corner and shifts the whole footprint.
3. Most buildings are **grid-aligned**. The engine **snaps** the aim onto the building grid; after place, **`observe`** / place success **`position`** is the snapped **center** — always re-read it (do not assume it equals the request). **`place_preview`** now echoes the snap itself: charted rows carry **`snapped_position`** + world **`bounding_box`**, and scan **`valid[].x, y` are the snapped build centres** (#733) — pass a row's `{x,y,direction}` straight to `place` and it lands on that center.
4. **Odd** `tile_width` / `tile_height` → prefer aim **`n.5`**; center lands on a **tile center**. An integer aim still works but typically snaps by **`+0.5,+0.5`** to `.5` (e.g. place `(36,20)` → `(36.5,20.5)` for a 3×3). **Even** dims → prefer **integer** aims; center sits on a **tile edge / transition**. A `.5` even aim snaps to a neighboring **integer** center (e.g. `(30.5,20.5)` → `(31,21)` for a 2×2). Read live dims — do not invent.
5. Character / vehicle / many non-building entities are **not** forced to `.5`. Poll **`get_state.agent.position`** as continuous world coords. Path arrival is “close enough” (`move` path radii), not “exactly on a tile center.”
6. Aim tools that resolve “nearest within ≤1 tile” (`mine`, `insert`, `take`, `get_entity_inventory`, `set_recipe`) at a point **near** the entity — prefer the live **`position`** from **`observe`**, or the port you care about when that is the target (see ports below).

### Surfaces

1. Every MCP world call is on one **`surface`** (default **`nauvis`**). Same `(x,y)` on another surface is a different place.
2. Pass `surface` when not on the default; confirm the agent is on that surface via **`get_state`** / move/place echoes before treating coords as local.
3. Surface-unique terrain (lava, oilsand, ice platform, space foundation, …) → compose the matching `*-unique-properties` / `space-platform-basics` skill for *what* those tiles mean; this skill owns the shared coordinate/charting mechanics only.

### Entity → tile mapping and collision footprints

1. **`get_item`** `name=<item>` when `place_result` is set → read **`tile_width`** / **`tile_height`**, and when present **`collision_box`** / **`selection_box`** (`left_top` / `right_bottom` relative to center) for actual clearance extents — tile ints alone understate the inset box. Same tile dims + boxes appear on **`observe`** entity rows, including **construction ghosts** (inner prototype via `ghost_name`). Observe boxes rotate for **cardinal** live `direction` only; diagonal/16-way leave north-reference; **mirroring not applied**. Never assume “everything is 3×3”; never invent box numbers when live fields exist.
2. Footprint is the integer tile rectangle the building occupies for placement/clearance. From a live snapped center `(cx,cy)` and dims `tw`×`th`: occupied tiles are **`floor(cx - tw/2) .. floor(cx - tw/2) + tw - 1`** (same for `y` / `th`). The world-space NW of that rectangle is approximately `(cx - tw/2, cy - th/2)` — use it only to reason about clearance, **never** as the `place` argument.
3. **Collision** boxes are usually **stricter** than the full tile square (small border so the character can slip beside buildings). **Read** live `collision_box`/`selection_box` for stand-off; engine placeability SoT is still **`place_preview`** / **`place`** (`cannot place`). Full ghost vs preview vs reach model: **`ghost-placement`**.
4. Clearance: **`observe`** the planned rectangle; ensure overlapping tiles are free of **blocking** entities (living trees, rocks, machines, belts, poles, pipes, …). Multi-tile machines need every tile of the footprint clear — aiming the center alone is not enough if a corner is blocked. Ground **`type=resource`** ore patches (and felled-tree `*-stump` **`type=corpse`** remnants — **`chop-tree`**) are **not** blockers — buildings may sit on resource tiles; **`place`** / **`place_preview`** can succeed on that pad. Construction **`entity-ghost`** rows are unfinished markers (`ghost`/`ghost_name`) — not place verify. To remove a **placed** blocker you own, **`mine`** it (expected pickup/deconstruct — belts, inserters, poles, pipes, machines, …; see **`pickup-placed-entities`**), then re-`place` if rearranging. Do **not** invent a separate deconstruct tool. **Stand outside** the footprint when placing (character on the pad → **`cannot place: character on footprint`** even when preview looks green).
5. **Loose piles vs `place`:** **item-on-ground** piles are usually **not** place blockers (`place_preview` / `place` can succeed on that tile). On **successful** **`place`**, piles inside the new footprint’s engine collision are vacuumed into character **main** (inventory-full leaves remainder on the ground). **`place_preview`** stays placeability-only — green over piles ≠ inventory delta. Use **`pickup_items`** for intentional F-collect, leftovers, and piles you are **not** covering with this stamp (or under an **existing** machine → `#575` cover-reject).
6. **`place_preview`** (charted-only) → green-box / `valid[]` sites for a `name` around a focus (placement-preview "ghost," not an observe `entity-ghost`). Green ≠ inventory held and ≠ build reach (`out of range`). **Scan `valid[{x,y,direction}]` rows are snapped build centres (#733)** — pass a row straight to `place` (it lands on that center); each charted row also carries **`snapped_position`** + world **`bounding_box`** and projected ports (`drop_position`/`would_drop_on`, `pickup_position`/`would_pickup_from`, `fluid_ports`, drill `would_cover_resources`) — all **omitted on fog/uncharted** (no fog oracle). Optional **`cover_tile` / `drop_at`** `{x,y}` filters keep scan candidates whose box covers a tile / whose projected drop tile matches (e.g. a furnace site catching a drill's `drop_position`). After **`place`**, trust the returned / **`observe`** `position`. Then **`move`** in range (off the pad) and **`place`**.

### `drop_position` vs entity `position`

1. Entity **`position`** is the body’s grid center (after snap). It is **not** automatically the ore dump, inserter handoff, or pipe abut.
2. Mining drills: live **`drop_position`** from **`observe`** is the **output port** — ore hits the **ground** or a covering collector (**chest**, **furnace**, **belt**, …). Orient / place so that port lands on the intended tile; verify after place — do **not** invent offsets from facing alone (`direction` + `mirroring` together).
3. Inserters: live **`pickup_position` → `drop_position`** is the from→to handoff. Confirm with **`observe`** after **`place`**.
4. Fluids: connection **`position`** is often **inside** the footprint; place pipes on **`target_position`** (abut) when present — compose `fluid-pipe-networks` / `power-poles-and-steam`.
5. Ground piles and drill stalls: prefer **`pickup_items`** at the **drop** tile (compose **`move`** into ≈1); hand-`mine` adjacent uncovered resource only when needed. Before **`mine`** on a ground pile: read pile **`stack: {name, count}`** from **`observe`**; if pile **`position`** falls inside a nearby machine’s absolute collision → sync **`blocked by entity (<name>)`** — do **not** mine; **`move`** into ≈1 tile and **`pickup_items`**, or intentionally pick up the machine via **`pickup-placed-entities`** (`name=<machine>`). Placing a cover **on** the drop pile may vacuum that covered pad into **main**; still use **`pickup_items`** for piles you are **not** stamping over.

### Spatial read tools by scale

Choose the cheapest spatial read for the scale you need (all charted/FoW-honest):

| Scale | Tool(s) | Use for |
|---|---|---|
| **Macro** | **`find_patches`**, **`find_nearest`**, **`ore_patch_details`**, **`get_factory_overview`** | Survey all charted ore/water/factory clusters, locate the nearest charted match, flood-fill one ore patch (`total_amount`, `row_runs`), or read whole-surface functional zones (`machines` + sparse `recipes`/`problems`/tags; `recipe`/`entity`/`status` filters — #822) |
| **Local 2D** | **`observe_map`** *(default)* | 2D charted ASCII grid with `x`/`y` rulers, **`tile_counts`** (top-24 charted tile prototype names, empty on fog), water `~~`, cliffs `##`, ore, trees/rocks, footprints, orientations, `@@` agent, uncovered `oo` drill drops, and `??` fog — **call before building, routing, laying out belts/pipes/drills, or checking water/cliffs**. Replaces deprecated **`inspect_terrain`** |
| **Local structured** | **`observe_counts`**, **`observe`** | Cheap area tallies/status (`observe_counts`) or filtered, paginated entity/port/fluidbox/belt detail (`observe`) |
| **Single entity** | **`get_entity`** | Full layout + live runtime + inventories incl. `module` (`get_entity_inventory` deprecated) |
| **Pre-build** | **`place_preview`** | Charted-only engine `can_place_entity` green-box scan + projected ports (`snapped_position`, `would_drop_on`, `cover_tile`/`drop_at`) |

### Terrain (walk / water / cliffs)

1. **Long-range water / tile search** — **`find_nearest`** with **`water=true`** and/or **`tile=`** (exact prototype). Charted-only; omit `hit` → explore and retry. Do **not** use entity **`type=water`**. Hit is a water **tile**, not an offshore-pump green — refine with local **`observe_map`** / **`place_preview`**.
2. Prefer **`observe_map`** (omit `x`/`y` to center on Clanker, or pass `x`,`y`, optional `radius` default 10 max 16, `surface`) for **local** 2D terrain layout, water `~~`, blocked `xx`, cliffs `##`, trees `TT`, rocks `RR`, and **`tile_counts`** (top-24 charted tile prototype counts sorted by count desc / name asc; empty `{}` on uncharted fog — zero fog leakage). **`inspect_terrain`** is **deprecated** in favor of `observe_map` (still functional for `walkable`/`blocked` tile-only tallies and `flags.cliff` / capped `cliffs[{x,y,name}]`). Do **not** probe **`move`** as the primary water/cliff oracle.
3. **Cliffs are entities** (`type=cliff`, many `cliff-*` prototypes, usually **neutral**) — not tiles named `"cliff"`. Prefer **`observe_map`** (`##` cliff tiles) and/or **`observe` / `observe_counts` / `find_nearest` with `type=cliff`** (not `name=cliff`; do **not** `force=player`). Compose `observe_map` / `observe` **before** long **`move`** hops near cliff bands. Empty `cliffs` / `flags.cliff=false` (or no `##` on `observe_map`) means no charted cliffs in the radius — it is **not** an escape oracle once already pocketed.
4. **Cliff pocket / enclosure:** if already inside a cliff band, poll **`last_error`**. Async **`unreachable (cliffs)`** means local cliff enclosure — expect **at most one** automatic **walk** escape toward an open standable tile outside the local cliff cluster (no travel teleport). After escape or named fail, **re-aim** to charted open grass (prefer backtrack along entry); do **not** spam N/S/E/W through the band. Bare **`unreachable`** (no cliffs nearby) is a different fail. Empty `cliffs` on a later inspect still does not invent an exit.
5. **`move`** validates the **exact goal** (ensures the goal chunk is generated with FoW frontier expand, then player-standable in a tight radius — entity collision via `find_non_colliding_position`, not tile flags alone). Bad goals → sync **`invalid destination`** (water/cliff/void **or** occupied by living **trees / rocks / machines** — no path started). **`inspect_terrain` `walkable`/`blocked` are tile-only** — grass under a tree can stay `walkable=true` while the tree center still rejects `move`. Do **not** use an entity’s **`position` center** as a stand goal for living trees/rocks; stand **beside** within the right reach (chop → **`chop-tree`**). Prefer **`observe_map`** (shows water `~~`, cliffs `##`, trees `TT`, rocks `RR`, and buildings in one 2D view) + **`observe`** for entity blockers, then pick a clear standable neighbor. Does **not** hard-wall at the initial gen pad (~±224). Before pathing, long **`move`** legs also **generate a chunk corridor** from the character to the goal (Bresenham + small lateral radius) so **mission-scale fog** (~1000 tiles / multi-chunk gaps) can obtain a path — that is **generate**, not chart: do **not** treat a far goal as “explored.” Re-issuing **`move`** mid-walk cancels the in-flight path, micro-unsticks the start if needed, then re-paths — do **not** treat cancel as a permanent brick.
6. **1-tile floor (#508 / #633):** Euclidean distance **`<1`** → sync **`arrived`** + **`reason=already_there`** (optional `distance`; no path / no micro-walk). Distance **`≥1`** (including exactly 1.0) **must path** — poll until settled; expect settle within a tight stop (`PATH_GOAL_RADIUS=0.5`), not ~1–2 tiles short. For **displacement** (step off footprint, clear pad), aim an integer stand tile **≥1** (often ≥2 / past half-footprint) away — do **not** issue sub-1 nudges hoping for motion. Keep cancel micro-unstick + ≈9 tiles/s + poll discipline.
7. Poll **`get_state.agent.position`** / `moving` / `last_error` until settled after a valid **`move`**. Use the **≈9 tiles/s** thumb above only to avoid absurd waits — never skip polling; path tiles / exos change the real rate. Immediate async **`unreachable`** with **zero displacement** on long fog should be rare after corridor generate — still poll `last_error`; water/cliff exact goals remain sync **`invalid destination`**.
8. **Macro patch survey** — **`find_patches`** clusters **all** charted ore patches / water bodies / player factory clusters in one read-only call (`kind=resources|water|factory`; omit `x`/`y` → origin on the character; `resource_name` filter for `kind=resources`; `max_radius` default 256, max 512; `limit` clusters default 20, max 30). Per cluster: `bbox` / `centroid` / `nearest_tile` / `distance` / 8-way `bearing` (resources add `name` / `total_amount` / `tile_count`; factory rows add `entity_count` / `top_entities` top-5 and **static layout only** — no live link fields, lazy wiring). Charted-only per chunk (`agent.is_chunk_explored` before every engine query; uncharted strictly hidden; `charted_chunks_scanned` / `scan_truncated` observable). Use to **compare** several patches (size/richness/distance/bearing) or locate shores / factory zones; **`find_nearest`** stays the single-hit tool and `observe` the local detail; empty clusters / fog → explore with **`move`**, never invent terrain. **When-to-use (#822):** `find_patches(kind=factory)` = charted coarse **geographic** survey (radius-capped, per-chunk FoW gate); **`get_factory_overview`** = **whole-surface functional** overview — player-force buildings clustered into zones with `machines` + sparse `recipes`/`problems` (12 non-healthy `entity_status` names)/nearby chart `tags`, `recipe`/`entity`/`status` filters, `cluster_radius` 8–128 (default 28). Self-knowledge scan (player-built entities only) → **no per-chunk FoW gating**, never spawns; caps `ENTITY_SCAN_CAP=5000` / `ZONES_CAP=40` / totals top-24 → truncated flags. Local/nearby clusters → `find_patches`; whole-surface "where am I making X / which sub-factory is stalled" → `get_factory_overview`; `get_state.surfaces` lists surfaces + player building counts.

### Charting / fog of war

1. The world is **practically unbounded**, but **fog of war / charted area only reveals what has been explored**. Uncharted fog is not a map of distant ore, water, or build sites — do not invent terrain beyond the charted set.
2. **What reveals chart** (how Factorio lifts fog; not goals):
   - **Walk vision** — orphan Clanker continuous reveal: roughly a **5×5 chunk** window (**160×160** tiles) centered on the character’s current chunk as it exists/moves — **charts and generates** that footprint as FoW expands (like a character; frontier grows with walk). Approximate vanilla character vision, **not** camera zoom or radar hacks. Farther fog needs **`move`** (or other reveal below).
   - **Starting chart** — once per save, freeplay-style **±200** tile reveal around spawn at orphan bootstrap/ensure; **separate** from ongoing walk vision (not a permanent ±200 walk box; does not replace the 5×5 continuous window).
   - **Radars / roboports (later)** — placed/powered **`radar`** and **`roboport`** entities chart additional force area once unlocked/built (usual FoW clearers beyond walk vision); early play relies on walk (+ starting chart), not radar coverage.
3. **Unified 3-tier visibility (`uncharted` / `charted` / `visible`):**
   - **`uncharted`** (unexplored black fog) — `observe` / `observe_counts` return empty (`matched: 0`, no entities/resources); `observe_map` renders `??` with empty `tile_counts` (`{}`) and `legend: []`; `inspect_terrain` (deprecated) / `place_preview` / `find_nearest` / `find_patches` skip uncharted chunks; `get_entity` denies with **`uncharted`** (fail closed — checked **before** the entity lookup, never reveals existence); `get_entity_inventory` denies with **`uncharted`**. Explore with **`move`** (or clear fog).
   - **`charted`** (mapped-fog, previously explored, no live vision) — static tools (`observe_map` static layer + `tile_counts`, `place_preview`, `find_nearest`, `find_patches`, deprecated `inspect_terrain`) work; `observe` / `observe_counts` show **resources and static entities only** (buildings/ghosts, trees/rocks/cliffs, static enemy spawners/turrets) with **`visibility: "charted"`** and static layout fields, while **omitting** live `status`, `health_ratio`, `belt_contents`, live fluid `name`/`amount`, ground `item-entity` piles, moving non-player units, and `status_counts` (and `status=` filter matches); `get_entity` returns the **static row only** (`visibility: "charted"` — no inventories / live runtime; moving non-player units + ground piles hidden); `get_entity_inventory` denies with **`not visible`**.
   - **`visible`** (live vision: Clanker's **5×5 chunk** window or engine live vision) — `observe` / `observe_counts` omit `visibility` and return full live state + `status_counts`; `observe_map` adds `**` piles, uncovered `oo` drill drops, live `status`, and `drop_target`; `get_entity` returns the full live payload (layout + runtime + inventories incl. `module` + `module_slots`) without hand-reach (including cross-surface when visibly illuminated); `get_entity_inventory` succeeds without hand-reach (including cross-surface when visibly illuminated).
   Corridor **generate** for pathing does **not** auto-explore mid-corridor tiles — `observe_map` / `observe` / `inspect_terrain` at an unwalked mid-ray stay empty/uncharted until vision reveals them.
4. Chunks are **32×32** tiles. Minimap paint for human observers can lag headless chart bookkeeping — tool Done uses explored/visibility bookkeeping, not spectator pixels.
5. **Persistent map bookmarks — `map_tag`** (how-only, surface-agnostic: chart tags work on every surface via `surface=`): named bookmarks stored **in the save file itself** (`set`/`delete`/`list` — `"Iron Smelting"`, `"Main Bus"`, `"Oil Outpost"`); visible to human spectators on the Factorio map and stable across sessions without `ai-memory`. `set` requires an **engine-charted** chunk (`force.is_chunk_charted` — the official `add_chart_tag` rule; uncharted → `uncharted`, never charts fog). Headless forces with zero players never complete the engine chart scan (#468), so headless `set` fails `uncharted` — it needs a connected client (join-and-watch); **`list`/`delete` are save reads and work headless**. Text required (trimmed, ≤80 UTF-8 bytes), optional `icon` (item/fluid/virtual-signal prototype name). **Always-create:** repeated `set` yields duplicate tags — **move/rename = `delete` then `set`** (no upsert API). `list` returns tag_number-ascending rows (agent blip excluded, capped 100 → `truncated`); `delete` refuses the agent blip (`cannot delete agent tag`). Which tool: **`observe_map`** / **`find_patches`** read what/where is charted; **`map_tag`** remembers named places.

### Compose for place / move / observe

1. **Read** — `get_state` (agent position / surface) → **`observe_map`** (default local 2D view: charted ASCII grid with aligned `x`/`y` rulers, **`tile_counts`** top-24 charted tile names, water `~~`, cliffs `##`, ore edges, multi-tile footprints, `@@` agent, uncovered `oo` drill drops, and `??` fog; omit `x`/`y` to center on the character; default `radius=10`, max `16`; prefer over deprecated `inspect_terrain`) → **`place_preview`** (charted green-box) and **`get_item`** footprint → **`observe`** for full entity/port fields (walk into the 5×5 window when `visibility: "charted"` hides live status/belts/piles/`oo`).
2. **Move** — standable charted goal **≥1** away when displacement is the intent → `move` → poll position (≈9 tiles/s base; path/exo modifiers above). Sub-1 aims may sync `arrived`/`already_there` with no motion.
3. **Place** — stand off the footprint, within **build distance ≈10** → `place` with **center** aim (odd prefer `.5`, even prefer integer) → re-`observe` snapped `position`, `direction`/`mirroring`, ports, footprint tiles from that center. Successful **`place`** vacuums loose piles inside the new footprint into **main**; use **`pickup_items`** for piles outside the stamp or leftovers.
4. **Mine / interact** — resources / trees / rocks within **≈2.7**; piles / buildings / `set_recipe` / insert-take within **≈10** (table above). Poll one machine's full state with remote **`get_entity`** (or inventories-only with the deprecated **`get_entity_inventory`**) when live-visible.
5. Cross-link machine procedures (`setup-mining-drill`, `inserter-mechanics`, `power-poles-and-steam`, …) without restating their full loops here.

## Errors

| MCP / mod text | What to do |
|---|---|
| `invalid destination` | Water/cliff/void **or** entity-blocked stand (living tree/rock/machine center, …) — **`inspect_terrain`** for tiles + **`observe`** for blockers; stand **beside** trees/rocks, not on their centers; do not keep probing `move` |
| `arrived` + `reason=already_there` | Goal was **`<1`** tile — no walk started; if you needed displacement, re-aim an integer stand **≥1** (often ≥2) away |
| `cannot place: character on footprint` | Character collides with the pad — **`move`** off the footprint (still within build ≈10; aim ≥1 away); retry `place` / check single-point **`place_preview`** `reason` |
| `cannot place: occupied by <name>` | Living tree / rock / machine / belt / pole / pipe (etc.) overlaps — re-`observe`; **`mine`** owned blockers or re-aim clear tiles. **Not** ground ore / `type=resource` — ore under a pad is normal; do **not** mine the patch to clear a place fail |
| `cannot place: water` / `cliff` / `terrain` | Bad land / coast — **`inspect_terrain`** + re-aim; do not blind-probe |
| `cannot place` (bare) | Unclassified engine reject (fluid-mix, offshore wrong-edge, …) — re-`observe` / **`place_preview`**; never invent clearance or NW-corner aims |
| `out of range` | **`move`** within the right distance (**≈2.7** for resource / tree / rock `mine`; **≈10** for place / pile / building / insert-take / `set_recipe` / rotate) — still **outside** a place footprint; retry. Place path uses **`build_distance`** — see **`ghost-placement`**. Not the right fix for fogged **`get_entity_inventory`**. |
| `uncharted` | **`get_entity`** / **`get_entity_inventory`** target chunk is unexplored FoW — explore with **`move`**, or clear fog with vision first |
| `not visible` | **`get_entity_inventory`** target chunk is charted map-fog without live vision — bring live vision (`move` into its 5×5 chunk window or illuminate it), then retry |
| `place_preview` green but `place` fails | Preview ignores inventory, reach, and the character body — gather items, move closer but **off** the pad; re-read snapped place/`observe` position after a successful place |
| empty `inspect_terrain` / no `find_nearest` `hit` | Fog or nothing charted — **`move`** to explore; not an invented resource |
| `flags.cliff=false` / omitted `cliffs` | No charted cliff entities in radius — not a pocket-escape signal; re-inspect after exploring cliff bands |
| empty observe/`find_nearest` with `name=cliff` or `force=player` | Use **`type=cliff`** and omit force (cliffs are usually neutral) |
| `unreachable (cliffs)` (async on `get_state`) | Cliff enclosure — wait for optional one walk escape, then re-aim to charted **open** grass (prefer backtrack); do **not** spam N/S/E/W through the band; empty `cliffs` is not an escape oracle. Distinct from stuck-gate **`stuck (cliffs)`**. |
| `unreachable (wedged near <entity>)` (async on `get_state`) | Wedged in a narrow gap next to a local building/blocker (#949) — the mod already tried one ≤2-tile micro-unstick + repath and is still boxed in; **`mine`** the named nearby building (e.g. pole/pipe) via **`pickup-placed-entities`** or pick an open stand, then re-issue **`move`**. |
| `stuck (tree)` (async; optional prototype suffix) | Walk progress timed out in a living-tree pocket — **`observe`** + **`mine`** the colliding living tree (compose **`chop-tree`**), then re-`move`. Not a mine-duration or speed bug. |
| `stuck (rock)` (async; optional prototype suffix) | Walk timed out against a rock — pick an intermediate waypoint / `observe` detour around the rock; do **not** expect auto-path around rocks. |
| `stuck (cliffs)` (async) | Stuck-gate named a nearby cliff collider — compose cliff inspect / path-fail **`unreachable (cliffs)`** escape how already on tip; re-aim open grass. Not the same token as path-fail. |
| `stuck (<prototype>)` (async) | Other colliding entity named — `observe` that prototype; clear or detour, then re-`move`. |
| `unreachable` / bare `stuck` (async on `get_state`) | Path failed after accept (non-cliff, no local blocker) **or** stuck with no nearby named collider — re-inspect terrain, pick another **standable** goal and re-issue **`move`** (should not stay bricked after mid-walk retarget or cliff escape; long fog should usually walk after corridor generate — zero-displacement immediate bare `unreachable` is a bug/regression); keep polling `last_error`. Do **not** treat fog crawl as a 15–30× slow walk — open-leg rate stays ≈9 tiles/s. |
| ports miss after place | Wrong facing/tile — re-`observe` live `drop_position` / `pickup_position` / fluidboxes; MCP **`rotate`** / **`flip`** then re-`observe` when the engine allows (prefer over re-place). Before the next place, read **`get_item` → `orientation`** (`fluid_ports_by_direction` / `inserter` / `belt`) so `place.direction` is chosen correctly — some entities (e.g. steam-engine) cannot reorient after place |
| `blocked by entity (…)` | Pile/resource sits under a covering player-force building — re-`observe`; **`move`** into ≈1 tile and **`pickup_items`**, or intentionally mine the machine via **`pickup-placed-entities`** (`name=<machine>`) |

No Lua, shell, or raw RCON. No goals / next milestones.

## Memory

Optional: note a bad tile or fog edge in player ai-memory (`player` / `session1`). Always re-read live **`get_state` / `observe` / `inspect_terrain`** — never trust stored coordinates as truth. Never write into delivery `factogent`.

## Out of scope

Goals / where to expand next (SI / `goal-stack`). Full machine loops (miner, inserter, steam, belts, …). Construction-ghost vs place_preview deep dive (**`ghost-placement`**). Surface-unique tile meanings beyond shared geometry. Radar/roboport craft/place loops (name them as FoW clearers only). Armor equip / exo MCP (none yet). Per-entity mining duration / loot. Exact diagonal quantize math beyond the ≈9 tiles/s thumb.
