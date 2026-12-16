# Plan: #882 Tighten remaining placement-only milestones & add `nuclear-power`

- **Issue:** #882
- **Base:** `main` (`c696dd1`, `factogent-api` `0.3.87`, `factorio-mcp` `0.3.92`, 49 quests — after #873 rate-only + `peak_1m` latch landed)

## Problem

1. After `#866` (powered belt-fed drills) and `#870` (belt-inserter-fed boilers), **8 placement-only milestones** remain in `factorio-mcp/mcp_milestones.py` that can still be satisfied by plopping bare, unpiped, unpowered, or unarmed entities on the ground:
   - `steam-power` (T1), `defense` (T2, opt), `oil-processing` (T3), `vulcanus-foundry` (T5), `fulgora-em-plant` (T5), `gleba-biochamber` (T5), `aquilo-cryo-plant` (T5), and `fusion-power` (T5).
   - Additionally, `power-expansion` (T3) only checks raw placed `steam-engine` / `solar-panel` / `nuclear-reactor` counts without checking electric-network connection.
2. There is no dedicated **`nuclear-power`** milestone (Tier 4 optional) verifying a working nuclear plant (`nuclear-reactor` + `heat-exchanger` + wired `steam-turbine` + `uranium-fuel-cell` + `steam`).

## Goal

Add three small, quest-agnostic read primitives to `factorio-api/mod/factogent-api/milestone_snapshot.lua` (fluid production stats, electric-network-connected entity counts, and armed/live turret counts), tighten all 8 remaining placement-only milestones + `power-expansion` in `factorio-mcp/mcp_milestones.py`, and add the Tier 4 optional `nuclear-power` quest (49 -> 50 quests).

## Design

### 1. Mod: `factorio-api/mod/factogent-api/milestone_snapshot.lua`

Add three optional request list keys to `ALLOWED_KEYS` (each absent/`nil` -> `{}`; bad type -> `bad arguments`):

1. **`fluids`** -> **`fluid_production`**:
   - Per requested existing surface (and summed `"all"`), call `force.get_fluid_production_statistics(surface)` (dot-calls only on `LuaFlowStatistics`, same convention as item stats).
   - Guard every fluid name with `if prototypes.fluid[fluid_name] then` so base-only saves lacking Space Age fluids (`molten-iron`, `molten-copper`, `ammonia`, `fusion-plasma`) return zeros without raising.
   - Fluids have no quality: call `stats.get_input_count(fluid_name)` (`produced_total`), `stats.get_output_count(fluid_name)` (`consumed_total`), and `stats.get_flow_count({ category = "input"|"output", name = fluid_name, precision_index = defines.flow_precision_index.one_minute }) / 60`.
   - Emit `fluid_production = { [surface_name] = { [fluid_name] = { produced_total, consumed_total, produced_per_sec, consumed_per_sec } }, all = ... }`.
   - **No fluid `peak_1m` latching required:** all fluid checks in this slice are total-only bootstrap/working proofs (`total >= 10` or `100`), so `storage.milestone_peak_1m` and `tick.lua`'s 10s sampler (#873) stay item-only and untouched.
2. **`connected_entities`** -> **`placed_connected`**:
   - For each requested existing surface and each `entity_name` (guarded by `prototypes.entity[entity_name]`): iterate concrete player-force `surface.find_entities_filtered({ force = force, name = entity_name })` and count entities where `ent.is_connected_to_electric_network() == true` (read under `pcall`).
   - Emit `placed_connected = { [surface_name] = { [entity_name] = count } }`.
3. **`armed_turrets`** -> **`placed_armed`**:
   - For each requested existing surface and each `entity_name` (guarded by `prototypes.entity[entity_name]`): iterate concrete player-force `surface.find_entities_filtered({ force = force, name = entity_name })` and count entities that are live/armed (all reads under `pcall`):
     - `ammo-turret` (`gun-turret`): `inv = ent.get_inventory(defines.inventory.turret_ammo)` is non-nil and `not inv.is_empty()`.
     - `electric-turret` (`laser-turret`): `ent.is_connected_to_electric_network() == true` and `type(ent.energy) == "number" and ent.energy > 0`.
     - `fluid-turret` (`flamethrower-turret`): `fb = ent.fluidbox` has at least one slot `i` (`1..#fb`) with `fb[i] ~= nil and fb[i].amount > 0`.
   - Emit `placed_armed = { [surface_name] = { [entity_name] = count } }`.

Include `fluid_production`, `placed_connected`, and `placed_armed` in `util.ok_result({ ... })`.

### 2. MCP: `factorio-mcp/mcp_milestones.py`

- **Check primitives:**
  - Extend `PlacedReq` with optional `connected: bool = False` and `armed: bool = False` flags (orthogonal to `#866`'s `belt_fed` and `#870`'s `belt_inserter_fed`), plus helpers `_placed_connected(...)` and `_placed_armed(...)`.
  - Extend `MilestoneCheck` with `fluid_produced_all: tuple[RateOrTotal, ...] = ()` and `fluid_produced_any: tuple[RateOrTotal, ...] = ()`.
  - Reuse `_flow_row(snapshot, surface, name, key="fluid_production")` (or a `_fluid_flow_row` helper) and the post-#873 5-tuple `_flow_ratio(row, req, "produced")` -> `(passed, ratio, per, peak, total)` against `snapshot["fluid_production"]` (`peak` defaults cleanly to `0` when absent on fluid rows), formatting missing lines with `fluid_produced:` prefix via `_flow_missing(req, "fluid_produced", per, peak, total)`.
  - Update `snapshot_request_args()` to emit sorted `fluids`, `connected_entities`, and `armed_turrets` derived from `MILESTONES`.
  - Update `_evaluate_check()` to read `placed_connected`, `placed_armed`, and `fluid_production` cleanly (falling back to empty dicts when absent).

- **Tighten the 8 placement-only milestones + `power-expansion`:**
  1. `steam-power` (T1): keep `offshore-pump`, `boiler`, `pole`; switch `steam-engine` to `_placed_connected(("steam-engine",), 1, "wired steam-engine")` AND add `fluid_produced_all=(_prod("steam", total=10),)` (proves coast water + fueled boiler + wired engine).
  2. `defense` (T2, opt): keep `>= 10` walls/gates; switch turrets to `_placed_armed(TURRET_NAMES, 4, "armed/powered turrets")`.
  3. `power-expansion` (T3): switch `steam-engine` (`8`) and `solar-panel` (`20`) to `_placed_connected(...)` (boilers stay aligned with `#870` belt-fed boilers; nuclear alternative checks `_placed_connected(("steam-turbine",), 1, "wired steam-turbine")` + `nuclear-reactor` >= 1).
  4. `oil-processing` (T3): keep `1+ pumpjack`, `1+ oil-refinery`, `2+ chemical-plant` AND add `fluid_produced_all=(_prod("petroleum-gas", total=100),)`.
  5. `vulcanus-foundry` (T5, `surface="vulcanus"`): keep `1+ foundry` (`_placed_connected`) AND add `fluid_produced_any=(_prod("molten-iron", total=10), _prod("molten-copper", total=10))`.
  6. `fulgora-em-plant` (T5, `surface="fulgora"`): keep `1+ electromagnetic-plant`, `1+ recycler` AND add `produced_all=(_prod("holmium-ore", total=10),)`.
  7. `gleba-biochamber` (T5, `surface="gleba"`): keep `1+ biochamber`, `1+ agricultural-tower` AND add `produced_all=(_prod("nutrients", total=10),)`.
  8. `aquilo-cryo-plant` (T5, `surface="aquilo"`): keep `1+ cryogenic-plant` (`_placed_connected`) + `10+ heat-pipe` AND add `fluid_produced_all=(_prod("ammonia", total=10),)`.
  9. `fusion-power` (T5): keep `1+ fusion-reactor`, switch `fusion-generator` to `_placed_connected(("fusion-generator",), 1, "wired fusion-generator")`, AND add `fluid_produced_all=(_prod("fusion-plasma", total=10),)`.

- **Add Tier 4 optional `nuclear-power` milestone (49 -> 50 quests):**
  - `id="nuclear-power"`, `title="Nuclear power"`, `tier=4`, `optional=True`, `prerequisites=("blue-science-scaled",)`
  - `summary`: `"Place 1+ nuclear reactor, 1+ heat exchanger, and 1+ wired steam turbine; produce uranium fuel cell and steam."`
  - `hint`: `"Mine uranium ore with sulfuric acid, centrifuge U-235/U-238 into uranium fuel cells, fuel a nuclear reactor linked via heat pipes to heat exchangers and wired steam turbines."`
  - `check`:
    - `placed_all`: `1+ nuclear-reactor`, `1+ heat-exchanger`, `1+ wired steam-turbine` (`_placed_connected`)
    - `produced_all`: `_prod("uranium-fuel-cell", total=1)`
    - `fluid_produced_all`: `_prod("steam", total=100)`

### 3. Docs, `run-monitor`, & memory staging

- `docs/milestones.md`: update the 9 tightened rows and add the Tier 4 `nuclear-power` row (keep the #886 pattern — no hardcoded quest count literals).
- `docs/factorio-api.md`: document `fluids` / `fluid_production`, `connected_entities` / `placed_connected`, and `armed_turrets` / `placed_armed` on `milestone_snapshot`.
- `README.md` and `run-monitor/README.md`: drop the hardcoded `"49"` quest count (point at `factorio-mcp/mcp_milestones.py`, following the #886 drift-prevention pattern instead of bumping to `50`).
- `run-monitor/test_run_monitor.py`: derive the expected full-ladder count from `len(mcp_milestones.MILESTONES)` instead of a hardcoded literal (`#885` lesson).
- `docs/staging-882-working-milestones-and-nuclear.md` + link in `docs/memory.md`.

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` (`SERVER_INFO["version"]`) sequentially from `main` at implementation time (one patch bump each).

## Files to modify

- `factorio-api/mod/factogent-api/milestone_snapshot.lua`
- `factorio-api/mod/factogent-api/info.json`
- `factorio-mcp/mcp_milestones.py`
- `factorio-mcp/mcp_constants.py`
- `factorio-mcp/test_offline.py`
- `factorio-mcp/live_tests/test_live_core.py`
- `run-monitor/test_run_monitor.py`
- `run-monitor/README.md`
- `README.md`
- `docs/milestones.md`
- `docs/factorio-api.md`
- `docs/staging-882-working-milestones-and-nuclear.md` (new)
- `docs/memory.md`

## Verification plan

1. **Offline tests (`PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py` + `PYTHONPATH=run-monitor:factorio-mcp python3 -m unittest run-monitor/test_run_monitor.py`):**
   - `snapshot_request_args()` includes `fluids`, `connected_entities`, and `armed_turrets`.
   - Bare `steam-power` (no steam / unwired engine), bare `defense` (empty turrets), bare `oil-processing` (no petroleum-gas), bare `nuclear-power` (no fuel cell or unwired turbine), and bare Tier 5 planet buildings all **fail** with clear `missing[]` lines; working snapshots **pass**.
   - `nuclear-power` is in `MILESTONE_BY_ID`, `optional=True`, tier 4, prereq `blue-science-scaled`, non-empty `hint`.
   - Static Lua checks: `fluids`, `connected_entities`, `armed_turrets` in `ALLOWED_KEYS`; `prototypes.fluid` and `prototypes.entity` guards present; `get_fluid_production_statistics` dot-calls only; `turret_ammo` / `fluidbox` / `is_connected_to_electric_network` under `pcall`.
   - No new hardcoded quest-count literals anywhere (`#885` lesson).
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_core.py`):**
   - `factogent.milestone_snapshot` with `fluids = ["steam", "petroleum-gas", "molten-iron"]` succeeds on base-only save (missing Space Age `molten-iron` returns 0 without raising).
   - Place a bare `gun-turret` (`placed_armed == 0`), insert `firearm-magazine` into `turret_ammo` (`placed_armed == 1`).
   - Place a bare `steam-engine` (`placed_connected == 0`), place a `small-electric-pole` in range (`placed_connected == 1`).
   - Clean up test entities.

## Out of scope

- Re-checking drills (`#866`), belt-fed boilers (`#870`), or changing item `peak_1m` rate latching (`#873`, already on `main`).
- Fixing `#885` (`test_get_milestones_dag_readonly_and_818` in `factorio-mcp/live_tests/test_live_core.py` hardcodes `48`/`46` quests — pre-existing red on `main`, tracked in `#885`; implementor adds only the new `#882` live test and does not absorb `#885`).
- Changing any existing non-optional prerequisite paths (new `nuclear-power` is `optional=True`).

## Player skills

**N/A — no `skill-library/` updates.** This slice changes mod snapshot internals and milestone completion checks only; player-facing how-mechanics (placing steam islands, turrets, oil, nuclear, and Space Age planet buildings) are unchanged.
