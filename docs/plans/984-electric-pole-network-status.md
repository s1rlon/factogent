# Plan: Expose `electric_network_id` and pole power-network stats on `get_entity`

**GitHub issue:** #984
**After merge:** #983 @ `ce184b9`

## Goal

Let agents inspect an electric pole (or any powered machine) via `get_entity` to see which power grid it belongs to, its exact live generator capacity (`max_production_w`, even at 0 load), Satisfaction %, Production %, and producer/consumer breakdown — matching Factorio's in-game Electric Network GUI — so agents never have to place throwaway inserters next to poles just to check whether a pole has power.

## In scope

- **`factorio-api/mod/factogent-api/electric_network.lua` (new focused helper module, ~110 lines) & `factorio-api/mod/factogent-api/entity_runtime.lua`:**
  - Keep `entity_runtime.lua` compact by placing the electric-network summary builder in `electric_network.lua` (`electric_network.read_id(ent)` and `electric_network.read_pole_summary(ent)`), composed from `entity_runtime.live_state` (visible tier only — `get_entity.lua` never calls `live_state` in `charted` fog).
  - **`electric_network_id` (all visible electric entities):** read `ent.electric_network_id` under `pcall_read`; when `type(net_id) == "number"`, emit `state.electric_network_id = net_id`. Works on electric poles, generators (`steam-engine`, `solar-panel`, `steam-turbine`, `fusion-generator`), and consumers (`assembling-machine`, `electric-mining-drill`, `inserter`, `lab`, `roboport`, …). Omitted on non-electric entities (burner machines, belts, chests) and in `charted` fog.
  - **`electric_network` (visible `electric-pole` only):** traverse the exact Factorio 2.1.28 hierarchy:
    1. `sub = pcall_read(function() return ent.electric_network end)` → `LuaElectricSubNetwork?` (check `sub and sub.valid`).
    2. `parent = sub and sub.valid and pcall_read(function() return sub.parent_network end)` → `LuaElectricNetwork?` (check `parent and parent.valid`).
    3. **When `parent` (`LuaElectricNetwork`) is valid:**
       - Read `flow = pcall_read(function() return parent.flow_last_tick end)` (all energy fields are joules/tick → multiply by **60** for **watts**):
         - `max_production_w`: `math.floor(flow.maximum_production * 60 + 0.5)` — total available generator capacity right now (nonzero even with **zero** consumers when a live steam engine / solar panel is wired to the pole; `0` on an unpowered pole).
         - `max_consumption_w`: `math.floor(flow.maximum_consumption * 60 + 0.5)` — total live demand watts.
         - `transfer_w`: `math.floor(flow.total_transfer * 60 + 0.5)` — actual watts delivered last tick.
         - `satisfaction`: `consumption_satisfaction` rounded to 3 decimals (`0.0..1.0` — exact Factorio Electric Network GUI **Satisfaction** bar; `< 1.0` = brownout).
         - `production_load`: `production_satisfaction` rounded to 3 decimals (`0.0..1.0` — exact Factorio Electric Network GUI **Production** bar; fraction of `max_production_w` currently used).
         - `accumulator_energy_j` & `accumulator_capacity_j`: emitted sparsely only when `flow.accumulator_capacity > 0`.
       - Read `stats = pcall_read(function() return parent.statistics end)` (`LuaFlowStatistics`).
    4. **Clean non-type-confused fallback when `sub` or `parent` is `nil`/invalid:**
       - Never treat `ent.electric_network_statistics` (`LuaFlowStatistics`) as a `LuaElectricNetwork` and never attempt `.flow_last_tick` on it.
       - Read `stats = pcall_read(function() return ent.electric_network_statistics end)` (`LuaFlowStatistics`, pole-only) and emit **only** the 5s statistics fields below (plus `id` if `net_id` is present), omitting all `flow_last_tick` fields (`max_production_w`, `satisfaction`, etc.).
       - If neither `flow` nor a valid `stats` (`LuaFlowStatistics`) is readable, omit `state.electric_network` completely.
    5. **5-second per-prototype breakdown from `stats` (`LuaFlowStatistics`, `defines.flow_precision_index.five_seconds`, `× 60` J/tick → watts):**
       - `window`: `"5s"`.
       - `production_w`: rounded 5s average production watts across all producer prototypes (`category = "output"`).
       - `consumption_w`: rounded 5s average consumption watts across all consumer prototypes (`category = "input"`).
       - `producers`: sorted (descending watts, tie-break name) list of `{ name = proto, watts = w }` for prototypes with `w > 0`, capped at `ELECTRIC_TOP_CAP = 16` (omitted when empty so Lua empty table `{}` never leaks as an object).
       - `consumers`: sorted (descending watts, tie-break name) list of `{ name = proto, watts = w }` for prototypes with `w > 0`, capped at `ELECTRIC_TOP_CAP = 16` (omitted when empty).
       - Quality-safe aggregation (matching `production_stats.lua` / `milestone_snapshot.lua`): prefer `output_quality_counts` / `input_quality_counts` (quality-first `dictionary[quality -> dictionary[proto -> count]]`) with fallback to `output_counts` / `input_counts` on base-only saves; dot-call `stats.get_flow_count({ name = { name = proto, quality = q }, category = ..., precision_index = defines.flow_precision_index.five_seconds })` (`EntityWithQualityID`, string fallback on base-only saves), summing across qualities per prototype name and multiplying by **60**.
    6. Include `id = net_id` on `state.electric_network` when `type(net_id) == "number"`.
