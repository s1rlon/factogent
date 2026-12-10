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
| `burner-copper-plates` | Early copper-plate loop (#13) |
| `make-red-science` | Plates → gear → `automation-science-pack` (#13) |
| `goal-stack` | v0 curriculum through red science packs held (#12/#13) |
| `critic-check` | Verify active milestone from live MCP state (#12/#13) |

Deny-`*` except `factorio_*`, minimal `memory_*` (existing ai-memory global plugin → **`player` / `session1`** via `player/.ai-memory.toml`), and these seven skill IDs — not `skill` / `*` broadly. Memory may inform SI / learning continuity and `goal-stack` resume notes in that player scope only; **critic** and game facts stay **live** Factorio MCP only. Packages: [`goal-stack/`](../goal-stack/), [`critic/`](../critic/). Smokes: `smoke_burner_plates.py`, `smoke_goal_critic.py`, `smoke_red_science.py`.
