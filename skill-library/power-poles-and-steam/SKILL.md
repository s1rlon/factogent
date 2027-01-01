---
name: power-poles-and-steam
description: How to place a minimal steam island (coast offshore-pump, land boiler, steam-engine) and electric poles via Factorio MCP — inspect_terrain → place_preview → place; fuel boiler; parameterized pole name; no planet-prefixed twin.
---

# Power poles and steam

Build a **minimal steam power island** and wire consumers with **electric poles**. Shared mechanics are surface-agnostic; **this skill owns the offshore-pump coast place procedure** (`inspect_terrain` → `place_preview` → `place`) — Nauvis water/coast *facts* stay in `nauvis-unique-properties` without restating place steps. Do not mint `nauvis-steam` or planet-prefixed clones. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `pole` | Electric-pole item / entity id — confirm live via **`get_item`** (`small-electric-pole`, `medium-electric-pole`, `big-electric-pole`, `substation`, …). |
| targets | Live positions of machines that need electricity (`steam-engine`, `lab`, assemblers, …) from **`observe`**. |

## When

Need electricity from steam (or to extend an existing steam network with poles). Compose here for coast pump + boiler + engine + poles — not inside lab/science skills.

## Workflow

1. **`get_inventory`** / **`get_item`** — ensure craft/place stock for `offshore-pump`, `boiler`, `steam-engine`, `pipe` (and/or `pipe-to-ground`), chosen `pole`, plus boiler fuel (`coal` / `wood`). Confirm footprints with **`get_item`** `tile_width`/`tile_height` — do **not** invent sizes. Before placing fluid machines, read **`get_item` → `orientation.fluid_ports_by_direction[<chosen place.direction>]`** (relative `orientation.fluidboxes` is the north/unmirrored reference) so steam/water ports face the pipe path — do **not** invent port offsets. **Steam-engine cannot post-place `rotate`/`flip`** (vanilla no-op) — pick the correct axis at **`place`**; boilers / pumps may still recover with MCP **`rotate`** / **`flip`**. Re-`get_research` if locked. Never invent items. Missing wood → compose **`chop-tree`** (omit mine `duration`; do not remine stumps).

2. **Find water (coast)** — from live position, prefer **`find_nearest`** with **`water=true`** (charted-only; omit `hit` → explore/chart more, retry). Do **not** use entity **`type=water`** (tiles are not entities). Then call local **`observe_map`** near the hit (`x`,`y`, optional `radius`) to see the 2D shoreline (`~~` water vs `..` land) and **`tile_counts`** (prefer over deprecated **`inspect_terrain`**), and **`place_preview` `offshore-pump`** for the **land edge**. Prefer this over probing **`move`**. Uncharted fog → empty/`ok` — do not invent water.

3. **Place `offshore-pump` on the coast (not on water)** — the pump sits on a **land** edge tile with its **intake facing water**. Do **not** place it on water tiles; do **not** put a `boiler` on the pump slot.
   - **`place_preview`** `name=offshore-pump` with **`directions=cardinals`** and **`radius`** around the coast — happy path is the scan `valid[]` green-box sites (charted-only; green ≠ inventory or build reach). Single-point `checks[]` is secondary.
   - Pick a hit from `valid[]` (or placeable `checks[]`); **`move`** within build distance; settle with **`wait(until="move")`**.
   - **`place`** with that live `direction`. Confirm with **`observe`**: entity exists, `direction` / `mirroring`, and nested **`fluidboxes[]`** (one object per box; **`connections[]`** ports with `position` = port identity and **`target_position`** = abut / placeable pipe tile when present). Wrong boiler / pump port facing → MCP **`rotate`** / **`flip`** then re-read nested `fluidboxes[]` — prefer over re-place.

4. **Land `boiler` + pipes** — call **`observe_map`** / **`observe`** for clear **land** tiles inland of the pump. **`place_preview`** / **`place`** `boiler` on land (never on water, never replacing the pump). On an **empty** boiler, read box **`filter`** (`water` vs `steam`) and each connection’s **`flow_direction`** — do **not** hardcode boiler port layout; same `index` with multiple **`connections[]`** is one box with many ports. Connect pump → boiler water box with **`pipe`** / **`pipe-to-ground`** on live connection **`target_position`** abut tiles (or orthogonal adjacency from that abut) — connection **`position`** is inside the footprint and is often **not** placeable. Longer pipe graphs → compose **`fluid-pipe-networks`**. Verify water with **`observe`** (`filter=water` when dry; live `name`/`amount` when filled — empty omits live fluid; never invent). Boiler `status` may show `no_input_fluid` until water arrives.

5. **`steam-engine`** — choose **`place.direction`** from **`get_item` `orientation.fluid_ports_by_direction`** so steam ports align with the boiler steam abut (wrong N/S vs E/W axis **cannot** be fixed with `rotate`/`flip` after place). **`place`** on land; pipe **steam** from the boiler steam box (box **`filter=steam`** / output **`flow_direction`**) to the engine via live connection **`target_position`** (compose `fluid-pipe-networks`). A **`steam-engine`** has **≥2 same-fluid steam ports** with **input and output** (`flow_direction` typically `input-output` on both long-axis ends) — steam **passes through** the engine. Chain a second engine on the far abut (or a short pipe into that abut) instead of wrapping a pipe around the footprint; same passthrough rule covers **`storage-tank`** on steam/water graphs when used. Confirm steam on boxes (`name=steam` when filled) when the boiler is fueled and running — do not invent °C (MCP may omit temperature).

