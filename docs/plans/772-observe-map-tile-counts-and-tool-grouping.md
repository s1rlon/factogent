# Plan: Add `tile_counts` to `observe_map`, group read tools by scale, and deprecate `inspect_terrain`

**GitHub issue:** [#772](https://github.com/s1rlon/factogent/issues/772)  
**After merge:** [#765](https://github.com/s1rlon/factogent/pull/765) @ `1f9084c` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`parallel`** (`P3`). Independent of `#728`, `#505`, and `#771` (touches `observe_map.lua`, `mcp_constants.py`, instructions, and `coordinates-and-terrain`). Keeps `inspect_terrain` functional as a deprecated alias so 53 existing skill/test references don't break or blow the 1000-line PR gate.

## Goal

Close the only remaining gap between `observe_map` and `inspect_terrain` by adding compact **`tile_counts`** (top-24 charted tile prototype counts in the rendered window, zero extra engine queries) to `observe_map`, mark `inspect_terrain` deprecated in favor of `observe_map`, and organize the read/spatial MCP tools by spatial scale (`Macro` → `Local 2D` → `Local structured` → `Single entity` → `Pre-build`) in `SERVER_INSTRUCTIONS`, `player/instructions.md`, `qa/instructions.md`, and `skill-library/coordinates-and-terrain/SKILL.md`. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`1f9084c`)

| Surface | Today |
|---|---|
| [`observe_map.lua`](../../factorio-api/mod/factogent-api/observe_map.lua) | Iterates every charted tile in the rendered window to paint `..`/`~~`/`xx`, but discards the tile prototype `tile.name` counts. |
| [`inspect_terrain.lua`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) | Returns `counts` (top `COUNTS_CAP = 24` tile prototype names), `walkable`/`blocked`, `flags`, and 20-tile `sample` — ~90% redundant with `observe_map` except for `counts`. |
| `mcp_constants.py` (`SERVER_INSTRUCTIONS`), `player/instructions.md`, `qa/instructions.md` | List all read tools in one flat paragraph rather than grouped by spatial scale. |

## Factorio 2.x Lua API verification

- **`LuaTile.name`** (`classes/LuaTile.html`): `:: R string` — already read inside `observe_map.lua`'s charted tile loop (zero new engine calls).

## Contract (binding)

1. **`observe_map.lua` (`tile_counts`):**
   - While iterating charted tiles (`vis ~= "uncharted"`) in the rendered window, tally `name_counts[tile.name] = (name_counts[tile.name] or 0) + 1`.
   - Cap to top **`TILE_COUNTS_CAP = 24`** distinct tile names sorted by `(count desc, name asc)` (matching `inspect_terrain.lua`'s `COUNTS_CAP = 24`).
   - Emit `tile_counts: { "<tile-name>": <count>, ... }` on the `observe_map` payload (omit or `{}` when `charted_tiles == 0`; never include uncharted tiles).
2. **Scale-grouped read-tool guide:**
   - Update `SERVER_INSTRUCTIONS` (`mcp_constants.py`), `player/instructions.md`, `qa/instructions.md`, and `skill-library/coordinates-and-terrain/SKILL.md` to group read/spatial tools cleanly:
     - **Macro:** `find_patches`, `find_nearest` (and `ore_patch_details` when landed)
     - **Local 2D:** `observe_map` (terrain + `tile_counts` + ore + obstacles + footprints + orientations + drill drop markers)
     - **Local structured:** `observe_counts` (cheap tallies), `observe` (filtered paginated detail)
     - **Single entity:** `get_entity` (when landed; `get_entity_inventory` deprecated)
     - **Pre-build:** `place_preview`
3. **Deprecate `inspect_terrain` (keep functional):**
   - Prefix `inspect_terrain`'s description in `mcp_constants.py` and `factorio-mcp/README.md` with `(Deprecated — prefer observe_map, which includes 2D layout and tile_counts.)`. Do **not** remove `inspect_terrain` from `ACTION_TOOLS` / `control.lua` in this PR (keeps existing skills/tests green until a dedicated sunset cleanup PR).
4. **Version pins:** bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `observe_map.lua`: tally and emit capped `tile_counts` (top 24 charted tile names).
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `observe_map` description (`tile_counts`), mark `inspect_terrain` deprecated, and organize `SERVER_INSTRUCTIONS` read tools by spatial scale.
  - `README.md`: document `observe_map.tile_counts` and `inspect_terrain` deprecation.
- **Docs & skills:** `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-observe-map-tile-counts.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/coordinates-and-terrain/SKILL.md`.
- **Tests:** `factorio-mcp/test_offline.py` guards (`tile_counts`, `TILE_COUNTS_CAP`, scale-grouped `SERVER_INSTRUCTIONS`, `inspect_terrain` deprecation) + `factorio-mcp/test_live.py` assertion that `observe_map` returns non-empty `tile_counts` summing to `charted_tiles` on charted spawn and empty on uncharted fog.

Expected size: ~180–320 lines net — tiny, clean, single reviewable PR (<1000 lines).

## Out of scope

- Removing `inspect_terrain.lua` / `inspect_terrain` MCP tool or bulk-rewriting all 53 references (separate mechanical sunset PR alongside `get_entity_inventory` removal).
- Renaming `observe`, `observe_counts`, `find_nearest`, `find_patches`, or `place_preview`.

## Player skills

**Required** (updates spatial tool guidance and deprecates `inspect_terrain` in favor of `observe_map`). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `player/instructions.md` | Group read/spatial tools by scale (`Macro` / `Local 2D` / `Local structured` / `Single entity` / `Pre-build`); prefer `observe_map` (with `tile_counts`) over deprecated `inspect_terrain`. |
| `qa/instructions.md` | Sync scale-grouped read-tool summary. |
| `skill-library/coordinates-and-terrain/SKILL.md` | Document `observe_map.tile_counts` and the scale-grouped read-tool selection guide; note `inspect_terrain` is deprecated in favor of `observe_map`. |

## Steps

1. **Mod (`observe_map.lua`):** add charted-only `tile_counts` (top 24) inside the existing tile loop; bump `info.json`.
2. **MCP (`mcp_constants.py`, `README.md`):** update `observe_map` & `inspect_terrain` descriptions, group `SERVER_INSTRUCTIONS` by scale, bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-observe-map-tile-counts.md`, and update `player/instructions.md`, `qa/instructions.md`, and `skill-library/coordinates-and-terrain/SKILL.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and extend `test_observe_map_live` in `factorio-mcp/test_live.py` to assert `tile_counts` parity with `charted_tiles`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `observe_map` returns charted-only `tile_counts` (capped at 24) with zero fog leakage.
- [ ] `inspect_terrain` remains functional and clearly marked deprecated; read tools are grouped by spatial scale in `SERVER_INSTRUCTIONS`, `player/instructions.md`, `qa/instructions.md`, and `coordinates-and-terrain/SKILL.md`.
- [ ] Live `FACTOGENT_LIVE=1` test verifies `tile_counts` sums to `charted_tiles` on spawn and omits uncharted tiles.

## Risks / open questions

- **Single-tile `tile_counts` sum when >24 distinct tile types exist:** On modded or multi-biome borders with >24 tile names, `sum(tile_counts) <= charted_tiles`; assert `<= charted_tiles` (and `== charted_tiles` when `len(tile_counts) < 24`) in `test_live.py`.
