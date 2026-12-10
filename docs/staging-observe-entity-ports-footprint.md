# Staging: observe entity ports + footprint

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/363-observe-entity-ports-footprint.md`](plans/363-observe-entity-ports-footprint.md). Issues: [#363](https://github.com/s1rlon/factogent/issues/363), [#354](https://github.com/s1rlon/factogent/issues/354).

## Decision

1. Extend **`observe` detail rows** (not a new MCP tool, not `observe_counts`) with orientation (`direction` string + `mirroring`), live miner `drop_position` / inserter `pickup_position`+`drop_position`, and a compact `fluidboxes[]` summary (`index`, `production_type`, world `position`, optional fluid `name`/`amount`).
2. Fold **footprint** (`tile_width` / `tile_height`) into the same observe-row enrichment PR, and emit the same dims on **`get_item`** when `place_result` is set.
3. Prefer live engine values; ports are interpreted only with **direction + mirroring together**.

## Why

Agents already place drills, wire inserters, and clear footprints, but observe returns name/position/status only — so they invent offsets and assume every machine is 3×3. Rotate writes (#254) without mirrored reads would still leave ports opaque.

## Consequences

- Skills must read live ports/footprint instead of hardcoding tile math.
- Post-place flip/rotate writes stay on #254; this slice is read-only.
- Payload stays sparse: omit N/A fields; do not grow `observe_counts`.
