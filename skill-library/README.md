# skill-library

Reusable **OpenCode client skills** for the local Factorio player — markdown procedures via OpenCode’s `skill` tool, **not** Factorio MCP tools.

| Layer | Role |
|---|---|
| `skill-library/<id>/SKILL.md` | Procedure (YAML `name` + `description`) |
| `player/opencode.jsonc` | Discover `../skill-library` + allowlisted `skill` IDs |
| `factorio-mcp` | Game API only (`factorio_*`) |

## Skills

| ID | Purpose |
|---|---|
| `setup-burner-drill` | Place + fuel drill on a real ore patch (#10) |
| `smelt-in-stone-furnace` | Place/fuel furnace, load ore, take plates (#10) |
| `burner-iron-plates` | Early iron-plate loop (#10) |
| `goal-stack` | v0 curriculum through iron plates (#12) |
| `critic-check` | Verify active milestone from live MCP state (#12) |

Deny-`*` except `factorio_*` and these five skill IDs — not `skill` / `*` broadly. Packages: [`goal-stack/`](../goal-stack/), [`critic/`](../critic/). Smokes: `smoke_burner_plates.py`, `smoke_goal_critic.py`.
