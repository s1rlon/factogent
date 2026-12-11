---
name: steel-and-furnaces
description: How to place/use furnaces (name parameterized) and smelt steel-plate via Factorio MCP — electric furnace needs power from power-poles-and-steam; no per-furnace tip skills.
---

# Steel and furnaces

Place and run a **furnace** (any vanilla furnace tier) and smelt **`steel-plate`** from **`iron-plate`**. One parameterized how-skill (#182) — do **not** mint `stone-furnace-*` / `electric-furnace-*` tip IDs. Surface-agnostic shared mechanics. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Furnace item / entity id — confirm live via **`get_item`** (`stone-furnace`, `steel-furnace`, `electric-furnace`, …). |
| product | Smelt product to take — this skill’s primary product is `steel-plate` (input `iron-plate`). Early ore→plate loops stay in `smelt-in-stone-furnace` / plate skills. |

## When

Need a furnace placed or powered, or need `steel-plate` from held / available `iron-plate`. Confirm unlocks and craft costs live — never invent tech or recipes.

## Workflow

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, live **`tile_width`×`tile_height`**. Re-`get_research` if locked. Never invent sizes (furnaces are usually **2×2**; do not copy assembler 3×3).
2. **`get_item`** `name=steel-plate` (when smelting steel) — confirm recipe ingredients / unlock. Vanilla steel is **`iron-plate` → `steel-plate`** in a furnace (no `set_recipe`). Never invent ratios; re-read live.
3. **`get_inventory`** — ensure ≥1 of furnace `name` (or craft ingredients), enough `iron-plate` for steel, plus **fuel** for burner furnaces (`wood` / `coal`). Craft/gather first; never invent.
4. **Clear footprint** — compose **`coordinates-and-terrain`**: furnaces are usually **even 2×2** — **`place` `x,y` is the integer entity center**, not the NW tile. **`observe`** / **`move`** within build distance but stand **outside** the pad; leave space matching live **`tile_width`/`tile_height`**. Avoid **living** trees, rocks, water, and existing machines. Felled-tree `*-stump` corpses (**`chop-tree`**) are **buildable** and do **not** block **`place`**. Poll **`get_state.agent.position`** / `moving` until settled.
5. **`place`** `name=<name>` (item-cost). Confirm player-force furnace via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count).
6. **Power the furnace:**
   - **Burner** (`stone-furnace`, `steel-furnace`, …) — **`insert`** fuel (`inventory`: `fuel`, `item`: `wood` or `coal`). Omit `count` dumps all held fuel (≤1000); pass explicit `count` when sharing across burners. Prefer coal when wood is scarce. Confirm with **`get_entity_inventory`**. Cross-link fuel patterns from `smelt-in-stone-furnace` without rewriting the ore→plate loop.
   - **Electric** (`electric-furnace`) — needs electricity; **no** fuel `insert`. Compose skill **`power-poles-and-steam`** (steam island + poles) so the furnace shares a live electric network with a generator. Do **not** duplicate steam/pole place steps here; do **not** invent free power.
7. **Load input** — **`insert`** `item=iron-plate`, `inventory=input` (for steel). Furnaces auto-pick the smelting recipe from input — there is **no** furnace **`set_recipe`**. Never `insert` into furnace `output` — crafter output is take-only (`cannot insert`).
8. **Poll** — **`get_entity_inventory`** (and optionally **`observe_counts`**) until `output` has `steel-plate`. Furnaces are real-time; do not assume same-tick products. Bound the wait; if empty after a long poll, check fuel/power/input and reload.
9. **`take`** `steel-plate` from `output` into character main — omit `count` to take all available plates (capped at 1000).

Cross-link early iron/copper plate loops to `smelt-in-stone-furnace` / `burner-iron-plates` / `burner-copper-plates`. Cross-link electric power to **`power-poles-and-steam`** only — no nested steam tutorial in this skill.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/take |
| `missing items` | Craft/gather the named furnace, plates, or fuel; never invent |
| `recipe locked` / locked furnace | Required tech not researched — re-`get_item` / `get_research`; never invent unlocks |
| `cannot place: …` / bare `cannot place` | Step off pad / clear occupied / re-aim — see **`coordinates-and-terrain`**; re-`observe` |
| `no inventory` / `cannot insert` | Wrong machine, full slot, bad key, or insert into crafter `output` (take-only) — fuel/input in; products out via `take` |
| electric furnace placed but idle | No electricity — compose **`power-poles-and-steam`** / connect poles; do not invent power tools here |
| empty `output` after wait | Still smelting, out of fuel/power/`iron-plate`, or wrong input — re-read inventories / power |

No Lua, shell, or raw RCON. Module slots OOS (#163). Do **not** add per-furnace or per-product tip skill IDs.

## Memory

Optional: note a failed place tile or power gap in player ai-memory (`player` / `session1`). Always re-read live MCP before insert/take — never store plate counts as truth. Never write into delivery `factogent`.

## Out of scope

Ore→`iron-plate` / `copper-plate` burner loops (existing plate / `smelt-in-stone-furnace` skills). Steam island / pole construction details (`power-poles-and-steam`). Assembler `set_recipe` (#253). Belt/inserter feed lines (`machine-to-machine-feed` / inserter / belt skills). Foundry or planet-unique smelting (surface-unique skills).
