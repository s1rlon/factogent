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
| `assembling-machine-held` | ≥1 `assembling-machine-1` via `get_inventory` (#290) |
| `assembling-machine-placed` | player-force `assembling-machine-1` via observe / observe_counts (#290) |
| `steam-power-online` | player-force `offshore-pump`, `boiler`, `steam-engine`, electric pole + `working` or `steam` fluidbox (#459) |
| `assembler-producing` | player-force configured, powered assembling machine + inserter + `working`/`full_output` or non-empty `output` (#459) |
| `red-science-automated` | player-force configured assembling machine + belt + inserter + powered `lab` + live flow/research progress (#459) |
| `logistic-science-automated` | player-force configured assembling machine + belt + inserter + powered `lab` + `logistic-science-pack` in assembler `output`/lab `input` or green-pack tech progress (#461) |
| `steel-smelting-online` | player-force active `boiler` + inserter + active furnace + `steel-plate` in furnace `output` (#461) |
| `chemical-science-automated` | player-force `pumpjack` + `oil-refinery` + `chemical-plant` (live fluid/working) + configured assembler + powered `lab` + `chemical-science-pack` flow/blue-tech (#462) |
| `defense-automated` | player-force `stone-wall`/`gate` + automated turret (inserter-fed gun, powered laser, or fueled flamethrower) (#462) |
| `robotics-online` | player-force powered `roboport` + `construction-robot` in world/machine/chest + configured mall assembler with inserter/logistic chest (#462) |
| `rocket-silo-active` | player-force powered `rocket-silo` working or fed rocket-part ingredients (`processing-unit` / `low-density-structure` / `rocket-fuel`) (#464) |
| `space-science-online` | player-force `space-platform-hub` or `surface_count >= 2` + `space-science-pack` in `lab`/container or white-science tech active/researched (#464) |

`evaluate_milestone(id, state=…, inventory=…, observe=…, research=…)`. Player: SI skill **`critic-check`**. Automation predicates live in [`critic/automation.py`](automation.py), [`critic/midgame.py`](midgame.py), and [`critic/nauvis_exit.py`](nauvis_exit.py). Smokes: `factorio-mcp/smoke_goal_critic.py`, `factorio-mcp/smoke_red_science.py`, `factorio-mcp/smoke_lab_research.py`, `factorio-mcp/smoke_assembler_place.py`. Planned Slice 5 predicates live in [`docs/milestones.md`](../docs/milestones.md).

```bash
python3 -m unittest discover -s critic -v
```
