---
name: concrete-and-engines
description: How to craft concrete, engine-unit, and electric-engine-unit in assemblers via Factorio MCP set_recipe — parameterized by recipe; fluids via pipes; surface-agnostic; no per-item tip skills.
---

# Concrete and engines

Craft **`concrete`**, **`engine-unit`**, and **`electric-engine-unit`** in a powered **assembling-machine** with MCP **`set_recipe`**, then feed ingredients and take products. One parameterized how-skill (#182 / #410) for these silo-gate intermediates. Surface-agnostic shared mechanics. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `recipe` | Product / recipe id — confirm live via **`get_item`**: at least `concrete`, `engine-unit`, `electric-engine-unit` (same set_recipe + feed pattern for later variants; do not invent items). |
| `assembler` | Crafting-machine entity to place/configure — confirm live via **`get_item`** (`assembling-machine-1`, `assembling-machine-2`, …). Match machine tier to the recipe’s live craft **category**. |

## When

Need concrete tiles/items or engine intermediates already chosen by the caller (e.g. silo craft costs). This skill does **not** decide when to leave a planet or build a silo.

## Workflow

1. **`get_item`** `name=<recipe>` — unlock path, ingredients / products, live recipe **`category`**. Re-`get_research` if locked. Never invent unlocks or ratios.
2. **Pick an assembler that can run that category** (live facts; do not hardcode forever):
   - **`engine-unit`** is typically **`advanced-crafting`** — hand craft cannot make it; **`assembling-machine-1`** (and higher) can once unlocked.
   - **`concrete`** and **`electric-engine-unit`** are typically **`crafting-with-fluid`** — need an assembler with fluidboxes (usually **`assembling-machine-2`+**). Aiming `set_recipe` at a machine that lacks the category → **`cannot set recipe`**. Compose **`craft-place-crafting-machine`** with `name=<assembler>` when the machine is not already placed.
3. **`get_inventory`** — ensure the assembler item (if placing), item ingredients, pipes / poles as needed. Craft/gather first; never invent. Cross-link:
   - `steel-plate` / `stone-brick` → **`smelting-and-furnaces`** (`input` / `product` live)
   - `iron-ore`, gears, pipes, circuits → mine / craft / plate skills as needed
   - Lubricant / oil fluids → **`oil-processing-basics`** + **`fluid-pipe-networks`** when present
4. **Place / aim** — **`observe`** / **`move`** within reach of a player-force assembling-machine (or place one). Confirm with **`observe`** / **`observe_counts`** (ghosts / enemy force do not count). Assemblers need **electricity** — compose **`power-poles-and-steam`** / poles; do **not** invent free power.
5. **`set_recipe`** `recipe=<recipe>` at the machine coords (optional `name=<assembler>`). Omit / `""` clears. Furnaces are **not** valid targets (`not assembling-machine`).
6. **Feed ingredients:**
   - **Items** — **`insert`** into `inventory=input` (or compose **`inserter-mechanics`** / belts / chests). Never `insert` into crafter `output` (`cannot insert`).
   - **Fluids** — **`water`** (concrete) and **`lubricant`** (electric-engine) move only through **pipes** into live **`observe`** `fluidboxes[]` ports. There is **no** MCP fluid `insert`/`take`. Compose **`fluid-pipe-networks`** (and coast water / chem lubricant producers from sibling skills). Confirm fluid **`name`/`amount`** from live boxes — empty omit means empty, not “assume water.”
7. **Poll** — **`get_entity_inventory`** / **`observe`** `status` / **`observe_counts`** until `output` holds the product. Assemblers are real-time; do not assume same-tick craft. Bound the wait; if idle, check power, recipe, item input, and fluidboxes.
8. **`take`** the product from `output` into character main — omit `count` to take all available (capped at 1000) — or leave continuous inserter take to feed skills.

Do **not** mint per-item tip skills (`concrete-*`, `engine-unit-*`, `electric-engine-*`) or planet-prefixed twins. Hazard / refined concrete variants use the same `recipe=` parameter pattern when unlocked — do not spawn sibling skill IDs.

**Walk speed (when path tiles exist):** placed **concrete** / hazard ≈ **+40%** walk; **refined** variants ≈ **+50%**; stone brick ≈ **+30%** — confirm live via **`get_item` → `move_speed.walking_speed_modifier`**; see **`coordinates-and-terrain`**. This skill crafts the **item**; lay walkways with **`place_tiles`** (`name=stone-brick` / `concrete` / `refined-concrete`, integer rectangle ≤100 tiles within build reach; replaced minable tiles refund — stone-path → stone-brick).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** within interact ≈10; retry place/insert/set_recipe/take |
| `missing items` | Craft/gather the named assembler or item ingredient; never invent |
| `recipe locked` / `unknown recipe` | Re-`get_research` / `get_item`; research or pick an unlocked `recipe` |
| `not assembling-machine` | Aim `set_recipe` at an assembling-machine — not furnace, lab, silo, or pipe |
| `cannot set recipe` | Wrong machine tier / category (fluid recipes need fluid-capable assemblers), or entity rejects — re-`get_item` category + place a matching assembler |
| `no inventory` / `cannot insert` for a **fluid** | Expected — pipe fluids; do not invent fluid-insert tools |
| `cannot insert` on `output` | Expected — take products from `output` |
| placed / set but idle / no products | No power, empty/wrong `input`, missing fluid at live fluidbox port, or backed-up `output` — re-`observe` status + fluidboxes + inventories |

No Lua, shell, or raw RCON. Module slots OOS (#163). No strategy / silo-next-steps text.

## Memory

Optional: note a failed fluid port or wrong assembler tier in player ai-memory (`player` / `session1`). Always re-read live MCP before set_recipe/insert/take — never store ingredient counts as truth. Never write into delivery `factogent`.

## Out of scope

Rocket-silo place/feed/launch (`rocket-silo-and-launch`). Oil/chem production details beyond consuming lubricant (`oil-processing-basics`). Pipe graph construction details (`fluid-pipe-networks`). Steam/pole construction (`power-poles-and-steam`). Furnace steel/brick loops (`smelting-and-furnaces`). Assembler craft+place alone (`craft-place-crafting-machine`). Tile paving beyond `place_tiles` rectangles (hazard-concrete left/right orientation variants; tile removal) — craft the **item**; lay with `place_tiles`. Goals / when to unlock silo tech.
