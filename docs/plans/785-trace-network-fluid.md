# Plan: Add `trace_network` tool (Slice 1: fluid/pipe segment tracing, endpoints, unconnected ports, and contents)

**GitHub issue:** [#785](https://github.com/s1rlon/factogent/issues/785)  
**After merge:** [#768](https://github.com/s1rlon/factogent/pull/768) @ `e97d895` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`P2, parallel`** — introduces `trace_network` + shared bounded-BFS / `#66` 3-tier visibility scaffold; Slice 2 ([#786](https://github.com/s1rlon/factogent/issues/786)) extends `trace_network` with belt/underground/splitter section tracing.

## Goal

Give agents a single-call, read-only, FoW-aware **`trace_network(x, y, name?, fluidbox_index?, surface?)`** tool (default `surface="nauvis"` for Space Age multi-surface support) that walks a connected **fluid/pipe segment** from a seed entity and returns its size/bbox, live fluid contents/capacity/temperature (on `"visible"` chunks), connected non-pipe machine endpoints (`offshore-pump`, `boiler`, `steam-engine`, `storage-tank`, `pump`, `oil-refinery`, `chemical-plant`, …), and open `unconnected_ports` — immediately diagnosing dry boilers, broken 1-tile-off pipe joins, and tank levels without paging `observe`. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`e97d895`)

| Surface | Today |
|---|---|
| [`observe_entity_detail.lua`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | Exposes per-entity `fluidboxes[].connections[]` (`position`, `target_position`, `flow_direction`, `target` on `"visible"` rows) — agents must manually follow `target` hop-by-hop across multiple `observe` calls to trace a pipe network. |
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | Provides find-only 3-tier `agent.chunk_visibility(force, surface, chunk, character)` (`"uncharted" | "charted" | "visible"`). |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs; all `LuaObject` methods dot-called inside `pcall` closures):

- **`LuaEntity.fluids_count :: R uint32`** & **`LuaEntity::get_fluid_box_pipe_connections(index) → array[PipeConnection]?`** (`classes/LuaEntity.html`, `concepts/PipeConnection.html`): each `PipeConnection` exposes `position`, `target_position`, `flow_direction`, `connection_type`, **`target :: LuaEntity?`**, and **`target_fluidbox_index :: uint32?`** (already verified and used in `observe_entity_detail.lua`!).
- **`LuaEntity::get_fluid(index) → Fluid?`** (`{name, amount, temperature}`) & **`LuaEntity::get_fluid_capacity(index) → FluidAmount`** & **`LuaEntity::get_fluid_box_prototype(index)`** (`production_type`, `filter`).
- **`LuaEntity::has_fluid_segment(index) → boolean`** & **`get_fluid_segment_fluid(index) → Fluid?`** / **`get_fluid_segment_capacity(index) → FluidAmount`** (Factorio 2.1 fluid-segment APIs; guard with `pcall` and fall back to summing per-entity `get_fluid(i)` / `get_fluid_capacity(i)` if unavailable).

## Contract (binding)

### 1. Tool signature (`trace_network`)

Read-only (`annotations: {"readOnlyHint": True}`), find-only (never spawns character), registered in `ACTION_TOOLS` / `TOOLS` (`mcp_constants.py`) and `control.lua`:

```json
{
  "x": 12.5,
  "y": -4.5,
  "name": "pipe",
  "fluidbox_index": 1,
  "surface": "nauvis"
}
```

| Arg | Type | Rule |
|---|---|---|
| `x`, `y` | `number` (required) | Aim coordinate on a charted/visible pipe or fluid-bearing entity (or belt-family entity in Slice 2 `#786`). Reject non-numeric/NaN with `bad arguments`. |
| `name` | `string` (optional) | Entity prototype name filter when multiple entities are near `(x, y)`. |
| `fluidbox_index` | `integer` (optional, default `1`) | Which fluidbox to seed from on multi-fluidbox machines (e.g. boiler water=1 vs steam=2, oil-refinery inputs/outputs). Reject `< 1` or non-integer with `bad arguments`. |
| `surface` | `string` (optional, default `"nauvis"`) | Surface name (supports Space Age planets & platforms via `util.resolve_surface`). |

### 2. Bounded fluid-segment BFS & 3-tier `#66` visibility (`trace_network.lua`)

1. **Seed FoW check:** resolve `chart_force = game.forces["player"]` (fail closed `"unknown force"`). Check `agent.chunk_visibility(chart_force, surface, chunk_of(x, y), char)`:
   - `"uncharted"` → error `"uncharted"` (never peek fog).
2. **Seed lookup:** nearest valid non-character entity within `util.MINE_RADIUS` matching optional `name` (only considering entities in charted/visible chunks). If none → `"no entity"`. If entity has no fluidboxes (`fluids_count < 1`, and not a belt once Slice 2 lands) → `"not a network entity"`. If `fluidbox_index > fluids_count` → `"invalid fluidbox_index"`.
3. **Graph traversal (`NODE_CAP = 500` `(entity, fluidbox_index)` states):**
   - Queue `(seed_ent, fluidbox_index)` keyed by `unit_number .. ":" .. fb_idx` (fallback `pos` key if no `unit_number`).
   - For each popped `(ent, fb_idx)`:
     - Check `vis = agent.chunk_visibility(chart_force, surface, chunk_of(ent.position), char)`. If `"uncharted"` → set `touches_fog = true` and skip.
     - If `vis == "charted"` → set `partial_visibility = true`.
     - Update `bbox`, `entity_count`, and `pipe_count` (`ent.type == "pipe" or ent.type == "pipe-to-ground"`).
     - Inspect `ent.get_fluid_box_pipe_connections(fb_idx)`:
       - When `conn.target` is valid: check target chunk visibility; if `"uncharted"` → `touches_fog = true`; else enqueue `(conn.target, conn.target_fluidbox_index or 1)`.
       - When `conn.target == nil`: record `{entity: {unit_number, name, position}, position: conn.position, target_position: conn.target_position, flow_direction?}` in `unconnected_ports` (capped at `PORT_CAP = 40`, `unconnected_ports_truncated`).
     - If `ent.type ~= "pipe" and ent.type ~= "pipe-to-ground"`: add to `endpoints[]` (capped at `ENDPOINT_CAP = 60`, `endpoints_truncated`) with `{unit_number, name, type, position, fluidbox_index, production_type?, filter?}` (and live `fluid: {name, amount, temperature?}` only when `vis == "visible"`).
4. **Segment fluid summary (only when at least one `"visible"` node was visited; omit when all nodes are `"charted"`):**
   - Prefer `get_fluid_segment_fluid(fb_idx)` / `get_fluid_segment_capacity(fb_idx)` on the first `"visible"` node (under `pcall`); fall back to summing `get_fluid` / `get_fluid_capacity` across visited `"visible"` nodes.

### 3. Response shape

```json
{
  "kind": "fluid",
  "surface": "nauvis",
  "seed": {"unit_number": 42, "name": "pipe", "position": {"x": 12.5, "y": -4.5}, "fluidbox_index": 1},
  "entity_count": 18,
  "pipe_count": 14,
  "bbox": {"left_top": {"x": 4, "y": -8}, "right_bottom": {"x": 16, "y": 2}},
  "fluid": {"name": "water", "amount": 1420.5, "capacity": 2800, "temperature": 15},
  "endpoints": [
    {"unit_number": 12, "name": "offshore-pump", "type": "offshore-pump", "position": {"x": 4.5, "y": -8.5}, "fluidbox_index": 1, "production_type": "output"},
    {"unit_number": 19, "name": "boiler", "type": "boiler", "position": {"x": 15.5, "y": -2.0}, "fluidbox_index": 1, "production_type": "input-output", "filter": "water"}
  ],
  "unconnected_ports": [],
  "touches_fog": false,
  "partial_visibility": false,
  "truncated": false
}
```

### 4. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `trace_network.lua`: shared seed/FoW/arg scaffold + fluid-segment BFS (`endpoints`, `unconnected_ports`, `fluid`, `bbox`, caps, `#66` 3-tier visibility).
  - `control.lua`: require and register `trace_network` on `factogent` remote interface; bump `info.json`.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `"trace_network"` to `ACTION_TOOLS` and `TOOLS` (`readOnlyHint: True`), update `SERVER_INSTRUCTIONS`, bump `SERVER_INFO`.
  - `mcp_actions.py`: normalize empty Lua `{}` arrays (`endpoints`, `unconnected_ports`) to `[]`.
  - `server.py` & `factorio-mcp/README.md`: document `trace_network`.
- **Docs & skills:** `docs/architecture.md`, `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-trace-network.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/fluid-pipe-networks/SKILL.md`, `skill-library/power-poles-and-steam/SKILL.md`.
- **Tests:** `factorio-mcp/test_offline.py` schema/Lua guards + `factorio-mcp/test_live.py` verifying (a) connected pipe + `storage-tank` / `boiler` returns accurate `pipe_count`, `endpoints`, and `unconnected_ports`, (b) adding a 1-tile-off broken pipe shows up in `unconnected_ports`, (c) uncharted seed returns `"uncharted"`, and (d) charted-but-fogged segment omits live `fluid` and sets `partial_visibility: true`.

Expected size: ~480–720 lines net — clean, focused, single reviewable PR (<1000 lines).

## Out of scope

- Belt/underground/splitter section tracing (Slice 2: [#786](https://github.com/s1rlon/factogent/issues/786)).
- Electric pole / circuit wire network tracing (separate future slice if needed).

## Player skills

**Required** (adds a primary fluid-network diagnostic MCP tool). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `player/instructions.md` | Add `trace_network` to the read/logistics tools list. |
| `qa/instructions.md` | Sync tool list. |
| `skill-library/fluid-pipe-networks/SKILL.md` | Teach calling `trace_network(x, y)` on a pipe/tank/machine to inspect the full connected fluid segment, `endpoints`, live `fluid`, and `unconnected_ports` in one call. |
| `skill-library/power-poles-and-steam/SKILL.md` | Mention `trace_network(x, y)` to verify `offshore-pump` → `boiler` → `steam-engine` water/steam connectivity and spot unconnected ports. |

## Steps

1. **Mod (`trace_network.lua` & `control.lua`):** implement shared seed/FoW/arg scaffold and fluid-segment BFS (`endpoints`, `unconnected_ports`, live `fluid`, caps); wire into `control.lua`; bump `info.json`.
2. **MCP (`mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`):** register `trace_network`, normalize empty arrays, bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-trace-network.md`, and update instructions + 2 skills.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live tests in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `trace_network(x, y, surface?)` traces a full connected fluid segment in one Lua call with `endpoints`, `unconnected_ports`, `fluid`, `bbox`, and `touches_fog`/`partial_visibility`/`truncated`.
- [ ] Strictly honors `#66` 3-tier `agent.chunk_visibility` and never spawns a character.
- [ ] Live `FACTOGENT_LIVE=1` test verifies connected pipe/machine segment, unconnected port detection, and FoW gating.
- [ ] Docs, staging doc (+ `docs/memory.md`), instructions, and 2 skills updated.

## Risks / open questions

- **Multi-fluidbox machines (boiler water vs steam):** Keying visited states by `unit_number .. ":" .. fb_idx` ensures tracing boiler water (box 1) never jumps across into the boiler's steam output (box 2)! Defaulting `fluidbox_index = 1` works for pipes, tanks, pumps, and boiler water; callers can pass `fluidbox_index = 2` to trace a boiler's steam side directly.
