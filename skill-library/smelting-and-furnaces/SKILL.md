---
name: smelting-and-furnaces
description: How to place/power furnaces and smelt products via Factorio MCP — furnace name, input, and product parameterized; ore→plates compose setup-mining-drill; electric needs power-poles-and-steam (#182).
---

# Smelting and furnaces

Place and run a **furnace** (any vanilla tier) and smelt a **product** from a matching **input** (ore→plates, `iron-plate`→`steel-plate`, `stone`→`stone-brick`, …). Prefer machines; never invent ore, plates, or tech. One parameterized how-skill (#182) — do **not** mint per-product `burner-*-plates`, `smelt-in-stone-furnace`, or per-furnace tip IDs. Surface-agnostic shared mechanics. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Furnace item / entity id — confirm live via **`get_item`** (`stone-furnace`, `steel-furnace`, `electric-furnace`, …). Freeplay starters grant one `stone-furnace`. |
| `input` | What goes in furnace **`input`** — confirm live (`iron-ore`, `copper-ore`, `stone`, `iron-plate`, …). |
| `product` | Matching furnace output to **`take`** — confirm live (`iron-plate`, `copper-plate`, `stone-brick`, `steel-plate`, …). |
| Drill (optional) | When machine-mining ore: compose **`setup-mining-drill`** with `entity=burner-mining-drill` (or later drill) and `resource_name=<input>`. |

## When

Need a furnace placed or powered, or need a furnace product from held / available input (including ore already in furnace **`input`** because a drill dumps into it — never from drill `output`). Furnace put/take uses **`fuel` / `input` / `output`**. Confirm unlocks and craft costs live — never invent tech or recipes.

## Workflow

### Confirm recipe and inventory

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, live **`tile_width`×`tile_height`**. Re-`get_research` if locked. Never invent sizes (furnaces are usually **2×2**; do not copy assembler 3×3).
2. **`get_item`** `name=<product>` (and/or `<input>`) — confirm recipe ingredients / unlock. Furnaces auto-pick the smelting recipe from input — there is **no** furnace **`set_recipe`**. Vanilla examples: ore→matching plate; **`iron-plate` → `steel-plate`**; `stone` → `stone-brick`. Never invent ratios; re-read live.
3. **`get_inventory`** — note furnace/`<name>`, fuel, `<input>`, `<product>`, and any drill. Craft/gather first; never invent.

### Ore source (when `input` is a mined resource)

4. Prefer machine + collector:
   - Compose **`setup-mining-drill`** (`entity=burner-mining-drill`, `resource_name=<input>`) or inline: `observe` → `move` → `place` drill → `insert` fuel.
   - Burner drills dump at the **output port** (`drop_position`): onto the **ground**, or into a cover (**chest**, **furnace**, **belt**). Prefer aiming that port at a cover; **never** `take` from drill `output` (absent). Chest → `take` / read `output`; furnace → ore in **`input`**.
   - **Fallback (no cover):** `mine` **adjacent uncovered** resource; for piles at the drill **`drop_position`**, **`move`** next to them and **`pickup_items`**. **Never** hand-mine the tiles under the drill. Piles → **`pickup_items`**, not `mine` / not `take`.
   - One starter drill may already sit on another patch — craft a second drill or hand-`mine` the needed resource.
5. Skip this subsection when input is already held (e.g. `iron-plate` for steel) or already feeding the furnace.

### Place and power the furnace

6. **Clear footprint** — compose **`coordinates-and-terrain`**: furnaces are usually **even 2×2** — **`place` `x,y` is the integer entity center**, not the NW tile. **`observe`** / **`move`** within build distance but stand **outside** the pad; leave space matching live **`tile_width`/`tile_height`**. Avoid **living** trees, rocks, water, and existing machines. Felled-tree `*-stump` corpses (**`chop-tree`**) are **buildable** and do **not** block **`place`**. Poll **`get_state.agent.position`** / `moving` until settled. Near an ore source, stand off the resource tile.
7. **`place`** `name=<name>` if none is already in reach (item-cost). Confirm player-force furnace via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count). On `missing items`, gather/craft first.
8. **Power the furnace:**
   - **Burner** (`stone-furnace`, `steel-furnace`, …) — **`insert`** fuel (`inventory`: `fuel`, `item`: `wood` or `coal`). Omit `count` dumps all held fuel (≤1000); pass explicit `count` when sharing across burners. Fuel v0: starter **`wood`**, then mined **`coal`** (more wood → **`chop-tree`**). Prefer coal when wood is scarce. Confirm with **`get_entity_inventory`**.
   - **Electric** (`electric-furnace`) — needs electricity; **no** fuel `insert`. Compose skill **`power-poles-and-steam`** (steam island + poles) so the furnace shares a live electric network with a generator. Do **not** duplicate steam/pole place steps here; do **not** invent free power.

### Load, poll, take

9. **Load input** — when hand-loading, **`insert`** `item=<input>`, `inventory=input`. If a mining drill already covers this furnace’s input face with its **output port**, ore arrives in **`input`** without character `insert` — still power/fuel as above. Omit `count` to dump all held of that item from hand (capped at 1000); pass an explicit `count` when sharing across machines. Compose **`move`** if `out of range`. Never `insert` into furnace `output` — crafter output is take-only (`cannot insert`).
10. **Poll** — **`get_entity_inventory`** when the furnace chunk is charted (remote FoW-only read; map-range OK) and optionally **`observe_counts`** until `output` has `<product>`. Furnaces are real-time; do not assume same-tick products. Bound the wait; if empty after a long poll, check fuel/power/input and reload. **`insert`** / **`take`** still need **`move`** into ≈10.
11. **`take`** `<product>` from `output` into character main (walk into reach first) — omit `count` to take all available (capped at 1000); pass an explicit `count` only for a partial take.
12. Confirm with **`get_inventory`** (full character read) — not the capped `get_state` snippet alone.

Cross-link electric power construction to **`power-poles-and-steam`** only — no nested steam tutorial in this skill.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/take |
| `missing items` | Craft/gather the named furnace, input, fuel, or ingredients; never invent |
| `recipe locked` / locked furnace | Required tech not researched — re-`get_item` / `get_research`; never invent unlocks |
| `cannot place: …` / bare `cannot place` | Step off pad / clear occupied / re-aim — see **`coordinates-and-terrain`**; re-`observe` |
| `no inventory` on drill `output` | Expected — collector (chest/furnace/belt) or hand-mine adjacent / drop piles |
| `no inventory` / `cannot insert` | Wrong machine, full slot, bad key, or insert into crafter `output` (take-only) — fuel/input in; products out via `take` |
| electric furnace placed but idle | No electricity — compose **`power-poles-and-steam`** / connect poles; do not invent power tools here |
| empty `output` after wait | Still smelting, out of fuel/power/`input`, or wrong recipe input — re-read inventories / power |
| no matching ore on map | Stop — never fake ore |

No unbounded “smelt forever” daemon — one load → wait → take cycle (or a clear bounded failure). No Lua, shell, or raw RCON. Module slots OOS (#163).

## Memory

Optional: persist lessons / failed place tile or power gap in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` / re-observe before the next place/mine/insert/take — never treat stored counts as truth. Never write into delivery `factogent`.

## Out of scope

Drill place/power details beyond compose (`setup-mining-drill`). Steam island / pole construction details (`power-poles-and-steam`). Pack crafting (`make-red-science`). Assembler `set_recipe` (#253). Belt/inserter feed lines (`machine-to-machine-feed` / inserter / belt skills). Foundry or planet-unique smelting (surface-unique skills). Goals / next milestones.
