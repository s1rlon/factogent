# world-state

Typed observation layer over Factorio MCP `observe` / `observe_counts`. Stdlib Python only — no Factorio import, no I/O.

## Contract

Frozen dataclasses:

| Type | Fields |
|---|---|
| `Position` | `x`, `y` |
| `EntityRef` | `name`, `position`, optional `type` / `ghost` / `ghost_name` / `force` / `health_ratio` / `status` / `direction` / `mirroring` / `drop_position` / `pickup_position` / `fluidboxes` / `tile_width` / `tile_height` / `collision_box` / `selection_box` / `orientation` / `move_speed` / `stack` / `belt_contents` / `unit_number` / `recipe` |
| `ItemStackRef` | `name`, `count`, optional `quality` — observe `item-on-ground` / `item-entity` stack (#575) |
| `BeltContentsRef` | live belt-family observe `belt_contents` (#583): `lanes[]` + `total[]` |
| `BeltLaneRef` | one transport-line lane: `index`, `side`, `items[{name,count}]` |
| `BeltLaneItemRef` | aggregated `{name, count}` on a lane or in `total` |
| `BoundingBoxRef` | `left_top`, `right_bottom` (`Position`) — observe/get_item `collision_box` / `selection_box` (#550) |
| `FluidBoxRef` | nested observe fluid box (#500): `index`, optional `production_type` / `filter` / live `name`/`amount` / `connections[]` |
| `FluidBoxConnectionRef` | pipe connection on a box: optional `position` / `target_position` (abut tile) / `flow_direction` |
| `ResourcePatch` | `name`, `position`, `amount` |
| `Observation` | detail page or fully collected set: `center`, `radius`, `matched`, paging fields, `entities`, `resources` (+ resource paging twins) |
| `ObservationCounts` | aggregates only: `matched`, `counts`, `status_counts`, optional `ghost_counts` / resource tallies |

Parsers:

- `observation_from_result(dict)` / `observation_from_text(str)` — **detail** `observe` envelope (rejects aggregate maps smuggled onto detail)
- `observation_counts_from_result` / `observation_counts_from_text` — **`observe_counts`** (rejects `entities` / `resources` row dumps)

Raise `WorldStateError` on `ok=false`, malformed, or missing fields. Empty Lua `{}` list fields normalize to `()`.

**Pager:** `collect_observe(fetch_page, x=…, y=…, …)` calls `fetch_page` with shared `offset`/`limit` until both `has_more` and `resource_has_more` are false. Use this (or a single complete page) before `nearest_resource` / `richest_resource`.

Selection helpers (pure; only return patches that were observed):

- `resources_by_name(obs, name)`
- `nearest_resource(obs, name=None, origin=None)` — origin defaults to `obs.center`
- `richest_resource(obs, name=None)`

## Read path

```text
player → MCP observe_counts (tallies)
       → MCP observe (+ collect_observe) → nearest_resource → MCP mine
```

**Reads real entities only; never invents resources.** Prefer `resource_name` filters so other ores cannot hide the target. Hand `nearest_resource` / `richest_resource` coordinates to MCP `mine` (#62). The no-LLM mine-iron vertical (#8) uses `collect_observe` + `resource_name="iron-ore"` (`factorio-mcp/smoke_mine_iron.py`). For **nearest across the charted map** (not one observe box), use MCP **`find_nearest`** (#367) — these helpers stay in-box.

## Tests

```bash
# offline (no Factorio)
python3 -m unittest discover -s world-state -v
```

The same offline discover runs on every PR/`main` push via [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (see [Offline CI vs live](../docs/operations.md#offline-ci-vs-live)).
