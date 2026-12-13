# Plan: Charted macro region/patch finder (`find_patches`) for ore patches, water coasts, and factory clusters

**GitHub issue:** [#735](https://github.com/s1rlon/factogent/issues/735)  
**After merge:** [#742](https://github.com/s1rlon/factogent/pull/742) @ `0e5e712` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#66](https://github.com/s1rlon/factogent/issues/66) | Current sole **`active-plan`** foundation (3-tier `agent.chunk_visibility`: `uncharted` / `charted` / `visible`; plan PR [#741](https://github.com/s1rlon/factogent/pull/741)). Macro region summaries (static resources, water tiles, player-force building layout) are visible on both `"charted"` and `"visible"` chunks and strictly hidden on `"uncharted"` chunks — `find_patches` gates every scanned chunk via `agent.is_chunk_explored` (or `agent.chunk_visibility ~= "uncharted"` after #66). |
| [#737](https://github.com/s1rlon/factogent/issues/737) | **`parallel`** (`ore_patch_details(x, y)` single-patch deep readout with exact tile sum + optional `row_runs`; plan PR [#749](https://github.com/s1rlon/factogent/pull/749)). `find_patches` gives the macro map overview of *all* charted patches; `ore_patch_details` drills into one chosen patch. |
| **#735 (this plan)** | **`parallel`** — standalone read-only Lua module (`find_patches.lua`) + MCP tool (`find_patches`). |

## Goal

Give agents a single-call **macro map overview** across explored chunks so they can compare multiple ore patches (size, richness, distance, bearing), locate nearby water shores, or jump between player-built factory clusters without blind probing or paging `observe`. Strictly charted-only, bounded, and compact (~300–700 tokens). **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`0e5e712`)

| Surface | Today |
|---|---|
| [`find_nearest.lua`](../../factorio-api/mod/factogent-api/find_nearest.lua) | Scans explored chunks within `max_radius` (default 256, hard max 1024) but returns only the **single** nearest hit (`hit`) — cannot compare multiple ore patches or list factory/water regions. |
| [`observe.lua`](../../factorio-api/mod/factogent-api/observe.lua) & [`observe_counts.lua`](../../factorio-api/mod/factogent-api/observe_counts.lua) | Local radius (max 64); paging across hundreds of tiles is slow and token-heavy. |
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | `agent.is_chunk_explored(force, surface, chunk)` (and `agent.chunk_visibility` after #66) provides headless-safe FoW gating. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs):

- **`LuaSurface::find_entities_filtered{area=..., type="resource", name=...}`** and **`{area=..., force="player"}`** (`classes/LuaSurface.html`): native C++ chunk-bounded queries.
- **`LuaSurface::find_tiles_filtered{area=..., collision_mask="water_tile"}`** (`classes/LuaSurface.html` / `concepts/TileSearchFilters.html`, or existing water-tile name/collision helper matching `find_nearest.lua` #570): locates water tiles per explored chunk without leaking fog.
- **`LuaEntity.amount`** (`classes/LuaEntity.html`): `:: RW uint32?` for resource yield totals.

## Contract (binding)

### 1. Tool signature (`find_patches`)

Read-only (`annotations: {"readOnlyHint": True}`), registered in `ACTION_TOOLS` (`mcp_constants.py`) and `remote.add_interface("factogent", ...)` (`control.lua`):

```json
{
  "kind": "resources",
  "resource_name": "iron-ore",
  "x": 0,
  "y": 0,
  "max_radius": 256,
  "limit": 20,
  "surface": "nauvis"
}
```

| Arg | Type | Rule |
|---|---|---|
| `kind` | `string` (optional, default `"resources"`) | Enum: `"resources"` \| `"water"` \| `"factory"`. Unknown value → `bad arguments`. |
| `resource_name` | `string \| string[]` (optional) | Only valid when `kind == "resources"`; filter to one or more resource prototype names (e.g. `"iron-ore"` or `["iron-ore", "coal"]`). Passing with `kind ~= "resources"` → `bad arguments`. |
| `x`, `y` | `number` (optional pair) | Origin for distance/bearing sorting and `max_radius` window. If both omitted, default to Clanker's current position (find-only; fallback `{0, 0}` if no character). Only one provided or NaN → `bad arguments`. |
| `max_radius` | `number` (optional) | Search radius in tiles; default **`256`**, hard max **`512`** (keeps macro Lua scan well within a single tick). |
| `limit` | `integer` (optional) | Max clusters returned; default **`20`**, hard max **`30`**. |
| `surface` | `string` (optional, default `"nauvis"`) | Surface name. |

### 2. Fast, bounded Lua clustering (`find_patches.lua`)

- **Charted-only chunk list:** iterate chunks `(cx, cy)` overlapping `[ox - max_radius, ox + max_radius] × [oy - max_radius, oy + max_radius]`, keeping **only** chunks where `agent.is_chunk_explored(chart_force, surface, {x=cx, y=cy})` is `true` (cap `CHUNK_SCAN_CAP = 400` chunks nearest-first; set `scan_truncated = true` if exceeded).
- **Grid-bucket connected-component clustering (O(N), no O(N²) pairwise scans):**
  - **`kind == "resources"`:**
    - For each explored chunk, query `type="resource"` (with optional `name` filter).
    - Bucket entities by `(name, cell_x, cell_y)` where cell size is **`4` tiles** for solid ores (merges adjacent/1-tile-gapped ore tiles into one clean patch) and **`16` tiles** for fluid resources (`crude-oil` spots in one oilfield).
    - Run 8-connected union-find / BFS over occupied cells of the same `name` → each connected component is one patch cluster!
    - Compute per-cluster: `name`, `total_amount`, `tile_count`, `bbox` (`{left_top, right_bottom}`), `centroid`, `nearest_tile` (closest tile to origin), `distance` (to `nearest_tile`), `bearing` (8-way compass `"N"`/`"NE"`/`"E"`/`"SE"`/`"S"`/`"SW"`/`"W"`/`"NW"`).
  - **`kind == "water"`:**
    - Per explored chunk, sample/query water tiles (`find_nearest.lua`'s water predicate); bucket into **`8`-tile** grid cells and cluster 8-connected water cells into distinct water bodies / shores.
    - Return per-body: `tile_count`, `bbox`, `centroid`, `nearest_tile` (closest water tile to origin), `distance`, `bearing`.
  - **`kind == "factory"`:**
    - Per explored chunk, query `force="player"` excluding `character` (and optionally excluding `entity-ghost` or counting them in `ghost_count`).
    - Bucket into **`16`-tile** grid cells and cluster 8-connected cells into distinct factory/outpost zones.
    - Return per-cluster: `entity_count`, `top_entities` (top 5 `{name, count}` summary so the agent immediately recognizes "smelting", "mining", "steam power", "labs"), `bbox`, `centroid`, `nearest_entity`, `distance`, `bearing`.
- **Deterministic sorting & capping:** sort clusters by `(distance asc, name asc, centroid.x asc, centroid.y asc)`, truncate to `limit`, and set `truncated: true` if more clusters existed.

### 3. Response shape (`kind == "resources"` example)

```json
{
  "kind": "resources",
  "origin": {"x": 0, "y": 0},
  "max_radius": 256,
  "charted_chunks_scanned": 169,
  "total_clusters": 6,
  "truncated": false,
  "scan_truncated": false,
  "clusters": [
    {
      "name": "iron-ore",
      "total_amount": 184320,
      "tile_count": 214,
      "bbox": {"left_top": {"x": 10, "y": -18}, "right_bottom": {"x": 27, "y": -4}},
      "centroid": {"x": 18.4, "y": -11.2},
      "nearest_tile": {"x": 12.5, "y": -6.5},
      "distance": 14.1,
      "bearing": "NE"
    }
  ]
}
```

### 4. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch together sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `find_patches.lua`: FoW-gated chunk enumerator, cell-bucket connected-component clustering for `"resources"`, `"water"`, and `"factory"`, compass bearing helper, deterministic sort + caps.
  - `control.lua`: require and register `find_patches` on `factogent` remote interface.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `"find_patches"` to `ACTION_TOOLS`, add schema to `TOOLS` (`readOnlyHint: True`), update `SERVER_INSTRUCTIONS`, bump `SERVER_INFO`.
  - `server.py`: update module docstring.
  - `README.md`: document `find_patches` modes (`resources`, `water`, `factory`), args, and response shape.
- **Docs & staging:**
  - `docs/architecture.md`, `docs/factorio-api.md`
  - `docs/staging-find-patches.md` (cloud-staged Decision/Why/Consequences for PM backport).
- **Player instructions & skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: schema registration, `ACTION_TOOLS`, `readOnlyHint`, Lua/docs contract guards.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying (a) `kind="resources"` finds starting iron/copper/coal/stone patches as distinct clusters with non-zero `total_amount` + `bbox` + `bearing`, (b) `resource_name` filter narrows cleanly, (c) `kind="water"` locates charted water body, (d) `kind="factory"` groups placed buildings into a cluster with `top_entities`, and (e) uncharted chunks beyond the explored area never appear in any mode.

Expected size: ~550–850 lines net across `find_patches.lua`, `control.lua`, `factorio-mcp/`, tests, docs, and skills — fits in **one** reviewable PR (<1000 lines).

## Out of scope

- Exact single-patch tile-level flood-fill & `row_runs` (`ore_patch_details`, tracked in [#737](https://github.com/s1rlon/factogent/issues/737)).
- Local 2D tile map (`observe_map`, [#734](https://github.com/s1rlon/factogent/issues/734)) and schematic PNG ([#736](https://github.com/s1rlon/factogent/issues/736)).
- Enemy base macro listing (not needed for build planning; `observe` / `find_nearest` cover charted enemy queries under #66 visibility rules).

## Player skills

**Required** (adds a new macro survey MCP tool). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `player/instructions.md` | Add `find_patches` to today's Factorio tools list (charted macro overview of ore patches, water bodies, and factory clusters). |
| `qa/instructions.md` | Sync tool list if enumerated. |
| `skill-library/coordinates-and-terrain/SKILL.md` | Document `find_patches` (`kind="resources"|"water"|"factory"`) as the macro survey companion to `find_nearest` (single hit) and `ore_patch_details` (single patch deep dive). |

## Steps

1. **Mod (`find_patches.lua` & `control.lua`):** implement FoW-gated chunk scanner, cell-bucket connected-component clustering for `resources`/`water`/`factory`, bearing + distance sorting, caps, and wire into `control.lua`; bump `info.json`.
2. **MCP (`factorio-mcp/`):** register `find_patches` in `mcp_constants.py`, `server.py`, and `factorio-mcp/README.md`; bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/coordinates-and-terrain/SKILL.md`, and add `docs/staging-find-patches.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live tests in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `find_patches` supports `kind="resources"`, `"water"`, and `"factory"` with `resource_name` filtering, deterministic distance sorting, `bbox`, `centroid`, `nearest_tile`, `distance`, and `bearing`.
- [ ] Strictly FoW-gated via `agent.is_chunk_explored` (zero uncharted leaks) and bounded by `CHUNK_SCAN_CAP` + `limit`.
- [ ] Live `FACTOGENT_LIVE=1` tests pass for all three modes and FoW isolation.
- [ ] Docs, instructions, `skill-library/coordinates-and-terrain/SKILL.md`, and `docs/staging-find-patches.md` updated.

## Risks / open questions

- **Large `max_radius` tick latency:** `max_radius=512` spans up to `33×33` chunks if fully explored; capping `CHUNK_SCAN_CAP = 400` nearest-first explored chunks and using O(N) cell-bucket clustering keeps Lua execution comfortably fast even on late-game saves.
- **Water tile scan cost:** On water-heavy maps, `find_tiles_filtered` over 400 chunks could return many tiles. **Mitigation:** only scan explored chunks within `max_radius`, and if water tile count exceeds a per-call budget (e.g. `WATER_TILE_CAP = 20000`), stop chunk scanning cleanly and set `scan_truncated: true` — nearest shores are already captured because chunks are visited nearest-first!
