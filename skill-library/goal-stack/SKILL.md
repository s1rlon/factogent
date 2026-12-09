---
name: goal-stack
description: Load the v0 curriculum (through burner iron plates) — what’s next, which MCP reads matter, which burner skills to compose.
---

# Goal stack (v0)

Ask **what’s next?** Game truth only from Factorio MCP. Not a new MCP tool.

1. **`agent-alive`** — `get_state` has an agent.
2. **`iron-ore-in-hand-or-sight`** — `get_inventory` has `iron-ore` **or** `observe` / `observe_counts` finds it (never invent).
3. **`burner-machines-placed`** — player-force `burner-mining-drill` + `stone-furnace` via observe (optional `get_entity_inventory` fuel).
4. **`iron-plates-held`** — ≥1 `iron-plate` via `get_inventory`.

Active = first incomplete. Compose burner skills `setup-burner-drill` / `smelt-in-stone-furnace` / `burner-iron-plates`. Verify with **`critic-check`**. Red science → #13.
