---
name: burner-iron-plates
description: Early iron-plate loop — set up a burner drill on iron-ore, smelt in a stone furnace, and take iron-plate using existing Factorio MCP tools (or sibling skills).
---

# Burner iron plates

Produce early **`iron-plate`** with the burner drill → furnace path. Prefer machines; fall back to hand-`mine` for ore when the drill is not ready.

## When

Need iron plates for crafting before belts/inserters. Compose sibling skills when helpful:

- OpenCode **`skill`** `setup-mining-drill` (`entity=burner-mining-drill`, `resource_name=iron-ore`)
- OpenCode **`skill`** `smelt-in-stone-furnace`

Or inline the same MCP sequences below. Game actions still only `factorio_*`.

## Workflow

1. **`get_inventory`** — note drill, furnace, fuel, `iron-ore`, `iron-plate`.
2. **Ore source (prefer machine + collector):**
   - Load **`setup-mining-drill`** with `entity=burner-mining-drill` and `resource_name=iron-ore` (or inline: `observe` → `move` → `place` drill → `insert` fuel).
   - Orient the drill so `drop_position` hits a **belt** or **chest** when practical; then `take` / read from a **chest** cover — **never** `take` ore from drill `output` (drills have none) and do **not** treat a furnace input face as the drop cover.
   - **Fallback (no cover):** `mine` **adjacent uncovered** iron-ore or piles at the drill **`drop_position`** (`observe` + `mine` + poll `get_state` / `#8` smoke). **Never** hand-mine the tiles under the drill. Piles → **`mine`**, not `take`.
3. **Smelt:** load **`smelt-in-stone-furnace`** (or inline place/fuel/insert ore → poll → `take` `iron-plate` from furnace `output`).
4. Confirm plates with **`get_inventory`** (full character read) — not the capped `get_state` snippet alone.

Fuel v0: starter **`wood`**, then mined **`coal`**. Do not invent ore or plates.

## Errors

Same as sibling skills: `out of range` → `move`; `missing items` → gather; `no inventory` on drill `output` → expected (collector or hand-mine); `cannot insert` → re-observe and fix slots. Never fake resources.

## Memory

Optional: persist lessons / failed approaches in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` / re-observe before the next place/mine/insert/take — never treat stored counts as truth. Never write into delivery `factogent`.

## Out of scope here

Module inventory (#163) and unbounded “produce N plates forever” daemons — stop after one successful plate take (or a clear bounded failure). Red packs: compose `make-red-science`.
