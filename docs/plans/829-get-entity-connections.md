# Plan: Expose sparse live neighbor/connection details on `get_entity` (`feeders`, `fluid_connections`, `logistic_network`, `circuit_connections`)

**GitHub issue:** [#829](https://github.com/s1rlon/factogent/issues/829)
**Baseline:** `main` @ `6f5515d` (mod **0.3.97** / MCP **0.3.102**); builds on #826 (merged @ `ff72848` — `get_entity.lua` / `observe_common.lua` unchanged since, so the line cites below still hold).

> **Queue note:** `P3, parallel`. Builds directly on [`factorio-api/mod/factogent-api/get_entity.lua`](../../factorio-api/mod/factogent-api/get_entity.lua) (shipped in `#826`). **Not independent of #904** (approved, unmerged, `feat/822-factory-overview-and-surfaces`): both touch `info.json`, `mcp_constants.py`, `README.md`, `test_offline.py`, `docs/factorio-api.md`, `docs/memory.md` (different regions — no file conflict expected), and #904 holds the next pin claim (§3) plus the README tool-count line. Merge order: **#904 first**, then this slice rebases onto its pins.

## Goal

Give play agents immediate local-topology answers when inspecting a machine with `get_entity(x, y)` — without extra `observe` scans or coordinate math — while keeping responses **sparse** (zero tokens when empty) and **3-tier FoW honest** (`visible` tier + `force == "player"` only):

1. **`feeders`**: which nearby player-force inserters / mining drills are feeding **into** (`role = "in"`) or pulling **out of** (`role = "out"`) this entity, plus any item currently held by an inserter (`held`). Immediately catches backwards, missing, or stalled inserters.
2. **`fluid_connections`**: direct attached neighbors per fluidbox port (`get_fluid_box_neighbours(i)` — the real 2.1 API; `LuaFluidBox`/`ent.fluidbox` were removed in 2.0). Immediately catches 1-tile-off pipe/boiler/refinery hookups (while `trace_network` `#785` still owns walking full pipe graphs).
3. **`logistic_network`**: compact logistic-network membership summary (`cells`, available/all logistic & construction robots) when the entity is inside a logistic network.
4. **`circuit_connections`**: red/green circuit wire neighbors when wired (0 tokens when unwired; future-proofs `get_entity` once circuit-wire tools arrive).

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`6f5515d`; `get_entity.lua` unchanged since `ff72848`, cites verified)

- [`get_entity.lua`](../../factorio-api/mod/factogent-api/get_entity.lua) (lines 178–206) handles the `"visible"` tier by composing `observe_common.entity_row(ent, "visible")`, `attach_bounding_box`, `attach_module_slots`, `entity_inventory.read_all(ent)` (player-force only), and `entity_runtime.live_state(ent)`.
- `"charted"` tier (lines 159–175) returns static layout + `bounding_box` + `module_slots` only — **must stay untouched** so neighbor/network state never leaks under map fog.
- `observe_common.entity_row` already returns `drop_target` / `pickup_target` *on* an inserter/drill, but inspecting the **target machine** (e.g. a furnace, chest, or assembler) does not show who is feeding into or pulling from it.

## Contract

### 1. New helper module: `factorio-api/mod/factogent-api/entity_connections.lua`

Single export **`entity_connections.read(ent, surface, chart_force)`**:
- Returns `nil` unless `ent` is valid, not a ghost (`not observe_common.is_ghost(ent)`), and `ent.force == chart_force`.
- Every `LuaObject` property/method access uses a `pcall` closure and **dot-call syntax** (never colon-calls on `LuaObject`; never `update_connections()`).
- Returns a sparse table (omitting every empty sub-key; returning `nil` if all 4 are empty) and sets `truncated = true` when **any** capped list (24) was cut — #772 precedent (`find_patches.lua` `truncated`/`scan_truncated`; #904 `zones_truncated`/`totals_truncated`): an agent seeing exactly 24 rows must be able to tell "24" from "capped".

1. **`feeders`** (array, cap `FEEDERS_CAP = 24`, omitted when empty):
   - Read `bb = ent.bounding_box`; search `area = {{bb.left_top.x - 3, bb.left_top.y - 3}, {bb.right_bottom.x + 3, bb.right_bottom.y + 3}}` (3-tile pad covers normal/fast/bulk inserters, long-handed inserters reach 2, and mining drills).
   - Query `surface.find_entities_filtered({ area = area, force = chart_force, type = { "inserter", "mining-drill" } })`.
   - For each neighbor `n` (skipping `n == ent`), check `n.drop_target == ent` (`role = "in"`) and `n.pickup_target == ent` (`role = "out"`).
   - Row: `{ name = n.name, unit_number = n.unit_number, position = { x = n.position.x, y = n.position.y }, role = role }` plus optional `held = stack.name` when `n.type == "inserter"` and `n.held_stack.valid_for_read`.
   - Sort deterministically by `(role, position.x, position.y, name)`.
   - Note: `feeders` checks only neighbors whose chunk is also `"visible"` (`agent.chunk_visibility(chart_force, surface, n_chunk) == "visible"`), so a chunk boundary never leaks fogged neighbors. The other three blocks need no per-neighbour chunk gate: fluid/wire/logistic neighbours are **static topology the charted tier already shows** (pipe runs, wire runs, roboport/network membership are not fog-hidden state), so exposing their adjacency leaks nothing new — `feeders` is the only block carrying **live** entity state (`held` stacks, roles), hence the per-neighbour gate.

