---
name: burner-copper-plates
description: Early copper-plate loop — drill or hand-mine copper-ore, smelt in a stone furnace, take copper-plate via Factorio MCP (or sibling skills).
---

# Burner copper plates

Produce **`copper-plate`**. Prefer machines; never invent ore/plates.

## When

Need copper for red science. Compose `setup-burner-drill` (on **`copper-ore`**), `smelt-in-stone-furnace`, or inline the same `factorio_*` calls. One starter drill may already sit on iron — craft a second drill or hand-`mine`.

## Workflow

1. **`get_inventory`** — note drill/furnace/fuel/`copper-ore`/`copper-plate`.
2. Ore: `setup-burner-drill` on copper **or** hand-`mine` (`observe` + `mine` + poll). Prefer a **collector** at the drill `drop_position` and `take` from that entity; **never** `take` from drill `output` (absent). Hand-`mine` when no collector.
3. Smelt via `smelt-in-stone-furnace`; confirm with **`get_inventory`**.

## Errors

`out of range` → `move`; `missing items` → gather; `no inventory` on drill `output` → expected; no copper on map → stop (never fake ore).

## Memory

Optional: persist lessons / failed approaches in player ai-memory (`player` / `session1`) when useful. Always re-observe live before place/mine/insert/take — do not store inventory counts as truth. Never write into delivery `factogent`.

## Out of scope

Pack crafting (`make-red-science`), lab/research, factory belts.
