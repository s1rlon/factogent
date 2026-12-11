# goal-stack

Curriculum through Tier 4 Nauvis exit (`space-science-online`, #464). Pure data + thin progression helpers (stdlib). No Factorio I/O.

| ID | Meaning |
|---|---|
| `agent-alive` | `get_state` has an agent character |
| `iron-ore-in-hand-or-sight` | `get_inventory` has `iron-ore` **or** observe finds it |
| `burner-machines-placed` | Player-force drill + furnace via observe |
| `iron-plates-held` | ≥1 `iron-plate` via `get_inventory` |
| `copper-ore-in-hand-or-sight` | `get_inventory` has `copper-ore` **or** observe finds it |
| `copper-plates-held` | ≥1 `copper-plate` via `get_inventory` |
| `automation-science-held` | ≥1 `automation-science-pack` via `get_inventory` |
| `lab-placed` | Player-force `lab` via observe / observe_counts |
| `automation-researched` | Technology `automation` `researched=true` via `get_research` (#252) |
| `assembling-machine-held` | ≥1 `assembling-machine-1` via `get_inventory` (#290) |
| `assembling-machine-placed` | Player-force `assembling-machine-1` via observe / observe_counts (#290) |
| `steam-power-online` | Player-force `offshore-pump`, `boiler`, `steam-engine`, and electric pole with live `working` status or `steam` fluidbox (#459) |
| `assembler-producing` | Player-force powered, configured assembling machine (`status` not `no_recipe`/`no_power`) + inserter + active `working`/`full_output` or non-empty `output` (#459) |
| `red-science-automated` | Player-force configured assembling machine + belt + inserter + powered `lab` + live red-science delivery or research progress (#459) |
| `logistic-science-automated` | Player-force configured assembling machine + belt + inserter + powered `lab` + live `logistic-science-pack` delivery or green-pack tech progress (#461) |
| `steel-smelting-online` | Player-force active `boiler` + inserter + active furnace producing `steel-plate` output (#461) |
| `chemical-science-automated` | Player-force `pumpjack`, `oil-refinery`, `chemical-plant` (live fluid/working) + configured assembler + powered `lab` + `chemical-science-pack` flow or blue-tech progress (#462) |
| `defense-automated` | Player-force walls/gates + automated turret (inserter-fed gun, powered laser, or fueled flamethrower) (#462) |
| `robotics-online` | Player-force powered `roboport` + `construction-robot` in world/machine/chest + configured mall assembler with inserter or logistic chest (#462) |
| `rocket-silo-active` | Player-force powered `rocket-silo` working or fed rocket-part ingredients (`processing-unit` / `low-density-structure` / `rocket-fuel`) (#464) |
| `space-science-online` | Live `space-platform-hub` or `surface_count >= 2` + `space-science-pack` in `lab`/container or white-science tech active/researched (#464) |

API: `list_milestones()`, `get_milestone(id)`, `current(progress)`, `next_after(id)`. Progress is in-process only.

Player reachability: SI skill **`goal-stack`** (allowlisted). Critic: [`critic/`](../critic/) + SI skill **`critic-check`**. Shipped gate = **Nauvis exit** (`#464`); planned Slice 5 Space Age endgame progression lives in [`docs/milestones.md`](../docs/milestones.md).

```bash
python3 -m unittest discover -s goal-stack -v
```
