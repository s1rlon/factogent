# Staging: `observe_map` `tile_counts`, scale-grouped read tools, and `inspect_terrain` deprecation (#772)

**Target ai-memory page:** `decisions/observe-map-tile-counts-and-tool-grouping.md` (PM backport from cloud git).

## Decision

1. **Add `tile_counts` to `observe_map`:** inside `observe_map.lua`'s existing charted tile loop (`vis_at(tx, ty) ~= "uncharted"`), tally `tile.name` counts with zero extra engine queries, cap to top **`TILE_COUNTS_CAP = 24`** sorted `(count desc, name asc)` (matching `inspect_terrain.lua`'s `COUNTS_CAP = 24`), and emit `tile_counts` on the payload (empty `{}` when `charted_tiles == 0`; never includes uncharted tiles).
2. **Deprecate `inspect_terrain` (keep functional):** prefix `inspect_terrain`'s MCP description and README entry with `(Deprecated — prefer observe_map, which includes 2D layout and tile_counts.)` while keeping `inspect_terrain` registered in `ACTION_TOOLS` and `control.lua` so existing referents/tests stay green until a dedicated sunset PR.
3. **Group spatial read tools by scale:** organize `SERVER_INSTRUCTIONS`, `player/instructions.md`, `qa/instructions.md`, and `skill-library/coordinates-and-terrain/SKILL.md` into `Macro` (`find_patches`, `find_nearest`, `ore_patch_details`) → `Local 2D` (`observe_map` default) → `Local structured` (`observe_counts`, `observe`) → `Single entity` (`get_entity`; `get_entity_inventory` deprecated) → `Pre-build` (`place_preview`), and promote `observe_map` across the key building/layout skills (`belt-lanes-and-splitters`, `machine-to-machine-feed`, `fluid-pipe-networks`, `craft-place-crafting-machine`, `power-poles-and-steam`).

## Why

`inspect_terrain` was ~90% redundant with `observe_map` except for tile prototype `counts`. Tallying `tile.name` in `observe_map`'s existing charted tile pass closes that gap for free, lets agents default to `observe_map` before building/routing/checking water or cliffs, and avoids a noisy 53-file removal diff in the same slice.

## Consequences

- Agents default to `observe_map` for local 2D layout, terrain, water/cliffs, and tile prototype counts, composing with `observe` for full entity/port detail and `place_preview` for engine placement checks.
- `inspect_terrain` remains callable as a deprecated alias until a dedicated sunset cleanup PR removes it alongside `get_entity_inventory`.
