---
name: coordinates-and-terrain
description: How to read Factorio coordinates, surfaces, terrain, place-as-center (not NW), odd/even .5 snaps, footprints, drop_position vs entity position, and charting/FoW via Factorio MCP — for place / move / observe; no goals.
---

# Coordinates and terrain

Shared **map geometry** how for Factorio MCP: coordinates, surfaces, tiles vs entities, footprints, ports, terrain walkability, and charting/fog. Compose before or beside place/move/observe workflows in other skills. Surface-agnostic mechanics; planet-unique tiles stay in surface skills. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `x`, `y` | World coordinates for focus / goal / **`place` entity-center aim** (never footprint NW/SW corner; numbers; odd buildings prefer `n.5`). |
| `surface` | Optional surface name (MCP default `nauvis`). Confirm live via **`get_state`** / tool echoes — never invent planet ids. |
| `name` | Optional entity / place-result id when reading footprint (`get_item` / `observe`). |

## When

Need correct tile aim, clearance, port vs body position, walkability, or charted-vs-fog honesty before **`place`**, **`move`**, **`observe`**, **`inspect_terrain`**, **`place_preview`**, or **`find_nearest`**.

## Workflow

### Coordinates and `.5` centers

1. The map is a **tile grid**. Integer lines are tile **corners**; the center of the tile whose southwest corner is `(n, m)` is **`(n + 0.5, m + 0.5)`**.
2. **`place` `x,y` is the entity-center aim** (pre-snap). It is **not** the footprint’s NW/SW corner and not “south-west tile of the pad.” Guessing a corner as the place arg puts the **body** on that corner and shifts the whole footprint.
3. Most buildings are **grid-aligned**. The engine **snaps** the aim onto the building grid; after place, **`observe`** / place success **`position`** is the snapped **center** — always re-read it (do not assume it equals the request or a `place_preview` `valid[]` row).
4. **Odd** `tile_width` / `tile_height` → prefer aim **`n.5`**; center lands on a **tile center**. An integer aim still works but typically snaps by **`+0.5,+0.5`** to `.5` (e.g. place `(36,20)` → `(36.5,20.5)` for a 3×3). **Even** dims → prefer **integer** aims; center sits on a **tile edge / transition**. A `.5` even aim snaps to a neighboring **integer** center (e.g. `(30.5,20.5)` → `(31,21)` for a 2×2). Read live dims — do not invent.
5. Character / vehicle / many non-building entities are **not** forced to `.5`. Poll **`get_state.agent.position`** as continuous world coords. Path arrival is “close enough” (`move` path radii), not “exactly on a tile center.”
6. Aim tools that resolve “nearest within ≤1 tile” (`mine`, `insert`, `take`, `get_entity_inventory`, `set_recipe`) at a point **near** the entity — prefer the live **`position`** from **`observe`**, or the port you care about when that is the target (see ports below).

### Surfaces

1. Every MCP world call is on one **`surface`** (default **`nauvis`**). Same `(x,y)` on another surface is a different place.
2. Pass `surface` when not on the default; confirm the agent is on that surface via **`get_state`** / move/place echoes before treating coords as local.
3. Surface-unique terrain (lava, oilsand, ice platform, space foundation, …) → compose the matching `*-unique-properties` / `space-platform-basics` skill for *what* those tiles mean; this skill owns the shared coordinate/charting mechanics only.

### Entity → tile mapping and collision footprints

1. **`get_item`** `name=<item>` when `place_result` is set → read **`tile_width`** / **`tile_height`**, and when present **`collision_box`** / **`selection_box`** (`left_top` / `right_bottom` relative to center) for actual clearance extents — tile ints alone can understate the box. Same tile dims + boxes appear on **`observe`** entity rows (observe boxes rotate for **cardinal** live `direction` only; diagonal/16-way leave north-reference; **mirroring not applied**). Never assume “everything is 3×3.”
2. Footprint is the integer tile rectangle the building occupies for placement/clearance. From a live snapped center `(cx,cy)` and dims `tw`×`th`: occupied tiles are **`floor(cx - tw/2) .. floor(cx - tw/2) + tw - 1`** (same for `y` / `th`). The world-space NW of that rectangle is approximately `(cx - tw/2, cy - th/2)` — use it only to reason about clearance, **never** as the `place` argument.
3. **Collision** is stricter than the full tile square (buildings leave a small border so the character can slip beside them) — do not invent `collision_box` math; treat live footprint + **`place_preview`** / **`cannot place`** as SoT.
4. Clearance: **`observe`** the planned rectangle; ensure overlapping tiles are free of **blocking** entities (living trees, rocks, machines, belts, poles, pipes, …). Multi-tile machines need every tile of the footprint clear — aiming the center alone is not enough if a corner is blocked. Felled-tree `*-stump` **`type=corpse`** remnants (**`chop-tree`**) are **not** blockers — **`place`** / **`place_preview`** can succeed on that tile. To remove a **placed** blocker you own, **`mine`** it (expected pickup/deconstruct — belts, inserters, poles, pipes, machines, …; see **`pickup-placed-entities`**), then re-`place` if rearranging. Do **not** invent a separate deconstruct tool. **Stand outside** the footprint when placing (character on the pad → `cannot place` even when preview looks green).
5. **`place_preview`** (charted-only) → green-box / `valid[]` sites for a `name` around a focus. Green ≠ inventory held and ≠ build reach. Scan **`valid[{x,y,direction}]` often uses an integer lattice** even for odd buildings — those coords are **pre-snap aims**, not guaranteed final entity centers. After **`place`**, trust the returned / **`observe`** `position` (odd may be `.5`). Then **`move`** in range (off the pad) and **`place`**.

