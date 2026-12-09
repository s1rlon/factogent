# critic

Live-state milestone checks over Factorio MCP JSON. Pure functions → `{ok, check, detail}`. **Never** achievements / RCON / save files.

| Check | Pass when |
|---|---|
| `agent-alive` | `get_state.agent` present |
| `iron-ore-in-hand-or-sight` | ore held or in `observe` / `observe_counts` |
| `burner-machines-placed` | player-force drill **and** furnace visible |
| `iron-plates-held` | ≥1 `iron-plate` (`get_inventory` preferred) |

`evaluate_milestone(id, state=…, inventory=…, observe=…)`. Player: OpenCode skill **`critic-check`**. Smoke: `factorio-mcp/smoke_goal_critic.py`.

```bash
python3 -m unittest discover -s critic -v
```
