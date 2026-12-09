# skill-library

Reusable **OpenCode client skills** for the local Factorio player. Markdown procedures the model loads via OpenCode’s `skill` tool — **not** Factorio MCP tools and **not** an MCP skill server.

## Exposure path

| Layer | Role |
|---|---|
| `skill-library/<id>/SKILL.md` | Procedure (YAML `name` + `description` for discovery) |
| `player/opencode.jsonc` | `skills: ["../skill-library"]` + allowlisted `skill` IDs |
| `factorio-mcp` | Game API only (`factorio_*` / unprefixed server names) |

Skills tell the player to call existing MCP tools (`observe`, `move`, `place`, `insert`, `take`, `get_entity_inventory`, `get_inventory`, `mine`, …). They never invent resources, run shell, or edit files.

## Skills (v0 — burner path, #10)

| ID (directory) | Purpose |
|---|---|
| `setup-burner-drill` | Place + fuel a burner mining drill on a real ore patch |
| `smelt-in-stone-furnace` | Place/fuel a stone furnace, load ore, take plates |
| `burner-iron-plates` | Early iron-plate loop composing the two skills above |

Permissions stay deny-`*` except `factorio_*` and these three `skill` IDs. Do not allow `skill` / `*` broadly.

## No-LLM proof

Same MCP sequence without a model: `factorio-mcp/smoke_burner_plates.py` (offline tests in `test_smoke_burner_plates.py`).
