# Plan: Expose `electric_network_id` and pole power-network stats on `get_entity`

**GitHub issue:** #984
**After merge:** #983 @ `ce184b9`

## Goal

Let agents inspect an electric pole (or any powered machine) via `get_entity` to see which power grid it belongs to and how much power that grid is producing/consuming — matching Factorio's in-game Electric Network GUI — so agents never have to place throwaway inserters next to poles just to check whether a pole has power.

## In scope

- **`factorio-api/mod/factogent-api/entity_runtime.lua`:**
  - Read `ent.electric_network_id` under `pcall_read` on any live (visible-tier) entity; when `type(net_id) == "number"`, emit `state.electric_network_id = net_id`. Works on electric poles, generators (`steam-engine`, `solar-panel`, `steam-turbine`, `fusion-generator`), and consumers (`assembling-machine`, `electric-mining-drill`, `inserter`, `lab`, `roboport`, …). Omitted on non-electric entities (burner machines, belts, chests) and in `charted` fog tier (`get_entity.lua` only composes `entity_runtime.live_state` in `visible` tier).
  - When `ent.type == "electric-pole"`, read `ent.electric_network_statistics` under `pcall_read` (`LuaFlowStatistics`) and build a compact, sparse `state.electric_network` table:
    - `id`: `net_id` (from `ent.electric_network_id`, omitted if nil).
    - `window`: `"5s"` (`defines.flow_precision_index.five_seconds`, responsive immediately after connecting generators/loads).
    - `production_w`: rounded total power production in **watts** across all producer prototypes (`category = "output"`, `get_flow_count(...) * 60`).
    - `consumption_w`: rounded total power consumption in **watts** across all consumer prototypes (`category = "input"`, `get_flow_count(...) * 60`).
    - `producers`: sorted (descending watts, tie-break name) list of `{ name = proto, watts = w }` for prototypes with `w > 0`, capped at `ELECTRIC_TOP_CAP = 16` (omitted when empty so Lua empty table `{}` never leaks as an object).
    - `consumers`: sorted (descending watts, tie-break name) list of `{ name = proto, watts = w }` for prototypes with `w > 0`, capped at `ELECTRIC_TOP_CAP = 16` (omitted when empty).
    - `accumulator_charge_j`: optional total stored accumulator energy in **joules** summed across `stats.storage_counts` (emitted only when `> 0`).
  - Quality-safe `LuaFlowStatistics` helper (matching `production_stats.lua` / `milestone_snapshot.lua` pattern):
    - Prefer `output_quality_counts` / `input_quality_counts` (quality-first `dictionary[quality -> dictionary[proto -> count]]`) with fallback to `output_counts` / `input_counts` on base-only saves.
    - Call `stats.get_flow_count({ name = { name = proto, quality = q }, category = ..., precision_index = defines.flow_precision_index.five_seconds })` (dot-called; string `proto` fallback on base-only saves), summing across qualities per prototype name, and multiply by **60** (electric network `get_flow_count` returns **joules per tick** → `× 60 = watts`).
- **`factorio-api/mod/factogent-api/info.json`:**
  - Bump mod version `0.3.113` → **`0.3.114`**.
- **`factorio-mcp/mcp_constants.py`:**
  - Update `get_entity` tool `description` to document `electric_network_id` (on poles and wired machines — compare IDs to verify two poles/machines share the same grid, even on a 0-load grid) and `electric_network` (`id`, `window`, `production_w`, `consumption_w`, sparse `producers[]`/`consumers[]`, sparse `accumulator_charge_j`) on `electric-pole` entities (visible tier only).
  - Bump `SERVER_INFO["version"]` `0.3.120` → **`0.3.121`**.
- **Docs sync:**
  - `docs/factorio-api.md` (`get_entity` / `entity_runtime` section) and `factorio-mcp/README.md` (`get_entity` summary): document `electric_network_id` and `electric_network` on visible-tier `get_entity`, including the 0-load generator caveat (compare `electric_network_id` with a generator when no consumers are drawing power yet).
- **Tests:**
  - `factorio-mcp/test_offline.py`: static guard asserting `entity_runtime.lua` reads `ent.electric_network_id` and `ent.electric_network_statistics` under `pcall_read`, uses dot-called `stats.get_flow_count`, uses `defines.flow_precision_index.five_seconds`, maps `category = "output"` → `production_w` and `category = "input"` → `consumption_w` (`* 60`), and `mcp_constants.py` `get_entity` description documents `electric_network_id` and `electric_network`.
  - `factorio-mcp/live_tests/test_live_production.py` (or `test_live_core.py`): add a live test (bumping `LIVE_TEST_COUNT` if adding a new method) placing an isolated pole vs a steam-island pole + consumer, verifying:
    1. Isolated pole has `electric_network_id` (int) and `electric_network.production_w == 0` with `producers` omitted.
    2. Powered pole shares `electric_network_id` with the connected `steam-engine` / consumer, and reports `electric_network.production_w > 0`, `consumption_w > 0`, and `steam-engine` in `electric_network.producers`.
- **Reviewable PR size:** ~180–250 lines net across ~6 files; well under the 2,000-line CI churn gate.

## Out of scope

