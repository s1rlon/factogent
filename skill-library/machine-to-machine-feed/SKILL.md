---
name: machine-to-machine-feed
description: How to set continuous machine↔machine item handoff without character hand-carry — compose inserter-mechanics, belt-lanes-and-splitters, and chests via Factorio MCP; parameterized entity names; surface-agnostic.
---

# Machine-to-machine feed

Keep items moving **between machines** (and optional **chests** / **belts**) without the character **`take`/`insert`**-carrying every item. One parameterized how-skill for the shared solid-item feed graph on any surface (#182 / #375 / #406). Act only through Factorio MCP (`factorio_*`).

**Compose** (do not duplicate their full tutorials):

| Skill | Role here |
|---|---|
| `inserter-mechanics` | Place/fuel/verify inserters; pickup→drop facing; insertion limits |
| `belt-lanes-and-splitters` | Place belts/splitters; two lanes; observe `belt_contents` for belt flow |
| (chests in this skill) | Buffer / inventory endpoints — MCP `output` key |

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `source` / `destination` | Live machine (or chest) positions from **`observe`** — furnaces, assemblers, drills (drop cover), labs, … |
| `inserter_name` | Inserter id — confirm via **`get_item`** (`burner-inserter`, `inserter`, `long-handed-inserter`, `fast-inserter`, …). |
| `belt_name` | Optional belt / underground / splitter id — confirm via **`get_item`** (`transport-belt`, `fast-transport-belt`, `underground-belt`, `splitter`, …). |
| `chest_name` | Optional chest id — confirm via **`get_item`** (`wooden-chest`, `iron-chest`, `steel-chest`, …). |

## When

Need **continuous** solid-item handoff from a producer (or buffer) into a consumer without walking items through character main each tick.

## Workflow

1. **Live endpoints** — call **`observe_map`** first to see 2D machine footprints, adjacency, obstacles, and belt/inserter directions (`B`/`I`+`^>v<`), then **`observe`** source and destination for exact footprints (`tile_width`/`tile_height`), machine **`status`**, and inserter **`pickup_position`/`drop_position`**. Never invent coords or inventory contents.
2. **`get_item` / `get_inventory`** — unlock and stock chosen `inserter_name` (and optional `belt_name` / `chest_name`). Craft/gather first; never invent. Re-`get_research` if locked.
3. **Pick a handoff shape** (mechanics only — caller chooses which; this skill does not rank layouts):
   - **Direct inserter** — place one inserter so observe `pickup_position` hits the source inventory face and `drop_position` hits the destination. Follow **`inserter-mechanics`** for place/`direction`/burner fuel/verify.
   - **Belt path** — source → inserter onto belt → belt run (optional splitter) → **inserter** into destination (chest or machine). Follow **`belt-lanes-and-splitters`** for place + lane/splitter rules. Belts have **no** MCP `fuel`/`input`/`output` — do **not** `take` / `get_entity_inventory` belts; read flow via observe **`belt_contents`**. **Vanilla:** belts never insert into adjacent chests/machines — belt→belt works; belt-end→chest without an inserter leaves items parked (expected, not a place-grid bug).
   - **Chest buffer** — source → inserter → chest → inserter → destination (or drill/`drop_position` into a chest cover, then inserter out). Chests are inventory machines: **`insert`/`take`/`get_entity_inventory`** use inventory key **`output`** (chests accept `insert` into `output`; crafter `output` stays take-only).
4. **Place order** — check clear 2D tiles with **`observe_map`** (prefer over deprecated `inspect_terrain`) and **`observe`**; **`move`** within build distance; place chest/belt tiles first when they define the path, then inserters whose pickup/drop must land on those tiles. Confirm every entity with **`observe`**. Wrong inserter facing → MCP **`rotate`** / **`flip`** then re-`observe` pickup/drop — prefer over re-place.
5. **Power / fuel** — electric inserters and electric machines need a live electric network (compose power skills when placing generators/poles). Burner inserters: fuel via **`inserter-mechanics`**. Do **not** invent free power.
6. **Verify continuous flow** — poll charted **`get_entity_inventory`** on chests (`output`) and machines (`input`/`output`/`fuel` as appropriate; remote FoW-only) plus observe **`belt_contents`** on belt-family rows. Character **`insert`/`take`** remain reach-gated on that surface. Flow is continuous when items leave the source and arrive at the destination **without** character `take`/`insert` shuttling. Confirm the handoff (#829): **`get_entity`** on the destination lists the expected feeder under `connections.feeders` (`role = "in"`). Character inventory tools remain fine for **bootstrap** (first fuel, first seed items) and for reading — not for the steady handoff path.
7. **Stalls** — if items stop: missing unload/load **inserter** (belt abutting a chest/machine alone never transfers), destination at **insertion limit** / full (see `inserter-mechanics`), wrong pickup/drop tiles, belt lane empty on the inserter’s side (check **`belt_contents.lanes`**), destination unpowered / no recipe / wrong item, or chest full. When the belt line is the suspect path, **`trace_network(x, y)`** on any belt of the line verifies `feeders`/`consumers` (tile-matched inserters/drills) and dead-ended `open_ends` in one call (#786) — a missing feeder/consumer row points at the stalled handoff. Re-`observe` and adjust place; do not invent filter/priority GUI tools (splitter filters stay GUI-only today).

Do **not** mint per-machine or per-planet feed skill IDs (`assembler-feed-*`, `nauvis-belt-feed`, …). Surface-agnostic: same procedure on any planet/platform; unique surface properties live in `*-unique-properties` skills.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather named inserter/belt/chest; never invent |
| `cannot place` | Clear footprint / pick another tile; re-`observe` |
| `no inventory` / `no entity` on a **belt** | Expected — not an inventory machine; read observe **`belt_contents`**; use chest `output` for inventory reads |
| `no inventory` / `cannot insert` | Wrong entity/key, full slot, or crafter `output` insert (take-only) — chests use `output`; machines use real `input`/`output`/`fuel` |
| placed but no continuous flow | Missed pickup/drop, lane side, insertion limit, no power/fuel, still hand-carrying, or belt-end→chest with no inserter — re-`observe` and fix the machine path |
| packs park on last belt beside empty chest | Expected vanilla — place an **inserter** belt→chest; adjacency alone is not a handoff |

No Lua, shell, or raw RCON. Fluids → `fluid-pipe-networks` (#405). Logistic chest roles / bots → optional `logistic-chest-roles` (#415). No strategy text.

## Memory

Optional: note a failed handoff tile or facing in player ai-memory (`player` / `session1`). Always re-`observe` live before place/insert — never trust stored coords or counts. Never write into delivery `factogent`.

## Out of scope

Choosing *what* to produce or *which* factory layout to build (Goal/SI). Duplicating full inserter or belt tutorials (compose those skills). Fluid networks. Lab pack research loop details (`lab-research-automation`). Recipe selection (`set_recipe`). Module slots (#163).
