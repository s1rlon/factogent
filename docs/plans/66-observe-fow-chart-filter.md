# Plan: 3-tier fog-of-war visibility (`uncharted` / `charted` / `visible`) on `observe` and `observe_counts`

**GitHub issue:** [#66](https://github.com/s1rlon/factogent/issues/66) (also closes duplicate [#657](https://github.com/s1rlon/factogent/issues/657), already closed as dupe)  
**After merge:** [#727](https://github.com/s1rlon/factogent/pull/727) @ `0de0a1b` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Queue / foundation note

- **Sole `active-plan` (foundation slice):** lands **before** [#732](https://github.com/s1rlon/factogent/issues/732), [#733](https://github.com/s1rlon/factogent/issues/733), and [#734](https://github.com/s1rlon/factogent/issues/734) so every downstream vision tool (`observe` links, `place_preview`, `observe_map`, `find_patches`, `ore_patch_details`, and future remote-view ops `#559`/`#560`/`#561`) shares one canonical 3-tier visibility helper (`agent.chunk_visibility`).

## Goal

Replicate Factorio's **3-tier human visibility model** (`uncharted` vs `charted` mapped-fog vs `visible` live radar/character vision) via a shared `agent.chunk_visibility(force, surface, chunk)` helper in `agent.lua`, and enforce it across `observe` and `observe_counts` (`observe_common.lua` + `observe_entity_detail.lua` + `observe_counts.lua`). This closes the god-view FoW leak (#657), prevents peeking live transient state (moving biters, belt contents, fluid levels, machine status, ground piles) through map fog without a radar or walking closer, and establishes the single visibility contract for all downstream observe/map tools. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`0de0a1b`)

| Surface | Today |
|---|---|
| [`observe_common.lua`](../../factorio-api/mod/factogent-api/observe_common.lua) | `collect_entities` (line 282) and `collect_resources` (line 315) call `surface.find_entities_filtered` with **no** FoW or visibility check — both `observe` and `observe_counts` leak uncharted biters/spawners (#657) and uncharted resources. |
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | `agent.is_chunk_explored(force, surface, chunk)` (line 212) provides binary explored/unexplored (`force.is_chunk_charted` OR `storage.agent_explored_chunks`), and `VISION_CHART_CHUNK_RADIUS = 2` (5×5 chunks) tracks the orphan character's continuous reveal — **no** distinction between `"charted"` (mapped-fog) and `"visible"` (live radar/character vision). |
| `inspect_terrain.lua`, `find_nearest.lua`, `place_preview.lua` | Gate on `agent.is_chunk_explored` (appropriate for static terrain/resources/green-box preview; live port queries in #733 will also reuse `agent.chunk_visibility`). |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/classes/LuaForce.html> (Factorio 2.1.25/2.1.27 runtime docs):

- **`LuaForce::is_chunk_charted(surface, chunk_position) → boolean`**: Has a chunk ever been charted?
- **`LuaForce::is_chunk_visible(surface, chunk_position) → boolean`**: *"Is the given chunk currently charted and visible (not covered by fog of war) on the map."* Covers active **radars**, **roboports** (2.x), **spidertrons**, **space platforms**, and connected players.
- **Headless orphan-character nuance:** Because Clanker is a mod-owned orphan `character` with no connected `LuaPlayer` (#341/#468), engine `force.is_chunk_visible` does **not** automatically illuminate Clanker's local 5×5 chunk window in headless servers. Therefore `agent.is_chunk_live_visible(force, surface, chunk)` must return `true` when **either**:
  1. `force.is_chunk_visible(surface, chunk) == true`, **or**
  2. Clanker's live `character` is on `surface` and `math.abs(chunk.x - char_cx) <= VISION_CHART_CHUNK_RADIUS` and `math.abs(chunk.y - char_cy) <= VISION_CHART_CHUNK_RADIUS` (5×5 chunks, matching `VISION_CHART_CHUNK_RADIUS = 2` in [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua#L24)).

## Contract (binding)

### 1. Shared 3-tier visibility helper (`agent.lua`)

Add two exported helpers in `agent.lua`:

- **`agent.is_chunk_live_visible(force, surface, chunk[, character]) → boolean`**
  - Returns `true` if `force and force.is_chunk_visible(surface, chunk)` is `true`.
  - Else resolves Clanker's character (accepting optional pre-fetched `character` to avoid repeated lookups in tight loops); if valid and `character.surface == surface`, returns `true` when `|chunk.x - floor(char.x / 32)| <= 2` and `|chunk.y - floor(char.y / 32)| <= 2`.
  - Else `false`.
- **`agent.chunk_visibility(force, surface, chunk[, character]) → "uncharted" | "charted" | "visible"`**
  - If `agent.is_chunk_live_visible(force, surface, chunk, character)` → `"visible"`.
  - Else if `agent.is_chunk_explored(force, surface, chunk)` → `"charted"`.
  - Else → `"uncharted"`.

### 2. Visibility rules on `observe` and `observe_counts`

Always resolve **`chart_force = game.forces["player"]`** (fail closed `"unknown force"` if absent). **Never** conflate `args.force` (entity-owner filter, e.g. `force="enemy"`) with `chart_force`. Memoize `chunk_visibility` per call by `cx .. "," .. cy` and pre-fetch `character` once per call.

| Layer / data | `"uncharted"` (black) | `"charted"` (mapped, under FoW) | `"visible"` (live vision) |
|---|---|---|---|
| **Resources** (`observe.resources`, `observe_counts.resource_*`) | **Hidden** | **Shown** (static map ore) | **Shown** |
| **Moving enemy units** (`type`: `"unit"`, `"spider-unit"`, `"segmented-unit"`, `"segment"` on non-player force) | **Hidden** | **Hidden** (invisible under map fog) | **Shown** |
| **Ground item piles** (`type == "item-entity"`) | **Hidden** | **Hidden** (not shown on map view) | **Shown** |
| **Static entities** (player-force buildings/ghosts, trees/rocks/cliffs, static enemy `unit-spawner` / `turret`) | **Hidden** | **Static layout only** (see below) | **Full live detail** |
| **Live transient fields** on `observe` rows (`status`, `health_ratio`, `belt_contents`, `fluidboxes[].name`/`amount`, `stack`) | N/A | **Omitted** + row sets `visibility: "charted"` | **Included** (`visibility` omitted for sparse payload) |
| **`observe_counts.status_counts`** | Excluded | **Excluded** (live status unknown under fog) | **Included** |

- **Static layout fields preserved on `"charted"` rows:** `name`, `type`, `position`, `ghost`, `ghost_name`, `force`, `direction`, `mirroring`, `tile_width`, `tile_height`, `collision_box`, `selection_box`, `orientation`, `drop_position`/`pickup_position` (geometric port positions), `fluidboxes` static structure (`index`, `production_type`, `filter`, `connections[].position`/`target_position`/`flow_direction` — omitting live fluid `name`/`amount`), and **`visibility = "charted"`**.
- **`observe_entity_detail.enrich(row, ent, ghost, visibility)`:** accepts optional `visibility` (default `"visible"` for backwards compatibility) and skips live transient fields (`belt_contents`, fluid `name`/`amount`, ground `stack`) when `visibility == "charted"`.
- **Uncharted areas** return normal empty envelopes (`matched: 0`, `entities: []` / `counts: {}`, `resource_matched: 0`) — never an error.

### 3. `world-state` & version pins

- `world-state/models.py` & `parse.py`: add optional `visibility: str | None = None` on `EntityRef` (populated as `"charted"` when present; `None` when omitted / live-visible). Existing consumers stay 100% backwards-compatible.
- Bump `factogent-api` patch (**0.3.71 → 0.3.72**) and MCP `SERVER_INFO` (**0.3.69 → 0.3.70**) together (or next sequential patch on `main` at implement time).

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `agent.lua`: add `agent.is_chunk_live_visible` and `agent.chunk_visibility` (`"uncharted" | "charted" | "visible"`).
  - `observe_common.lua`: require `agent`; resolve `chart_force = game.forces["player"]` + once-per-call `character` + chunk visibility memo cache; gate `collect_entities` (hiding `"uncharted"` entities and `"charted"` moving enemies / ground piles) and `collect_resources` (hiding `"uncharted"` resources); pass `visibility` into `entity_row` and omit `status`/`health_ratio` + set `visibility = "charted"` when mapped-fogged.
  - `observe_entity_detail.lua`: accept `visibility` parameter in `enrich` and omit live transient fields (`belt_contents`, fluid `name`/`amount`, `stack`) when `visibility == "charted"`.
  - `observe_counts.lua`: only tally `status_counts` for `"visible"` entities (keep `counts` and `ghost_counts` for all visible + charted static entities).
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `observe` and `observe_counts` descriptions (and `SERVER_INSTRUCTIONS`) to explain the 3-tier `uncharted` / `charted` / `visible` rules.
  - `README.md`: document 3-tier visibility behavior and `visibility: "charted"` field.
- **`world-state/`:**
  - `models.py`, `parse.py`, `test_world_state.py`: parse optional `visibility` on `EntityRef`.
- **Docs & staging:**
  - `docs/architecture.md`: remove stale "Observe entity FoW filter remains #66" note; document 3-tier `chunk_visibility` (`uncharted` / `charted` / `visible`) and radar live vision.
  - `docs/factorio-api.md`: document `agent.chunk_visibility` and per-tier field rules.
  - `docs/staging-observe-fow-filter.md`: cloud-staged Decision/Why/Consequences for PM backport.
- **Player skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: Lua/schema/docs guards for `chunk_visibility`, `is_chunk_live_visible`, `is_chunk_visible`, and `visibility` parsing.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying:
    1. **Uncharted** far coordinate (beyond ±200 freeplay chart pad) returns `matched == 0` / empty `counts` / empty `resources` on both `observe` and `observe_counts` (repro of #657).
    2. **Charted (mapped-fogged)** coordinate (inside ±200 starting chart pad but outside Clanker's 5×5 chunk live window and outside radar range): resources + static buildings appear with `visibility: "charted"` and **without** `status` / `belt_contents` / live fluid `amount` / ground piles / moving biters; `observe_counts.status_counts` excludes fogged machines.
    3. **Visible** coordinate (inside Clanker's 5×5 chunk window **or** covered by a powered `radar`): full live detail (`status`, `belt_contents`, ground piles, etc.) appears without `visibility: "charted"`.
    4. `force="enemy"` filter still respects `player` visibility (never leaks uncharted enemies or fogged moving biters).

Expected size: ~350–550 lines net — clean, focused, single reviewable PR (<1000 lines).

## Out of scope

- Implementing `drop_target`/`pickup_target`/`belt_neighbours` ([#732](https://github.com/s1rlon/factogent/issues/732)), `place_preview` port projections ([#733](https://github.com/s1rlon/factogent/issues/733)), or `observe_map` ([#734](https://github.com/s1rlon/factogent/issues/734)) — those slices will immediately reuse `agent.chunk_visibility` once #66 merges.
- Storing stale historical snapshots of destroyed/moved entities in uncharted/fogged chunks (live engine entities filtered by visibility tier is clean, stateless, and matches Factorio without save bloat).
- Remote/map-view write tools ([#559](https://github.com/s1rlon/factogent/issues/559), [#560](https://github.com/s1rlon/factogent/issues/560), [#561](https://github.com/s1rlon/factogent/issues/561)) — this slice settles their FoW primitive (`agent.chunk_visibility`) without implementing them.

## Player skills

**Required** (changes live `observe` / `observe_counts` visibility semantics and gives radars a concrete observation role). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/coordinates-and-terrain/SKILL.md` | Document the 3-tier visibility model on `observe` / `observe_counts`: **uncharted** returns empty (`move` to explore); **charted** (mapped-fog, `visibility: "charted"`) shows static terrain/ore/buildings only (no `status`, `belt_contents`, ground piles, or moving biters); **visible** (within Clanker's 5×5 chunk window or powered **radar** coverage) returns full live state. |
| `player/instructions.md` | Brief note in the `observe`/`observe_counts` sentence that charted-but-fogged areas omit live status/belt contents/moving enemies until covered by radar or character vision. |

## Steps

1. **Mod (`agent.lua`):** add `agent.is_chunk_live_visible(force, surface, chunk[, character])` (checking `force.is_chunk_visible` OR Clanker's 5×5 chunk window) and `agent.chunk_visibility(force, surface, chunk[, character])`.
2. **Mod (`observe_common.lua`, `observe_entity_detail.lua`, `observe_counts.lua`):** enforce 3-tier visibility across entities, resources, detail enrichment, and `status_counts`; bump `info.json`.
3. **MCP & `world-state/`:** bump `SERVER_INFO`, update `mcp_constants.py` / `factorio-mcp/README.md`, and parse optional `visibility` in `world-state/models.py` + `parse.py` + `test_world_state.py`.
4. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `skill-library/coordinates-and-terrain/SKILL.md`, and add `docs/staging-observe-fow-filter.md`.
5. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live 3-tier tests (uncharted / charted-fog / character-visible / radar-visible) in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `agent.chunk_visibility` returns `"uncharted"`, `"charted"`, or `"visible"` cleanly in both headless (orphan character + radar) and connected-player servers.
- [ ] `observe` and `observe_counts` hide uncharted entities/resources, obfuscate charted-fogged rows (`visibility: "charted"`, no live `status`/`belt_contents`/fluid `amount`/ground piles/moving enemies, excluded from `status_counts`), and expose full live detail in `"visible"` chunks.
- [ ] Live `FACTOGENT_LIVE=1` tests verify all 3 tiers including radar illumination and the #657 uncharted-enemies repro.
- [ ] Docs, player instructions, `skill-library/coordinates-and-terrain/SKILL.md`, and `docs/staging-observe-fow-filter.md` updated.

## Risks / open questions

- **Static enemy nests under `"charted"` fog:** Plan keeps static enemy `unit-spawner` / `turret` visible on charted map (matching vanilla red blobs on the darkened map) while hiding moving `unit`s (biters/spitters). If the consultant/auditor prefers hiding *all* enemy-force entities under fog (Option A), changing that predicate is a 2-line tweak in `observe_common.lua`.
- **Existing live tests & `critic/`:** Spawn-local tests sit inside Clanker's 5×5 chunk live window (`±64`–`96` tiles around Clanker), so they remain `"visible"`. Audit `factorio-mcp/test_live.py` and `critic/` during implementation for any far-away `observe`/`observe_counts` check that expects live `status` outside 5×5 without a radar.
- **Downstream plans (#732, #733, #734):** All three should reuse `agent.chunk_visibility`:
  - `#732`: omit `drop_target` / `pickup_target` / `belt_neighbours` / fluid `conn.target` when `visibility == "charted"` (live connections are live-visible only).
  - `#733`: `place_preview` `would_drop_on` / `would_pickup_from` / `would_cover_resources` respect `"charted"` (static layout + ore) vs `"uncharted"` (omitted).
  - `#734`: `observe_map` renders `"uncharted"` as `??`, `"charted"` (mapped-fog) without moving biters/ground piles/live `drop_target`, and `"visible"` with full live detail!
