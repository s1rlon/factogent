# goal-stack

v0 curriculum through local phase-0 red science (`automation-science-held`). Pure data + thin progression helpers (stdlib). No Factorio I/O.

| ID | Meaning |
|---|---|
| `agent-alive` | `get_state` has an agent character |
| `iron-ore-in-hand-or-sight` | `get_inventory` has `iron-ore` **or** observe finds it |
| `burner-machines-placed` | Player-force drill + furnace via observe |
| `iron-plates-held` | ≥1 `iron-plate` via `get_inventory` |
| `copper-ore-in-hand-or-sight` | `get_inventory` has `copper-ore` **or** observe finds it |
| `copper-plates-held` | ≥1 `copper-plate` via `get_inventory` |
| `automation-science-held` | ≥1 `automation-science-pack` via `get_inventory` (local phase-0 gate) |

API: `list_milestones()`, `get_milestone(id)`, `current(progress)`, `next_after(id)`. Progress is in-process only.

Player reachability: OpenCode skill **`goal-stack`** (allowlisted). Critic: [`critic/`](../critic/) + skill **`critic-check`**. Lab feed / research writes / Windows validation / belt-assembler factory lines are deferred follow-ups after [#13](https://github.com/s1rlon/factogent/issues/13).

```bash
python3 -m unittest discover -s goal-stack -v
```
