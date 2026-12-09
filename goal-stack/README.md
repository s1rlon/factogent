# goal-stack

v0 curriculum through burner iron plates. Pure data + thin progression helpers (stdlib). No Factorio I/O.

| ID | Meaning |
|---|---|
| `agent-alive` | `get_state` has an agent character |
| `iron-ore-in-hand-or-sight` | `get_inventory` has `iron-ore` **or** observe finds it |
| `burner-machines-placed` | Player-force drill + furnace via observe |
| `iron-plates-held` | ≥1 `iron-plate` via `get_inventory` |

API: `list_milestones()`, `get_milestone(id)`, `current(progress)`, `next_after(id)`. Progress is in-process only.

Player reachability: OpenCode skill **`goal-stack`** (allowlisted). Critic: [`critic/`](../critic/) + skill **`critic-check`**. Red science → [#13](https://github.com/s1rlon/factogent/issues/13).

```bash
python3 -m unittest discover -s goal-stack -v
```
