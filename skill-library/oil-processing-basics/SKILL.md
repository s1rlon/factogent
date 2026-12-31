---
name: oil-processing-basics
description: How to place pumpjack → oil-refinery chains and solid-fuel-from-oil recipes via Factorio MCP — parameterized by entity and recipe name; surface-agnostic; no nauvis-oil skill ID.
---

# Oil processing basics

Wire **crude-oil extraction** into an **oil-refinery**, and run **oil-fraction → solid-fuel** chem recipes when needed. One parameterized how-skill (#182 / #407). Act only through Factorio MCP (`factorio_*`).

**Ownership:** this skill owns **extraction + refining** (+ solid-fuel from petroleum-gas / light-oil / heavy-oil). Mid/late **intermediates** (`plastic-bar`, `sulfur`, `sulfuric-acid`, `battery`, `lubricant`, `low-density-structure`, `processing-unit`, `rocket-fuel`) belong to **`advanced-crafting-intermediates`** — compose that skill (and oil feed from here) instead of duplicating those recipes here.

**Not a surface skill.** Oil is a **resource fact** wherever patches exist — do **not** mint a `nauvis-oil` (or planet-prefixed) skill ID. Surface-unique oil quirks belong in `*-unique-properties` skills.

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `entity` | Machine to craft/place — confirm live via **`get_item`**: at least `pumpjack`, `oil-refinery`, and (for solid-fuel) `chemical-plant`. Same place/power pattern for later variants; do not invent items. |
| `recipe` | Refinery / solid-fuel recipe id for **`set_recipe`** — confirm unlock via **`get_item`** / **`get_research`**. Examples (not a curriculum): `basic-oil-processing`, `advanced-oil-processing`, `solid-fuel-from-petroleum-gas`, `solid-fuel-from-light-oil`, `solid-fuel-from-heavy-oil`. |
| `resource_name` | For pumpjacks: crude patch filter for **`observe`** / **`find_nearest`** — typically `crude-oil`. Never invent a patch. |

## When

You already need oil extraction, refining, or solid-fuel from oil fractions (caller chose `entity` / `recipe`). For plastic/sulfur/acid/battery/lubricant/LDS/PU/rocket-fuel → **`advanced-crafting-intermediates`** (compose this skill for crude → refinery feed). Pipe how → **`fluid-pipe-networks`**. Power → **`power-poles-and-steam`**.

## Workflow

1. **Unlock check** — **`get_research`** / **`get_item`** for the chosen `entity` and `recipe`. Oil gathering / processing techs gate pumpjacks, refineries, and chem plants. Fluids are catalog-visible too (#807): **`get_item(name="petroleum-gas")`** / **`get_item(query="oil")`** / **`get_item(filter="fluid")`** return `type='fluid'` rows + producing recipes (`basic-oil-processing`, `advanced-oil-processing`) with `ingredients`/`products`/`energy`/`unlock_path`; `crude-oil` rows carry `mining` metadata. Before **`place`**, read **`get_item` → `orientation.fluid_ports_by_direction[place.direction]`** (and relative `orientation.fluidboxes` when useful) so fluid faces match the planned pipe graph — compose **`fluid-pipe-networks`** for the pipes themselves. Never invent unlocks, footprints, port offsets, or fluid products.
2. **`get_inventory`** — ensure the `entity` item (and pipes / poles as needed). Craft/gather first; never invent.
3. **Pumpjack (extraction)** — when `entity=pumpjack`:
   - Find a **`crude-oil`** (or chosen `resource_name`) patch with **`observe`** / **`find_nearest`**; page observe until `has_more` / `resource_has_more` are false.
   - **`get_item`** for live **`tile_width`/`tile_height`** and **`orientation.fluid_ports_by_direction`**; **`place_preview`** / **`observe`** a clear footprint on the patch; **`move`** within build distance; **`place`** `pumpjack` with a Factorio 2.1 **`direction`** chosen so the catalog fluid port faces the planned pipe run.
   - Pumpjacks are **`mining-drill`** entities that output **fluid**, not ground ore piles. There is **no** dump-tile / belt cover step (unlike `setup-mining-drill`). Connect the live **`observe`** `fluidboxes[]` pipe port(s) / abut **`target_position`** with **`pipe`** / **`pipe-to-ground`** toward the refinery. Confirm fluid with **`observe`** (`name` / `amount` when present; empty boxes omit them).
   - Pumpjacks need **electricity**. This skill does not place a power grid — state the dependency; compose poles/steam when those skills exist. Do not invent power tools.
   - Pumpjacks have **no** MCP item `input`/`output` for crude — do **not** `insert`/`take` the fluid. Expected `no inventory` on crafter slots.
4. **Oil refinery** — when `entity=oil-refinery` (or after a pumpjack feed exists):
   - Clear footprint from **`get_item`** sizes; pick **`place.direction`** from catalog **`orientation.fluid_ports_by_direction`**; **`place`** the refinery; confirm player-force via **`observe`**.
   - **`set_recipe`** `recipe=<recipe>` at the refinery coords (optional `name=oil-refinery`). Oil-refinery is an **`assembling-machine`** — MCP **`set_recipe`** applies. Furnace-style auto-recipe does **not**.
   - Pipe **crude-oil** (and **water** when the chosen recipe needs it) into the matching **`fluidboxes`** ports from live **`observe`** (`production_type` + world `position` / abut **`target_position`**). Pipe **petroleum-gas** / **light-oil** / **heavy-oil** outputs onward. Do **not** invent port offsets from facing alone — catalog orientation for pre-place facing; observe for live abut.
   - Power the refinery (electric). Verify `status` / fluidboxes with **`observe`** / **`observe_counts`**.
5. **Solid-fuel from oil fractions** — when `entity=chemical-plant` and `recipe` is a `solid-fuel-from-*` id:
   - **`place`** → **`set_recipe`** (assembling-machine; same MCP as refineries).
   - Pipe the matching oil fraction into live `fluidboxes`; **`take`** / **`get_entity_inventory`** `solid-fuel` from `output` (or compose inserters). Do **not** `insert` fluids; do **not** `insert` into crafter `output`.
   - Other chem/assembler intermediates → **`advanced-crafting-intermediates`** (do not expand this step into plastic/sulfur/acid/rocket-fuel how).
6. **Verify** — poll **`observe`** fluidboxes + machine `status`, and **`get_entity_inventory`** for item products. Prefer **`observe_counts`** for tallies. Pumpjack/refinery port abutment is checkable via `connections.fluid_connections` on either machine (`get_entity`, #829). Never treat stored coords or amounts as truth.

Do **not** mint per-recipe or per-entity sibling skills (`plastic-bar-*`, `sulfur-chem-*`, `nauvis-oil`, …).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/set_recipe |
| `missing items` | Craft/gather the named machine, pipe, or ingredient; never invent |
| `cannot place` / blocked footprint | Clear tiles / pick another spot on (or near) the patch; re-`observe` / `place_preview` |
| `cannot place: no resource in mining area` | `pumpjack` is a `mining-drill`; off-patch place uses this classified reject — re-aim onto `crude-oil` |
| `recipe locked` / `unknown recipe` | Re-`get_research` / `get_item`; research or pick a different unlocked `recipe` |
| `not assembling-machine` | Aim `set_recipe` at oil-refinery / chemical-plant — not pumpjack, pipe, or furnace |
| `no inventory` on pumpjack item slots | Expected for crude fluid — use pipes + `observe` fluidboxes |
| `no inventory` / `cannot insert` for a fluid | Expected — fluids are not MCP inventory; pipe them |
| `no entity` | Re-find with **`observe`** / **`find_nearest`**; do not assume coords. On `no entity (nearest: X)`, retry with `name` set to the machine you want, not X. If X is what you were aiming at, it has no fuel/input/output inventory, so a retry cannot help. |
| placed but idle / `no_input_fluid` / no products | Missing power, wrong/missing pipe to the live fluidbox port, wrong `recipe`, or backed-up output — re-`observe` fluidboxes and `status` |

No Lua, shell, or raw RCON. No inventing fluid-insert MCP tools, barrel automations, or GUI-only recipe filters. Module slots OOS (#163). Continuous pipe graphs → prefer skill **`fluid-pipe-networks`** when present.

## Memory

Optional: note a failed pipe facing or dry fluidbox in player ai-memory (`player` / `session1`). Always re-`observe` live before place/insert/set_recipe — never trust stored oil maps. Never write into delivery `factogent`.

## Out of scope

Goals / next milestones / which science to unlock next. Plastic / sulfur / sulfuric-acid / battery / lubricant / LDS / processing-unit / rocket-fuel how (**`advanced-crafting-intermediates`**). Planet-unique oil properties. Coal liquefaction deep dives beyond choosing `recipe` when unlocked. Barrel fill/empty as a separate logistics skill. New MCP tools.
