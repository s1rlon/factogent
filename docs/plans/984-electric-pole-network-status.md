# Plan: Expose `electric_network_id` and pole power-network stats on `get_entity`

**GitHub issue:** #984
**After merge:** #983 @ `ce184b9`

## Goal

Let agents inspect an electric pole (or any powered machine) via `get_entity` to see which power grid it belongs to, its exact live generator capacity (`max_production_w`, even at 0 load), Satisfaction %, Production %, and producer/consumer breakdown — matching Factorio's in-game Electric Network GUI — so agents never have to place throwaway inserters next to poles just to check whether a pole has power.

## In scope

- **`factorio-api/mod/factogent-api/entity_runtime.lua`:**
  - Read `ent.electric_network_id` under `pcall_read` on any live (visible-tier) entity; when `type(net_id) == "number"`, emit `state.electric_network_id = net_id`. Works on electric poles, generators (`steam-engine`, `solar-panel`, `steam-turbine`, `fusion-generator`), and consumers (`assembling-machine`, `electric-mining-drill`, `inserter`, `lab`, `roboport`, …). Omitted on non-electric entities (burner machines, belts, chests) and in `charted` fog tier (`get_entity.lua` only composes `entity_runtime.live_state` in `visible` tier).
  - When `ent.type == "electric-pole"`, read `ent.electric_network` (`LuaElectricNetwork`, Factorio 2.1) under `pcall_read` (falling back to `ent.electric_network_statistics` if `electric_network` is nil) and build a compact `state.electric_network` table:
    - `id`: `net_id` (from `ent.electric_network_id`, omitted if nil).
    - **Live last-tick grid metrics from `net.flow_last_tick`** (all energy fields are joules/tick → multiply by **60** for **watts**):
      - `max_production_w`: `math.floor(flow.maximum_production * 60 + 0.5)` — total available generator capacity right now (nonzero even with **zero** consumers when a live steam engine / solar panel is wired to the pole; `0` on an unpowered pole!).
      - `max_consumption_w`: `math.floor(flow.maximum_consumption * 60 + 0.5)` — total live demand watts.
      - `transfer_w`: `math.floor(flow.total_transfer * 60 + 0.5)` — actual watts delivered last tick.
      - `satisfaction`: `consumption_satisfaction` rounded to 3 decimals (`0.0..1.0` — exact Factorio Electric Network GUI **Satisfaction** bar; `< 1.0` = brownout).
      - `production_load`: `production_satisfaction` rounded to 3 decimals (`0.0..1.0` — exact Factorio Electric Network GUI **Production** bar; fraction of `max_production_w` currently used).
      - `accumulator_energy_j` & `accumulator_capacity_j`: emitted sparsely only when `flow.accumulator_capacity > 0`.
    - **5-second per-prototype breakdown from `net.statistics`** (`LuaFlowStatistics`, `defines.flow_precision_index.five_seconds`, `× 60` J/tick → watts):
      - `window`: `"5s"`.
      - `production_w`: rounded 5s average production watts across all producer prototypes (`category = "output"`).
      - `consumption_w`: rounded 5s average consumption watts across all consumer prototypes (`category = "input"`).
      - `producers`: sorted (descending watts, tie-break name) list of `{ name = proto, watts = w }` for prototypes with `w > 0`, capped at `ELECTRIC_TOP_CAP = 16` (omitted when empty so Lua empty table `{}` never leaks as an object).
      - `consumers`: sorted (descending watts, tie-break name) list of `{ name = proto, watts = w }` for prototypes with `w > 0`, capped at `ELECTRIC_TOP_CAP = 16` (omitted when empty).
  - Quality-safe `LuaFlowStatistics` helper (matching `production_stats.lua` / `milestone_snapshot.lua` pattern):
    - Prefer `output_quality_counts` / `input_quality_counts` (quality-first `dictionary[quality -> dictionary[proto -> count]]`) with fallback to `output_counts` / `input_counts` on base-only saves.
    - Call `stats.get_flow_count({ name = { name = proto, quality = q }, category = ..., precision_index = defines.flow_precision_index.five_seconds })` (dot-called; string `proto` fallback on base-only saves), summing across qualities per prototype name, and multiply by **60**.
- **`factorio-api/mod/factogent-api/info.json`:**
  - Bump mod version `0.3.113` → **`0.3.114`**.
