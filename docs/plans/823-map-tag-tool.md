# Plan: Add `map_tag` MCP tool (`set` / `delete` / `list`) for persistent in-save Factorio chart tags

**GitHub issue:** [#823](https://github.com/s1rlon/factogent/issues/823)
**After merge:** [#801](https://github.com/s1rlon/factogent/pull/801) @ `86b6b8f` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P3, parallel`. Tiny, self-contained mod module (`map_tag.lua`) + MCP tool. Pairs with [#822](https://github.com/s1rlon/factogent/issues/822) (`get_factory_overview` automatically surfaces player chart tags per zone) — independent and can land in either order.

## Goal

Let play agents leave persistent, human-visible spatial bookmarks (`"Iron Smelting"`, `"Main Bus"`, `"Oil Outpost"`, `"Rocket Silo"`) directly inside the Factorio save file via Factorio's native chart-tag API (`force.add_chart_tag`, `force.find_chart_tags`, `tag.destroy`):

- Stored in the save itself (never drifts across saves/resets, works identically in Cloud and local harnesses without `ai-memory`).
- Visible to human spectators right on the Factorio map.
- FoW-honest (`set` requires an explored/charted chunk, matching Factorio's in-game rule) and never spawns the character.
- Protects the mod-managed agent position pin (`storage.agent_chart_tag_number`) from being listed or deleted.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. Mod module: `factorio-api/mod/factogent-api/map_tag.lua` + `control.lua`

Single remote **`factogent.map_tag(args)`** (`ALLOWED_KEYS`: `action`, `surface`, `x`, `y`, `text`, `icon`, `tag_number`):

- Resolve `surface` via `util.resolve_surface(args.surface)` (default `"nauvis"`) and `force = game.forces["player"]`.
- Never spawns the agent character.
- **`action == "list"`** (default when `action` omitted? Require explicit `action` in `{"set", "delete", "list"}` to avoid accidental writes):
  - Calls `force.find_chart_tags(surface)` (under `pcall` closure).
  - Filters out `tag.tag_number == storage.agent_chart_tag_number`.
  - Sorts by `tag_number` ascending, caps at `TAGS_CAP = 100`.
  - Returns `util.ok_result({ surface = surface.name, count = #rows, tags = rows })` where each row is `{ tag_number, position = {x, y}, text, icon? }`.
- **`action == "set"`**:
  - Requires numeric finite `x`, `y` and non-empty string `text` (length ≤ `TEXT_MAX = 80` chars; trim or reject empty/too-long with `bad arguments`).
  - Optional `icon`: string item/fluid/virtual-signal prototype name (if provided, resolve `{ type = "item"|"fluid"|"virtual", name = icon }` by checking `prototypes.item`, `prototypes.fluid`, `prototypes.virtual_signal`; unknown icon → `unknown icon`).
  - **FoW gate:** check `agent.is_chunk_explored(force, surface, { x = math.floor(x / 32), y = math.floor(y / 32) })`; if uncharted, return `util.err_result("uncharted")` (never chart fog!).
  - Calls `force.add_chart_tag(surface, spec)` under `pcall`; returns `util.ok_result({ surface = surface.name, tag = { tag_number, position, text, icon? } })`.
- **`action == "delete"`**:
  - Requires positive integer `tag_number`.
  - Rejects `tag_number == storage.agent_chart_tag_number` with `util.err_result("cannot delete agent tag")`.
  - Finds matching tag in `force.find_chart_tags(surface)`; if absent, returns `util.err_result("unknown tag")`; otherwise calls `tag.destroy()` and returns `util.ok_result({ surface = surface.name, deleted = tag_number })`.

### 2. MCP registration & version pins
- Register **`map_tag`** in `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, and `server.py`.
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time.

## Scope

### In scope
- `factorio-api/mod/factogent-api/map_tag.lua` + `control.lua` + `info.json`.
- `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`.
- `docs/factorio-api.md`, `docs/staging-map-tag-tool.md`, `docs/memory.md`.
- `factorio-mcp/test_offline.py` — schema checks, tool-list update, Lua static guards (`agent.is_chunk_explored` FoW gate, `storage.agent_chart_tag_number` protection, no character spawn, `TAGS_CAP`).
- `factorio-mcp/test_live.py` — live Factorio 2.1 round-trip: `map_tag(action="set", x=0, y=0, text="Test Hub", icon="iron-plate")` → `list` includes it and excludes agent pin → `delete` removes it → `set` on far uncharted coords returns `uncharted` error.

### Out of scope
- Moving or modifying the mod-managed agent pin (`agent.sync_chart_tag` stays untouched).
- Automatic auto-tagging of districts (agents choose meaningful names themselves; `get_factory_overview` `#822` already summarizes unnamed zones automatically).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 round-trip (`set` → `list` → `delete` + uncharted `set` rejection + agent pin protection) passes.

## Risks & Notes

- **Factorio 2.1 `SignalID` for `add_chart_tag` icon:** `agent.lua:147` already calls `force.add_chart_tag(surface, { position = ..., icon = { type = "virtual", name = ... }, text = ... })` on 2.1 — mirror that exact `SignalID` shape and verify item/fluid/virtual icons in `test_live.py`.
- **Expected diff size:** ~220–340 lines net — tiny, clean PR well under the 1,000-line CI gate.
