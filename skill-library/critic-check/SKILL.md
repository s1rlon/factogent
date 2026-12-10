---
name: critic-check
description: Verify the active goal-stack milestone using live Factorio MCP reads — never achievements.
---

# Critic check (v0)

Ask **did that work?** Mirrors `critic/` predicates. **Live Factorio MCP predicates only** — never achievements, never memory-as-pass. Call only the MCP tools needed:

| Milestone | Reads | Pass |
|---|---|---|
| `agent-alive` | `get_state` | agent present |
| `iron-ore-in-hand-or-sight` | `get_inventory` / `observe` / `observe_counts` | ore held or in sight |
| `burner-machines-placed` | `observe` / `observe_counts` (+ optional `get_entity_inventory`) | player drill **and** furnace |
| `iron-plates-held` | `get_inventory` | ≥1 `iron-plate` |
| `copper-ore-in-hand-or-sight` | `get_inventory` / `observe` / `observe_counts` | copper ore held or in sight |
| `copper-plates-held` | `get_inventory` | ≥1 `copper-plate` |
| `automation-science-held` | `get_inventory` | ≥1 `automation-science-pack` |
| `lab-placed` | `observe` / `observe_counts` | player-force `lab` (not ghost) |
| `automation-researched` | `get_research` | technology `automation` `researched=true` |
| `assembling-machine-held` | `get_inventory` | ≥1 `assembling-machine-1` |
| `assembling-machine-placed` | `observe` / `observe_counts` | player-force `assembling-machine-1` (not ghost) |

On fail, do not fake success. Ghosts / enemy force do not count. No new MCP tools. Recipe config / belt-assembler factory checks stay out of scope.
