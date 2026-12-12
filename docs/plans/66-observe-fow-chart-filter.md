# Plan: Filter `observe` and `observe_counts` to explored/charted chunks (no FoW leak)

**GitHub issue:** [#66](https://github.com/s1rlon/factogent/issues/66) (also closes duplicate [#657](https://github.com/s1rlon/factogent/issues/657), already closed as dupe)  
**After merge:** [#727](https://github.com/s1rlon/factogent/pull/727) @ `0de0a1b` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Issue #66 is labeled **`P2, parallel`** — orthogonal to `active-plan` [#732](https://github.com/s1rlon/factogent/issues/732) (`observe_entity_detail.lua` / `place.lua` / `rotate_flip.lua`) and parallel plans [#733](https://github.com/s1rlon/factogent/issues/733) / [#734](https://github.com/s1rlon/factogent/issues/734).
- Touches `observe_common.lua` (not `observe_entity_detail.lua`), so it stays cleanly mergeable alongside #732.

## Goal

Close the last god-view fog-of-war leak in the read-only MCP observation tools by filtering **both** `observe` and `observe_counts` (`entities`, `counts`, `status_counts`, `ghost_counts`, and `resources`) through the existing explored-chunk gate (`agent.is_chunk_explored`) for force `player`, matching `inspect_terrain`, `find_nearest`, and `place_preview`. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`0de0a1b`)

| Surface | Today |
|---|---|
| [`observe_common.lua`](../../factorio-api/mod/factogent-api/observe_common.lua) | `collect_entities` (line 282) and `collect_resources` (line 315) call `surface.find_entities_filtered` directly with **no** chunk-explored check — both `observe` and `observe_counts` leak uncharted entities (e.g. enemy biters/spawners at `(200, 200)` in #657) and uncharted resources. |
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | `agent.is_chunk_explored(force, surface, chunk)` (line 212) already implements the canonical headless-safe FoW gate (`force.is_chunk_charted(surface, chunk)` OR `storage.agent_explored_chunks[key] == true`, shipped in #366 / #468 / #591 / #604). |
| `inspect_terrain.lua`, `find_nearest.lua`, `place_preview.lua` | All three already gate on `agent.is_chunk_explored(game.forces["player"], surface, chunk)`. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> and existing mod code:

- **`LuaForce::is_chunk_charted(surface, position)`** (`classes/LuaForce.html`): returns `boolean` for `{x = math.floor(px / 32), y = math.floor(py / 32)}`. Already wrapped by **`agent.is_chunk_explored(force, surface, chunk)`** so headless saves without a connected `LuaPlayer` still honor mod-tracked exploration (`storage.agent_explored_chunks`).
- **Chunk coordinates:** `cx = math.floor(pos.x / 32)`, `cy = math.floor(pos.y / 32)` (same formula as `inspect_terrain.lua` line 85 and `place_preview.lua` line 32).

## Contract (binding)

1. **Single gate in `observe_common.lua`:**
   - Resolve `chart_force = game.forces["player"]` inside `parse_area_args` (fail closed with `"unknown force"` if absent, matching `inspect_terrain.lua` and `place_preview.lua`).
   - **Do not conflate `args.force` with `chart_force`:** `args.force` remains the **entity-owner filter** (e.g., `observe(force="enemy")` returns enemy entities *inside chunks explored by `player`*, never peeking enemy-charted fog).
   - Gate both `collect_entities(filters)` and `collect_resources(filters)` on `agent.is_chunk_explored(filters.chart_force, filters.surface, chunk)` using `ent.position`.
   - Memoize chunk checks per call (small local cache keyed by `cx .. "," .. cy`) so dense scans over hundreds of entities in the same chunk stay O(1) per entity.
2. **Charted vs radar-visible:** use **charted / explored** (`agent.is_chunk_explored`), **not** live `is_chunk_visible` — matches Issue #66 and all peer read tools (`inspect_terrain`, `find_nearest`, `place_preview`).
3. **Uncharted behavior:** entities and resources in uncharted chunks are silently excluded (empty area → `matched: 0`, `entities: []` / `counts: {}`, `resource_matched: 0` — never an error, never leaks existence).
4. **No `world-state` breaking change:** response envelope shapes for `observe` and `observe_counts` stay identical.
5. **Version pins:** bump `factogent-api` patch and MCP `SERVER_INFO` patch together sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `observe_common.lua`: require `agent`, attach `chart_force` (`game.forces["player"]`), add per-call memoized `position_explored`, filter `collect_entities` and `collect_resources`.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `observe` and `observe_counts` tool descriptions (and `SERVER_INSTRUCTIONS`) to state clearly that results are charted/explored-only (consistent with `inspect_terrain` / `find_nearest` / `place_preview`).
  - `README.md`: document charted-only FoW gating on `observe` and `observe_counts`.
- **Docs & staging:**
  - `docs/architecture.md`: remove the stale "Observe entity FoW filter remains #66" note and mark `observe`/`observe_counts` as charted-only.
  - `docs/factorio-api.md`: note `agent.is_chunk_explored` gating on `observe` / `observe_counts`.
  - `docs/staging-observe-fow-filter.md`: short cloud-staged Decision/Why/Consequences for PM backport.
- **Player skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: Lua/docs/description guards verifying `observe_common.lua` requires `agent` and calls `is_chunk_explored` in both entity and resource collection.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying:
    1. Uncharted far coordinate (e.g. `(600, 600)` or beyond initial ±200 freeplay chart pad) returns `matched == 0` / empty `counts` / empty `resources` on both `observe` and `observe_counts`, even when entities/resources exist there in raw engine state (repro of #657).
    2. Charted spawn / explored area still returns entities and resources normally.
    3. `force="enemy"` filter still respects `player` charting (does not leak uncharted enemies).

Expected size: ~180–300 lines net — very small, clean, single reviewable PR.

## Out of scope

- Live radar visibility (`is_chunk_visible`) vs charted distinction (charted-only per #66).
- Remote/map-view FoW rules for future tools [#559](https://github.com/s1rlon/factogent/issues/559), [#560](https://github.com/s1rlon/factogent/issues/560), [#561](https://github.com/s1rlon/factogent/issues/561) (those will align with `agent.is_chunk_explored` when planned).
- `world-state` model changes (response schema is unchanged).
- Auto-charting or exploration pathfinding.

## Player skills

**Required** (changes live `observe` / `observe_counts` behavior on uncharted coordinates). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/coordinates-and-terrain/SKILL.md` | Note that `observe` and `observe_counts` are charted/explored-only (matching `inspect_terrain`, `find_nearest`, `place_preview`); empty results far from spawn mean unexplored fog — `move` to explore rather than assuming the area is barren. |

## Steps

1. **Mod (`observe_common.lua`):** require `agent`, resolve `chart_force = game.forces["player"]` in `parse_area_args`, add memoized `position_explored`, and filter both `collect_entities` and `collect_resources`; bump `info.json`.
2. **MCP (`factorio-mcp/`):** bump `SERVER_INFO`; update `observe` / `observe_counts` descriptions in `mcp_constants.py` and `factorio-mcp/README.md`.
3. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `skill-library/coordinates-and-terrain/SKILL.md`, and add `docs/staging-observe-fow-filter.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live FoW tests in `factorio-mcp/test_live.py` (audit existing live tests to ensure none accidentally query uncharted coordinates expecting hits).

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate.
- [ ] Both `observe` and `observe_counts` exclude entities and resources in uncharted chunks while keeping `args.force` as the entity-owner filter.
- [ ] Live `FACTOGENT_LIVE=1` test proves uncharted coordinates return zero entities/resources (closing #657 repro) while charted coordinates return normal rows.
- [ ] `docs/architecture.md` updated (stale `#66` note removed), `skill-library/coordinates-and-terrain/SKILL.md` updated, and `docs/staging-observe-fow-filter.md` staged.

## Risks / open questions

- **Existing live tests / smoke scripts:** Any existing test in `factorio-mcp/test_live.py` or `smoke_*.py` that calls `observe`/`observe_counts` at an arbitrary far coordinate without charting/moving there first could start returning 0 rows. Audit `test_live.py` during implementation; bootstrap already charts ±200 around spawn (#591), so spawn-local tests remain unaffected.
- **Multi-tile entities straddling a chunk boundary:** Checking `ent.position` (entity center) matches `inspect_terrain.lua` (cliffs) and `find_nearest.lua` — simple, consistent, and fast.
