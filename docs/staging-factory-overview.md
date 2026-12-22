# Staging: #822 `get_factory_overview` whole-surface functional zones + `get_state.surfaces`

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/factory-overview-whole-surface-zones.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #824 SIGNOFF @ `777f569`, merged as `c80cded`; implemented per plan)

1. **One new read-only tool: `get_factory_overview`.** Whole-surface
   functional overview of force-`player` non-ghost **functional buildings
   only** (28 canonical 2.1 type IDs: assemblers/furnaces/drills/labs/power/
   storage/roboport/rocket-silo/cargo-pad/space-hub/turrets/radar/beacon/
   agricultural-tower/containers/train-stop). Linear connectors (belts,
   pipes, poles, rails, walls, gates, inserters) are **deliberately excluded
   from cluster seeding** — a single power-pole line or main bus must never
   collapse an entire planet into one giant zone.
2. **No per-chunk FoW gating — by construction.** The whole-surface
   `force="player"` scan is **self-knowledge**: player-built entities only,
   no terrain/resource/enemy reads → zero FoW leak without a gate. This is
   the explicit difference from `find_patches` (charted-only, per-chunk
   `agent.is_chunk_explored` gate). Positioning is **complementary, not
   duplicative**: local/nearby coarse factory clusters →
   `find_patches(kind=factory)` (radius-capped geographic survey);
   whole-surface functional overview ("where am I making `X`?" / which
   sub-factory is `no_power`/`no_fuel`?) → `get_factory_overview`.
3. **Fast O(N) spatial clustering: union-find over grid cells.** Entities
   bucketed into `(floor(x/R), floor(y/R))` cells; entities in the same or
   8-neighbouring cells within Euclidean distance ≤ R merge (`cluster_radius`
   default 28, clamped [8, 128]). Zones sorted machine-count desc (tie-break
   `center.x`, `center.y`), capped `ZONES_CAP=40` → `zones_truncated`.
   Engine-side `limit = ENTITY_SCAN_CAP` (5000) on **both**
   `find_entities_filtered` shapes (type list / explicit `entity=` name) →
   `truncated`. `totals` top-24 by count desc / name asc (the #772
   `observe_map` `tile_counts` precedent) → `totals_truncated`.
4. **Shared helpers, no forks.** Per-zone `recipes` via
   `entity_runtime.recipe_name(ent)` (pcall-guarded `get_recipe()`; there is
   no `recipe_of`); `problems` = counts of the 12 non-healthy
   `defines.entity_status` names via `observe_common.status_name(ent)`
   (`observe_common.STATUS_NAMES` reverse map — status strings match
   `observe`/`get_entity` exactly). Zone `tags` = player chart-tag texts
   whose position falls inside the zone bbox expanded by `cluster_radius`;
   the agent's own blip (`storage.agent_chart_tag_number`) is excluded from
   both zone tags and the top-level `tags` list. Zone tag lists skip empty
   text (icon-only tags fall back to the signal name); `icon` is carried as
   a compact SignalID copy `{type?, name?, quality?}` (official 2.1.28
   runtime-api.json: `LuaCustomChartTag.icon` read_type is SignalID — a
   table or nil, never a number).
5. **`get_state.surfaces` additive field.** Sorted
   `[{name, player_entities}]` — every surface + its player-force building
   count via `count_entities_filtered({force="player"})` (O(1) engine count,
   zero FoW leak, never spawns). `surface_count` kept as `#surfaces`
   (back-compat). Agents discover which surfaces exist/have bases before
   calling `get_factory_overview(surface=…)`.
6. **Strictly read-only / never spawns.** No `create_entity`, no character
   resolution, no `update_connections` (#732 corruption guard), no tile
   queries. Malformed args fail closed `bad arguments`; unknown surface →
   `unknown surface`.

## Why

- Play agents lacked macro-scale visibility across large bases and multiple
  Space Age surfaces in one compact call — especially right after context
  compaction or a planet switch. `find_patches(kind=factory)` is
  charted-only, radius-capped, and carries no recipe/problem/tag payload;
  `observe` is local (≤64) and FoW-gated.
- **Self-knowledge FoW rationale (auditor-verified):** player-built entities
  reveal nothing about uncharted terrain/resources/enemies, so the tool
  needs no per-chunk gate — the honest alternative (gating every cell) would
  defeat the whole-surface purpose. The exclusion of linear connectors from
  seeding is what keeps the ungated scan from producing one planet-wide
  mega-zone.
- **Caps keep the payload bounded:** 5000 scanned / 40 zones / top-24
  totals, all with observable truncation flags — same bounded-design
  discipline as `find_patches` (#735) and `trace_network` (#785).
- **#901 pin lesson applied:** #902 merged **first** at `6f5515d` (mod
  `0.3.97` / MCP `0.3.102`); this slice rebased onto it and claims
  **mod `0.3.98` / MCP `0.3.103`** sequential from there — identical pin
  edits in two open PRs silently collapse the second merge.

## Consequences

- One new read-only MCP tool (`readOnlyHint` + `idempotentHint`, registered
  in `mcp_constants.py` per the plan site) + additive `get_state.surfaces`.
  `find_patches` unchanged; `get_state` back-compat (`surface_count` kept).
- Player instructions Macro row + `coordinates-and-terrain` skill (Macro row
  + "Macro patch survey" when-to-use note) + `factorio-mcp/README.md`
  (count/table/readOnlyHint) shipped in the same PR — no new skill, no
  allowlist change.
- Pins bumped sequential from main `6f5515d` (#902 merged first): mod
  `0.3.97 → 0.3.98`, MCP `0.3.102 → 0.3.103` (pin-collision claim per
  the #901 lesson; tag `factogent-api-v0.3.98` verified unused).

## Files

- `factorio-api/mod/factogent-api/factory_overview.lua` (new) +
  `control.lua` (remote + `get_state.surfaces`) + `info.json`
- `factorio-mcp/mcp_constants.py` / `mcp_actions.py` (`zones`/`tags` empty-list
  normalization) / `server.py` / `README.md`
- `factorio-mcp/test_offline.py` (Lua static guards + docs-sync + decoder
  normalization) + `live_tests/test_live_vision.py` (live gates — pending
  world restart; LAN stopped at implement time)
- `docs/factorio-api.md` + `docs/architecture.md` + `player/instructions.md`
  + `skill-library/coordinates-and-terrain/SKILL.md` + this staging note