# Plan: Expose sparse live neighbor/connection details on `get_entity` (`feeders`, `fluid_connections`, `logistic_network`, `circuit_connections`)

**GitHub issue:** [#829](https://github.com/s1rlon/factogent/issues/829)
**After merge:** [#826](https://github.com/s1rlon/factogent/pull/826) @ `ff72848` on `main` (mod **0.3.82** / MCP **0.3.81**)

> **Queue note:** `P3, parallel`. Builds directly on [`factorio-api/mod/factogent-api/get_entity.lua`](../../factorio-api/mod/factogent-api/get_entity.lua) (shipped in `#826`). Independent of other open slices.

## Goal

Give play agents immediate local-topology answers when inspecting a machine with `get_entity(x, y)` — without extra `observe` scans or coordinate math — while keeping responses **sparse** (zero tokens when empty) and **3-tier FoW honest** (`visible` tier + `force == "player"` only):

1. **`feeders`**: which nearby player-force inserters / mining drills are feeding **into** (`role = "in"`) or pulling **out of** (`role = "out"`) this entity, plus any item currently held by an inserter (`held`). Immediately catches backwards, missing, or stalled inserters.
2. **`fluid_connections`**: direct attached neighbors per fluidbox port (`fluidbox.get_connections(i)`). Immediately catches 1-tile-off pipe/boiler/refinery hookups (while `trace_network` `#785` still owns walking full pipe graphs).
3. **`logistic_network`**: compact logistic-network membership summary (`roboports`, available/all logistic & construction robots) when the entity is inside a logistic network.
4. **`circuit_connections`**: red/green circuit wire neighbors when wired (0 tokens when unwired; future-proofs `get_entity` once circuit-wire tools arrive).

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`ff72848`)

- [`get_entity.lua`](../../factorio-api/mod/factogent-api/get_entity.lua) (lines 178–206) handles the `"visible"` tier by composing `observe_common.entity_row(ent, "visible")`, `attach_bounding_box`, `attach_module_slots`, `entity_inventory.read_all(ent)` (player-force only), and `entity_runtime.live_state(ent)`.
- `"charted"` tier (lines 159–175) returns static layout + `bounding_box` + `module_slots` only — **must stay untouched** so neighbor/network state never leaks under map fog.
- `observe_common.entity_row` already returns `drop_target` / `pickup_target` *on* an inserter/drill, but inspecting the **target machine** (e.g. a furnace, chest, or assembler) does not show who is feeding into or pulling from it.

## Contract

### 1. New helper module: `factorio-api/mod/factogent-api/entity_connections.lua`

Single export **`entity_connections.read(ent, surface, chart_force)`**:
- Returns `nil` unless `ent` is valid, not a ghost (`not observe_common.is_ghost(ent)`), and `ent.force == chart_force`.
- Every `LuaObject` property/method access uses a `pcall` closure and **dot-call syntax** (never colon-calls on `LuaObject`; never `update_connections()`).
- Returns a sparse table (omitting every empty sub-key; returning `nil` if all 4 are empty):

1. **`feeders`** (array, cap `FEEDERS_CAP = 24`, omitted when empty):
   - Read `bb = ent.bounding_box`; search `area = {{bb.left_top.x - 3, bb.left_top.y - 3}, {bb.right_bottom.x + 3, bb.right_bottom.y + 3}}` (3-tile pad covers normal/fast/bulk inserters, long-handed inserters reach 2, and mining drills).
   - Query `surface.find_entities_filtered({ area = area, force = chart_force, type = { "inserter", "mining-drill" } })`.
   - For each neighbor `n` (skipping `n == ent`), check `n.drop_target == ent` (`role = "in"`) and `n.pickup_target == ent` (`role = "out"`).
   - Row: `{ name = n.name, unit_number = n.unit_number, position = { x = n.position.x, y = n.position.y }, role = role }` plus optional `held = stack.name` when `n.type == "inserter"` and `n.held_stack.valid_for_read`.
   - Sort deterministically by `(role, position.x, position.y, name)`.
   - Note: `feeders` checks only neighbors whose chunk is also `"visible"` (`agent.chunk_visibility(chart_force, surface, n_chunk) == "visible"`), so a chunk boundary never leaks fogged neighbors.

2. **`fluid_connections`** (array, cap `FLUID_CONN_CAP = 24`, omitted when empty):
   - Read `fb = ent.fluidbox`; if present and `#fb > 0`, loop `i = 1 .. #fb` and call `fb.get_connections(i)` under `pcall`.
   - For each connected fluidbox `conn`, read `owner = conn.owner`; if valid and `owner ~= ent`, emit `{ fluidbox_index = i, name = owner.name, unit_number = owner.unit_number, position = { x = owner.position.x, y = owner.position.y } }`.
   - Sort deterministically by `(fluidbox_index, position.x, position.y, name)`.

3. **`logistic_network`** (object, omitted when `ent.logistic_network == nil`):
   - Read `net = ent.logistic_network` under `pcall`.
   - Emit `{ roboports = #(net.cells or {}), available_logistic_robots = net.available_logistic_robots, all_logistic_robots = net.all_logistic_robots, available_construction_robots = net.available_construction_robots, all_construction_robots = net.all_construction_robots }` (skipping nil numeric fields).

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
- Note `#592` JSON array normalization in `factorio-mcp/mcp_actions.py` (`decode_get_entity_result` if any empty array could ever appear — since we omit empty arrays in Lua, `connections` only ever contains non-empty lists, and we can still guard cleanly).

### 3. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` (`0.3.82` → next patch) and `factorio-mcp/mcp_constants.py` `SERVER_INFO` (`0.3.81` → next patch) sequentially from `main` at implement time.
- Add concise 1-sentence mention of optional `connections` (`feeders`, `fluid_connections`, `logistic_network`, `circuit_connections`) in `get_entity`'s description in `mcp_constants.py`.

## Scope

### In scope
- `factorio-api/mod/factogent-api/entity_connections.lua` — new helper module (`feeders`, `fluid_connections`, `logistic_network`, `circuit_connections`).
- `factorio-api/mod/factogent-api/get_entity.lua` — wire `entity_connections.read` in the `"visible"` tier only.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — document `get_entity` `connections` block.
- `docs/staging-get-entity-connections.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards for `entity_connections.lua` (`pcall` closures, dot-calls, no `update_connections`, `FEEDERS_CAP`/`FLUID_CONN_CAP`/`CIRCUIT_CONN_CAP`, `get_entity.lua` only attaches `connections` in visible tier).
- `factorio-mcp/test_live.py` — live Factorio 2.1 checks:
  - Chest/furnace with an inserter feeding into it → `get_entity` on the chest/furnace reports `connections.feeders` with `role == "in"` (and another inserter pulling out → `role == "out"`).
  - Connected boiler + pipe (or two adjacent pipes) → `get_entity` reports `connections.fluid_connections` naming the neighbor.
  - Standalone unconnected chest → `connections` omitted completely.
  - Charted-only (fog) `get_entity` → `connections` strictly absent.

### Out of scope
- Walking multi-hop belt or pipe networks (owned by `trace_network` `#785`/`#786`).
- Placing or removing circuit wires (future MCP slice).
- Showing `feeders` / `fluid_connections` on `observe` rows (keep `observe` compact; `get_entity` is the deep-inspect endpoint).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 verification passes for `feeders` (`in`/`out`), `fluid_connections`, sparse omission when unconnected, and absence under `charted` fog.

## Risks & Notes

- **Factorio 2.1 `LuaFluidBox.get_connections(i)` and `LuaEntity.get_wire_connectors(false)`:** wrap in `pcall` closures and confirm exact 2.1 behavior in `test_live.py` (especially `fb.get_connections(i)` returning an array of `LuaFluidBox` objects with `.owner`, and `connector.real_connections` entries having `.target.owner`).
- **Expected diff size:** ~280–420 lines net — clean, focused PR well under the 1,000-line CI gate.