- **`factorio-mcp/mcp_constants.py`:**
  - Update `get_entity` tool `description` to document `electric_network_id` (on poles and wired machines — compare IDs to verify same grid) and `electric_network` (`id`, `max_production_w`, `max_consumption_w`, `transfer_w`, `satisfaction`, `production_load`, `window`, `production_w`, `consumption_w`, sparse `producers[]`/`consumers[]`, sparse `accumulator_energy_j`/`accumulator_capacity_j`) on `electric-pole` entities (visible tier only).
  - Bump `SERVER_INFO["version"]` `0.3.120` → **`0.3.121`**.
- **Docs sync:**
  - `docs/factorio-api.md` (`get_entity` / `entity_runtime` section) and `factorio-mcp/README.md` (`get_entity` summary): document `electric_network_id` and `electric_network` on visible-tier `get_entity`.
- **Tests:**
  - `factorio-mcp/test_offline.py`: static guard asserting `entity_runtime.lua` reads `ent.electric_network_id`, `ent.electric_network`, `flow_last_tick` (`maximum_production`, `maximum_consumption`, `total_transfer`, `consumption_satisfaction`, `production_satisfaction`), and `statistics` under `pcall_read`, uses dot-called `stats.get_flow_count` with `defines.flow_precision_index.five_seconds`, maps `category = "output"` → production and `category = "input"` → consumption (`* 60`), and `mcp_constants.py` `get_entity` description documents `electric_network_id` and `electric_network`.
  - `factorio-mcp/live_tests/test_live_production.py` (or `test_live_core.py`): add a live test (bumping `LIVE_TEST_COUNT` if adding a new method) placing an isolated pole vs a steam-island pole (first at 0 load, then with a consumer), verifying:
    1. Isolated pole has `electric_network_id` (int) and `electric_network.max_production_w == 0` with `producers` omitted.
    2. Powered pole at 0 load shares `electric_network_id` with the `steam-engine` and reports `electric_network.max_production_w > 0`.
    3. Powered pole with a consumer reports `electric_network.transfer_w > 0`, `satisfaction > 0`, `production_w > 0`, `consumption_w > 0`, and `steam-engine` in `electric_network.producers`.
- **Reviewable PR size:** ~200–270 lines net across ~6 files; well under the 2,000-line CI churn gate.

## Out of scope

