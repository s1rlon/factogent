---
name: burner-iron-plates
description: How to produce early iron-plate via Factorio MCP — burner drill on iron-ore, smelt in stone furnace, take plates (or sibling skills).
---

# Burner iron plates

Produce early **`iron-plate`** with the burner drill → furnace path. Prefer machines; fall back to hand-`mine` for ore when the drill is not ready.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| ore | `iron-ore` (confirm live). |
| product | `iron-plate`. |

## When

Need iron plates for crafting before belts/inserters. Compose sibling skills when helpful:

- OpenCode **`skill`** `setup-mining-drill` (`entity=burner-mining-drill`, `resource_name=iron-ore`)
- OpenCode **`skill`** `smelt-in-stone-furnace`

Or inline the same MCP sequences below. Game actions still only `factorio_*`.

## Workflow

1. **`get_inventory`** — note drill, furnace, fuel, `iron-ore`, `iron-plate`.
2. **Ore source (prefer machine + collector):**
   - Load **`setup-mining-drill`** with `entity=burner-mining-drill` and `resource_name=iron-ore` (or inline: `observe` → `move` → `place` drill → `insert` fuel).
   - Burner drills dump at the **output port** (`drop_position`): onto the **ground**, or into a cover (**chest**, **furnace**, **belt**). Orient so that port hits the cover when practical. **Never** `take` ore from drill `output` (drills have none). Chest cover → `take` / read chest `output`; furnace cover → ore lands in furnace **`input`** (furnace put/take = **`fuel` / `input` / `output`**).
   - **Fallback (no cover):** `mine` **adjacent uncovered** iron-ore; for piles at the drill **`drop_position`**, **`move`** next to them and **`pickup_items`**. **Never** hand-mine the tiles under the drill. Piles → **`pickup_items`**, not `mine` / not `take`.
3. **Smelt:** load **`smelt-in-stone-furnace`** (or inline place/fuel/`insert` ore into furnace `input` → poll → `take` `iron-plate` from furnace `output`). If the drill already dumps into the furnace, fuel it and skip hand-loading ore.
4. Confirm plates with **`get_inventory`** (full character read) — not the capped `get_state` snippet alone.

Fuel v0: starter **`wood`**, then mined **`coal`** (more wood → **`chop-tree`**). Do not invent ore or plates.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry |
| `missing items` | Gather/craft; never invent |
| `no inventory` on drill `output` | Expected — use collector (chest/furnace/belt) or hand-mine adjacent / drop piles |
| `cannot insert` | Re-observe slots; fix fuel/input keys |
| no iron on map | Stop — never fake ore |

## Memory

Optional: persist lessons / failed approaches in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` / re-observe before the next place/mine/insert/take — never treat stored counts as truth. Never write into delivery `factogent`.

## Out of scope

Module inventory (#163) and unbounded “produce N plates forever” daemons — stop after one successful plate take (or a clear bounded failure). Red packs: compose `make-red-science`.