6. **Fuel the boiler** — before **`insert`**, **`get_item`** each held fuel candidate and compare **`fuel.value_mj`** (verify live — do not hardcode wiki MJ). Then **`insert`** `item=coal` or `wood`, `inventory=fuel`, `name=boiler`. Confirm with **`get_entity_inventory`** (`fuel` only — fluids are **not** inventory keys). `status` may be `no_fuel` until fueled (even if water is empty — vanilla precedence).

7. **Electric poles** — **`get_item`** the chosen `pole` and read **`orientation.electric_pole`**: `supply_area_distance` (radius; tooltip supply area ≈ `2×` / `supply_area_span`) and `maximum_wire_distance` (tooltip “wire reach”). Space poles so each powered machine sits inside some pole’s supply square and adjacent poles are within **`min(maximum_wire_distance)`** of each other (`wire_connects_within`). Do **not** hardcode wire lengths or supply sizes per tier. **`place`** poles so the **`steam-engine`** and each powered target share one electric network. Chain poles when the gap exceeds `maximum_wire_distance`. Confirm consumers leave unpowered statuses (`no_power` / idle without electricity) once connected — poll **`observe`** / **`observe_counts`** `status`. Wrong pole / rearrange run → **`mine`** the pole (or boiler/engine/pump/pipe segment) then re-`place` — expected pickup/deconstruct (**`pickup-placed-entities`**); no separate tool. For pole lines prefer **`place_line`** with explicit `step` (e.g. `step=7` for `small-electric-pole`) — one axis-aligned call; verify supply coverage with `observe` (#910).

8. **Verify island** — **`trace_network`** `x`,`y` on the pump/boiler/engine water side is the one-call connectivity check: `endpoints[]` should list `offshore-pump` → `boiler` → `steam-engine` (via the pipe graph), and `unconnected_ports[]` must be empty — a listed port is a broken join (fix before re-trace). Water side = `fluidbox_index` 1 (boiler water box); the boiler steam box is box 2 — trace it separately to verify steam → engine (pass through both engine ends). Charted-fog traces are topology-only (`partial_visibility`) — move in range for live `fluid`. Then **`observe`** pump, boiler, engine: water/steam on `fluidboxes`, boiler `fuel` via **`get_entity_inventory`**, engine / consumers not stuck on `no_power`. **`observe_counts`** helps tally `working` / `no_fuel` / `no_input_fluid`. On a visible power pole, call **`get_entity`** and read **`electric_network_id`** (matching IDs mean the same copper-wire grid) and **`electric_network`**: `max_production_w` > 0 proves live generator capacity even at 0 load. Treat `satisfaction` < 1.0 as a brownout only when the pole has load or capacity (`max_production_w` > 0); an isolated / unloaded pole can report `satisfaction` 0 while `max_production_w` is 0, which is not a brownout. `production_w` / `consumption_w` / `producers` / `consumers` show the 5s breakdown. Do **not** place probe inserters just to test whether a pole is powered. Never invent fluid, power, or free-energy cheats.

Do **not** mint per-tier tip IDs (`small-electric-pole-*`, `boiler-*`) or surface-prefixed steam twins. Parameterize `pole` (and reuse vanilla machine ids) instead (#182).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather pump, boiler, engine, pipe, pole, or fuel; never invent |
| `cannot place: …` / bare `cannot place` | Re-`inspect_terrain` / **`place_preview`** (`reason` when present); pick another coast or land tile — see **`coordinates-and-terrain`**; do not blind-probe |
| `place_preview` green but `place` fails | Preview ignores inventory and build reach — gather items and **`move`** in range |
| empty live fluid / `no_input_fluid` | No water/steam yet — check pump facing (intake to water), pipes on connection **`target_position`** abuts (not port `position`), use box **`filter`** / **`flow_direction`** to pick the water box; never invent fluid |
| `cannot place` / `placeable: false` on connection `position` | Port tile is inside the footprint — **`place`/`place_preview`** on **`target_position`** instead |
| `no_fuel` | **`insert`** fuel into the boiler; re-`get_entity_inventory` |
| `no inventory` on fluid slots | Expected — fluids are observe `fluidboxes` only, not `insert`/`take` keys |
| machine `no_power` / idle electric | Gap in pole chain or out of supply area — re-`observe` and extend poles; **`get_entity`** the pole (`electric_network_id`, `electric_network.max_production_w`, `satisfaction`) instead of probing with an inserter |
| uncharted / empty `inspect_terrain` | Explore to chart chunks; fog is not a water oracle |

No Lua, shell, or raw RCON. No strategy / next-milestone text. Lab feed and `set_research` stay in `lab-research-automation`; pipe-only graphs in `fluid-pipe-networks`.

## Memory

Optional: note a failed coast tile or pole gap in player ai-memory (`player` / `session1`). Always re-`inspect_terrain` / `place_preview` / `observe` live before place — never trust stored coords or fluid amounts. Never write into delivery `factogent`.

## Out of scope

Lab feed / `set_research` (`lab-research-automation`). Pipe-only graphs (`fluid-pipe-networks`). Goals / next milestones. Planet-prefixed steam twins.
