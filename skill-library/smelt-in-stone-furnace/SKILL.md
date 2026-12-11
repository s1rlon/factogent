---
name: smelt-in-stone-furnace
description: How to place and fuel a stone furnace, load ore, poll until plates appear, and take output via Factorio MCP insert/take/get_entity_inventory.
---

# Smelt in stone furnace

Place (or reuse) a `stone-furnace`, fuel it, load ore, wait for plates, and **`take`** them. MCP tools only.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| ore | `iron-ore` or `copper-ore` (confirm live in inventory). |
| product | Matching plate (`iron-plate` / `copper-plate`). |

## When

Need plates from ore already in character inventory (hand-mined, or taken from a **collector** at a drill `drop_position` — not from drill `output`). Freeplay starters grant one furnace.

## Workflow

1. **`get_inventory`** — confirm `stone-furnace` (if placing), fuel (`wood`/`coal`), and ore (`iron-ore` or `copper-ore`). Mine coal if fuel is gone; for more wood compose **`chop-tree`**.
2. **`move`** to a clear tile near the ore source (not on the resource tile). Poll position until settled.
3. **`place`** `stone-furnace` if none is already in reach (item-cost). On `missing items`, gather first.
4. **`insert`** fuel (`inventory`: `fuel`) then ore (`inventory`: `input`). Omit `count` to dump all held of that item from hand (capped at 1000); pass an explicit `count` when sharing fuel/ore across machines. Compose **`move`** if `out of range`. Never `insert` into furnace `output` — crafter output is take-only (`cannot insert`).
5. **Poll** — call **`get_entity_inventory`** (and optionally **`observe_counts`**) until `output` has plates (`iron-plate` / `copper-plate`). Furnaces are real-time; do not assume same-tick products. Bound the wait; if empty after a long poll, check fuel/input and refuel/reload.
6. **`take`** plates from `output` into character main — omit `count` to take all available plates in that inventory (capped at 1000); pass an explicit `count` only when you need a partial take.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry |
| `missing items` | Get ore/fuel/furnace via mine/craft/collector take — never invent |
| `no inventory` / `cannot insert` | Wrong machine, full slot, bad key, or insert into crafter `output` (take-only) — fuel/input in; plates out via `take` |
| empty `output` after wait | Still smelting, out of fuel/ore, or wrong recipe input — re-read inventories |

No unbounded “smelt forever” daemon in this skill — one load → wait → take cycle. No module inventory (#163).

## Memory

Optional: note a failed approach in player ai-memory (`player` / `session1`) when useful. Always re-read live inventories before insert/take — do not store plate counts as truth. Never write into delivery `factogent`.

## Out of scope

Drill setup (`setup-mining-drill`). Electric / steel furnaces (`steel-and-furnaces`). Goals / next milestones.
