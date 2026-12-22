# Plan: Add `map_tag` MCP tool (`set` / `delete` / `list`) for persistent in-save Factorio chart tags

**GitHub issue:** [#823](https://github.com/s1rlon/factogent/issues/823)
**After merge:** [#902](https://github.com/s1rlon/factogent/pull/902) @ `6f5515d` on `main` (mod **0.3.97** / MCP **0.3.102**)

> **Queue note:** `P3, parallel`. Tiny, self-contained mod module (`map_tag.lua`) + MCP tool. **Ordering vs [#822](https://github.com/s1rlon/factogent/issues/822) matters — land after [#904](https://github.com/s1rlon/factogent/pull/904):** the #822 *plan doc* merged via #824, but its *implementation* PR #904 (in revision after review, unmerged) adds `get_factory_overview`, which **reads** player chart tags with the agent blip excluded (`storage.agent_chart_tag_number`; verified in #904's diff + its offline guard) — both tools must agree on the same exclusion; #904 also owns README "Thirty-two" (map_tag follows with "Thirty-three") and touches the same skill/instructions files.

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
- **`action` is required** — explicit value in `{"set", "delete", "list"}`; omitted/unknown → `bad arguments` (no default action, no accidental writes).
- **`action == "list"`**:
  - Calls `force.find_chart_tags(surface)` (under `pcall` closure).
  - Filters out `tag.tag_number == storage.agent_chart_tag_number`.
  - Sorts by `tag_number` ascending, caps at `TAGS_CAP = 100`; sets `truncated = true` when the cap is reached (`count` = returned rows; `truncated` omitted when false — #904 / observe-pagination precedent) so truncation is never hidden.
  - Returns `util.ok_result({ surface = surface.name, count = #rows, truncated?, tags = rows })` where each row is `{ tag_number, position = {x, y}, text, icon? }` (row shape agrees with #904's `get_factory_overview` tag rows).
- **`action == "set"`**:
  - Requires numeric finite `x`, `y` and non-empty string `text` (length ≤ `TEXT_MAX = 80` chars; trim or reject empty/too-long with `bad arguments`).
  - Optional `icon`: string item/fluid/virtual-signal prototype name (if provided, resolve `{ type = "item"|"fluid"|"virtual", name = icon }` by checking `prototypes.item`, `prototypes.fluid`, `prototypes.virtual_signal`; unknown icon → `unknown icon`).
  - **FoW gate:** check `agent.is_chunk_explored(force, surface, { x = math.floor(x / 32), y = math.floor(y / 32) })`; if uncharted, return `util.err_result("uncharted")` (never chart fog!).
  - Calls `force.add_chart_tag(surface, spec)` under `pcall`; returns `util.ok_result({ surface = surface.name, tag = { tag_number, position, text, icon? } })`.
  - **Always-create semantics (decision):** the engine's `add_chart_tag` **always creates** a new tag — there is no upsert API. Repeated `set` at the same position therefore yields duplicate tags; **move/rename = `delete` then `set`** (documented in the tool description + README row). Rejected upsert-via-`find_chart_tags` position match: ambiguous (several tags can share a position) and would silently destroy an unrelated tag.
- **`action == "delete"`**:
  - Requires positive integer `tag_number`.
  - Rejects `tag_number == storage.agent_chart_tag_number` with `util.err_result("cannot delete agent tag")`.
  - Finds matching tag in `force.find_chart_tags(surface)`; if absent, returns `util.err_result("unknown tag")`; otherwise calls `tag.destroy()` and returns `util.ok_result({ surface = surface.name, deleted = tag_number })`.

### 2. MCP registration & version pins
- Register **`map_tag`** in `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, and `server.py`.
- **Write-tool specifics (decisions):** no tool annotations — write tools carry no `readOnlyHint` (precedent: `mine`/`place`); **exclude from `ANNOUNCE_TOOLS`** (`mcp_announce.py`) — a chart tag is inherently human-visible on the map, the same rationale as `chat` not being auto-announced (stated so the implementor doesn't guess; README announce list stays unchanged).
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time.
- **Pending pin-claim chain (disclose, don't absorb):** main @ `6f5515d` is mod **0.3.97** / MCP **0.3.102** (#902 merged); **#904** (unmerged, in revision round — its fix head keeps the claim) holds **0.3.98/0.3.103**. While #904 is open the next free numbers are **0.3.99/0.3.104** — the same numbers you get after it merges. Implement by rebasing from the then-current main tip at implement time and re-sequencing pins from there (the sequential-pin rule covers pins; #822-plan precedent) — no literal claim baked into this plan.

## Scope

### In scope
- `factorio-api/mod/factogent-api/map_tag.lua` + `control.lua` + `info.json`.
- `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`.
- `docs/factorio-api.md`, `docs/staging-map-tag-tool.md`, `docs/memory.md`.
- `skill-library/coordinates-and-terrain/SKILL.md` + `player/instructions.md` — see **Player skills** (land after #904; it touches both files).
- `factorio-mcp/test_offline.py` — schema checks, tool-list update, Lua static guards (`agent.is_chunk_explored` FoW gate, `storage.agent_chart_tag_number` protection, no character spawn, `TAGS_CAP`), and `LIVE_TEST_COUNT` bump (currently 65 — "update on add/drop", #731 convention).
- `factorio-mcp/live_tests/test_live_vision.py` — live Factorio 2.1 round-trip (map/FoW domain module; `test_live.py` is a shim since the #832 split; same module #904 extends): `map_tag(action="set", x=0, y=0, text="Test Hub", icon="iron-plate")` → `list` includes it and excludes agent pin → `delete` removes it → `set` on far uncharted coords returns `uncharted` error.

### Out of scope
- Moving or modifying the mod-managed agent pin (`agent.sync_chart_tag` stays untouched).
- Automatic auto-tagging of districts (agents choose meaningful names themselves; the #822 plan doc is merged but its implementation PR **#904 is unmerged** — once it lands, `get_factory_overview` summarizes nearby player chart tags per zone; `map_tag` `set` semantics stay independent of it).

## Player skills

- `skill-library/coordinates-and-terrain/SKILL.md` — short how-only, surface-agnostic update in the **Charting / fog of war** section: `map_tag` = persistent named map bookmarks inside the save (`set`/`delete`/`list`), FoW-gated (charted chunk required, mirrors the in-game rule), agent blip protected (`list` excludes / `delete` refuses `storage.agent_chart_tag_number`); always-create — move/rename via delete-then-set. Ships in the **same** implement PR (which lands after [#904](https://github.com/s1rlon/factogent/pull/904) — its unmerged update touches the same file: Macro row + Macro patch survey); skill already allowlisted — body update only.
- `player/instructions.md` — tool-index row: name `map_tag` among the spatial writes (persistent bookmarks; which-tool note vs the `observe_map`/`find_patches` reads). Ships in the **same** implement PR, landing after #904 (it touches the Macro row of the same index).
- `factorio-mcp/README.md` — tool-list count sequencing **"Thirty-one" (main) → "Thirty-two" (#904) → "Thirty-three" (map_tag)**, tool-table row, and the announce list unchanged (`map_tag` excluded from `ANNOUNCE_TOOLS`).
- No new skill → no `player/opencode.jsonc` allowlist change beyond the above. How-only (never goals/strategy); surface-agnostic (chart tags work on every surface via `surface=`).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate — **2,000 churn lines** per `scripts/check_pr_contract.py` `SIZE_TARGET = 2000`, fails at/over).
2. Live Factorio 2.1 round-trip (`set` → `list` → `delete` + uncharted `set` rejection + agent pin protection) passes in `live_tests/test_live_vision.py`; `LIVE_TEST_COUNT` bumped in `test_offline.py`.
3. Impl PR uses the conventional commit type **`feat(mcp):`** (touches both the mod and the MCP server), per the #822-plan precedent.

## Risks & Notes

- **Factorio 2.1 `SignalID` for `add_chart_tag` icon:** the mod's own call at `agent.lua:147` passes `{ position, text }` only — **no `icon`** field (verified on main). The icon shape is justified by the official 2.1.28 runtime docs — `ChartTagSpec.icon = SignalID{type, name}`, types item/virtual/fluid — not by that call; verify item/fluid/virtual icons in `live_tests/test_live_vision.py`.
- **Expected diff size:** ~220–340 lines net — tiny, clean PR well under the 2,000-churn CI gate.
