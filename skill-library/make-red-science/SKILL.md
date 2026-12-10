---
name: make-red-science
description: Phase-0 red science — ensure iron+copper plates, craft iron-gear-wheel, then automation-science-pack via Factorio MCP craft/get_craft_queue/get_inventory.
---

# Make red science

Hold ≥1 **`automation-science-pack`**. Hand-craft is OK (assemblers need Automation research).

## Workflow

1. **`get_inventory`** — need ≥2 `iron-plate` + ≥1 `copper-plate` (prefer full inventory).
2. Missing iron → `burner-iron-plates`; missing copper → `burner-copper-plates`. Never invent.
3. **`craft`** `iron-gear-wheel`; poll **`get_craft_queue`** / **`get_inventory`**.
4. **`craft`** `automation-science-pack`; confirm pack in main. Optional: `critic-check` → `automation-science-held`.

Vanilla ids: `iron-gear-wheel`, `automation-science-pack`.

## Errors

Craft/`missing ingredients` → gather via plate skills. No copper → stop. No same-tick assumptions.

## Memory

Optional: note failed craft sequences in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` before craft — never store plate/pack counts as truth. Never write into delivery `factogent`.

## Out of scope

Lab feed / `set_research`, Windows validation, belt/assembler factory lines.
