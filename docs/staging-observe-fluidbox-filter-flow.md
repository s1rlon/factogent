# Staging: observe fluidbox `filter` + `flow_direction` + nested shape

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/500-observe-fluidbox-filter-flow.md`](plans/500-observe-fluidbox-filter-flow.md). Issue: [#500](https://github.com/s1rlon/factogent/issues/500).

## Decision

1. Replace flat observe `fluidboxes[]` (one row per pipe connection, duplicating box fields) with **nested** objects: one entry per fluid **box**, each with optional **`connections[]`**.
2. Emit box-level prototype **`filter`** when `get_fluid_box_prototype(i).filter` (or equivalent) is a known string — including on **empty** boxes (boiler water/steam).
3. Emit per-connection **`flow_direction`** (`input` / `output` / `input-output`) from live pipe connections when present.
4. Keep shipped **`target_position`** (#491/#502) on each connection; omit absent fields; do not invent recipe fluids (#499), neighbours (#492), or temperature (#381).

## Why

Empty boilers expose fixed filters and connection flow directions in RCON, but MCP only showed duplicated `index` + coarse `production_type`, so agents could not tell water arms from steam stem without hardcoded entity knowledge. Nesting makes “one water box, two ports” unambiguous; `filter` + `flow_direction` close the identity gap that `target_position` alone does not.

## Consequences

- `world-state` and steam/pipe skills must parse/teach the nested shape in the same feature PR.
- Recipe-derived empty ports (assembler lubricant) remain [#499](https://github.com/s1rlon/factogent/issues/499).
- Rotate/flip writes to fix wrong facing stay [#501](https://github.com/s1rlon/factogent/issues/501); this slice is observe-only.
- `#500` stays **`parallel`** beside `#464` `active-plan` until PM retargets.
