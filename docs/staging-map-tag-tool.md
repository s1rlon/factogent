# Staging: #823 `map_tag` — persistent in-save Factorio chart tags (`set`/`delete`/`list`)

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/map-tag-persistent-chart-tags.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #825 SIGNOFF @ `6bb8323`; implemented per plan)

1. **One new write tool: `map_tag`.** Persistent, human-visible spatial
   bookmarks (`"Iron Smelting"`, `"Main Bus"`, `"Oil Outpost"`) stored **in
   the save file itself** via the native chart-tag API
   (`force.add_chart_tag` / `force.find_chart_tags` / `tag.destroy`, force
   `player`) — never drifts across saves/resets, works identically in Cloud
   and local harnesses without `ai-memory`, and is visible to human
   spectators right on the Factorio map.
2. **`action` is required — explicit `{"set", "delete", "list"}`.** Omitted or
   unknown → `bad arguments`; no default action, no accidental writes.
   Unknown keys rejected (`ALLOWED_KEYS`: `action`, `surface`, `x`, `y`,
   `text`, `icon`, `tag_number`).
3. **`set` is FoW-gated and always-create.** Requires finite numeric `x`/`y`
   + non-empty trimmed `text` (≤ `TEXT_MAX = 80`); the tag chunk must pass
   `agent.is_chunk_explored(force, surface, {x=floor(x/32), y=floor(y/32)})`
   (engine chart **or** mod vision bookkeeping — mirrors Factorio's in-game
   rule); uncharted → `uncharted` and **fog is never charted**. The engine's
   `add_chart_tag` always creates a new tag (no upsert API exists): repeated
   `set` yields duplicates; **move/rename = `delete` then `set`**. Upsert via
   position match was rejected: ambiguous (several tags can share a position)
   and would silently destroy an unrelated tag.
4. **Optional `icon` resolves against prototypes.** String item/fluid/
   virtual-signal prototype name → `ChartTagSpec.icon` = `SignalID
   {type, name}` checked against `prototypes.item` → `prototypes.fluid` →
   `prototypes.virtual_signal` (official 2.1.28 runtime docs; the mod's own
   `agent.lua` call passes `{position, text}` only — no icon precedent in
   repo). Unknown → `unknown icon`. Prototype reads pcall-guarded (strict
   userdata indexing).
5. **Agent blip protection, agreeing with #904.** The mod-managed position
   pin (`storage.agent_chart_tag_number`, text `Clanker`) is filtered from
   `list` and refused by `delete` (`cannot delete agent tag`); `agent.sync_chart_tag`
   stays untouched. Row shape `{tag_number, position, text, icon?}` matches
   #904's `get_factory_overview` tag rows (compact SignalID copy
   `{type?, name?, quality?}`).
6. **Bounded, honest `list`.** `force.find_chart_tags(surface)` under `pcall`;
   rows sorted `tag_number` ascending; `TAGS_CAP = 100` with observable
   `truncated = true` when reached (`count` = returned rows; `truncated`
   omitted when false — #904 / observe-pagination precedent). Invalid/
   unreadable tags skipped, never fatal.
7. **`delete` is exact and protective.** Positive integer `tag_number`;
   agent pin refused; absent number → `unknown tag`; else `tag.destroy()` →
   `{deleted}`.
8. **Write-tool specifics.** No tool annotations (no `readOnlyHint` —
   `mine`/`place` precedent); **excluded from `ANNOUNCE_TOOLS`** — a chart
   tag is inherently human-visible on the map, the same rationale as `chat`
   not being auto-announced; README announce list unchanged. Never spawns
   the character.

## Why

- Play agents needed spatial memory **inside the save**: `ai-memory` pages do
  not travel with a save/clone and are invisible to human spectators; chart
  tags are native, persistent, and map-visible. This is the bookmark layer
  above the read tools (`observe_map` / `find_patches` answer "what is
  here"; `map_tag` answers "remember this place").
- **FoW gate mirrors the in-game rule:** the engine itself refuses tags on
  uncharted chunks; gating via `agent.is_chunk_explored` keeps the tool
  honest headless (vision bookkeeping) and with a connected client (engine
  chart) — and never charts fog as a side effect.
- **Always-create is engine reality, not a shortcut:** there is no upsert
  API; documenting delete-then-set keeps agents from expecting duplicate
  suppression and from position-matching destroys.
- **#901/#902 pin lesson applied:** pins re-sequenced from the then-current
  main tip at implement time (`a35a347`, #904 merged): mod **0.3.98 →
  0.3.99**, MCP **0.3.103 → 0.3.104**; tags `factogent-api-v0.3.99` /
  `v0.3.104` verified absent before claiming.

## Consequences

- One new write MCP tool + one mod module; `get_factory_overview` (#904)
  unchanged — it only reads tags, and both tools agree on the blip
  exclusion. No new skill (body updates only: `coordinates-and-terrain`
  Charting/fog-of-war section + `player/instructions.md` tool-index row);
  skill already allowlisted.
- `mcp_actions.py` needed **no decoder change**: the `tags` key normalization
  added for #904 already covers `map_tag` `list` payloads.
- Pins bumped sequential from main at implement time: mod `0.3.98 → 0.3.99`,
  MCP `0.3.103 → 0.3.104` (tag-absence re-verified at implement time).
- Live round-trip test lands in `live_tests/test_live_vision.py`
  (FACTOGENT_LIVE-gated, self-cleaning); **LAN world stopped at implement
  time — live gate deferred to world restart** (disclosed in the PR).

## Files

- `factorio-api/mod/factogent-api/map_tag.lua` (new) + `control.lua`
  (remote wiring) + `info.json` (pin)
- `factorio-mcp/mcp_constants.py` (pin, `ACTION_TOOLS`, `TOOLS` schema,
  `SERVER_INSTRUCTIONS`) / `mcp_actions.py` (comment scope) / `server.py`
  (docstring tool list) / `README.md` (count + table row)
- `factorio-mcp/test_offline.py` (schema + tool-order + Lua static guards +
  decoder normalization + docs-sync + `LIVE_TEST_COUNT` 67 → 68) +
  `live_tests/test_live_vision.py` (live round-trip — pending world restart)
- `docs/factorio-api.md` + `player/instructions.md` +
  `skill-library/coordinates-and-terrain/SKILL.md` + this staging note