# Plan: Add `get_factory_overview` (whole-surface zone clustering, recipes, problems) and `get_state.surfaces`

**GitHub issue:** [#822](https://github.com/s1rlon/factogent/issues/822)
**After merge:** [#801](https://github.com/s1rlon/factogent/pull/801) @ `86b6b8f` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P2, parallel`. Self-contained new read-only mod module (`factory_overview.lua`) + small `get_state.surfaces` addition in `control.lua`. Pairs with [#823](https://github.com/s1rlon/factogent/issues/823) (`map_tag` — independent, can land in either order).

## Goal

Give play agents macro-scale visibility across large bases and multiple Space Age surfaces — even immediately after context compaction or switching planets — in a single compact tool call:

1. **`get_state.surfaces`:** list every surface name and its player-force building count (`surfaces: [{name, player_entities}]`) alongside existing `surface_count`, so agents know which surfaces exist and have bases before calling `get_factory_overview(surface=...)`.
2. **`get_factory_overview`:** whole-surface read-only overview of player-owned (`force = "player"`, non-ghost) buildings clustered into spatial **zones** (`bbox`, `center`, active `recipes`, `machines`, sparse `problems`, and nearby player chart `tags`), plus optional filters (`recipe`, `entity`, `status`) so agents can answer *"where am I making `electronic-circuit`?"* or *"which sub-factory has `no_power` / `no_fuel`?"* across an entire planet.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. `get_state.surfaces` (`factorio-api/mod/factogent-api/control.lua`)

Inside `get_state` (`control.lua:63-74`), build a sorted array `surfaces`:
```lua
surfaces = {
  { name = "nauvis", player_entities = 142 },
  { name = "vulcanus", player_entities = 0 },
}
```
- `player_entities` via `surf.count_entities_filtered({ force = "player" })` (O(1) engine count, zero FoW leak, never spawns character).
- Keep `surface_count = #surfaces` for backward compatibility.

### 2. `get_factory_overview` (`factorio-api/mod/factogent-api/factory_overview.lua`)

Strictly read-only, never spawns the character, strictly `force = "player"` non-ghost entities (zero FoW leak).

**Arguments (`ALLOWED_KEYS`):**
- `surface` (optional string, default `"nauvis"` via `util.resolve_surface`)
- `recipe` (optional string): filter to buildings currently configured with `recipe == <name>` (or furnaces smelting `<name>` via `entity_runtime` / `get_recipe()`).
- `entity` (optional string): filter to buildings with `ent.name == <name>`.
- `status` (optional string): filter to buildings whose mapped `defines.entity_status` name equals `<status>` (e.g. `"no_power"`, `"no_fuel"`, `"no_ingredients"`, `"full_output"`, `"no_recipe"`).
- `cluster_radius` (optional number, default `28`, clamped to `[8, 128]`): grid-cell / Euclidean merge radius in tiles for grouping functional buildings into zones.

**Functional building types for clustering (CRITICAL — prevents power-line mega-merge):**
- Cluster **functional buildings only** (`assembling-machine`, `furnace`, `mining-drill`, `lab`, `boiler`, `generator`, `solar-panel`, `accumulator`, `reactor`, `fusion-reactor`, `fusion-generator`, `offshore-pump`, `pump`, `storage-tank`, `roboport`, `rocket-silo`, `cargo-landing-pad`, `space-platform-hub`, `ammo-turret`, `electric-turret`, `fluid-turret`, `artillery-turret`, `radar`, `beacon`, `agricultural-tower`, `container`, `logistic-container`, `train-stop`).
- Exclude linear connectors (`transport-belt`, `underground-belt`, `splitter`, `pipe`, `pipe-to-ground`, `electric-pole`, `straight-rail`, `curved-rail`, `wall`, `gate`, `inserter`) from cluster-seeding so a single power-pole line, rail track, or main bus never collapses an entire planet into one giant zone!
- When `entity` is explicitly passed (e.g. `entity="roboport"` or `entity="electric-pole"`), query that exact entity name directly instead of the default type list.

**Fast O(N) spatial clustering (union-find over grid cells of size `cluster_radius`):**
- Query `surface.find_entities_filtered({ force = "player", type = CLUSTER_TYPES })` (or `{ force = "player", name = args.entity }` when `entity` is given), capped at `ENTITY_SCAN_CAP = 5000` (sets `truncated = true` if cap reached).
- Bucket entities into `(floor(x / R), floor(y / R))` cells and union entities in the same or 8-neighboring cells whose Euclidean distance `<= R` (pure Lua, O(N) average, handles thousands of entities in a few milliseconds).
- Sort zones by machine count descending (tie-break by `center.x`, `center.y`), cap returned zones at `ZONES_CAP = 40` (sets `zones_truncated = true` if exceeded).

**Per-zone payload:**
```json
{
  "bbox": {"min_x": -40, "min_y": 10, "max_x": -12, "max_y": 34},
  "center": {"x": -26.0, "y": 22.0},
  "entity_count": 28,
  "machines": {"stone-furnace": 20, "electric-mining-drill": 8},
  "recipes": {"iron-plate": 16, "steel-plate": 4},
  "problems": {"no_fuel": 2},
  "tags": ["Iron Smelting"]
}
```
- `recipes`: omitted when empty; read via `entity_runtime.recipe_of(ent)` (or `pcall` `ent.get_recipe()`).
- `problems`: omitted when empty; counts non-healthy statuses (`no_power`, `low_power`, `no_fuel`, `no_ingredients`, `full_output`, `no_recipe`, `no_minable_resources`, `fluid_ingredient_shortage`, `item_ingredient_shortage`, `disabled_by_control_behavior`, `frozen`, `not_plugged_in_electric_network`) via `entity_runtime` status helper.
- `tags`: omitted when empty; any player chart tag (`force.find_chart_tags(surface)`, excluding `storage.agent_chart_tag_number`) whose position falls inside `bbox` expanded by `cluster_radius`.

**Top-level response payload (via `util.ok_result`):**
- `surface`: resolved surface name
- `entity_count`: total matched functional buildings
- `zone_count`: total zones before `ZONES_CAP`
- `truncated` / `zones_truncated`: booleans (omitted when false)
- `totals`: `{[entity_name] = count}` across all matched buildings (capped/sorted cleanly)
- `tags`: all player chart tags on the surface (`[{tag_number, position, text, icon?}]`, excluding `storage.agent_chart_tag_number`; omitted when empty)
- `zones`: array of zone objects above

### 3. MCP registration & version pins
- Register **`get_factory_overview`** (`readOnlyHint: true`, `idempotentHint: true`) in `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, and `server.py`.
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time.

## Scope

### In scope
- `factorio-api/mod/factogent-api/factory_overview.lua` — whole-surface player-entity clustering, recipe/problem aggregation, chart-tag attachment.
- `factorio-api/mod/factogent-api/control.lua` — register `get_factory_overview` remote + add `surfaces` array to `get_state`.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`.
- `docs/factorio-api.md`, `docs/staging-factory-overview.md`, `docs/memory.md`.
- `player/instructions.md` — short note to use `get_factory_overview` to orient across a large base / multiple surfaces or locate stalled sub-factories.
- `factorio-mcp/test_offline.py` — schema checks, tool-list update, Lua static guards (`force = "player"`, no character spawn, `ENTITY_SCAN_CAP`, `ZONES_CAP`, excludes `storage.agent_chart_tag_number`).
- `factorio-mcp/test_live.py` — live Factorio 2.1 checks: `get_state.surfaces` lists `nauvis`; `get_factory_overview()` on an empty base returns `zones: []`; after placing a drill/furnace/assembler, `get_factory_overview()` returns a zone with matching `machines`, `recipes`, and `problems`, and `get_factory_overview(entity="stone-furnace")` filters cleanly.

### Out of scope
- Creating/deleting map tags — tracked in [#823](https://github.com/s1rlon/factogent/issues/823).
- Individual belt/pipe tracing — already covered by `trace_network` (`#785`/`#786`).
- Enemy/biter bases or uncharted territory (strictly `force = "player"`).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 verification confirms `get_state.surfaces` and `get_factory_overview` (unfiltered, `entity=`, `recipe=`, `status=`, and empty-base behavior) without spawning the character.

## Risks & Notes

- **Reuse existing `entity_runtime.lua`:** `entity_runtime.lua` already maps `defines.entity_status` and reads recipes under `pcall` — reuse it directly so status strings match `observe` / `get_entity`.
- **Expected diff size:** ~380–580 lines net — well under the 1,000-line CI gate.
