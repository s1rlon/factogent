# goal-stack

v0 curriculum through assembler craft+place (`assembling-machine-placed`). Pure data + thin progression helpers (stdlib). No Factorio I/O.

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

API: `list_milestones()`, `get_milestone(id)`, `current(progress)`, `next_after(id)`. Progress is in-process only.

Player reachability: OpenCode skill **`goal-stack`** (allowlisted). Critic: [`critic/`](../critic/) + skill **`critic-check`**. Lab research: **`lab-research-automation`**. Craft+place machines: parameterized **`craft-place-crafting-machine`** (`name=assembling-machine-1` for this gate; [#182](https://github.com/s1rlon/factogent/issues/182)). Local gate shipped today = **assembler crafted + placed**; planned post-assembler progression through Nauvis exit and Space Age victory lives in [`docs/milestones.md`](../docs/milestones.md) (next active slice: [#459](https://github.com/s1rlon/factogent/issues/459) / [`docs/plans/459-post-assembler-milestones.md`](../docs/plans/459-post-assembler-milestones.md)).

```bash
python3 -m unittest discover -s goal-stack -v
```
