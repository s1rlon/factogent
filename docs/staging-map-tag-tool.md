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
3. **`set` is engine-chart-gated and always-create.** Requires finite
   numeric `x`/`y` + non-empty trimmed `text` (≤ `TEXT_MAX = 80` **UTF-8
   bytes**, `#text`; chat #293 precedent — fail-closed superset of chars);
   the tag chunk must pass the **engine** charted predicate
   `force.is_chunk_charted(surface, {x=floor(x/32), y=floor(y/32)})`
   (official 2.1.28 `add_chart_tag`: "The chunk must be charted for a tag
   to be valid at that location"); uncharted → `uncharted` and **fog is
   never charted**. **Headless consequence:** zero-player forces never
   complete the engine chart scan (#468 / Rseding — `is_chunk_charted`
   stays false even after `force.chart`), so headless `set` fails closed
   `uncharted` — `set` needs a connected client (join-and-watch) or a
   verified engine-charted path. **Convention divergence (justified):**
   the read tools gate on `agent.is_chunk_explored` (engine OR vision
   bookkeeping) so reads stay alive headless (#468 decision); bookkeeping
   can never make the engine accept a tag, so gating `set` on it would
   only convert the engine nil into a misleading pass and a confusing
   `tag not created`. The honest write gate surfaces the engine
   requirement instead. The engine's `add_chart_tag` always creates a new
   tag (no upsert API exists): repeated `set` yields duplicates;
   **move/rename = `delete` then `set`**. Upsert via position match was
   rejected: ambiguous (several tags can share a position) and would
   silently destroy an unrelated tag.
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
   `{type?, name?, quality?}`); tags with unreadable `text` are **skipped**
   (aligned with `factory_overview.lua`, review nit 5 — `text` is
   non-optional in the engine, so this stays defensive). Headless the blip
   cannot exist (`sync_chart_tag` soft-fails identically), so the exclusion
   paths are join-and-watch observable only.
6. **Bounded, honest `list`.** `force.find_chart_tags(surface)` under `pcall`
   — the official docs give it **no charted requirement** ("Finds all custom
   chart tags within a given area on the given surface"), so `list`/`delete`
   are save reads that work headless (an earlier "charted-gated" claim was
   unsourced and is removed, review nit 8); rows sorted `tag_number`
   ascending; `TAGS_CAP = 100` with observable `truncated = true` when
   reached (`count` = returned rows; `truncated` omitted when false — #904 /
   observe-pagination precedent). Invalid/unreadable tags skipped, never
   fatal.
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
- **FoW gate = the engine's own rule (fix round):** the engine refuses
  tags on uncharted chunks (`add_chart_tag` → nil), and zero-player forces
  never complete the chart scan (#468 / Rseding) — so the gate is
  `force.is_chunk_charted` (engine alone): headless `set` fails honestly
  `uncharted`, a connected client's charted areas work, and fog is never
  charted. The read tools keep `agent.is_chunk_explored` (engine OR
  bookkeeping) so they stay alive headless; the write gate deliberately
  diverges because bookkeeping cannot make the engine accept a tag.
- **Plan correction (review finding 1):** the plan's "works identically in
  Cloud and local harnesses" goal is **false for `set`** — headless forces
  can never create a chart tag. The plan doc is merged/read-only; this
  staging note + the PR fix-round comment carry the correction, and the PM
  must backport only this corrected version into
  `decisions/map-tag-persistent-chart-tags.md`.
- **Radar question (open — do not assert):** whether radar charting
  completes with zero players is not covered by the official docs or repo
  evidence (Rseding's quote was about `force.chart` scan requests; radar is
  entity behavior). If radar charting does complete headless, `set` would
  work in radar-covered base areas — **unverifiable offline; open question
  for world-restart QA.**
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
  MCP `0.3.103 → 0.3.104` (tag-absence re-verified at implement time; the
  fix round does **not** renumber).
- Live test lands in `live_tests/test_live_vision.py` as the
  **headless-observable contract** (far/near uncharted `set` → `uncharted`;
  `list` count == raw RCON count — headless pin is nil so the blip filter
  excludes nothing; `delete` unknown-tag + bad-args; bad-arg sets; unknown
  icon precedes the gate); the **full round-trip** (`set` → `list` incl.
  icon variants → `delete` → pin refusal) is a documented **join-and-watch
  QA step** (needs connected client + engine-charted area — headless can
  never create a tag). **LAN world stopped at implement time — live gate
  deferred to world restart** (disclosed in the PR).

## Files

- `factorio-api/mod/factogent-api/map_tag.lua` (new) + `control.lua`
  (remote wiring) + `info.json` (pin)
- `factorio-mcp/mcp_constants.py` (pin, `ACTION_TOOLS`, `TOOLS` schema,
  `SERVER_INSTRUCTIONS`) / `mcp_actions.py` (comment scope) / `server.py`
  (docstring tool list) / `README.md` (count + table row)
- `factorio-mcp/test_offline.py` (schema + tool-order + Lua static guards —
  engine-gate pin + icon table-check pin + no-spawn + ANNOUNCE exclusion —
  decoder normalization + docs-sync + `LIVE_TEST_COUNT` 67 → 68) +
  `live_tests/test_live_vision.py` (headless contract — pending world
  restart; full round-trip = join-and-watch QA step)
- `docs/factorio-api.md` + `player/instructions.md` +
  `skill-library/coordinates-and-terrain/SKILL.md` + this staging note