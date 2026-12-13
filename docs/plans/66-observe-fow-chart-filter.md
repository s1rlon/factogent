# Plan: 3-tier fog-of-war visibility (`uncharted` / `charted` / `visible`) on `observe`, `observe_counts`, and `get_entity_inventory`

**GitHub issue:** [#66](https://github.com/s1rlon/factogent/issues/66) (also closes duplicate [#657](https://github.com/s1rlon/factogent/issues/657), already closed as dupe)  
**After merge:** [#727](https://github.com/s1rlon/factogent/pull/727) @ `0de0a1b` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Queue / foundation note

- **Sole `active-plan` (foundation slice):** lands **before** [#732](https://github.com/s1rlon/factogent/issues/732), [#733](https://github.com/s1rlon/factogent/issues/733), and [#734](https://github.com/s1rlon/factogent/issues/734) so every read/vision tool — existing (`observe`, `observe_counts`, `get_entity_inventory`, `inspect_terrain`, `find_nearest`, `place_preview`), planned (`#732`/`#733`/`#734`/`#735`/`#737`), and future remote-view ops (`#560`/`#561`) — shares one canonical 3-tier visibility helper (`agent.chunk_visibility`).

## Goal

Replicate Factorio's **3-tier human visibility model** (`uncharted` vs `charted` mapped-fog vs `visible` live vision) via a shared `agent.chunk_visibility(force, surface, chunk)` helper in `agent.lua`, and enforce it across **`observe`**, **`observe_counts`**, **and `get_entity_inventory`**. This closes both the god-view FoW leak (#657) and the charted-fog live-inventory peek path on `get_entity_inventory` (moving #559's binary charted gate onto the unified 3-tier contract), prevents peeking live transient state (moving biters, belt contents, fluid levels, machine status, ground piles, live machine inventories) through map fog without live vision, and establishes the single visibility contract for all downstream observe/map tools. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`0de0a1b`)

| Surface | Today |
|---|---|
| [`observe_common.lua`](../../factorio-api/mod/factogent-api/observe_common.lua) | `collect_entities` (line 282) and `collect_resources` (line 315) call `surface.find_entities_filtered` with **no** FoW or visibility check — both `observe` and `observe_counts` leak uncharted biters/spawners (#657) and uncharted resources. |
| [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | Shipped `#559` (header lines 2–3, gate at line 243): `get_entity_inventory` read path gates on binary `agent.is_chunk_explored` (no hand-reach, find-only / never spawns character), allowing live machine inventory reads through charted map fog. |
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | `agent.is_chunk_explored(force, surface, chunk)` (line 212) provides binary explored/unexplored (`force.is_chunk_charted` OR `storage.agent_explored_chunks`), and `VISION_CHART_CHUNK_RADIUS = 2` (5×5 chunks) tracks the orphan character's continuous reveal — **no** distinction between `"charted"` (mapped-fog) and `"visible"` (live vision). |
| `inspect_terrain.lua`, `find_nearest.lua`, `place_preview.lua` | Gate on `agent.is_chunk_explored` (static terrain/resources/green-box preview — appropriate for `"charted"` + `"visible"`; live port lookups in #733 will also reuse `agent.chunk_visibility`). |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/classes/LuaForce.html> (`runtime-api.json`, Factorio 2.1.25/2.1.27):

- **`LuaForce::is_chunk_charted(surface, chunk_position) → boolean`**: *"Has a chunk been charted?"*
- **`LuaForce::is_chunk_visible(surface, chunk_position) → boolean`**: *"Is the given chunk currently charted and visible (not covered by fog of war) on the map."* (Note: the official method description does not enumerate engine-internal vision sources such as radars/roboports/connected players; headless radar illumination is **unverified** given #468's headless chart-scan behavior and must be probed early during live implementation — see Risks.)
- **Headless orphan-character fallback:** Because Clanker is a mod-owned orphan `character` with no connected `LuaPlayer` (#341/#468), engine `force.is_chunk_visible` does **not** automatically illuminate Clanker's local 5×5 chunk window in headless servers. Therefore `agent.is_chunk_live_visible(force, surface, chunk[, character])` returns `true` when **either**:
  1. `force.is_chunk_visible(surface, chunk) == true`, **or**
  2. Clanker's existing `character` (resolved **find-only** via `agent.find_agent_character`, **never** spawning a character on read — preserves `#559` no-spawn invariant) is on `surface` and `math.abs(chunk.x - char_cx) <= VISION_CHART_CHUNK_RADIUS` and `math.abs(chunk.y - char_cy) <= VISION_CHART_CHUNK_RADIUS` (5×5 chunks, matching `VISION_CHART_CHUNK_RADIUS = 2` in [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua#L24)).

## Contract (binding)

### 1. Shared 3-tier visibility helper (`agent.lua`)

Add two exported helpers in `agent.lua` (both **strictly read-only / find-only**, never calling `ensure_agent_character`):

- **`agent.is_chunk_live_visible(force, surface, chunk[, character]) → boolean`**
  - Returns `true` if `force and force.is_chunk_visible(surface, chunk)` is `true`.
  - Else if `character` is not passed, look up `agent.find_agent_character(surface, force)` (find-only, no spawn). If valid and `character.surface == surface`, returns `true` when `|chunk.x - floor(char.x / 32)| <= 2` and `|chunk.y - floor(char.y / 32)| <= 2`.
  - Else `false`.
- **`agent.chunk_visibility(force, surface, chunk[, character]) → "uncharted" | "charted" | "visible"`**
  - If `agent.is_chunk_live_visible(force, surface, chunk, character)` → `"visible"`.
  - Else if `agent.is_chunk_explored(force, surface, chunk)` → `"charted"`.
  - Else → `"uncharted"`.

### 2. Visibility rules on `observe` and `observe_counts`

Always resolve **`chart_force = game.forces["player"]`** (fail closed `"unknown force"` if absent, matching `find_nearest.lua:290`, `inspect_terrain.lua:61`, `place_preview.lua:96-97`). **Never** conflate `args.force` (entity-owner filter, e.g. `force="enemy"`) with `chart_force`. Memoize `chunk_visibility` per call by `cx .. "," .. cy` and pre-fetch `character` (find-only) once per call.

| Layer / data | `"uncharted"` (black) | `"charted"` (mapped, under FoW) | `"visible"` (live vision) |
|---|---|---|---|
| **Resources** (`observe.resources`, `observe_counts.resource_*`) | **Hidden** | **Shown** (static map ore) | **Shown** |
| **Moving enemy units** (`type`: `"unit"`, `"spider-unit"`, `"segmented-unit"`, `"segment"` on non-player force) | **Hidden** | **Hidden** (invisible under map fog) | **Shown** |
| **Ground item piles** (`type == "item-entity"`) | **Hidden** | **Hidden** (not shown on map view) | **Shown** |
| **Static entities** (player-force buildings/ghosts, trees/rocks/cliffs, static enemy `unit-spawner` / `turret`) | **Hidden** | **Static layout only** (preserves `#630` cliff live test) | **Full live detail** |
| **Live transient fields** on `observe` rows (`status`, `health_ratio`, `belt_contents`, `fluidboxes[].name`/`amount`, `stack`) | N/A | **Omitted** + row sets `visibility: "charted"` | **Included** (`visibility` omitted for sparse payload) |
| **`observe_counts.status_counts`** | Excluded | **Excluded** (live status unknown under fog) | **Included** |

- **Static layout fields preserved on `"charted"` rows:** `name`, `type`, `position`, `ghost`, `ghost_name`, `force`, `direction`, `mirroring`, `tile_width`, `tile_height`, `collision_box`, `selection_box`, `orientation`, `drop_position`/`pickup_position` (geometric port positions), `fluidboxes` static structure (`index`, `production_type`, `filter`, `connections[].position`/`target_position`/`flow_direction` — omitting live fluid `name`/`amount`), and **`visibility = "charted"`**.
- **`observe_entity_detail.enrich(row, ent, ghost, visibility)`:** accepts optional `visibility` (default `"visible"` for backwards compatibility) and skips live transient fields (`belt_contents`, fluid `name`/`amount`, ground `stack`) when `visibility == "charted"`.
- **Uncharted areas** return normal empty envelopes (`matched: 0`, `entities: []` / `counts: {}`, `resource_matched: 0`) — never an error.

### 3. Visibility rule on `get_entity_inventory` (`entity_inventory.lua`)

Move `#559`'s read-only gate (`entity_inventory.lua:243`) from binary `agent.is_chunk_explored` onto **`agent.chunk_visibility(force, parsed.surface, chunk)`** (still find-only, never spawning a character, no hand-reach required):

- `"uncharted"` → error `"uncharted"` (unchanged).
- `"charted"` (mapped-fogged, not live-visible) → error `"not visible"` (matches vanilla Remote View: you cannot inspect a remote machine's live inventory through map fog without radar/character live vision).
- `"visible"` → allow read (still works beyond hand `reach_distance` anywhere inside Clanker's 5×5 live chunk window or engine `force.is_chunk_visible` coverage, including cross-surface when visibly illuminated).
- Writes (`insert` / `take`) remain unchanged (hand-reach on the entity's surface).

### 4. `world-state` & version pins

- `world-state/models.py` & `parse.py`: add optional `visibility: str | None = None` on `EntityRef` (populated as `"charted"` when present; `None` when omitted / live-visible). Existing consumers stay 100% backwards-compatible.
- Bump `factogent-api` patch (**0.3.71 → 0.3.72**) and MCP `SERVER_INFO` (**0.3.69 → 0.3.70**) together (or next sequential patch on `main` at implement time).

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `agent.lua`: add find-only `agent.is_chunk_live_visible` and `agent.chunk_visibility` (`"uncharted" | "charted" | "visible"`).
  - `observe_common.lua`: require `agent`; resolve `chart_force = game.forces["player"]` + find-only `character` + chunk visibility memo cache; gate `collect_entities` and `collect_resources`; pass `visibility` into `entity_row` and omit `status`/`health_ratio` + set `visibility = "charted"` when mapped-fogged.
  - `observe_entity_detail.lua`: accept `visibility` in `enrich` and omit live transient fields (`belt_contents`, fluid `name`/`amount`, `stack`) when `visibility == "charted"`.
  - `observe_counts.lua`: only tally `status_counts` for `"visible"` entities (keep `counts` and `ghost_counts` for all visible + charted static entities).
  - `entity_inventory.lua`: switch read-path gate (line 243) from `agent.is_chunk_explored` to `agent.chunk_visibility` (`"uncharted"` → `"uncharted"`, `"charted"` → `"not visible"`, `"visible"` → allow).
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `observe`, `observe_counts`, and `get_entity_inventory` descriptions (and `SERVER_INSTRUCTIONS`) to document the unified 3-tier `uncharted` / `charted` / `visible` rules and `not visible` error on `get_entity_inventory`.
  - `README.md`: document 3-tier visibility behavior, `visibility: "charted"`, and `get_entity_inventory` `"not visible"` error.
- **`world-state/`:**
  - `models.py`, `parse.py`, `test_world_state.py`: parse optional `visibility` on `EntityRef`.
- **Docs & staging:**
  - `docs/architecture.md`: remove stale "Observe entity FoW filter remains #66" note; document unified 3-tier `chunk_visibility` (`uncharted` / `charted` / `visible`).
  - `docs/factorio-api.md`: document `agent.chunk_visibility`, per-tier field rules, and `get_entity_inventory` `"not visible"` gate.
  - `docs/staging-observe-fow-filter.md`: cloud-staged Decision/Why/Consequences for PM backport (including the `#559` read-path alignment to `"visible"`).
- **Player skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: update `#559` offline guard (`test_offline.py:1328` `is_chunk_explored` → `chunk_visibility` + `"not visible"`) and add Lua/schema/docs guards for `chunk_visibility`, `is_chunk_live_visible`, `is_chunk_visible`, and `visibility` parsing.
  - `factorio-mcp/test_live.py`:
    - Update `#559` live tests (`test_live.py:3743–3916`) to verify: beyond hand-reach but inside 5×5 live window → `get_entity_inventory` ok; charted-but-fogged (outside 5×5, no radar) → `"not visible"`; uncharted → `"uncharted"`; cross-surface without live vision → `"not visible"` (and with live vision if supported → ok).
    - Audit `test_live.py` lines 2571 (`radius: 64`) and 2631 (`radius: 96` at `(0, 0)`) for any live-status assertion outside Clanker's 5×5 window; preserve `#630` cliff test (charted statics stay shown).
    - Add live 3-tier tests verifying: (1) **uncharted** far coordinate returns `matched == 0` / empty `counts` / empty `resources` (repro of #657); (2) **charted-fogged** coordinate returns resources + static buildings with `visibility: "charted"` and no `status`/`belt_contents`/fluid `amount`/ground piles/moving biters, excluded from `status_counts`, and `get_entity_inventory` returns `"not visible"`; (3) **visible** coordinate (within 5×5 character window, plus early empirical probe of powered `radar` → `force.is_chunk_visible` in headless) returns full live detail and allows `get_entity_inventory`; (4) `force="enemy"` filter respects `player` visibility.

Expected size: ~550–850 lines net across ~15 files — stays under the 1000-line CI bound in one coherent vertical slice. (Per implement contract: if net churn approaches ~900, stop for planner amend + re-signoff.)

## Out of scope

- Implementing `drop_target`/`pickup_target`/`belt_neighbours` ([#732](https://github.com/s1rlon/factogent/issues/732)), `place_preview` port projections ([#733](https://github.com/s1rlon/factogent/issues/733)), or `observe_map` ([#734](https://github.com/s1rlon/factogent/issues/734)) — those slices immediately reuse `agent.chunk_visibility` once #66 merges.
- Storing stale historical snapshots of destroyed/moved entities in uncharted/fogged chunks (stateless live filtering by visibility tier avoids save bloat).
- Future remote/map-view write tools ([#560](https://github.com/s1rlon/factogent/issues/560) remote ghost place, [#561](https://github.com/s1rlon/factogent/issues/561) remote rotate/flip) — this slice settles their FoW primitive (`agent.chunk_visibility`) without implementing them.

## Player skills

**Required** (changes live `observe` / `observe_counts` / `get_entity_inventory` visibility semantics). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/coordinates-and-terrain/SKILL.md` | Document the unified 3-tier visibility model (`uncharted` / `charted` / `visible`) across `observe`, `observe_counts`, and `get_entity_inventory`: **uncharted** returns empty / `"uncharted"` (`move` to explore); **charted** (mapped-fog, `visibility: "charted"`) shows static terrain/ore/buildings only (no `status`, `belt_contents`, ground piles, moving biters, or `get_entity_inventory` — returns `"not visible"`); **visible** (Clanker's 5×5 chunk window or live engine vision) returns full live state and allows `get_entity_inventory`. |
| `player/instructions.md` | Sync the `observe` / `observe_counts` / `get_entity_inventory` lines to reflect the unified 3-tier visibility rule (`not visible` on fogged remote inventory reads). |

## Steps

1. **Early live probe (if live Factorio available):** verify whether a powered `radar` sets `force.is_chunk_visible(surface, chunk) == true` in a 0-player headless server (record result in PR notes and scope radar wording in MCP descriptions accordingly; the 5×5 character-window fallback always covers headless).
2. **Mod (`agent.lua`):** add find-only `agent.is_chunk_live_visible(force, surface, chunk[, character])` and `agent.chunk_visibility(force, surface, chunk[, character])`.
3. **Mod (`observe_common.lua`, `observe_entity_detail.lua`, `observe_counts.lua`, `entity_inventory.lua`):** enforce 3-tier visibility across `observe`, `observe_counts`, and `get_entity_inventory`; bump `info.json`.
4. **MCP & `world-state/`:** bump `SERVER_INFO`, update `mcp_constants.py` / `factorio-mcp/README.md`, and parse optional `visibility` in `world-state/models.py` + `parse.py` + `test_world_state.py`.
5. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `skill-library/coordinates-and-terrain/SKILL.md`, and add `docs/staging-observe-fow-filter.md`.
6. **Tests:** update `#559` offline/live guards (`test_offline.py:1328`, `test_live.py:3743–3916`), audit `test_live.py:2571/2631` and `#630` cliff test, and add live 3-tier tests (uncharted / charted-fog / character-visible / radar probe).

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `agent.chunk_visibility` is find-only (never spawns character) and returns `"uncharted"`, `"charted"`, or `"visible"`.
- [ ] `observe` and `observe_counts` hide uncharted entities/resources, obfuscate charted-fogged rows (`visibility: "charted"`, no live `status`/`belt_contents`/fluid `amount`/ground piles/moving enemies, excluded from `status_counts`), and expose full live detail in `"visible"` chunks.
- [ ] `get_entity_inventory` uses `agent.chunk_visibility`: `"uncharted"` → `"uncharted"`, `"charted"` → `"not visible"`, `"visible"` → allow (no hand-reach, no character spawn).
- [ ] Live `FACTOGENT_LIVE=1` tests verify all 3 tiers (including `#657` uncharted-enemies repro, `#559` updated expectations, `#630` cliff compat, and headless radar probe).
- [ ] Docs, player instructions, `skill-library/coordinates-and-terrain/SKILL.md`, and `docs/staging-observe-fow-filter.md` updated.

## Risks / open questions

- **Headless radar `is_chunk_visible` behavior (#468 precedent):** Official `LuaForce.is_chunk_visible` docs do not enumerate vision sources, and #468 showed 0-player headless servers skip engine chart scan. Implementor must probe a powered radar in headless early; if engine `is_chunk_visible` stays false headless without a connected player, scope radar wording in MCP descriptions accordingly (and optionally track radar-vision fallback in a separate follow-up Issue — do not inflate #66).
- **Static enemy nests under `"charted"` fog:** Plan keeps static enemy `unit-spawner` / `turret` visible on charted map (matching vanilla red blobs on the darkened map) while hiding moving `unit`s (biters/spitters).
- **Compat handoffs verified in audit:**
  - `#630` cliff live test (`test_live.py` ~1726+) marks its pocket explored via `storage.agent_explored_chunks` (`"charted"` tier) → stays green because charted statics remain visible.
  - Check `test_live.py` lines 2571 (`radius: 64`) and 2631 (`radius: 96` at `(0, 0)`) during implementation for any live-status assertion outside the 5×5 window.
  - Update `#559` tests (`test_offline.py:1328`, `test_live.py:3743–3916`) to match the unified `"not visible"` gate on charted-only chunks.
- **Downstream plans (#732, #733, #734):** All three reuse `agent.chunk_visibility` (`#732` live links on `"visible"` only; `#733` `place_preview` static layout+ore on `"charted"`/`"visible"`, omitted on `"uncharted"`; `#734` `observe_map` renders `"uncharted"` as `??`, `"charted"` without piles/moving enemies/live status, `"visible"` full live).