- **`factorio-api/mod/factogent-api/info.json`:**
  - Bump mod version `0.3.113` → **`0.3.114`**.
- **`factorio-mcp/mcp_constants.py`:**
  - Update `get_entity` tool `description` to document `electric_network_id` (copper-wire sub-network ID on poles and wired machines — matching IDs confirm direct copper-wire connectivity; note power switches bridge separate sub-networks) and `electric_network` (`id`, `max_production_w`, `max_consumption_w`, `transfer_w`, `satisfaction`, `production_load`, `window`, `production_w`, `consumption_w`, sparse `producers[]`/`consumers[]`, sparse `accumulator_energy_j`/`accumulator_capacity_j`) on `electric-pole` entities (visible tier only).
  - Bump `SERVER_INFO["version"]` `0.3.120` → **`0.3.121`**.
- **Docs sync:**
  - `docs/factorio-api.md` (module list + `get_entity` / `entity_runtime` section) and `factorio-mcp/README.md` (`get_entity` summary): document `electric_network.lua`, `electric_network_id` (sub-network ID semantics), and `electric_network` on visible-tier `get_entity`.
- **Tests:**
  - `factorio-mcp/test_offline.py`: static guard asserting `electric_network.lua` reads `ent.electric_network` (`LuaElectricSubNetwork`) under `pcall_read`, then `sub.parent_network` (`LuaElectricNetwork`), then `parent.flow_last_tick` (`maximum_production`, `maximum_consumption`, `total_transfer`, `consumption_satisfaction`, `production_satisfaction`) and `parent.statistics` (with `ent.electric_network_statistics` used strictly as `LuaFlowStatistics` fallback, never calling `.flow_last_tick` on `ent.electric_network` or `electric_network_statistics`), uses dot-called `stats.get_flow_count` with `defines.flow_precision_index.five_seconds`, maps `category = "output"` → production and `category = "input"` → consumption (`* 60`), and `mcp_constants.py` `get_entity` description documents `electric_network_id` and `electric_network`.
  - `factorio-mcp/live_tests/test_live_production.py` (or `test_live_core.py`): add a live test (bumping `LIVE_TEST_COUNT` if adding a new method) placing an isolated pole vs a steam-island pole (first at 0 load, then with a consumer), verifying:
    1. Isolated pole has `electric_network_id` (int) and `electric_network.max_production_w == 0` with `producers` omitted.
    2. Powered pole at 0 load shares `electric_network_id` with the `steam-engine` and reports `electric_network.max_production_w > 0`.
    3. Powered pole with a consumer reports `electric_network.transfer_w > 0`, `satisfaction > 0`, `production_w > 0`, `consumption_w > 0`, and `steam-engine` in `electric_network.producers`.
- **Reviewable PR size:** ~220–290 lines net across ~7 files; well under the 2,000-line CI churn gate.

## Out of scope

