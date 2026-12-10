---
name: goal-stack
description: Load the v0 curriculum (through assembler craft+place / assembling-machine-placed) — what’s next, which MCP reads matter, which skills to compose.
---

# Goal stack (v0)

Ask **what’s next?** Game truth only from Factorio MCP. Not a new MCP tool.

You **may read** player ai-memory (`player` / `session1`) for resume / prior SI notes when choosing what’s next. Still **verify** the active milestone with live MCP before acting. Do not treat memory as tick/inventory/map truth; do not write into delivery `factogent`.

1. **`agent-alive`** — `get_state` has an agent.
2. **`iron-ore-in-hand-or-sight`** — `get_inventory` has `iron-ore` **or** `observe` / `observe_counts` finds it (never invent).
3. **`burner-machines-placed`** — player-force `burner-mining-drill` + `stone-furnace` via observe (optional `get_entity_inventory` fuel).
4. **`iron-plates-held`** — ≥1 `iron-plate` via `get_inventory`.
5. **`copper-ore-in-hand-or-sight`** — `get_inventory` has `copper-ore` **or** observe finds it (never invent).
6. **`copper-plates-held`** — ≥1 `copper-plate` via `get_inventory`.
7. **`automation-science-held`** — ≥1 `automation-science-pack` via `get_inventory`.
8. **`lab-placed`** — player-force `lab` via `observe` / `observe_counts`.
9. **`automation-researched`** — technology `automation` with `researched=true` via `get_research`.
10. **`assembling-machine-held`** — ≥1 `assembling-machine-1` via `get_inventory`.
11. **`assembling-machine-placed`** — player-force `assembling-machine-1` via `observe` / `observe_counts` (local gate after Automation; #290).

Active = first incomplete. Compose `setup-mining-drill` (`entity=burner-mining-drill`) / `smelt-in-stone-furnace` / `burner-iron-plates` / `burner-copper-plates` / `make-red-science` / `lab-research-automation` / `craft-place-crafting-machine` (`name=assembling-machine-1`). Verify with **`critic-check`**. After place, assembler recipe config is MCP **`set_recipe`** (#253); belt-assembler factory lines stay deferred.