2. **`fluid_connections`** (array, cap `FLUID_CONN_CAP = 24`, omitted when empty):
   - **Real 2.1 API (verified against official `runtime-api.json` + [`docs/factorio-lua-api.md`](../../docs/factorio-lua-api.md)):** `LuaFluidBox` / `ent.fluidbox` / `get_connections` **do not exist** (removed in 2.0 — issue #829's body predates that check; never implement its shape). Real shapes: `ent.fluids_count` (attribute — count of fluid storages), `ent.get_fluid_box_neighbours(index)` → array of `FluidBoxNeighbourRecord` `{entity: LuaEntity, index: FluidStorageIndex}`, `ent.fluidbox_neighbours` (attribute — same neighbors grouped by fluidbox index).
   - Under `pcall`, read `n = ent.fluids_count`; loop `i = 1 .. n` and call `ent.get_fluid_box_neighbours(i)`. (`fluids_count` also counts non-fluidbox storages — fluid-wagon tanks, turret buffers; indices past the real fluidbox count simply return empty, harmless.)
   - For each record `rec`, `owner = rec.entity`; if valid and `owner ~= ent`, emit `{ fluidbox_index = i, name = owner.name, unit_number = owner.unit_number, position = { x = owner.position.x, y = owner.position.y } }`.
   - Sort deterministically by `(fluidbox_index, position.x, position.y, name)`.

3. **`logistic_network`** (object, omitted when `ent.logistic_network == nil`):
   - Read `net = ent.logistic_network` under `pcall`.
   - Emit `{ cells = #(net.cells or {}), available_logistic_robots = net.available_logistic_robots, all_logistic_robots = net.all_logistic_robots, available_construction_robots = net.available_construction_robots, all_construction_robots = net.all_construction_robots }` (skipping nil numeric fields). `LuaLogisticNetwork.cells` = logistic **cells**; no roboport-count attribute exists (verified vs `runtime-api.json`) — label the field `cells`, never `roboports`.

4. **`circuit_connections`** (object `{ red?: [...], green?: [...] }`, cap `CIRCUIT_CONN_CAP = 24` per color, omitted when both empty):
   - Use Factorio 2.1 `ent.get_wire_connectors(false)` under `pcall` (returning `{[wire_connector_id] = LuaWireConnector}`).
   - Inspect `defines.wire_connector_id.circuit_red` and `defines.wire_connector_id.circuit_green`; for each `conn` in `connector.real_connections`, extract `target = conn.target.owner` (skipping `target == ent`) → `{ name = target.name, unit_number = target.unit_number, position = { x = target.position.x, y = target.position.y } }`.
   - Sort deterministically and omit empty color keys; omit `circuit_connections` entirely when neither color has connections.

### 2. Wire into `get_entity.lua` (`visible` tier only)

In [`get_entity.lua:198`](../../factorio-api/mod/factogent-api/get_entity.lua) (strictly inside the `"visible"` branch, after `entity_runtime.live_state(ent)`):
```lua
local connections = entity_connections.read(ent, surface, chart_force)
if connections ~= nil then
  row.connections = connections
end
```
- `"charted"` and `"uncharted"` branches are **untouched** (zero fog leak).
- No character spawn; no `update_connections()`.
- Note `#592` (open) JSON array normalization in `factorio-mcp/mcp_actions.py`: the real convention is omit-empty-in-Lua. There is **no** `decode_get_entity_result` — the generic decoder is `decode_action_result`, and the get_entity list precedent is `_normalize_entity_inventories` / `_normalize_empty_list_field` (#771). Since we omit empty arrays in Lua, `connections` only ever contains non-empty lists; if that ever changes, extend the existing `_normalize_empty_list_field` handling in `decode_action_result` — do not invent a new decoder.

### 3. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` **sequentially from `main` at implement time** — mechanism verbatim, no literal baked in. Baseline at `6f5515d`: mod **0.3.97** / MCP **0.3.102**. Pin-claim chain: open **#904** (approved, unmerged) claims **0.3.98 / 0.3.103** (verified in its diff; tag `factogent-api-v0.3.98`), so this slice takes **0.3.99 / 0.3.104** if it merges after #904 (expected order).
- Add concise 1-sentence mention of optional `connections` (`feeders`, `fluid_connections`, `logistic_network`, `circuit_connections`) in `get_entity`'s description in `mcp_constants.py`.

## Scope

### In scope
- `factorio-api/mod/factogent-api/entity_connections.lua` — new helper module (`feeders`, `fluid_connections`, `logistic_network`, `circuit_connections`).
- `factorio-api/mod/factogent-api/get_entity.lua` — wire `entity_connections.read` in the `"visible"` tier only.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — document `get_entity` `connections` block.
- `docs/staging-get-entity-connections.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards for `entity_connections.lua` (`pcall` closures, dot-calls, no `update_connections`, `FEEDERS_CAP`/`FLUID_CONN_CAP`/`CIRCUIT_CONN_CAP` + `truncated` flag, real 2.1 fluid API names — no `LuaFluidBox`/`ent.fluidbox`/`get_connections`, `cells` not `roboports`, `get_entity.lua` only attaches `connections` in visible tier). Also bump `LIVE_TEST_COUNT` for the new live checks — **read the constant from file at implement time** (66 at `6f5515d`, `test_offline.py:6613`; #904's head takes it to 67); do not bake a number (#731/#807 guard).
- `factorio-mcp/test_live.py` — live Factorio 2.1 checks:
  - Chest/furnace with an inserter feeding into it → `get_entity` on the chest/furnace reports `connections.feeders` with `role == "in"` (and another inserter pulling out → `role == "out"`).
  - Connected boiler + pipe (or two adjacent pipes) → `get_entity` reports `connections.fluid_connections` naming the neighbor with a `fluidbox_index` (sourced from `get_fluid_box_neighbours`).
  - Standalone unconnected chest → `connections` omitted completely.
  - Charted-only (fog) `get_entity` → `connections` strictly absent.

### Out of scope
- Walking multi-hop belt or pipe networks (owned by `trace_network` `#785`/`#786`).
- Placing or removing circuit wires (future MCP slice).
- Showing `feeders` / `fluid_connections` on `observe` rows (keep `observe` compact; `get_entity` is the deep-inspect endpoint).

## Player skills

Play-touching (MCP `get_entity` payload). How-only, surface-agnostic, **no new skill IDs, no `player/opencode.jsonc` allowlist change** — one-line verify notes added to existing skills, shipped in the **same** implement PR:

- `skill-library/inserter-mechanics/SKILL.md` — inverse check: `get_entity` on the **target machine** reports `connections.feeders` (`role` in/out + `held`); use it when an inserter looks wired but the machine starves.
- `skill-library/fluid-pipe-networks/SKILL.md` — `get_entity` on a fluidbox machine reports `connections.fluid_connections` (per-port neighbors) as the inverse of observe's `fluidboxes[].connections[]`.
- `skill-library/machine-to-machine-feed/SKILL.md` — confirm the handoff: `get_entity` on the destination lists the expected feeder under `connections.feeders` (`role = "in"`).
- `skill-library/logistic-chest-roles/SKILL.md` — network membership is visible via `connections.logistic_network` (`cells` + available/all robots; omitted outside a network); robot-network **placement** stays deferred per this skill's scope.
- `skill-library/oil-processing-basics/SKILL.md` — pumpjack/refinery port abutment checkable via `connections.fluid_connections` on either machine.
- `skill-library/setup-mining-drill/SKILL.md` — cover check from the other side: `get_entity` on the chest/furnace shows the drill under `connections.feeders` (`role = "out"`) once mining actually starts (#732 link honesty unchanged).
- `skill-library/smelting-and-furnaces/SKILL.md` — furnace feed check via `connections.feeders` on the furnace.
- **N/A:** `belt-lanes-and-splitters` — belt-lane/splitter verification is unchanged by this slice; `feeders` covers only `inserter`/`mining-drill` types and no `connections` key changes belt behavior. `coordinates-and-terrain` — map-geometry skill; entity-topology data does not alter coordinate/terrain procedure. **Disclose-not-absorb:** #904's unmerged update touches `coordinates-and-terrain/SKILL.md` (Macro row); this slice does not touch that file, so no skill-file ordering constraint (pin order is §3).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 verification passes for `feeders` (`in`/`out`), `fluid_connections`, sparse omission when unconnected, and absence under `charted` fog.

## Risks & Notes

- **Factorio 2.1 fluid + wire API:** `LuaFluidBox` / `ent.fluidbox` / `get_connections` **do not exist in 2.1** (removed in 2.0 — verified against official `runtime-api.json` and [`docs/factorio-lua-api.md`](../../docs/factorio-lua-api.md); issue #829's body carries the stale shape — the plan implements the real API). Shapes used: `ent.fluids_count` + `ent.get_fluid_box_neighbours(i)` → `{entity, index}` records; `LuaEntity.get_wire_connectors(false)` → dict keyed by `defines.wire_connector_id`; `real_connections` entries → `.target.owner`. Wrap all in `pcall` closures and confirm exact 2.1 behavior in `test_live.py`.
- **Expected diff size:** ~280–420 lines net — clean, focused PR well under the 1,000-line CI gate.
