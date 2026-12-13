# Plan: Enrich `place_preview` with snapped bounds, projected ports, drop-target preview, and `cover_tile`/`drop_at` filters

**GitHub issue:** [#733](https://github.com/s1rlon/factogent/issues/733)  
**After merge:** [#726](https://github.com/s1rlon/factogent/pull/726) @ `5169b05` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#66](https://github.com/s1rlon/factogent/issues/66) | Current sole **`active-plan`** foundation (3-tier `agent.chunk_visibility`: `uncharted` / `charted` / `visible`; plan PR [#741](https://github.com/s1rlon/factogent/pull/741)). `place_preview` port/resource lookups reuse `agent.chunk_visibility` (`uncharted` → omitted; `charted`/`visible` → static layout + ore; never reveal moving enemies/piles). |
| [#732](https://github.com/s1rlon/factogent/issues/732) | **`parallel`** (live `drop_target`/`pickup_target`/`belt_neighbours` on `observe` + `place`/`rotate`/`flip`; plan PR [#738](https://github.com/s1rlon/factogent/pull/738)). |
| **#733 (this plan)** | Read-only pre-placement port/footprint preview + `cover_tile`/`drop_at` scan filters on `place_preview`. Labeled **`parallel`** — touches `place_preview.lua` / `placeable_orientation.lua`. |

## Goal

Give agents pre-placement spatial certainty in `place_preview` so they can see **where a candidate entity will snap**, **which tiles its footprint covers**, **where its exit/input/fluid ports will land**, **what entity (or ore/ground) sits at those ports**, and **filter scan hits by `cover_tile` or `drop_at`** (e.g. "find a valid `stone-furnace`/`wooden-chest`/`transport-belt` placement that catches a miner's `drop_position`") — all strictly read-only and charted-only. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`5169b05`)

| Surface | Today |
|---|---|
| [`place_preview.lua`](../../factorio-api/mod/factogent-api/place_preview.lua) | Single-point (`radius=0`) returns `{direction, placeable[, reason]}`; scan (`radius>0`) returns `valid: [{x, y, direction}]` capped at 20. **No** snapped center, **no** world `bounding_box`, **no** projected ports (`drop_position`/`pickup_position`/`fluid_ports`), **no** `would_drop_on` / `would_cover_resources`, and **no** `cover_tile`/`drop_at` filter. |
| [`placeable_orientation.lua`](../../factorio-api/mod/factogent-api/placeable_orientation.lua) | Already computes rotated `collision_box`/`selection_box` (`entity_boxes`), `inserter_pickup_position`/`inserter_drop_position`, and `fluid_ports_by_direction` — but does not yet expose `vector_to_place_result` (drill drop offset) or world-space projection helpers. |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `place_preview` schema accepts `{name, x, y, direction?, directions?, radius?, surface?, force?}` with `additionalProperties: False`. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs):

- **`LuaEntityPrototype.vector_to_place_result`** (`classes/LuaEntityPrototype.html`): `:: Read Vector?` — *"Can only be used if this is MiningDrill or CraftingMachine."* North-facing offset from entity center to output drop position; rotate CW (+y south) for cardinal directions (`east`, `south`, `west`). Guarded with `pcall`.
- **`LuaEntityPrototype.inserter_pickup_position` / `inserter_drop_position`** (`classes/LuaEntityPrototype.html`): north-facing offsets already read in [`placeable_orientation.lua`](../../factorio-api/mod/factogent-api/placeable_orientation.lua#L363-L379); rotate CW for cardinal directions.
- **`LuaEntityPrototype::get_mining_drill_radius(quality?) → double?`** (`classes/LuaEntityPrototype.html`): mining area half-width around the drill center (`[cx - r, cy - r]` to `[cx + r, cy + r]`). Guard with `pcall` (fallback `proto.mining_drill_radius` if needed).
- **`LuaEntityPrototype.tile_width` / `tile_height` / `build_grid_size`** (`classes/LuaEntityPrototype.html`): grid snapping dimensions (odd width → `.5` center `math.floor(x) + 0.5`; even width → integer center `math.floor(x + 0.5)`; respect `build_grid_size` when `> 1`, e.g. 2 for rails).
- **`LuaSurface::can_place_entity{name, position, direction, force, build_check_type}`** (`classes/LuaSurface.html`): existing read-only manual placement check.

## Contract (binding)

### 1. Snapping & world-space projection helpers (`placeable_orientation.lua` or dedicated `place_preview_geometry.lua`)

- **`snap_position(proto, x, y, direction_name)`:**
  - Compute effective `tw, th` for `direction_name` (swap `tile_width`/`tile_height` on `east`/`west`).
  - Snap axis: if `dim % 2 == 1` → `math.floor(v) + 0.5`; else → `math.floor(v + 0.5)` (when `build_grid_size == 2`, snap to even grid `math.floor(v / 2 + 0.5) * 2`).
- **`world_bounding_box(proto, snapped_pos, direction_name)`:**
  - Translate rotated `collision_box` (fallback to half-`tw`/`th` tile box when `collision_box` is empty) by `snapped_pos` → `{left_top: {x, y}, right_bottom: {x, y}}`.
- **Projected ports (cardinal directions `north`/`east`/`south`/`west`; omit on non-cardinal):**
  - `mining-drill`: `drop_position = snapped_pos + rotate(proto.vector_to_place_result, dir)`.
  - `inserter`: `pickup_position = snapped_pos + rotate(proto.inserter_pickup_position, dir)`, `drop_position = snapped_pos + rotate(proto.inserter_drop_position, dir)`.
  - Fluid entities: `fluid_ports[]` from `fluid_ports_by_direction[dir]` translated by `snapped_pos` (each `{box_index, position, production_type?, filter?, flow_direction?}`).

### 2. Live charted context at projected ports (read-only, FoW-gated)

For each **charted** candidate (and **only** when the projected port's chunk is also charted via `agent.is_chunk_explored` — never peek fog):

- **`would_drop_on`** (when `drop_position` is projected):
  - Query `surface.find_entities_filtered{position = drop_position}` skipping `resource`, `item-entity`, `corpse`, `character`, `decorative` / non-collector types; return first matching building/belt/chest as `{unit_number, name, position}`, or `"ground"` if none.
  - Omit if `drop_position`'s chunk is uncharted.
- **`would_pickup_from`** (when `pickup_position` is projected):
  - Same lookup at `pickup_position` → `{unit_number, name, position}` or `"ground"`; omit if uncharted.
- **`would_cover_resources`** (only for `proto.type == "mining-drill"`):
  - Query `surface.find_entities_filtered{area = mining_area, type = "resource"}` where `mining_area` uses `get_mining_drill_radius()`; filter every resource entity through `agent.is_chunk_explored`.
  - Aggregate into compact array `[{name, tiles, amount}, ...]` sorted by `amount` desc (omit or `[]` when zero charted ore is under the drill).

### 3. Enriched `place_preview` response rows

- **Single-point (`radius == 0`) `checks[]` rows:** keep `{direction, placeable[, reason]}`; when `charted == true`, add sparse:
  - `snapped_position`: `{x, y}`
  - `bounding_box`: `{left_top, right_bottom}` (world coords)
  - `drop_position`, `would_drop_on` (drills/inserters)
  - `pickup_position`, `would_pickup_from` (inserters)
  - `fluid_ports` (fluid entities)
  - `would_cover_resources` (drills)
- **Scan (`radius > 0`) `valid[]` rows:** keep `{x, y, direction}` (where `x, y` are the snapped coordinates or include `snapped_position` alongside `x, y` — prefer `x, y` as the snapped buildable center so passing `{x, y, direction}` straight to `place` matches `bounding_box` identically), plus the same sparse projection fields (`bounding_box`, `drop_position`, `would_drop_on`, `pickup_position`, `would_pickup_from`, `would_cover_resources`, `fluid_ports`). Keep `HIT_CAP = 20` so payloads remain bounded.
- **Uncharted (`charted == false`)**: emit **none** of the world/port/resource fields (strictly no fog oracle).

### 4. New optional scan filters (`place_preview` input args)

Add two optional `{x, y}` object arguments to `place_preview` (valid in both single-point and scan modes; most useful with `radius > 0` and `directions="cardinals"`):

- **`cover_tile: {x: number, y: number}`** — candidate matches only if its world `bounding_box` contains `(cover_tile.x, cover_tile.y)` (or overlaps tile `[floor(x), floor(x)+1) × [floor(y), floor(y)+1)` so both integer tile coords `{11, 4}` and tile-center coords `{11.5, 4.5}` work naturally!).
- **`drop_at: {x: number, y: number}`** — candidate matches only if it projects a `drop_position` whose tile matches `(drop_at.x, drop_at.y)` (`math.floor(drop.x) == math.floor(target.x) and math.floor(drop.y) == math.floor(target.y)`).
- Validation: reject malformed `cover_tile` / `drop_at` (non-table, non-numeric or NaN `x`/`y`) with `bad arguments`.

### 5. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch together sequentially from `main` at implement time (e.g. +0.0.1 over whatever `main` holds after #732 or standalone).

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `placeable_orientation.lua`: export `rotate_offset`, `drill_drop_offset(eproto)`, and `inserter_offsets(eproto)` (or small helper module `place_preview_geometry.lua` if `place_preview.lua` + `placeable_orientation.lua` would get long — keep module shape clean).
  - `place_preview.lua`: add snapping, world `bounding_box`, projected ports, charted `would_drop_on` / `would_pickup_from` / `would_cover_resources`, and `cover_tile` / `drop_at` filters.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; add `cover_tile` and `drop_at` to `place_preview` `inputSchema`; update `place_preview` description.
  - `README.md`: document new args and response fields.
- **Tests:**
  - `factorio-mcp/test_offline.py`: schema tests for `cover_tile`/`drop_at` validation and Lua contract assertions.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) covering:
    1. `burner-mining-drill` (2×2) and `electric-mining-drill` (3×3) preview returning exact `snapped_position`, `drop_position` matching actual placed `entity.drop_position`, and `would_cover_resources` on ore vs empty ground.
    2. `place_preview(name="stone-furnace", ..., radius=3, cover_tile=drill.drop_position)` returning a valid furnace site that actually catches the drill's output when placed.
    3. `place_preview(name="burner-inserter", ..., directions="cardinals", radius=2, drop_at=...)` finding valid inserter orientation + `would_pickup_from` / `would_drop_on`.
    4. Fogged candidate returns no `would_drop_on` / `would_cover_resources` (FoW preserved).
- **Docs & staging:**
  - `docs/factorio-api.md`
  - `docs/staging-place-preview-ports-filters.md` (cloud-staged Decision/Why/Consequences for PM backport).
- **Player skills** (below).

Expected size: ~550–850 lines net across mod Lua, `factorio-mcp/`, tests, docs, and skills — fits in **one** reviewable PR (<1000 lines).

## Out of scope

- Live `observe` / `place` / `rotate` / `flip` `drop_target`/`pickup_target`/`belt_neighbours` fields (tracked in [#732](https://github.com/s1rlon/factogent/issues/732)).
- Mirroring (`flip`) projection inside `place_preview` (vanilla placement starts unmirrored; post-place `flip` + `observe` covers mirrored layouts).
- 2D ASCII map tool `observe_map` ([#734](https://github.com/s1rlon/factogent/issues/734)), `find_patches` ([#735](https://github.com/s1rlon/factogent/issues/735)), `ore_patch_details` ([#737](https://github.com/s1rlon/factogent/issues/737)).
- Checking inventory or character `build_distance` inside `place_preview` (preview stays inventory- and reach-independent).

## Player skills

**Required** (touches `place_preview` workflow for placing drills, catch covers, inserters, and fluid machines). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| Skill | Update |
|---|---|
| `skill-library/setup-mining-drill/SKILL.md` | Teach using `place_preview` before placing a drill to confirm `would_cover_resources` + projected `drop_position`, and using `place_preview(..., radius=2..3, cover_tile=drill.drop_position)` to find a valid `stone-furnace`/`wooden-chest`/`transport-belt` site that catches the drill output without footprint overlap. |
| `skill-library/inserter-mechanics/SKILL.md` | Teach using `place_preview(..., directions="cardinals", radius=2, drop_at=...)` and reading `would_pickup_from` / `would_drop_on` before placing an inserter. |
| `skill-library/coordinates-and-terrain/SKILL.md` | Document `place_preview`'s `snapped_position`, world `bounding_box`, projected ports, and `cover_tile` / `drop_at` scan filters (keeping charted-only / fog behavior explicit). |

## Steps

1. **Mod geometry helper:** add cardinal offset rotation + snapping + world `bounding_box` + `vector_to_place_result` / inserter / fluid port projection helpers (in `placeable_orientation.lua` or sibling `place_preview_geometry.lua`).
2. **Mod (`place_preview.lua`):** integrate projection helpers, charted-only `would_drop_on` / `would_pickup_from` / `would_cover_resources`, and `cover_tile` / `drop_at` filters into both `radius == 0` and `radius > 0` paths; bump `info.json`.
3. **MCP (`factorio-mcp/`):** bump `SERVER_INFO`; extend `place_preview` schema with `cover_tile` and `drop_at`; update tool description and `factorio-mcp/README.md`.
4. **Docs & skills:** update `docs/factorio-api.md`, add `docs/staging-place-preview-ports-filters.md`, and update the 3 `skill-library/` files listed above.
5. **Tests:** add offline schema/contract tests in `factorio-mcp/test_offline.py` and live verification tests in `factorio-mcp/test_live.py` (including proving projected `drop_position` equals live `entity.drop_position` after `place`).

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `place_preview` returns `snapped_position`, world `bounding_box`, projected ports, `would_drop_on`/`would_pickup_from`, and drill `would_cover_resources` on charted candidates, and omits them on fogged candidates.
- [ ] `cover_tile` and `drop_at` scan filters work for both integer and `.5` tile coordinates and reject invalid inputs with `bad arguments`.
- [ ] Live `FACTOGENT_LIVE=1` tests confirm projected `drop_position` matches placed `entity.drop_position` for 2×2 burner drill, 3×3 electric drill, and inserter, and `cover_tile` finds a valid furnace/belt catch site.
- [ ] Player skills updated (how-only, surface-agnostic) and `docs/staging-place-preview-ports-filters.md` staged.

## Risks / open questions

- **Even-vs-odd tile snapping parity with `create_entity`:** Factorio's `surface.can_place_entity` / `create_entity` snaps coordinates internally based on prototype `tile_width`/`tile_height` (and `build_grid_size`). Live tests must assert `preview.snapped_position == placed.position` and `preview.drop_position == placed.drop_position` across all 4 cardinal directions for both even (`burner-mining-drill`, `stone-furnace`) and odd (`electric-mining-drill`, `inserter`, `assembling-machine-1`) footprints.
- **Scan performance with `radius=16` + `directions=cardinals`:** Evaluating `would_drop_on` / `would_cover_resources` for every candidate in a `33×33×4` sweep would be wasteful. **Mitigation:** run `can_place_entity` and cheap pure-Lua `cover_tile`/`drop_at` geometry checks *first*, sort nearest-first, cap to `HIT_CAP = 20`, and only run surface entity/resource lookups (`would_drop_on`, `would_pickup_from`, `would_cover_resources`) on the final ≤20 returned hits!
- **Dual-tile entity at `cover_tile`:** Using tile-box overlap (`[floor(cx), floor(cx)+1) × [floor(cy), floor(cy)+1)` intersects `bounding_box`) handles both `{11, 4}` and `{11.5, 4.5}` cleanly without off-by-half-tile misses.
