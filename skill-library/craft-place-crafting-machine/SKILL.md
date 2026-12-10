---
name: craft-place-crafting-machine
description: Parameterized craft+place for a crafting-machine item (e.g. assembling-machine-1) — get_item unlock/cost → craft → clear footprint → place → observe; no set_recipe.
---

# Craft + place crafting machine

Hand-craft and place a **crafting-machine** item by **name**. How-only: the caller (or SI) supplies which machine; this skill does not pick milestones or strategy.

**Parameter:** `name` — vanilla item / placeable entity id (e.g. `assembling-machine-1`). Confirm live via **`get_item`**; never invent unlocks, costs, or footprints.

Curriculum gate (#290) uses **`name=assembling-machine-1`** after Automation. The same procedure covers later assemblers when unlocked. Placed machines may have **no recipe** — configuring recipes is a separate tool (`set_recipe`), not this skill.

## When

You already need a crafting-machine item or entity on the map (caller chose `name`). For `assembling-machine-1`, technology **`automation`** must be researched first.

## Workflow

1. **`get_item`** `name=<name>` — confirm unlocked / ingredients / `place_result`. Re-`get_research` if locked. Never invent costs; read live ingredients and collision size.
2. **`get_inventory`** — ensure ingredients (compose plate / circuit / gear skills as needed for that recipe). Never invent.
3. **`craft`** `recipe=<name>` → poll **`get_craft_queue`** / **`get_inventory`** until ≥1 held.
4. **Clear footprint** — **`observe`** / **`move`** within build distance; leave space for the entity’s collision box (assemblers are typically **3×3**). Avoid trees, rocks, water, and existing machines.
5. **`place`** `name=<name>` at the chosen tile. Confirm player-force entity via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count).

Optional: skill **`critic-check`** for the caller’s held/placed predicates (e.g. `assembling-machine-held` / `assembling-machine-placed` when `name=assembling-machine-1`).

## Errors

| MCP / mod text | What to do |
|---|---|
| `recipe locked` | Required tech not researched — re-`get_item` / `get_research`; for assembler-1 finish Automation first |
| `missing ingredients` | Gather/craft the named ingredients; never invent |
| `cannot place` / blocked footprint | Pick another clear tile matching the entity size; re-`observe` |
| `out of range` | **`move`** closer; retry place |
| `missing items` | Craft the machine first; never invent the item |

No same-tick assumptions. Do **not** call or invent `set_recipe`.

## Memory

Optional: note failed place tiles in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store inventory/map as truth. Never write into delivery `factogent`.

## Out of scope

`set_recipe` / recipe clear, rotate, ground pickup, belt/inserter factory lines, module slots. Full burner-skill consolidation remains [#182](https://github.com/s1rlon/factogent/issues/182) — this skill is the craft+place machine surface, not a rename of every burner-* skill.