### `drop_position` vs entity `position`

1. Entity **`position`** is the body’s grid center (after snap). It is **not** automatically the ore dump, inserter handoff, or pipe abut.
2. Mining drills: live **`drop_position`** from **`observe`** is where ore hits the ground / collector. Orient / place so that port lands on the intended tile; verify after place — do **not** invent offsets from facing alone (`direction` + `mirroring` together).
3. Inserters: live **`pickup_position` → `drop_position`** is the from→to handoff. Confirm with **`observe`** after **`place`**.
4. Fluids: connection **`position`** is often **inside** the footprint; place pipes on **`target_position`** (abut) when present — compose `fluid-pipe-networks` / `power-poles-and-steam`.
5. Ground piles and drill stalls: mine / collect at the **drop** tile (or adjacent uncovered resource), **never** invent mining under a covering building footprint (that selects the machine — intentional machine pickup is **`pickup-placed-entities`**, not ore mining).

### Terrain (walk / water / cliffs)

1. Prefer **`inspect_terrain`** `x,y` (optional `radius`, `surface`) for tile names, **`walkable`/`blocked`**, and cheap **`flags.water` / `flags.cliff`**. Do **not** probe **`move`** as the primary water/cliff oracle.
2. **`move`** validates the **exact goal tile** (chunk generated + player-standable in a tight radius). Bad goals → sync **`invalid destination`** (no path started). Prefer terrain inspect, then pick a standable neighbor.
3. Poll **`get_state.agent.position`** / `moving` / `last_error` until settled after a valid **`move`**. No walk ETA formula in this skill.

### Charting / fog of war

1. Orphan Clanker vision charts roughly a **5×5 chunk** window (**160×160** tiles) centered on the character’s current chunk as it exists/moves — approximate vanilla continuous reveal, not camera zoom or radar hacks.
2. **Charted-only tools** (empty/`ok` when fogged — not a peek): **`inspect_terrain`**, **`place_preview`**, **`find_nearest`**. Uncharted → explore with **`move`** to extend charting; do not invent ore, water, or green boxes beyond fog.
3. **`observe` / `observe_counts`** may still return entities in uncharted chunks (**god-view** until [#66](https://github.com/s1rlon/factogent/issues/66)). Prefer charted tools + exploration for “what have I actually seen”; do not treat fogged observe hits as explored ground truth for planning terrain.
4. Chunks are **32×32** tiles. Minimap paint for human observers can lag headless chart bookkeeping — tool Done uses explored/chart bookkeeping, not spectator pixels.

### Compose for place / move / observe

1. **Read** — `get_state` (agent position / surface) → `get_item` footprint → `inspect_terrain` / `place_preview` (charted) → `observe` for live entities/ports.
2. **Move** — standable charted goal → `move` → poll position.
3. **Place** — stand off the footprint, in build distance → `place` with **center** aim (odd prefer `.5`, even prefer integer) → re-`observe` snapped `position`, `direction`/`mirroring`, ports, footprint tiles from that center.
4. Cross-link machine procedures (`setup-mining-drill`, `inserter-mechanics`, `power-poles-and-steam`, …) without restating their full loops here.

## Errors

| MCP / mod text | What to do |
|---|---|
| `invalid destination` | Goal tile blocked / water / ungenerated — **`inspect_terrain`**, pick another standable tile; do not keep probing `move` |
| `cannot place` | Footprint blocked, character standing on the pad, wrong coast/land, or fogged site — step off the footprint; re-`observe` / **`place_preview`** / **`inspect_terrain`**; never invent clearance or NW-corner aims |
| `out of range` | **`move`** within build/reach distance (still **outside** the footprint); retry |
| `place_preview` green but `place` fails | Preview ignores inventory, reach, and the character body — gather items, move closer but **off** the pad; re-read snapped place/`observe` position after a successful place |
| empty `inspect_terrain` / no `find_nearest` `hit` | Fog or nothing charted — **`move`** to explore; not an invented resource |
| `unreachable` / `stuck` (async on `get_state`) | Path failed after accept — re-inspect terrain, pick another goal |
| ports miss after place | Wrong facing/tile — re-`observe` live `drop_position` / `pickup_position` / fluidboxes; MCP **`rotate`** / **`flip`** then re-`observe` when the engine allows (prefer over re-place). Before the next place, read **`get_item` → `orientation`** (`fluid_ports_by_direction` / `inserter` / `belt`) so `place.direction` is chosen correctly — some entities (e.g. steam-engine) cannot reorient after place |

No Lua, shell, or raw RCON. No goals / next milestones.

## Memory

Optional: note a bad tile or fog edge in player ai-memory (`player` / `session1`). Always re-read live **`get_state` / `observe` / `inspect_terrain`** — never trust stored coordinates as truth. Never write into delivery `factogent`.

## Out of scope

Goals / where to expand next (SI / `goal-stack`). Full machine loops (miner, inserter, steam, belts, …). Surface-unique tile meanings beyond shared geometry. Implementing observe FoW filter (#66). Walk-time formulas.
