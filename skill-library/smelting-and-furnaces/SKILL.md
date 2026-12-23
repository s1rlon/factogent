---
name: smelting-and-furnaces
description: How to place/power furnaces and foundries and smelt/cast products via Factorio MCP — furnace name/input/product parameterized; foundry set_recipe metallurgy (lava/calcite/molten); electric via power-poles-and-steam (#182).
---

# Smelting and furnaces

Place and run **furnaces** (any vanilla tier) and **foundries**, and produce smelted / cast products. Prefer machines; never invent ore, plates, fluids, or tech. One parameterized how-skill (#182) — do **not** mint per-product `burner-*-plates`, `smelt-in-stone-furnace`, per-furnace tip IDs, or a separate foundry tip skill. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Machine to place/run — confirm live via **`get_item`**: furnace tiers (`stone-furnace`, `steel-furnace`, `electric-furnace`, …) or **`foundry`**. Freeplay starters grant one `stone-furnace`. |
| `input` | Furnace solid into **`input`**, or foundry solid feed (e.g. `calcite`) — confirm live (`iron-ore`, `copper-ore`, `stone`, `iron-plate`, `calcite`, …). |
| `product` | Furnace solid to **`take`**, or foundry item/fluid product to verify — confirm live (`iron-plate`, `copper-plate`, `stone-brick`, `steel-plate`, molten fluids, cast plates, `tungsten-plate`, …). |
| `recipe` (foundry) | Foundry **`set_recipe`** id — confirm live (`molten-iron-from-lava`, `molten-copper-from-lava`, casting recipes, `tungsten-plate`, …). Furnaces have **no** `set_recipe`. |
| Drill (optional) | When machine-mining a solid resource: compose **`setup-mining-drill`** (`entity` + `resource_name`). |

## When

Need a furnace or foundry placed/powered, or need a smelting/casting product from held / piped / dumped inputs. Furnace put/take uses **`fuel` / `input` / `output`**. Foundries are assembling-machines: recipe via **`set_recipe`**, solids via **`insert`**, fluids via pipes (`fluid-pipe-networks`). Confirm unlocks and craft costs live — never invent tech or recipes.

## Workflow

### Confirm recipe and inventory

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, live **`tile_width`×`tile_height`**. Re-`get_research` if locked. Never invent sizes (furnaces are usually **2×2**; foundries are larger — read live dims; do not copy assembler 3×3 blindly).
2. **`get_item`** `name=<product>` / `<input>` / `<recipe>` as needed — confirm ingredients / unlock / hand-craftability. **Furnaces** auto-pick the smelting recipe from solid input — there is **no** furnace **`set_recipe`**. **Foundries** need an explicit **`set_recipe`**. Vanilla furnace examples: ore→matching plate; **`iron-plate` → `steel-plate`**; `stone` → `stone-brick`. Never invent ratios; re-read live.
3. **`get_inventory`** — note machine/`<name>`, fuel (burner furnaces), solids, and any drill. Craft/gather first; never invent.

### Ore source (when `input` is a mined solid resource)

4. Prefer machine + collector:
   - Compose **`setup-mining-drill`** (`entity` + `resource_name=<input>`) or inline: `observe` → `move` → `place` drill → power/fuel.
   - Drills dump at the **output port** (`drop_position`): onto the **ground**, or into a cover (**chest**, **furnace**, **belt**). Prefer aiming that port at a cover; **never** `take` from drill `output` (absent). Chest → `take` / read `output`; furnace → ore in **`input`**.
   - **Fallback (no cover):** `mine` **adjacent uncovered** resource; for piles at the drill **`drop_position`**, **`move`** next to them and **`pickup_items`**. **Never** hand-mine the tiles under the drill. Piles → **`pickup_items`**, not `mine` / not `take`.
5. Skip this subsection when input is already held (e.g. `iron-plate` for steel) or already feeding the machine.

### Place and power a furnace

6. **Clear footprint** — compose **`coordinates-and-terrain`**: furnaces are usually **even 2×2** — **`place` `x,y` is the integer entity center**, not the NW tile. **`observe`** / **`move`** within build distance but stand **outside** the pad; leave space matching live **`tile_width`/`tile_height`**. Avoid **living** trees, rocks, water/lava, and existing machines. Felled-tree `*-stump` corpses (**`chop-tree`**) are **buildable** and do **not** block **`place`**. Poll **`get_state.agent.position`** / `moving` until settled. Near an ore source, stand off the resource tile. For aligned furnace rows prefer **`place_line`** (`step=2` or the furnace default footprint width — one axis-aligned call; verify with `observe`, #910).
7. **`place`** furnace `name=<name>` if none is already in reach (item-cost). Confirm player-force furnace via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count). On `missing items`, gather/craft first.
8. **Power the furnace:**
   - **Burner** (`stone-furnace`, `steel-furnace`, …) — **`insert`** fuel (`inventory`: `fuel`, `item`: `wood` or `coal`). Omit `count` fills the furnace to capacity (excess stays in hand); pass explicit `count` when sharing across burners. Fuel v0: starter **`wood`**, then mined **`coal`** (more wood → **`chop-tree`**). When choosing among held fuels, **`get_item`** each candidate and compare **`fuel.value_mj`** (verify live — do not hardcode wiki MJ). Confirm with **`get_entity_inventory`**.
   - **Electric** (`electric-furnace`) — needs electricity; **no** fuel `insert`. Compose skill **`power-poles-and-steam`** (steam island + poles) so the furnace shares a live electric network with a generator. Do **not** duplicate steam/pole place steps here; do **not** invent free power.

### Load, poll, take (furnaces)

9. **Load input** — when hand-loading, **`insert`** `item=<input>`, `inventory=input`. If a mining drill already covers this furnace’s input face with its **output port**, ore arrives in **`input`** without character `insert` — still power/fuel as above. Omit `count` fills the machine to capacity from hand (excess stays in hand); pass an explicit `count` when sharing across machines. Compose **`move`** if `out of range`. Never `insert` into furnace `output` — crafter output is take-only (`cannot insert`).
10. **Poll** — **`get_entity_inventory`** when the furnace chunk is charted (remote FoW-only read; map-range OK) and optionally **`observe_counts`** until `output` has `<product>`. Furnaces are real-time; do not assume same-tick products. Bound the wait; if empty after a long poll, check fuel/power/input and reload. **`insert`** / **`take`** still need **`move`** into ≈10. Furnace feed check (#829): **`get_entity`** on the furnace lists feeders under `connections.feeders`.
11. **`take`** `<product>` from `output` into character main (walk into reach first) — omit `count` to take all available (capped at 1000); pass an explicit `count` only for a partial take.
12. Confirm with **`get_inventory`** (full character read) — not the capped `get_state` snippet alone.

### Foundry metallurgy (Vulcanus how)

Foundries are **not** furnaces: they are assembling-machines with fluid ports. Keep lava-shore pumps, calcite patches, tungsten/`big-mining-drill`, acid-steam power, and other Vulcanus surface facts in **`vulcanus-unique-properties`** — this subsection owns **how foundry smelting/casting works**.

13. **`get_state`** — confirm surface when acting off the tool default; re-pass `surface=vulcanus` on MCP calls that need it. Crafting **`foundry`** can be Vulcanus-pressure-gated — if **`craft`** / recipe is locked off-surface, that is expected; never invent a free craft.
14. Place a **`foundry`** via **`craft-place-crafting-machine`** / inventory **`place`** once unlocked. Confirm footprint and power need with **`get_item`** / **`observe`** — foundries are large **electric** machines; compose poles/power (`power-poles-and-steam` or live network); do not fake a grid. Stand outside the pad when placing.
15. **`set_recipe`** on the reachable player-force foundry to live `<recipe>` (confirm with **`get_item`** / **`get_research`** — examples, not invent: `molten-iron-from-lava`, `molten-copper-from-lava`, casting recipes, `tungsten-plate`, …; lava / molten-metal fluid names are catalog-visible as `type='fluid'` rows — #807). Aiming a **furnace** with **`set_recipe`** → **`not assembling-machine`** — retarget the foundry.
16. **Lava → molten** recipes need piped **lava** fluid + solid **`calcite`** (`insert` / inserters). Output molten metal fluid + often **`stone`** byproduct — clear stone from the machine (`take` / inserter out) or it stalls (read **`get_entity_inventory`** / observe `status`). Compose lava feed from **`vulcanus-unique-properties`** (lava offshore-pump) + **`fluid-pipe-networks`**; calcite from that skill / **`setup-mining-drill`**.
17. **Casting / plate recipes** — pipe molten metal in (and any other live fluid inputs); feed solids as the recipe requires; **`take`** / remove solid products from inventories; verify fluid **`name`** on **`observe`** **`fluidboxes`**. There is **no** MCP fluid `insert` / `take` — never invent fluid writes or molten amounts.
18. Bound the wait; if idle/stalled, check power, `set_recipe`, calcite/solids, full stone/`output`, pipe connectivity, and fluidbox `name`s — re-observe live.

Cross-link electric / steam island construction to **`power-poles-and-steam`** only — no nested steam tutorial here. Cross-link Vulcanus lava shores, acid-steam water, and tungsten drills to **`vulcanus-unique-properties`**.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/take/`set_recipe` |
| `missing items` | Craft/gather the named machine, input, fuel, or ingredients; never invent |
| `recipe locked` / locked furnace/foundry | Required tech / surface condition — re-`get_item` / `get_research`; never invent unlocks |
| `cannot place: …` / bare `cannot place` | Step off pad / clear occupied / re-aim — see **`coordinates-and-terrain`**; re-`observe` |
| `no inventory` on drill `output` | Expected — collector (chest/furnace/belt) or hand-mine adjacent / drop piles |
| `no inventory` / `cannot insert` | Wrong machine, full slot, bad key, or insert into crafter `output` (take-only) — fuel/input in; products out via `take` |
| `not assembling-machine` on `set_recipe` | Aimed a furnace or non-crafter — retarget **`foundry`** (or other assembling-machine) |
| electric furnace / foundry placed but idle | No electricity — compose **`power-poles-and-steam`** / connect poles; do not invent power tools here |
| empty `output` / empty fluidboxes after wait | Still working, out of fuel/power/`input`/calcite/lava, full stone byproduct, or wrong recipe — re-read inventories / fluidboxes / status |
| no matching ore on map | Stop — never fake ore |

No unbounded “smelt forever” daemon — one load → wait → take/verify cycle (or a clear bounded failure). No Lua, shell, or raw RCON. Module slots OOS (#163).

## Memory

Optional: persist lessons / failed place tile, power gap, or foundry stall cause in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` / re-observe before the next place/mine/insert/take/`set_recipe` — never treat stored counts as truth. Never write into delivery `factogent`.

## Out of scope

Drill place/power details beyond compose (`setup-mining-drill`). Steam island / pole construction details (`power-poles-and-steam`). Pack crafting (`make-red-science`). Generic assembler craft+place beyond foundry (`craft-place-crafting-machine`). Belt/inserter feed lines (`machine-to-machine-feed` / inserter / belt skills). Vulcanus lava-shore pumps, acid geysers, tungsten/`big-mining-drill`, acid-steam water/power quirks (`vulcanus-unique-properties`). Goals / next milestones.
