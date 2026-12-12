---
name: smelt-ore-to-plates
description: How to produce furnace plates from ore via Factorio MCP — mine or drill ore, place/fuel a stone furnace, load input, poll, take plates (ore/product parameterized; #182).
---

# Smelt ore to plates

Produce furnace plates (`iron-plate`, `copper-plate`, …) from matching ore. Prefer machines; never invent ore or plates. One parameterized how-skill (#182) — do **not** mint per-product `burner-*-plates` or `smelt-in-stone-furnace` tip IDs. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `ore` | Furnace input item — confirm live (`iron-ore`, `copper-ore`, `stone`, …). |
| `product` | Matching furnace output — confirm live (`iron-plate`, `copper-plate`, `stone-brick`, …). |
| Drill (optional) | When machine-mining: compose **`setup-mining-drill`** with `entity=burner-mining-drill` (or later drill) and `resource_name=<ore>`. |

## When

Need plates (or other stone-furnace products) from ore already held, taken from a **chest** at a drill `drop_position`, hand-mined, or already in a furnace **`input`** because a drill dumps into it — never from drill `output`. Furnace put/take uses **`fuel` / `input` / `output`**. Freeplay starters grant one `stone-furnace`. Steel plate / electric / steel furnaces → **`steel-and-furnaces`**.

## Workflow

1. **`get_inventory`** — note drill/furnace/fuel/`<ore>`/`<product>`. Confirm `ore`↔`product` live via **`get_item`** when unsure; never invent recipes.
2. **Ore source (prefer machine + collector):**
   - Compose **`setup-mining-drill`** (`entity=burner-mining-drill`, `resource_name=<ore>`) or inline: `observe` → `move` → `place` drill → `insert` fuel.
   - Burner drills dump at the **output port** (`drop_position`): onto the **ground**, or into a cover (**chest**, **furnace**, **belt**). Prefer aiming that port at a cover; **never** `take` from drill `output` (absent). Chest → `take` / read `output`; furnace → ore in **`input`** (put/take **`fuel` / `input` / `output`**).
   - **Fallback (no cover):** `mine` **adjacent uncovered** ore; for piles at the drill **`drop_position`**, **`move`** next to them and **`pickup_items`**. **Never** hand-mine the tiles under the drill. Piles → **`pickup_items`**, not `mine` / not `take`.
   - One starter drill may already sit on another patch — craft a second drill or hand-`mine` the needed `ore`.
3. **Furnace:**
   - **`move`** to a clear tile near the ore source (not on the resource tile). Poll position until settled.
   - **`place`** `stone-furnace` if none is already in reach (item-cost). On `missing items`, gather first. Compose **`coordinates-and-terrain`** for footprint (usually **2×2** entity center).
   - **`insert`** fuel (`inventory`: `fuel`, `item`: `wood` or `coal`) then ore (`inventory`: `input`, `item`: `<ore>`) when hand-loading. If a mining drill already covers this furnace’s input face with its **output port**, ore arrives in **`input`** without character `insert` — still **`insert`** fuel. Omit `count` to dump all held of that item from hand (capped at 1000); pass an explicit `count` when sharing fuel/ore across machines. Compose **`move`** if `out of range`. Never `insert` into furnace `output` — crafter output is take-only (`cannot insert`). Fuel v0: starter **`wood`**, then mined **`coal`** (more wood → **`chop-tree`**). Prefer coal when wood is scarce.
4. **Poll** — call **`get_entity_inventory`** when the furnace chunk is charted (remote FoW-only read; map-range OK) and optionally **`observe_counts`** until `output` has `<product>`. Furnaces are real-time; do not assume same-tick products. Bound the wait; if empty after a long poll, check fuel/input and refuel/reload. **`insert`** / **`take`** still need **`move`** into ≈10.
5. **`take`** `<product>` from `output` into character main (walk into reach first) — omit `count` to take all available plates in that inventory (capped at 1000); pass an explicit `count` only when you need a partial take.
6. Confirm with **`get_inventory`** (full character read) — not the capped `get_state` snippet alone.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry |
| `missing items` | Gather/craft ore, fuel, or furnace; never invent |
| `no inventory` on drill `output` | Expected — collector (chest/furnace/belt) or hand-mine adjacent / drop piles |
| `no inventory` / `cannot insert` | Wrong machine, full slot, bad key, or insert into crafter `output` (take-only) — fuel/input in; plates out via `take` |
| empty `output` after wait | Still smelting, out of fuel/ore, or wrong recipe input — re-read inventories |
| no matching ore on map | Stop — never fake ore |

No unbounded “smelt forever” daemon — one load → wait → take cycle (or a clear bounded failure). No module inventory (#163).

## Memory

Optional: persist lessons / failed approaches in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` / re-observe before the next place/mine/insert/take — never treat stored counts as truth. Never write into delivery `factogent`.

## Out of scope

Drill place/power details beyond compose (`setup-mining-drill`). Electric / steel furnaces and `steel-plate` (`steel-and-furnaces`). Pack crafting (`make-red-science`). Lab/research, factory belts. Goals / next milestones.
