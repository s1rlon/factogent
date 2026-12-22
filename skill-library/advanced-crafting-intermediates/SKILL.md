---
name: advanced-crafting-intermediates
description: How to craft mid/late intermediates (plastic, sulfur, sulfuric acid, battery, lubricant, LDS, processing-unit, rocket-fuel) via Factorio MCP — parameterized by product/recipe; chem-plant and assembler paths; surface-agnostic.
---

# Advanced crafting intermediates

Produce **mid/late craft intermediates** with one parameterized how-skill (#182 / #411). Caller picks the **product** (recipe); this skill does not choose what to unlock next. Surface-agnostic shared mechanics — do **not** mint `nauvis-plastic` / per-product tip skill IDs. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `product` | Item or fluid product id to make — confirm live via **`get_item`**. Covered set (vanilla names): `plastic-bar`, `sulfur`, `sulfuric-acid`, `battery`, `lubricant`, `low-density-structure`, `processing-unit`, `rocket-fuel`. |
| `recipe` | Recipe id when it differs from `product`, or when several recipes share a product — always re-read from **`get_item`** `recipes[]` / unlock path. Never invent ingredients or categories. |
| machine | Live chem-plant / assembling-machine from **`observe`** (or place via **`craft-place-crafting-machine`** / oil skills). Category must fit the recipe — confirm with live prototype/`get_item`, not assumed tiers. |

**Ownership:** this skill owns the listed intermediates. Crude **extraction + refining** (+ solid-fuel-from-oil-fraction recipes) belong to **`oil-processing-basics`** (#407) — compose that skill for pumpjack → refinery feed (and solid-fuel feedstock when needed). Pipe graphs → **`fluid-pipe-networks`** (#405). Power → **`power-poles-and-steam`** (#403). This skill is the **recipe → machine → verify** loop for the intermediates above — do not restate the full oil-island place workflow here.

## When

You already need one of the listed intermediates (caller chose `product`). Confirm unlocks and machine category live — never invent tech trees or free fluids.

## Workflow

1. **`get_item`** `name=<product>` — read producing **`recipes[]`**: ingredients (item vs fluid), products, `category`, `unlock_path`, `hand_craftable`. Fluid products (`sulfuric-acid`, `lubricant`, …) are catalog-visible as `type='fluid'` rows (#807) — `get_item(name="sulfuric-acid")` resolves; there is no "fluid recipes are not lookable" gap. Re-`get_research` if locked. Never invent ratios or categories.
2. **Pick machine from category (live):**
   - **Chemistry** (`plastic-bar`, `sulfur`, `sulfuric-acid`, `battery`, `lubricant`, …) → **`chemical-plant`** (Factorio type **`assembling-machine`** — MCP **`set_recipe`** applies). Compose **`oil-processing-basics`** for oil/chem place + crude chain when needed.
   - **Crafting / crafting-with-fluid** (`low-density-structure`, `processing-unit`, `rocket-fuel`, …) → an **`assembling-machine-*`** whose crafting categories accept the recipe (often tier-2+ when fluids are required). Confirm via **`get_item`** / machine prototype — never invent “assembler-1 can do fluids.”
3. **Ensure machine** — if missing: craft+place with **`craft-place-crafting-machine`** (`name=chemical-plant` or `assembling-machine-2`, …) or the oil skill’s place path. Clear footprint from live **`tile_width`/`tile_height`**. Power electric machines (compose poles/steam; do not invent power).
4. **`set_recipe`** at the machine coords with `recipe=<recipe or product>` (optional `name=` filter). Clear with omit/`""`. Furnaces stay auto-recipe via **`insert`** — do not aim `set_recipe` at furnaces, pipes, or pumpjacks (`not assembling-machine`).
5. **Feed ingredients (MCP-honest):**
   - **Items** (coal, iron-plate, copper-plate, sulfur, plastic-bar, solid-fuel, steel-plate, circuits, …) → **`insert`** `inventory=input`, or compose **`inserter-mechanics`** / belts / chests. Never `insert` into crafter **`output`** (take-only).
   - **Fluids** (water, petroleum-gas, sulfuric-acid, heavy-oil, light-oil, lubricant, …) → **pipes only** into live **`observe`** `fluidboxes[]` ports (`production_type` + world `position`). There is **no** MCP fluid `insert`/`take`. Empty boxes omit `name`/`amount` — that means empty, not “assume petroleum.” Compose **`fluid-pipe-networks`** / oil skill for the graph.
6. **Verify** — poll **`get_entity_inventory`** for item products (`output` → **`take`** when holding), and **`observe`** fluidboxes + machine `status` for fluid products (`lubricant`, `sulfuric-acid`, …). Prefer **`observe_counts`** for tallies. Bound the wait; idle / `no_input_fluid` / empty output → re-check power, recipe, pipes, and item input — never invent products.
7. **Hand-craft path (only when live says so)** — if **`get_item`** marks the recipe **`hand_craftable`** and inventory holds only **item** ingredients, compose **`hand-craft`** (prefer leaf inputs; engine `allow_intermediates`) or **`craft`** `recipe=<…>` → poll **`get_craft_queue`** / **`get_inventory`**. Fluid-bearing recipes are **not** hand-craftable via character craft — use the machine + pipes path. Never invent a hand craft that needs a fluid.

Do **not** mint sibling skills per product (`plastic-bar-*`, `battery-*`, `lds-*`, …). One skill; parameters select the recipe.

### Covered products (names only — always re-`get_item`)

| `product` | Typical machine path |
|---|---|
| `plastic-bar` | chem-plant + petroleum-gas + coal |
| `sulfur` | chem-plant + petroleum-gas + water |
| `sulfuric-acid` | chem-plant + sulfur + iron-plate + water (fluid product) |
| `battery` | chem-plant + iron-plate + copper-plate + sulfuric-acid |
| `lubricant` | chem-plant + heavy-oil (fluid product) |
| `low-density-structure` | assembling-machine + steel / copper / plastic (items) |
| `processing-unit` | assembling-machine + circuits + sulfuric-acid (fluid) |
| `rocket-fuel` | assembling-machine + solid-fuel + light-oil (fluid) — or chem solid-fuel recipes then assemble |

Exact ingredients/categories are **live MCP facts**, not this table.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/set_recipe/take |
| `missing items` / `missing ingredients` | Craft/gather named items; never invent |
| `recipe locked` / `unknown recipe` | Re-`get_research` / `get_item`; research or pick another unlocked recipe |
| `not assembling-machine` | Aim `set_recipe` at chemical-plant / assembling-machine — not furnace, pipe, pumpjack, chest |
| `cannot set recipe` | Wrong machine category for the recipe, or recipe_locked entity — re-`get_item` and pick a fitting machine tier |
| `no inventory` / `cannot insert` for a **fluid** | Expected — pipe fluids; do not invent fluid inventory tools |
| `cannot insert` on crafter `output` | Take-only — use `take` / inserters out |
| idle / empty after wait | Missing power, wrong recipe, dry fluidbox, missing item input, or output backed up — re-`observe` / inventories |

No Lua, shell, or raw RCON. No inventing fluid-write MCP, barrel automations, or GUI-only filters. Module slots OOS (#163).

## Memory

Optional: note a failed machine/recipe pairing in player ai-memory (`player` / `session1`). Always re-`get_item` / `observe` live before acting — never store ingredient counts or fluid amounts as truth. Never write into delivery `factogent`.

## Out of scope

Goals / which science or silo step is next. Crude extraction and basic refining how (`oil-processing-basics`). Pipe topology tutorials (`fluid-pipe-networks`). Science-pack assembly (`science-pack-crafting`). Steel/furnace smelting (`smelting-and-furnaces`). Rocket silo / launch (`rocket-silo-and-launch`). Planet-unique recipes (surface-unique skills).
