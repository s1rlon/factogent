# Plan: `ore_patch_details` tool in Lua (flood-fill charted ore patch from `(x, y)`)

**GitHub issue:** [#737](https://github.com/s1rlon/factogent/issues/737)  
**After merge:** [#742](https://github.com/s1rlon/factogent/pull/742) @ `0e5e712` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#66](https://github.com/s1rlon/factogent/issues/66) | Current sole **`active-plan`** foundation (3-tier `agent.chunk_visibility`: `uncharted` / `charted` / `visible`; plan PR [#741](https://github.com/s1rlon/factogent/pull/741)). Static resources are visible on both `"charted"` and `"visible"` chunks and hidden on `"uncharted"` chunks — `ore_patch_details` uses `agent.is_chunk_explored` (or `agent.chunk_visibility ~= "uncharted"` once #66 lands). |
| [#735](https://github.com/s1rlon/factogent/issues/735) | **`parallel`** macro patch finder (`find_patches`) across explored chunks; complements `ore_patch_details` (which drills into one specific patch from a single `(x, y)` seed tile). |
| **#737 (this plan)** | **`parallel`** — standalone read-only Lua module (`ore_patch_details.lua`) + MCP tool (`ore_patch_details`). |

## Goal

Replicate Factorio's in-game map-hover ore patch readout over MCP: given a single charted `(x, y)` coordinate on an ore/fluid resource tile, flood-fill the connected charted patch in Lua in a single RCON round-trip and return exact `name`, `resource_category`, `total_amount`, `tile_count`, `bbox`, `centroid`, richness min/max, `touches_fog`, `truncated`, and optional compact tile coordinates for drill layout planning. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`0e5e712`)

| Surface | Today |
|---|---|
| [`find_nearest.lua`](../../factorio-api/mod/factogent-api/find_nearest.lua) | Returns a single nearest resource tile `{name, position, amount, distance}` — no patch total, tile count, or bounding box. |
| [`observe.lua`](../../factorio-api/mod/factogent-api/observe.lua) & [`observe_counts.lua`](../../factorio-api/mod/factogent-api/observe_counts.lua) | Bounded area scans around `(x, y)` — cannot tell where one patch ends and another begins without manual paging and summation. |
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | Provides `agent.is_chunk_explored(force, surface, chunk)` (and `agent.chunk_visibility` after #66). |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs):

- **`LuaSurface::find_entities_filtered{area=..., type="resource", name=...}`** (`classes/LuaSurface.html`): native C++ spatial query for resource entities.
- **`LuaEntity.amount`** (`classes/LuaEntity.html`): `:: RW uint32?` — remaining resource amount on a `resource` entity (for fluid resources like `crude-oil`, represents yield units).
- **`LuaEntityPrototype.resource_category`** (`classes/LuaEntityPrototype.html`): `:: R string?` — e.g. `"basic-solid"`, `"basic-fluid"` (read under `pcall` via `ent.prototype.resource_category`).

## Contract (binding)

### 1. Tool signature (`ore_patch_details`)

Read-only (`annotations: {"readOnlyHint": True}`), registered in `ACTION_TOOLS` (`mcp_constants.py`) and `remote.add_interface("factogent", ...)` (`control.lua`):

```json
{
  "x": 14.5,
  "y": -9.5,
  "include_coords": false,
  "surface": "nauvis"
}
```

| Arg | Type | Rule |
|---|---|---|
| `x`, `y` | `number` (required) | Seed coordinate on (or within 1 tile of) a charted resource. Reject non-numeric/NaN with `bad arguments`. |
| `include_coords` | `boolean` (optional, default `false`) | When `true`, include compact `row_runs` (`[{y, x_min, x_max}, ...]`) or capped `coords` (`[{x, y}, ...]`, cap `400`) for exact drill-footprint planning. Prefer **`row_runs`** (run-length encoded horizontal spans per `y` row — represents a 1,000-tile patch in ~30 rows instead of 1,000 `{x,y}` objects!). |
| `surface` | `string` (optional, default `"nauvis"`) | Surface name. |

### 2. FoW gate & Lua flood-fill algorithm (`ore_patch_details.lua`)

1. **Resolve `chart_force = game.forces["player"]`** (fail closed `"unknown force"` if absent).
2. **Seed FoW check:** if `not agent.is_chunk_explored(chart_force, surface, chunk_of(x, y))` → return `{found: false, charted: false, center: {x, y}}` (never peek the engine in fog!).
3. **Seed resource lookup:** query `surface.find_entities_filtered{area = {{x-0.6, y-0.6}, {x+0.6, y+0.6}}, type = "resource"}` and pick the nearest valid resource entity to `(x, y)` whose chunk is explored. If none → return `{found: false, charted: true, center: {x, y}}`.
4. **Connected-component BFS (bounded & fast):**
   - `target_name = seed.name`; `category = pcall(seed.prototype.resource_category)` (`"basic-fluid"` vs solid).
   - **Neighbor radius (`step`):**
     - Solid ores (`category ~= "basic-fluid"`): **8-connected tile neighbors** (search box `±1.5` tiles around current tile center, or chunk-batched cache — **chunk-batched cache strongly preferred**: when BFS visits a chunk `(cx, cy)`, load all `type="resource", name=target_name` entities in that chunk *once* into a Lua tile-key map `tx .. "," .. ty → ent`, then BFS purely in Lua memory over the 8 neighbors `(tx+dx, ty+dy)`! This avoids thousands of C++ `find_entities_filtered` calls and runs in <1ms!).
     - Fluid resources (`category == "basic-fluid"`, e.g. `crude-oil`): oil spots in one oilfield are typically 3–10 tiles apart, so use a fixed cluster link radius (e.g. `FLUID_LINK_RADIUS = 12` tiles) over explored chunks within a bounded window.
   - **Strict FoW boundary:** before loading any neighbor chunk `(ncx, ncy)`, check `agent.is_chunk_explored(chart_force, surface, {x=ncx, y=ncy})`. If uncharted → do **not** query that chunk and set **`touches_fog = true`**.
   - **Safety cap:** `TILE_CAP = 2000` entities (and `CHUNK_CAP = 64` chunks loaded). If the BFS frontier is still non-empty when capped, stop cleanly and set **`truncated = true`**.

### 3. Response shape

```json
{
  "found": true,
  "charted": true,
  "name": "iron-ore",
  "resource_category": "basic-solid",
  "total_amount": 184320,
  "tile_count": 214,
  "min_amount": 412,
  "max_amount": 1490,
  "bbox": {
    "left_top": {"x": 10, "y": -18},
    "right_bottom": {"x": 27, "y": -4}
  },
  "centroid": {"x": 18.4, "y": -11.2},
  "touches_fog": false,
  "truncated": false
}
```

- When `include_coords: true`: add `row_runs: [{y: -18, x_min: 14, x_max: 19}, ...]` (sorted by `y`, then `x_min`, capped at `200` runs with `coords_truncated: true` if exceeded) for solid ores, or `spots: [{x, y, amount}, ...]` for fluid resources (where spots are discrete pumpjack positions!).
- `centroid`: arithmetic mean of visited tile coordinates rounded to 1 decimal place (or raw float matching `observe` conventions).

### 4. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch together sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `ore_patch_details.lua`: FoW-gated seed lookup, chunk-cached 8-connected BFS for solid ores + cluster BFS for fluid resources, `touches_fog` detection, `TILE_CAP = 2000`, `row_runs` / fluid `spots` optional coords.
  - `control.lua`: require and register `ore_patch_details` on `factogent` remote interface.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `"ore_patch_details"` to `ACTION_TOOLS`, add schema to `TOOLS` (`readOnlyHint: True`), update `SERVER_INSTRUCTIONS`, bump `SERVER_INFO`.
  - `server.py`: update module docstring.
  - `README.md`: document `ore_patch_details` args and response shape.
- **Docs & staging:**
  - `docs/architecture.md`, `docs/factorio-api.md`
  - `docs/staging-ore-patch-details.md` (cloud-staged Decision/Why/Consequences for PM backport).
- **Player instructions & skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: schema registration, `ACTION_TOOLS`, `readOnlyHint`, Lua/docs guards (`is_chunk_explored`, `TILE_CAP`, `touches_fog`).
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying (a) seed on starting iron/copper/coal patch matches exact sum of `surface.find_entities_filtered` on that connected component, (b) two separated patches of the same ore do **not** merge, (c) empty tile returns `found: false, charted: true`, (d) uncharted coordinate returns `found: false, charted: false`, (e) patch bordering an uncharted chunk sets `touches_fog: true` without leaking fogged tiles, and (f) `include_coords: true` returns accurate `row_runs` covering all `tile_count` tiles.

Expected size: ~450–700 lines net — clean, focused, single reviewable PR (<1000 lines).

## Out of scope

- Multi-patch macro scanning across the whole explored map (`find_patches`, tracked in [#735](https://github.com/s1rlon/factogent/issues/735)).
- Drill placement optimization / auto-layout algorithms (agents compose `ore_patch_details` + `place_preview` [#733]).
- Uncharted ore peeking (strictly FoW-gated).

## Player skills

**Required** (adds a new read-only MCP tool for resource survey). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `player/instructions.md` | Add `ore_patch_details` to today's Factorio tools list. |
| `qa/instructions.md` | Sync tool list if enumerated. |
| `skill-library/setup-mining-drill/SKILL.md` | Mention calling `ore_patch_details(x, y)` on a found ore tile to see full patch `total_amount`, `tile_count`, `bbox`, and optional `row_runs` before laying out drills. |

## Steps

1. **Mod (`ore_patch_details.lua` & `control.lua`):** implement FoW-gated seed lookup, chunk-cached solid-ore BFS, fluid-spot cluster BFS, `touches_fog`, `TILE_CAP`, optional `row_runs`/`spots`, and register in `control.lua`; bump `info.json`.
2. **MCP (`factorio-mcp/`):** register `ore_patch_details` in `mcp_constants.py`, `server.py`, and `factorio-mcp/README.md`; bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/setup-mining-drill/SKILL.md`, and add `docs/staging-ore-patch-details.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live tests in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `ore_patch_details(x, y)` returns exact `name`, `resource_category`, `total_amount`, `tile_count`, `bbox`, `centroid`, `touches_fog`, and `truncated` in one Lua call.
- [ ] Stops cleanly at uncharted chunk borders (`touches_fog: true`) and fails closed on fogged seeds (`found: false, charted: false`).
- [ ] Live `FACTOGENT_LIVE=1` tests pass for solid ore patch sum, separated-patch isolation, `touches_fog`, empty tile, and `include_coords: true`.
- [ ] Docs, instructions, `skill-library/setup-mining-drill/SKILL.md`, and `docs/staging-ore-patch-details.md` updated.

## Risks / open questions

- **Chunk-cached BFS performance:** Loading resources per-chunk once during BFS keeps even a 2,000-tile mega-patch to ~4–9 `find_entities_filtered` calls instead of 2,000.
- **Fluid oilfield link radius:** `crude-oil` spots are spaced several tiles apart; `FLUID_LINK_RADIUS = 12` tiles groups standard vanilla oilfields without merging separate distant oilfields. Verify on a live seed with oil if present, or with a fixture in `test_live.py`.