- Tracing full copper-wire pole graphs in `trace_network` (separate future enhancement if needed; `electric_network_id` already answers direct copper-wire connectivity in O(1) without BFS).
- Exposing `electric_network` on `observe` rows (keep `observe` compact; `get_entity` is the single-entity live inspect tool).
- Exposing electric stats in `charted` fog tier (`get_entity` preserves 3-tier FoW — live runtime stats remain `visible`-only).
- Adding a new MCP tool (composing onto `get_entity` avoids tool sprawl and matches Factorio's click-a-pole workflow).
- Any `run-monitor` changes.

## Player skills

- **`skill-library/power-poles-and-steam/SKILL.md` (update in the same implement PR):** add concise verification guidance telling the player to call **`get_entity`** on a power pole to read **`electric_network_id`** (matching IDs confirm same copper-wire grid) and **`electric_network`** (`max_production_w` > 0 proves live generator capacity even at 0 load; `satisfaction` < 1.0 detects brownouts; `production_w`/`consumption_w`/`producers`/`consumers`) instead of placing probe inserters to test whether a pole is powered (how-only, surface-agnostic).
- No new skill ID, no `player/opencode.jsonc` / `qa/opencode.jsonc` allowlist change, and no `skill-library/README.md` catalog row required.

## Engine / API facts

Verified directly against official Factorio **2.1.28** `runtime-api.json` (<https://lua-api.factorio.com/latest/runtime-api.json>):
- **`LuaEntity.electric_network_id`** (`uint32?`, read-only): returns the ID of the electric network (copper-wire sub-network) this entity is connected to, or `nil` if not connected / not an electric entity. Guard with `pcall`.
- **`LuaEntity.electric_network`** (`LuaElectricSubNetwork?`, read-only): returns the copper-wire **sub-network** (`LuaElectricSubNetwork`), **not** `LuaElectricNetwork`. Its members are `valid`, `id` (`uint32`), `parent_network` (`LuaElectricNetwork`), `neighbours` (`array[LuaElectricSubNetwork]`), and accumulator helpers — it does **not** have `flow_last_tick` or `statistics`.
- **`LuaElectricSubNetwork.parent_network`** (`LuaElectricNetwork`, read-only): the parent `LuaElectricNetwork` spanning connected sub-networks (e.g. across closed power switches or surface global networks). Its members include `valid`, `flow_last_tick`, and `statistics` (it has no `id`).
- **`LuaElectricNetwork.flow_last_tick`** (read-only table): exposes exact engine-computed per-tick values from the latest electric network update:
  - `maximum_production` (`double`, J/tick — sum of `solar_output`, `primary_output`, `secondary_output` + active tertiary/accumulators; **nonzero even at 0 load** when generators are ready)
  - `maximum_consumption` (`double`, J/tick)
  - `total_transfer` (`double`, J/tick)
  - `consumption_satisfaction` (`double`, `0..1`)
  - `production_satisfaction` (`double`, `0..1`)
  - `accumulator_energy` (`double`, J) and `accumulator_capacity` (`double`, J)
- **`LuaElectricNetwork.statistics` / `LuaEntity.electric_network_statistics`** (`LuaFlowStatistics`; `electric_network_statistics` is pole-only and has no `flow_last_tick`):
  - `category = "input"` = **power consumption** (left side of the Electric Network GUI).
  - `category = "output"` = **power production** (right side of the Electric Network GUI).
  - `stats.get_flow_count({ name = ..., category = ..., precision_index = defines.flow_precision_index.five_seconds })` takes `EntityWithQualityID` (`{ name = proto, quality = q }` or string) and returns **joules per tick** for electric networks (`× 60` = **watts**).
  - `input_quality_counts` and `output_quality_counts` are **quality-first** (`dictionary[quality -> dictionary[proto -> count]]`).
  - All `LuaFlowStatistics` methods are **dot-called** (`stats.get_flow_count({...})`).

## Steps

1. Create `factorio-api/mod/factogent-api/electric_network.lua` implementing `electric_network.read_id(ent)` and `electric_network.read_pole_summary(ent)` using the verified `ent.electric_network` (`LuaElectricSubNetwork`) → `sub.parent_network` (`LuaElectricNetwork`) → `flow_last_tick` + `statistics` path, with a clean statistics-only fallback to `ent.electric_network_statistics` (never calling `flow_last_tick` on `sub` or `LuaFlowStatistics`) and omitting `electric_network` if neither is readable.
2. Compose `electric_network.read_id` (all visible electric entities) and `electric_network.read_pole_summary` (`ent.type == "electric-pole"`) in `factorio-api/mod/factogent-api/entity_runtime.lua`.
3. Bump `factorio-api/mod/factogent-api/info.json` (`0.3.113` → `0.3.114`) and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` (`0.3.120` → `0.3.121`), updating `get_entity`'s description.
4. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/power-poles-and-steam/SKILL.md`.
5. Add offline static guards in `factorio-mcp/test_offline.py` pinning the `electric_network` → `parent_network` → `flow_last_tick`/`statistics` path, and add a live verification test in `factorio-mcp/live_tests/test_live_production.py` (isolated pole vs 0-load powered pole vs loaded steam-island pole; also verify `electric_network_id` matches `sub.id`).
6. Verify Offline CI is green (`.github/workflows/ci.yml`) and run the live test against local/in-VM Factorio when available.

## Done when

- [ ] `electric_network.lua` traverses `ent.electric_network` (`LuaElectricSubNetwork`) → `sub.parent_network` (`LuaElectricNetwork`) → `flow_last_tick` + `statistics`, with clean statistics-only fallback on `ent.electric_network_statistics` (never treating `LuaFlowStatistics` or `LuaElectricSubNetwork` as `LuaElectricNetwork`).
- [ ] `get_entity` (visible tier) emits `electric_network_id` on electric poles and wired electric machines, and omits it on non-electric entities and in `charted` fog.
- [ ] `get_entity` (visible tier) on `electric-pole` emits `electric_network` with `id`, `max_production_w`, `max_consumption_w`, `transfer_w`, `satisfaction`, `production_load`, `window: "5s"`, `production_w`, `consumption_w`, sparse `producers[]`/`consumers[]` (omitted when empty), and sparse `accumulator_energy_j`/`accumulator_capacity_j` (when capacity > 0).
- [ ] `info.json` bumped `0.3.113` → `0.3.114` and `SERVER_INFO["version"]` bumped `0.3.120` → `0.3.121`.
- [ ] `mcp_constants.py`, `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/power-poles-and-steam/SKILL.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`).
- [ ] Live gate (local LAN/in-VM Factorio): live test passes confirming isolated pole `max_production_w == 0`, 0-load steam pole `max_production_w > 0` + matching `electric_network_id`, and loaded pole `transfer_w > 0` + `satisfaction > 0` + `steam-engine` in `producers`.

## Risks / open questions

- **One-tick settle after placing a pole/generator:** `flow_last_tick` reflects the latest electric network tick update; on the exact tick a generator is placed, `max_production_w` updates on the very next tick (≤1/60 s). Live tests should wait ≥2 ticks after placing a steam engine before asserting `max_production_w > 0`.
- **Power switches & `electric_network_id`:** `electric_network_id` identifies the copper-wire **sub-network** (`LuaElectricSubNetwork.id`), whereas `parent_network` (`LuaElectricNetwork`) spans sub-networks bridged by closed power switches and has no `id`. Docs and `get_entity` description note that matching `electric_network_id` confirms direct copper-wire connectivity (and live verification confirms `electric_network_id` behavior).
- **Mod reload reminder:** Because mod Lua changes (`0.3.114`), restart/sync the Factorio server after merge so the updated mod loads.

## Durable decision (for PM backport to `decisions/`)

- **Decision:** Expose `electric_network_id` (all wired electric entities) and `electric_network` (`parent_network.flow_last_tick` capacity/satisfaction + 5s `statistics` breakdown on `electric-pole`, built in a focused `electric_network.lua` helper) inside existing `get_entity` (visible tier only) rather than adding a new MCP tool.
- **Why:** Matches Factorio's native click-a-pole workflow, avoids MCP tool bloat, respects 3-tier FoW automatically, works even on 0-load grids via `LuaElectricNetwork.flow_last_tick.maximum_production`, and eliminates agents placing throwaway inserters to probe pole power.
- **Consequences:** Single-call live capacity check (`max_production_w`), brownout detection (`satisfaction`), grid-split detection (`electric_network_id`), and producer/consumer attribution without new tool schemas or permissions.
