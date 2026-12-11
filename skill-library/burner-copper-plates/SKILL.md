---
name: burner-copper-plates
description: How to produce early copper-plate via Factorio MCP — drill or hand-mine copper-ore, smelt in stone furnace, take plates (or sibling skills).
---

# Burner copper plates

Produce **`copper-plate`**. Prefer machines; never invent ore/plates.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| ore | `copper-ore` (confirm live). |
| product | `copper-plate`. |

## When

Need copper for crafting or red science. Compose `setup-mining-drill` (`entity=burner-mining-drill`, `resource_name=copper-ore`), `smelt-in-stone-furnace`, or inline the same `factorio_*` calls. One starter drill may already sit on iron — craft a second drill or hand-`mine`.

## Workflow

1. **`get_inventory`** — note drill/furnace/fuel/`copper-ore`/`copper-plate`.
2. Ore: `setup-mining-drill` (`entity=burner-mining-drill`, `resource_name=copper-ore`) **or** hand-`mine` (`observe` + `mine` + poll). Burner drills dump at the **output port** (`drop_position`): onto the **ground**, or into a cover (**chest**, **furnace**, **belt**). Prefer aiming that port at a cover; **never** `take` from drill `output` (absent). Chest → `take` / read `output`; furnace → ore in **`input`** (put/take **`fuel` / `input` / `output`**). **No cover:** `mine` adjacent uncovered copper-ore; **`drop_position` piles** → **`move`** + **`pickup_items`** — never under the drill; piles → **`pickup_items`**, not `mine` / not `take`.
3. Smelt via `smelt-in-stone-furnace` (furnace already getting dump ore → fuel only, then `take` plates from `output`); confirm with **`get_inventory`**.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry |
| `missing items` | Gather/craft; never invent |
| `no inventory` on drill `output` | Expected — collector (chest/furnace/belt) or hand-mine |
| no copper on map | Stop — never fake ore |

## Memory

Optional: persist lessons / failed approaches in player ai-memory (`player` / `session1`) when useful. Always re-observe live before place/mine/insert/take — do not store inventory counts as truth. Never write into delivery `factogent`.

## Out of scope

Pack crafting (`make-red-science`), lab/research, factory belts.