- Tracing full copper-wire pole graphs in `trace_network` (separate future enhancement if needed; `electric_network_id` already answers "same grid vs split grid" in O(1) without BFS).
- Exposing `electric_network_statistics` on `observe` rows (keep `observe` compact; `get_entity` is the single-entity live inspect tool).
- Exposing electric stats in `charted` fog tier (`get_entity` preserves 3-tier FoW — live runtime stats remain `visible`-only).
- Adding a new MCP tool (composing onto `get_entity` avoids tool sprawl and matches Factorio's click-a-pole workflow).
- Any `run-monitor` changes.

## Player skills

- **`skill-library/power-poles-and-steam/SKILL.md` (update in the same implement PR):** add concise verification guidance telling the player to call **`get_entity`** on a power pole to read **`electric_network_id`** (compare against a generator/machine to confirm same grid even at 0 load) and **`electric_network`** (`production_w`, `consumption_w`, `producers`, `consumers`) instead of placing probe inserters to test whether a pole is powered (how-only, surface-agnostic).
- No new skill ID, no `player/opencode.jsonc` / `qa/opencode.jsonc` allowlist change, and no `skill-library/README.md` catalog row required.

## Engine / API facts

Verified against official Factorio 2.1 Runtime Docs (<https://lua-api.factorio.com/latest/classes/LuaEntity.html> and <https://lua-api.factorio.com/latest/classes/LuaFlowStatistics.html>):
- **`LuaEntity.electric_network_id`** (`uint32?`, read-only): returns the ID of the electric network this entity is connected to, or `nil` if not connected / not an electric entity. Guard with `pcall` (strict userdata indexing).
- **`LuaEntity.electric_network_statistics`** (`LuaFlowStatistics`, read-only): valid on `electric-pole` entities; guard with `pcall` and `ent.type == "electric-pole"`.
- **`LuaFlowStatistics` electric-network conventions (inverted vs item/fluid production!):**
  - `category = "input"` = **power consumption** (left side of the Electric Network GUI).
  - `category = "output"` = **power production** (right side of the Electric Network GUI).
  - `storage` / `storage_counts` = **accumulator stored energy** (joules).
  - `stats.get_flow_count({ name = ..., category = ..., precision_index = defines.flow_precision_index.five_seconds })` returns **joules per tick** for electric networks (unlike per-minute for items/fluids), so **watts = value × 60**.
  - `input_quality_counts` and `output_quality_counts` are **quality-first** (`dictionary[quality -> dictionary[proto -> count]]`).
  - All `LuaFlowStatistics` methods are **dot-called** (`stats.get_flow_count({...})`).

## Steps

1. In `factorio-api/mod/factogent-api/entity_runtime.lua`, add `electric_network_id` (all visible electric entities) and `electric_network` (`ent.type == "electric-pole"`, reading `ent.electric_network_statistics` over `five_seconds` with quality-safe prototype aggregation, `output` → `production_w`, `input` → `consumption_w`, `* 60` J/tick → watts, sparse sorted top-16 `producers`/`consumers`, sparse `accumulator_charge_j`).
2. Bump `factorio-api/mod/factogent-api/info.json` (`0.3.113` → `0.3.114`) and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` (`0.3.120` → `0.3.121`), updating `get_entity`'s description.
3. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/power-poles-and-steam/SKILL.md`.
4. Add offline static guards in `factorio-mcp/test_offline.py` and a live verification test in `factorio-mcp/live_tests/test_live_production.py` (isolated pole vs powered steam-island pole).
5. Verify Offline CI is green (`.github/workflows/ci.yml`) and run the live test against local/in-VM Factorio when available.

## Done when

- [ ] `get_entity` (visible tier) emits `electric_network_id` on electric poles and wired electric machines, and omits it on non-electric entities and in `charted` fog.
- [ ] `get_entity` (visible tier) on `electric-pole` emits `electric_network` with `id`, `window: "5s"`, `production_w`, `consumption_w`, sparse `producers[]`/`consumers[]` (omitted when empty), and sparse `accumulator_charge_j` (when > 0), with `output` = production and `input` = consumption (`× 60` = watts).
- [ ] `info.json` bumped `0.3.113` → `0.3.114` and `SERVER_INFO["version"]` bumped `0.3.120` → `0.3.121`.
- [ ] `mcp_constants.py`, `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/power-poles-and-steam/SKILL.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`).
- [ ] Live gate (local LAN/in-VM Factorio): live test passes confirming isolated pole `production_w == 0` vs powered pole matching generator `electric_network_id` with `production_w > 0` and `steam-engine` in `producers`.

## Risks / open questions

- **0-load generator caveat:** Factorio generators only produce power to match demand, so a pole wired to a live steam engine with **zero** consumers reports `production_w: 0` and omits `producers`. Documented clearly in `get_entity` description and `power-poles-and-steam/SKILL.md`: compare `pole.electric_network_id == generator.electric_network_id` to confirm grid connectivity even before placing consumers.
- **Mod reload reminder:** Because `entity_runtime.lua` changes (`0.3.114`), restart/sync the Factorio server after merge so the updated mod loads.

## Durable decision (for PM backport to `decisions/`)

- **Decision:** Expose `electric_network_id` (all wired electric entities) and `electric_network` power stats (on `electric-pole`) inside existing `get_entity` (visible tier only) rather than adding a new MCP tool.
- **Why:** Matches Factorio's native click-a-pole workflow, avoids MCP tool bloat, respects 3-tier FoW automatically, and eliminates agents placing throwaway inserters to probe pole power.
- **Consequences:** Single-call brownout detection (`consumption_w` vs `production_w`), grid-split detection (`electric_network_id`), and producer/consumer attribution without new tool schemas or permissions.
