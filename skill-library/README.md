# skill-library

Reusable **OpenCode client skills** for the local Factorio player — markdown procedures via OpenCode’s `skill` tool, **not** Factorio MCP tools.

**How only:** skills teach Factorio mechanics (like a human tutorial); never goals, next steps, or strategy. Goal selection / “what to do” belongs to learning/SI (ai-memory providers), not skills — see [`docs/staging-player-skills-how-only.md`](../docs/staging-player-skills-how-only.md) (ingest → `decisions/player-skills-how-only.md`). Related: [#182](https://github.com/s1rlon/factogent/issues/182).

| Layer | Role |
|---|---|
| `skill-library/<id>/SKILL.md` | Procedure (YAML `name` + `description`) |
| `player/opencode.jsonc` | Completion play: discover `../skill-library` + nine skill IDs |
| `qa/opencode.jsonc` | Separate QA dir (#185): discover `../skill-library` + `skill` `*` |
| `factorio-mcp` | Game API only (`factorio_*`) |

## Skills

| ID | Purpose |
|---|---|
| `setup-burner-drill` | Place + fuel drill on a real ore patch (#10) |
| `smelt-in-stone-furnace` | Place/fuel furnace, load ore, take plates (#10) |
| `burner-iron-plates` | Early iron-plate loop (#10) |
| `burner-copper-plates` | Early copper-plate loop (#13) |
| `make-red-science` | 2.1 electronics→lab unlock → `automation-science-pack` (#13/#227) |
| `lab-research-automation` | Place/power/feed lab → `set_research` `automation` → verify (#252) |
| `goal-stack` | v0 curriculum through first lab research / `automation-researched` (#12/#13/#252) |
| `critic-check` | Verify active milestone from live MCP state (#12/#13/#252) |
| `file-player-feedback` | Allowlisted `gh issue create --repo s1rlon/factogent` for wrong instructions / missing-broken tools (#184) |

Completion **`player/`** (top-level human-launched): deny-`*` except `factorio_*`, minimal `memory_*` (ai-memory global plugin → **`player` / `session1`** via `player/.ai-memory.toml`), these nine skill IDs, and one narrow shell allow (`gh issue create --repo s1rlon/factogent *`) — not `skill` / `shell` / `*` broadly. **`qa/`** (#185, **PM-spawned per-feature playtest worker**) is a **superset** (`skill` `*` + create/list/view `gh` for label `qa`; pin `qa` / `session1`); `qa/opencode.jsonc` is that allowlist SoT. Memory may inform SI / learning continuity and `goal-stack` resume notes in the harness’s own scope only; **critic** and game facts stay **live** Factorio MCP only. Packages: [`goal-stack/`](../goal-stack/), [`critic/`](../critic/). Smokes: `smoke_burner_plates.py`, `smoke_goal_critic.py`, `smoke_red_science.py`, `smoke_lab_research.py`.
