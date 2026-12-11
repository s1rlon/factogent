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

1. **`get_inventory`** / **`get_item`** — ensure craft/place stock for `offshore-pump`, `boiler`, `steam-engine`, `pipe` (and/or `pipe-to-ground`), chosen `pole`, plus boiler fuel (`coal` / `wood`). Confirm footprints with **`get_item`** `tile_width`/`tile_height` — do **not** invent sizes. Re-`get_research` if locked. Never invent items. Missing wood → compose **`chop-tree`** (omit mine `duration`; do not remine stumps).

2. **Find water (coast)** — **`inspect_terrain`** near the planned site (`x`,`y`, optional `radius`). Use charted `flags.water` / sample / walkable vs blocked tallies to locate a **water edge**. Prefer this over probing **`move`**. Uncharted fog returns empty tallies (`ok`) — explore / chart more; do not invent water. Optional: **`observe`** / **`find_nearest`** for context, but water tiles come from terrain.

3. **Place `offshore-pump` on the coast (not on water)** — the pump sits on a **land** edge tile with its **intake facing water**. Do **not** place it on water tiles; do **not** put a `boiler` on the pump slot.
   - **`place_preview`** `name=offshore-pump` with **`directions=cardinals`** and **`radius`** around the coast — happy path is the scan `valid[]` green-box sites (charted-only; green ≠ inventory or build reach). Single-point `checks[]` is secondary.
   - Pick a hit from `valid[]` (or placeable `checks[]`); **`move`** within build distance; poll **`get_state.agent.position`** / `moving` until settled.
   - **`place`** with that live `direction`. Confirm with **`observe`**: entity exists, `direction` / `mirroring`, and **`fluidboxes[]`** rows (`position` = port identity; **`target_position`** = abut / placeable pipe tile when present). Wrong facing → re-`place_preview` / re-place (no rotate write yet — [#254](https://github.com/s1rlon/factogent/issues/254)).

4. **Land `boiler` + pipes** — **`observe`** clear **land** tiles inland of the pump. **`place_preview`** / **`place`** `boiler` on land (never on water, never replacing the pump). Connect pump → boiler water input with **`pipe`** / **`pipe-to-ground`** on live fluidbox **`target_position`** abut tiles (or orthogonal adjacency from that abut) — **`position`** is the port point inside the machine footprint and is often **not** placeable. Longer pipe graphs → compose **`fluid-pipe-networks`**. Verify water with **`observe`** `fluidboxes` (`name=water` + `amount` when filled; empty boxes omit `name`/`amount` — never invent fluid). Boiler `status` may show `no_input_fluid` until water arrives.

5. **`steam-engine`** — **`place`** on land; pipe **steam** from the boiler output to the engine input via live `fluidboxes` **`target_position`** (compose `fluid-pipe-networks`). Confirm steam on boxes (`name=steam`) when the boiler is fueled and running — do not invent °C (MCP may omit temperature).

6. **Fuel the boiler** — **`insert`** `item=coal` or `wood`, `inventory=fuel`, `name=boiler`. Prefer coal when wood is scarce. Confirm with **`get_entity_inventory`** (`fuel` only — fluids are **not** inventory keys). `status` may be `no_fuel` until fueled (even if water is empty — vanilla precedence).

7. **Electric poles** — **`get_item`** the chosen `pole`. **`place`** poles so the **`steam-engine`** and each powered target share one electric network (pole copper reach / supply area are live prototype facts — re-`get_item` / observe; do **not** hardcode wire lengths per tier). Chain poles when the gap exceeds one pole’s reach. Confirm consumers leave unpowered statuses (`no_power` / idle without electricity) once connected — poll **`observe`** / **`observe_counts`** `status`.

8. **Verify island** — **`observe`** pump, boiler, engine: water/steam on `fluidboxes`, boiler `fuel` via **`get_entity_inventory`**, engine / consumers not stuck on `no_power`. **`observe_counts`** helps tally `working` / `no_fuel` / `no_input_fluid`. Never invent fluid, power, or free-energy cheats.

Do **not** mint per-tier tip IDs (`small-electric-pole-*`, `boiler-*`) or surface-prefixed steam twins. Parameterize `pole` (and reuse vanilla machine ids) instead (#182).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather pump, boiler, engine, pipe, pole, or fuel; never invent |
| `cannot place` | Re-`inspect_terrain` / **`place_preview`**; pick another coast or land tile; do not blind-probe |
| `place_preview` green but `place` fails | Preview ignores inventory and build reach — gather items and **`move`** in range |
| empty `fluidboxes` / `no_input_fluid` | No water/steam yet — check pump facing (intake to water), pipes on **`target_position`** abuts (not port `position`), underground pair; never invent fluid |
| `cannot place` / `placeable: false` on fluidbox `position` | Port tile is inside the footprint — **`place`/`place_preview`** on **`target_position`** instead |
| `no_fuel` | **`insert`** fuel into the boiler; re-`get_entity_inventory` |
| `no inventory` on fluid slots | Expected — fluids are observe `fluidboxes` only, not `insert`/`take` keys |
| machine `no_power` / idle electric | Gap in pole chain or out of supply area — re-`observe` and extend poles |
| uncharted / empty `inspect_terrain` | Explore to chart chunks; fog is not a water oracle |

No Lua, shell, or raw RCON. No strategy / next-milestone text. Lab feed and `set_research` stay in `lab-research-automation`; pipe-only graphs in `fluid-pipe-networks`.

## Memory

Optional: note a failed coast tile or pole gap in player ai-memory (`player` / `session1`). Always re-`inspect_terrain` / `place_preview` / `observe` live before place — never trust stored coords or fluid amounts. Never write into delivery `factogent`.

## Out of scope

Lab feed / `set_research` (`lab-research-automation`). Pipe-only graphs (`fluid-pipe-networks`). Goals / next milestones. Planet-prefixed steam twins.
