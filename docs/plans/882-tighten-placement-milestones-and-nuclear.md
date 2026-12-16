# Plan: #882 Tighten remaining placement-only milestones & add `nuclear-power`

- **Issue:** #882
- **Base:** `main` (`c696dd1` code tip; `main` tip `1a4e1bc` — the post-refresh #784 plan merge is docs-only, no code impact; `factogent-api` `0.3.87`, `factorio-mcp` `0.3.92`, 49 quests — after #873 rate-only + `peak_1m` latch landed)

## Problem

1. On current `main` (after #873), **11 milestones** in `factorio-mcp/mcp_milestones.py` can still be satisfied by plopping bare, unpiped, unpowered, or unarmed entities on the ground (no flow / electric-network / ammo conjunct):
   - `steam-power` (T1), `defense` (T2, opt), `electric-mining` (T1), `power-expansion` (T3), `oil-processing` (T3), `vulcanus-foundry` (T5), `fulgora-em-plant` (T5), `gleba-biochamber` (T5), `aquilo-cryo-plant` (T5), `scale-mining` (T3), and `fusion-power` (T5).
   - This plan tightens 9 of the 11: the 8 quests listed in Design §2 items 1–2 and 4–9 plus `power-expansion`'s missing electric-network check. `power-expansion` (T3) currently only checks raw placed `boiler` / `steam-engine` / `solar-panel` / `nuclear-reactor` counts.
   - **Honest premise (no unmerged fiction):** `#866` (belt-fed drills) and `#870` (belt-fed boilers) are OPEN — only their plan docs merged — so `main`'s `PlacedReq` has no `belt_fed` / `belt_inserter_fed` fields and the mod's `ALLOWED_KEYS` is still `{items, entities, surfaces}`. The two drill milestones not tightened here (`electric-mining`, `scale-mining`) therefore remain placement-only on `main`; `electric-mining` is tracked by `#866`, and this slice does not absorb `scale-mining` or the boiler-feed half of `power-expansion` (`#870`).
2. There is no dedicated **`nuclear-power`** milestone (Tier 4 optional) verifying a working nuclear plant (`nuclear-reactor` + `heat-exchanger` + wired `steam-turbine` + `uranium-fuel-cell` + `steam`).

## Goal

Add three small, quest-agnostic read primitives to `factorio-api/mod/factogent-api/milestone_snapshot.lua` (fluid production stats, electric-network-connected entity counts, and armed/live turret counts), tighten 8 placement-only milestones and add `power-expansion`'s missing electric-network check in `factorio-mcp/mcp_milestones.py`, and add the Tier 4 optional `nuclear-power` quest (49 -> 50 quests).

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
     - `fluid-turret` (`flamethrower-turret`): Factorio 2.0 removed `LuaEntity.fluidbox` / `LuaFluidBox` — `fluidbox[i].amount` does NOT exist in 2.1 (no attribute in runtime-api 2.1.27; `LuaFluidBox.html` 404s). Read `ent.get_fluid_contents()` under `pcall` (map of fluid name -> amount); armed when the map is non-empty and at least one amount is `> 0` (`ent.get_fluid_count()` under `pcall` `> 0` is the equivalent fallback). A `pcall` around the removed 2.0 shape would silently always report flamethrower turrets unarmed -> `defense` gate false-negative; the live test below pins the real 2.1 shape.
   - Emit `placed_armed = { [surface_name] = { [entity_name] = count } }`.

Include `fluid_production`, `placed_connected`, and `placed_armed` in `util.ok_result({ ... })`.

### 2. MCP: `factorio-mcp/mcp_milestones.py`

- **Check primitives:**
  - Extend `PlacedReq` with optional `connected: bool = False` and `armed: bool = False` flags — main's `PlacedReq` has only `entities` / `min_count` / `label` (no `belt_fed` / `belt_inserter_fed`; those belong to OPEN `#866` / `#870` and are not touched here) — plus helpers `_placed_connected(...)` and `_placed_armed(...)`.
  - Extend `MilestoneCheck` with `fluid_produced_all: tuple[RateOrTotal, ...] = ()` and `fluid_produced_any: tuple[RateOrTotal, ...] = ()`.
  - `_flow_row(snapshot, surface, item)` on main reads `snapshot["production"]` and has NO `key` param — add a section param to it or a sibling `_fluid_flow_row(snapshot, surface, item)` helper (do not assume `key=` exists). Then reuse the post-#873 5-tuple `_flow_ratio(row, req, "produced")` -> `(passed, ratio, per, peak, total)` against `snapshot["fluid_production"]` (`peak` defaults cleanly to `0` when absent on fluid rows), formatting missing lines with `fluid_produced:` prefix via `_flow_missing(req, "fluid_produced", per, total, peak)` (main's signature order is `req, direction, per, total, peak`).
  - Update `snapshot_request_args()` to emit sorted `fluids`, `connected_entities`, and `armed_turrets` derived from `MILESTONES`.
  - Update `_evaluate_check()` to read `placed_connected`, `placed_armed`, and `fluid_production` cleanly (falling back to empty dicts when absent).

- **Tighten the 8 placement-only milestones + `power-expansion`:**
  1. `steam-power` (T1): keep `offshore-pump`, `boiler`, `pole`; switch `steam-engine` to `_placed_connected(("steam-engine",), 1, "wired steam-engine")` AND add `fluid_produced_all=(_prod("steam", total=10),)` (proves coast water + fueled boiler + wired engine).
  2. `defense` (T2, opt): keep `>= 10` walls/gates; switch turrets to `_placed_armed(TURRET_NAMES, 4, "armed/powered turrets")`.
  3. `power-expansion` (T3): switch `steam-engine` (`8`) and `solar-panel` (`20`) to `_placed_connected(...)` (boilers stay raw placed counts here — belt->inserter boiler feeding is OPEN `#870`, not this slice; nuclear alternative checks `_placed_connected(("steam-turbine",), 1, "wired steam-turbine")` + `nuclear-reactor` >= 1).
  4. `oil-processing` (T3): keep `1+ pumpjack`, `1+ oil-refinery`, `2+ chemical-plant` AND add `fluid_produced_all=(_prod("petroleum-gas", total=100),)`.
  5. `vulcanus-foundry` (T5, `surface="vulcanus"`): keep `1+ foundry` (`_placed_connected`) AND add `fluid_produced_any=(_prod("molten-iron", total=10), _prod("molten-copper", total=10))`.
  6. `fulgora-em-plant` (T5, `surface="fulgora"`): keep `1+ electromagnetic-plant`, `1+ recycler` AND add `produced_all=(_prod("holmium-ore", total=10),)`.
  7. `gleba-biochamber` (T5, `surface="gleba"`): keep `1+ biochamber`, `1+ agricultural-tower` AND add `produced_all=(_prod("nutrients", total=10),)`.
  8. `aquilo-cryo-plant` (T5, `surface="aquilo"`): keep `1+ cryogenic-plant` (`_placed_connected`) + `10+ heat-pipe` AND add `fluid_produced_all=(_prod("fluoroketone-hot", total=10),)`. Ammonia is an Aquilo **input** (per `skill-library/aquilo-unique-properties`: ammoniacal solution is separated into ammonia, which cryo/lithium recipes consume), so a `fluid_produced ammonia` conjunct would prove ammoniacal-solution separation — the wrong machine. `fluoroketone-hot` is the cryogenic plant's exclusive recipe output (solid fuel + lithium + fluorine + ammonia -> fluoroketone-hot), so its production proves the cryo plant itself ran. Also update the milestone hint to carry the route: `"Run heating towers and heat pipes across Aquilo ice platforms to thaw machines, then run a powered cryogenic plant on the ammonia route: separate ammoniacal solution into ammonia and feed it (plus fluorine, lithium, and solid fuel) into the plant's fluoroketone recipe."`
  9. `fusion-power` (T5): keep `1+ fusion-reactor`, switch `fusion-generator` to `_placed_connected(("fusion-generator",), 1, "wired fusion-generator")`, AND add `fluid_produced_all=(_prod("fusion-plasma", total=10),)`.

- **Add Tier 4 optional `nuclear-power` milestone (49 -> 50 quests):**
  - `id="nuclear-power"`, `title="Nuclear power"`, `tier=4`, `optional=True`, `prerequisites=("blue-science-scaled",)`
  - `summary`: `"Place 1+ nuclear reactor, 1+ heat exchanger, and 1+ wired steam turbine; produce uranium fuel cell and steam."`
  - `hint`: `"Mine uranium ore with an electric drill fed sulfuric acid (it cannot be mined by hand or a burner drill), centrifuge the ore into U-235/U-238, assemble uranium fuel cells in an assembler (10 iron plates + 1 U-235 + 19 U-238 -> 10 cells), then fuel a nuclear reactor linked via heat pipes to heat exchangers and wired steam turbines."` (wiki-verified: `uranium-processing` runs in a **centrifuge**, 10 ore -> U-235/U-238; uranium fuel cells are **assembled**, not centrifuged; uranium ore requires sulfuric acid fed to the electric drill, 10 acid per 10 ore.)
  - `check`:
    - `placed_all`: `1+ nuclear-reactor`, `1+ heat-exchanger`, `1+ wired steam-turbine` (`_placed_connected`)
    - `produced_all`: `_prod("uranium-fuel-cell", total=1)`
    - `fluid_produced_all`: `_prod("steam", total=100)`
  - QA-loop containment: the QA `milestone-run` loop is paused at `oil-processing` and resumes radar-first; `nuclear-power` is an optional leaf and `recommended_milestone()` prefers non-optional quests, so it does not affect the recommendation order.
  - Relationship to `#857` (OPEN, consultant-deferred "add uranium later"): `#857` owns the fuller uranium/nuclear quest chain (ore discovery -> mining -> enrichment -> nuclear power) and any stricter working-reactor proof; this plan's `nuclear-power` is a single lightweight optional leaf (placed reactor/exchanger/wired turbine + `uranium-fuel-cell` produced + `steam` total) and does not absorb `#857`.

### 3. Docs, `run-monitor`, & memory staging

- `docs/milestones.md`: update the 9 tightened rows and add the Tier 4 `nuclear-power` row (keep the #886 pattern — no hardcoded quest count literals).
- `docs/factorio-api.md`: document `fluids` / `fluid_production`, `connected_entities` / `placed_connected`, and `armed_turrets` / `placed_armed` on `milestone_snapshot`.
- `docs/factorio-lua-api.md`: **fold in tree finding #888** — repoint the "Fluidboxes & pipes" URL-map row off the removed `classes/LuaFluidBox.html` (404 on 2.1) to the 2.1 fluid API surface (`classes/LuaEntity.html` `get_fluid*` family + the still-resolving `concepts/PipeConnectionDefinition.html` / `concepts/FluidBoxConnectionRecord.html`). Decision: **fold** it here — same 2.0→2.1 fluid-API drift the `armed_turrets` fix addresses, one table row, precedent: #886 folded into the #873 plan; the map-wide "no mapped URL 404s" sweep stays tracked in `#888`.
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
- `docs/factorio-lua-api.md` (#888 fold-in)
- `docs/staging-882-working-milestones-and-nuclear.md` (new)
- `docs/memory.md`

## Verification plan

1. **Offline tests (`PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py` + `PYTHONPATH=run-monitor:factorio-mcp python3 -m unittest run-monitor/test_run_monitor.py`):**
   - `snapshot_request_args()` includes `fluids`, `connected_entities`, and `armed_turrets`.
   - Bare `steam-power` (no steam / unwired engine), bare `defense` (empty turrets), bare `oil-processing` (no petroleum-gas), bare `nuclear-power` (no fuel cell or unwired turbine), and bare Tier 5 planet buildings all **fail** with clear `missing[]` lines; working snapshots **pass**.
   - `nuclear-power` is in `MILESTONE_BY_ID`, `optional=True`, tier 4, prereq `blue-science-scaled`, non-empty `hint`.
   - Static Lua checks: `fluids`, `connected_entities`, `armed_turrets` in `ALLOWED_KEYS`; `prototypes.fluid` and `prototypes.entity` guards present; `get_fluid_production_statistics` dot-calls only; `turret_ammo` / `get_fluid_contents` / `get_fluid_count` / `is_connected_to_electric_network` under `pcall`; no `ent.fluidbox` / `LuaFluidBox` access anywhere (removed 2.0 API — would silently read as unarmed).
   - No new hardcoded quest-count literals anywhere (`#885` lesson).
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_core.py`):**
   - `factogent.milestone_snapshot` with `fluids = ["steam", "petroleum-gas", "molten-iron"]` succeeds on base-only save (missing Space Age `molten-iron` returns 0 without raising).
   - Place a bare `gun-turret` (`placed_armed == 0`), insert `firearm-magazine` into `turret_ammo` (`placed_armed == 1`).
   - Place a bare `flamethrower-turret` (`placed_armed == 0`), insert `flamethrower-ammo` into its `turret_ammo` inventory so the fluidbox fills (`placed_armed == 1`) — exercises the 2.1 `get_fluid_contents()` / `get_fluid_count()` path and guards the false-negative class the removed `fluidbox[i].amount` shape would cause on the `defense` gate.
   - Place a bare `steam-engine` (`placed_connected == 0`), place a `small-electric-pole` in range (`placed_connected == 1`).
   - Clean up test entities.

## Out of scope

- Re-checking drills (`#866` — OPEN, plan doc only; `electric-mining` stays placement-only on `main`) or belt-fed boilers (`#870` — OPEN; `power-expansion`'s boiler conjunct stays a raw placed count). `scale-mining` also stays placement-only on `main` and is not absorbed by this slice (follow-up-Issue candidate — board triage is the PM's). Changing item `peak_1m` rate latching (`#873`, already on `main`) is also out of scope.
- Fixing `#885` (`test_get_milestones_dag_readonly_and_818` in `factorio-mcp/live_tests/test_live_core.py` hardcodes `48`/`46` quests — pre-existing red on `main`, tracked in `#885`; implementor adds only the new `#882` live test and does not absorb `#885`).
- Changing any existing non-optional prerequisite paths (new `nuclear-power` is `optional=True`).

## Player skills

**N/A — no `skill-library/` updates.** This slice changes mod snapshot internals and milestone completion checks only; player-facing how-mechanics (placing steam islands, turrets, oil, nuclear, and Space Age planet buildings) are unchanged.
