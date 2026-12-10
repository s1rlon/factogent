# goal-stack

v0 curriculum through first lab research (`automation-researched`). Pure data + thin progression helpers (stdlib). No Factorio I/O.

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
| `automation-researched` | Technology `automation` `researched=true` via `get_research` (local gate after packs; #252) |

API: `list_milestones()`, `get_milestone(id)`, `current(progress)`, `next_after(id)`. Progress is in-process only.

Player reachability: OpenCode skill **`goal-stack`** (allowlisted). Critic: [`critic/`](../critic/) + skill **`critic-check`**. Lab research compose: skill **`lab-research-automation`**. Windows validation / belt-assembler factory lines stay deferred.

```bash
python3 -m unittest discover -s goal-stack -v
```