- Tracing full copper-wire pole graphs in `trace_network` (separate future enhancement if needed; `electric_network_id` already answers "same grid vs split grid" in O(1) without BFS).
- Exposing `electric_network` on `observe` rows (keep `observe` compact; `get_entity` is the single-entity live inspect tool).
- Exposing electric stats in `charted` fog tier (`get_entity` preserves 3-tier FoW — live runtime stats remain `visible`-only).
- Adding a new MCP tool (composing onto `get_entity` avoids tool sprawl and matches Factorio's click-a-pole workflow).
- Any `run-monitor` changes.

## Player skills

- **`skill-library/power-poles-and-steam/SKILL.md` (update in the same implement PR):** add concise verification guidance telling the player to call **`get_entity`** on a power pole to read **`electric_network_id`** (compare against a generator/machine to confirm same grid) and **`electric_network`** (`max_production_w` > 0 proves live generator capacity even at 0 load; `satisfaction` < 1.0 detects brownouts; `production_w`/`consumption_w`/`producers`/`consumers`) instead of placing probe inserters to test whether a pole is powered (how-only, surface-agnostic).
- No new skill ID, no `player/opencode.jsonc` / `qa/opencode.jsonc` allowlist change, and no `skill-library/README.md` catalog row required.

## Engine / API facts

Verified directly against official Factorio **2.1.28** `runtime-api.json` (<https://lua-api.factorio.com/latest/runtime-api.json>):
- **`LuaEntity.electric_network_id`** (`uint32?`, read-only): returns the ID of the electric network this entity is connected to, or `nil` if not connected / not an electric entity. Guard with `pcall`.
- **`LuaEntity.electric_network`** (`LuaElectricNetwork?`, read-only, new in 2.1): the electric network this entity is connected to. Guard with `pcall` and `net.valid`.
- **`LuaElectricNetwork.flow_last_tick`** (read-only table): exposes exact engine-computed per-tick values from the latest electric network update:
  - `maximum_production` (`double`, J/tick — sum of `solar_output`, `primary_output`, `secondary_output` + active tertiary/accumulators; **nonzero even at 0 load** when generators are ready!)
  - `maximum_consumption` (`double`, J/tick)
  - `total_transfer` (`double`, J/tick)
  - `consumption_satisfaction` (`double`, `0..1`)
  - `production_satisfaction` (`double`, `0..1`)
  - `accumulator_energy` (`double`, J) and `accumulator_capacity` (`double`, J)
- **`LuaElectricNetwork.statistics`** (same `LuaFlowStatistics` as `LuaEntity.electric_network_statistics`):
  - `category = "input"` = **power consumption** (left side of the Electric Network GUI).
  - `category = "output"` = **power production** (right side of the Electric Network GUI).
  - `stats.get_flow_count({ name = ..., category = ..., precision_index = defines.flow_precision_index.five_seconds })` returns **joules per tick** for electric networks (`× 60` = **watts**).
  - `input_quality_counts` and `output_quality_counts` are **quality-first** (`dictionary[quality -> dictionary[proto -> count]]`).
  - All `LuaFlowStatistics` methods are **dot-called** (`stats.get_flow_count({...})`).

## Steps

1. In `factorio-api/mod/factogent-api/entity_runtime.lua`, add `electric_network_id` (all visible electric entities) and `electric_network` (`ent.type == "electric-pole"`, reading `ent.electric_network.flow_last_tick` for `max_production_w` / `max_consumption_w` / `transfer_w` / `satisfaction` / `production_load` / sparse accumulator energy+capacity, plus `net.statistics` over `five_seconds` with quality-safe prototype aggregation for `production_w`, `consumption_w`, and sparse sorted top-16 `producers`/`consumers`).
2. Bump `factorio-api/mod/factogent-api/info.json` (`0.3.113` → `0.3.114`) and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` (`0.3.120` → `0.3.121`), updating `get_entity`'s description.
3. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/power-poles-and-steam/SKILL.md`.
4. Add offline static guards in `factorio-mcp/test_offline.py` and a live verification test in `factorio-mcp/live_tests/test_live_production.py` (isolated pole vs 0-load powered pole vs loaded steam-island pole).
5. Verify Offline CI is green (`.github/workflows/ci.yml`) and run the live test against local/in-VM Factorio when available.

## Done when

- [ ] `get_entity` (visible tier) emits `electric_network_id` on electric poles and wired electric machines, and omits it on non-electric entities and in `charted` fog.
- [ ] `get_entity` (visible tier) on `electric-pole` emits `electric_network` with `id`, `max_production_w`, `max_consumption_w`, `transfer_w`, `satisfaction`, `production_load`, `window: "5s"`, `production_w`, `consumption_w`, sparse `producers[]`/`consumers[]` (omitted when empty), and sparse `accumulator_energy_j`/`accumulator_capacity_j` (when capacity > 0).
- [ ] `info.json` bumped `0.3.113` → `0.3.114` and `SERVER_INFO["version"]` bumped `0.3.120` → `0.3.121`.
- [ ] `mcp_constants.py`, `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/power-poles-and-steam/SKILL.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`).
- [ ] Live gate (local LAN/in-VM Factorio): live test passes confirming isolated pole `max_production_w == 0`, 0-load steam pole `max_production_w > 0` + matching `electric_network_id`, and loaded pole `transfer_w > 0` + `satisfaction > 0` + `steam-engine` in `producers`.

## Risks / open questions

- **One-tick settle after placing a pole/generator:** `flow_last_tick` reflects the latest electric network tick update; on the exact tick a generator is placed, `max_production_w` updates on the very next tick (≤1/60 s). Live tests should wait ≥2 ticks after placing a steam engine before asserting `max_production_w > 0`.
- **Mod reload reminder:** Because `entity_runtime.lua` changes (`0.3.114`), restart/sync the Factorio server after merge so the updated mod loads.

## Durable decision (for PM backport to `decisions/`)

- **Decision:** Expose `electric_network_id` (all wired electric entities) and `electric_network` (`flow_last_tick` capacity/satisfaction + 5s `statistics` breakdown on `electric-pole`) inside existing `get_entity` (visible tier only) rather than adding a new MCP tool.
- **Why:** Matches Factorio's native click-a-pole workflow, avoids MCP tool bloat, respects 3-tier FoW automatically, works even on 0-load grids via `LuaElectricNetwork.flow_last_tick.maximum_production`, and eliminates agents placing throwaway inserters to probe pole power.
- **Consequences:** Single-call live capacity check (`max_production_w`), brownout detection (`satisfaction`), grid-split detection (`electric_network_id`), and producer/consumer attribution without new tool schemas or permissions.
