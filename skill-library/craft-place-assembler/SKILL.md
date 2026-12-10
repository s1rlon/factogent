---
name: craft-place-assembler
description: Craft assembling-machine-1 after Automation unlock, place a clear 3×3 footprint, verify via observe — Factorio MCP compose only; no set_recipe.
---

# Craft + place assembling machine

Hand-craft and place **`assembling-machine-1`**. How-only: do not pick the next milestone here — compose MCP tools when you already need an assembler item or entity. Placed machines may have **no recipe** — configuring recipes is a separate tool (`set_recipe`), not this skill.

## When

Technology **`automation`** is researched (or you already need an assembler). Prefer after `lab-research-automation`.

## Workflow

1. **`get_item`** `name=assembling-machine-1` — confirm unlocked / ingredients / `place_result`. Re-`get_research` if still locked. Never invent costs; read live ingredients.
2. **`get_inventory`** — ensure enough `iron-plate`, `iron-gear-wheel`, and `electronic-circuit` (compose `burner-iron-plates` / `burner-copper-plates` / `make-red-science` intermediates as needed). Never invent.
3. **`craft`** `assembling-machine-1` → poll **`get_craft_queue`** / **`get_inventory`** until ≥1 held. Optional: skill **`critic-check`** → `assembling-machine-held`.
4. **Find a clear 3×3** — **`observe`** / **`move`** within build distance; avoid trees, rocks, water, and existing machines.
5. **`place`** `assembling-machine-1` at the chosen tile. Confirm player-force entity via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count). Optional: **`critic-check`** → `assembling-machine-placed`.

Vanilla ids: `assembling-machine-1`, `iron-plate`, `iron-gear-wheel`, `electronic-circuit`, technology `automation`.

## Errors

| MCP / mod text | What to do |
|---|---|
| `recipe locked` | Automation not researched — finish `lab-research-automation` / re-`get_research` |
| `missing ingredients` | Gather/craft the named ingredients; never invent |
| `cannot place` / blocked footprint | Pick another clear 3×3; re-`observe` |
| `out of range` | **`move`** closer; retry place |
| `missing items` | Craft the assembler first; never invent the item |

No same-tick assumptions. Do **not** call or invent `set_recipe`.

## Memory

Optional: note failed place tiles in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store inventory/map as truth. Never write into delivery `factogent`.

## Out of scope

`set_recipe` / recipe clear, rotate, ground pickup, belt/inserter factory lines, module slots.
