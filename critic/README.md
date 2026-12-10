# critic

Live-state milestone checks over Factorio MCP JSON. Pure functions → `{ok, check, detail}`. **Never** achievements / RCON / save files.

| Check | Pass when |
|---|---|
| `agent-alive` | `get_state.agent` present |
| `iron-ore-in-hand-or-sight` | ore held or in `observe` / `observe_counts` |
| `burner-machines-placed` | player-force drill **and** furnace visible |
| `iron-plates-held` | ≥1 `iron-plate` (`get_inventory` preferred) |
| `copper-ore-in-hand-or-sight` | copper ore held or in sight |
| `copper-plates-held` | ≥1 `copper-plate` (`get_inventory` preferred) |
| `automation-science-held` | ≥1 `automation-science-pack` |
| `lab-placed` | player-force `lab` via observe / observe_counts |
| `automation-researched` | `get_research` shows technology `automation` with `researched=true` (#252) |

`evaluate_milestone(id, state=…, inventory=…, observe=…, research=…)`. Player: OpenCode skill **`critic-check`**. Smokes: `factorio-mcp/smoke_goal_critic.py`, `factorio-mcp/smoke_red_science.py`, `factorio-mcp/smoke_lab_research.py`. Windows / belt-assembler factory checks stay out of scope.

```bash
python3 -m unittest discover -s critic -v
```
