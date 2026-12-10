---
name: oil-processing-basics
description: How to place pumpjack → oil-refinery → chemical-plant fluid/item chains via Factorio MCP — parameterized by entity and recipe name; surface-agnostic; no nauvis-oil skill ID.
---

# Oil processing basics

Wire **crude-oil extraction** into a **refinery**, then a **chemical plant**, for mid-game fluid/item recipes (plastic, sulfur, acid, solid/rocket fuel, and similar). One parameterized how-skill (#182 / #407). Act only through Factorio MCP (`factorio_*`).

**Not a surface skill.** Oil is a **resource fact** wherever patches exist — do **not** mint a `nauvis-oil` (or planet-prefixed) skill ID. Surface-unique oil quirks belong in `*-unique-properties` skills.

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Arg | Meaning |
|---|---|
| `entity` | Machine to craft/place — confirm live via **`get_item`**: at least `pumpjack`, `oil-refinery`, `chemical-plant` (same place/power pattern for later variants; do not invent items). |
| `recipe` | Refinery / chem-plant recipe id for **`set_recipe`** — confirm unlock via **`get_item`** / **`get_research`**. Examples (not a curriculum): `basic-oil-processing`, `advanced-oil-processing`, `plastic-bar`, `sulfur`, `sulfuric-acid`, `solid-fuel-from-petroleum-gas` / `solid-fuel-from-light-oil` / `solid-fuel-from-heavy-oil`, `rocket-fuel`. |
| `resource_name` | For pumpjacks: crude patch filter for **`observe`** / **`find_nearest`** — typically `crude-oil`. Never invent a patch. |

## When

You already need oil extraction, refining, or chem-plant conversion of oil products (caller chose `entity` / `recipe`). Compose pipe how from **`fluid-pipe-networks`** when that skill is loaded; otherwise place `pipe` / `pipe-to-ground` / `pump` with the same observe rules below. Power poles / steam → **`power-poles-and-steam`** when available.

## Workflow

1. **Unlock check** — **`get_research`** / **`get_item`** for the chosen `entity` and `recipe`. Oil gathering / processing techs gate pumpjacks, refineries, and chem plants. Never invent unlocks, footprints, or fluid products.
2. **`get_inventory`** — ensure the `entity` item (and pipes / poles as needed). Craft/gather first; never invent.
3. **Pumpjack (extraction)** — when `entity=pumpjack`:
   - Find a **`crude-oil`** (or chosen `resource_name`) patch with **`observe`** / **`find_nearest`**; page observe until `has_more` / `resource_has_more` are false.
   - **`get_item`** for live **`tile_width`/`tile_height`**; **`can_place`** / **`observe`** a clear footprint on the patch; **`move`** within build distance; **`place`** `pumpjack` with a Factorio 2.1 **`direction`**.
   - Pumpjacks are **`mining-drill`** entities that output **fluid**, not ground ore piles. There is **no** dump-tile / belt cover step (unlike `setup-mining-drill`). Connect the live **`observe`** `fluidboxes[]` pipe port(s) with **`pipe`** / **`pipe-to-ground`** toward the refinery. Confirm fluid with **`observe`** (`name` / `amount` when present; empty boxes omit them).
   - Pumpjacks need **electricity**. This skill does not place a power grid — state the dependency; compose poles/steam when those skills exist. Do not invent power tools.
   - Pumpjacks have **no** MCP item `input`/`output` for crude — do **not** `insert`/`take` the fluid. Expected `no inventory` on crafter slots.
4. **Oil refinery** — when `entity=oil-refinery` (or after a pumpjack feed exists):
   - Clear footprint from **`get_item`** sizes; **`place`** the refinery; confirm player-force via **`observe`**.
   - **`set_recipe`** `recipe=<recipe>` at the refinery coords (optional `name=oil-refinery`). Oil-refinery is an **`assembling-machine`** — MCP **`set_recipe`** applies. Furnace-style auto-recipe does **not**.
   - Pipe **crude-oil** (and **water** when the chosen recipe needs it) into the matching **`fluidboxes`** ports from live **`observe`** (`production_type` + world `position`). Pipe **petroleum-gas** / **light-oil** / **heavy-oil** outputs onward. Do **not** invent port offsets from facing alone.
   - Power the refinery (electric). Verify `status` / fluidboxes with **`observe`** / **`observe_counts`**.
5. **Chemical plant** — when `entity=chemical-plant`:
   - **`place`** → **`set_recipe`** `recipe=<recipe>` (assembling-machine; same MCP as assemblers/refineries).
   - **Fluids** (petroleum-gas, water, light-oil, sulfuric-acid, …) move only through **pipes** into `fluidboxes` — never via `insert`/`take`.
   - **Items** (coal, iron-plate, sulfur, solid-fuel, …) use machine **`input`** / **`output`**: **`insert`** ingredients, **`take`** / **`get_entity_inventory`** products, or compose **`inserter-mechanics`** / belts / chests for continuous feed. Do **not** `insert` into crafter `output`.
6. **Verify** — poll **`observe`** fluidboxes + machine `status`, and **`get_entity_inventory`** for item products. Prefer **`observe_counts`** for tallies. Never treat stored coords or amounts as truth.

Do **not** mint per-recipe or per-entity sibling skills (`plastic-bar-*`, `sulfur-chem-*`, `nauvis-oil`, …).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/set_recipe |
| `missing items` | Craft/gather the named machine, pipe, or ingredient; never invent |
| `cannot place` / blocked footprint | Clear tiles / pick another spot on (or near) the patch; re-`observe` / `can_place` |
| `recipe locked` / `unknown recipe` | Re-`get_research` / `get_item`; research or pick a different unlocked `recipe` |
| `not assembling-machine` | Aim `set_recipe` at oil-refinery / chemical-plant / assembler — not pumpjack, pipe, or furnace |
| `no inventory` on pumpjack item slots | Expected for crude fluid — use pipes + `observe` fluidboxes |
| `no inventory` / `cannot insert` for a fluid | Expected — fluids are not MCP inventory; pipe them |
| `no entity` | Re-find with **`observe`** / **`find_nearest`**; do not assume coords |
| placed but idle / `no_input_fluid` / no products | Missing power, wrong/missing pipe to the live fluidbox port, wrong `recipe`, or backed-up output — re-`observe` fluidboxes and `status` |

No Lua, shell, or raw RCON. No inventing fluid-insert MCP tools, barrel automations, or GUI-only recipe filters. Module slots OOS (#163). Continuous pipe graphs → prefer skill **`fluid-pipe-networks`** when present. Science-pack assembly from sulfur/plastic → **`science-pack-crafting`** when present (compose; do not duplicate here).

## Memory

Optional: note a failed pipe facing or dry fluidbox in player ai-memory (`player` / `session1`). Always re-`observe` live before place/insert/set_recipe — never trust stored oil maps. Never write into delivery `factogent`.

## Out of scope

Goals / next milestones / which science to unlock next. Planet-unique oil properties. Coal liquefaction deep dives beyond choosing `recipe` when unlocked. Barrel fill/empty as a separate logistics skill. New MCP tools.
