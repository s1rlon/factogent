# Staging: `find_nearest` charted water / tile search

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/570-find-nearest-water.md`](plans/570-find-nearest-water.md). Issue: [#570](https://github.com/s1rlon/factogent/issues/570) (co-close [#638](https://github.com/s1rlon/factogent/issues/638)).

## Decision

1. Extend existing MCP/mod **`find_nearest`** with **`water=true`** and/or **`tile=`** filters that return charted tile hits (`kind=tile`), not a sibling tool.
2. Keep FoW honesty: only force-`player` explored chunks (`agent.is_chunk_explored`); unexplored water never appears.
3. Do **not** overload entity **`type=water`** as tile magic; coast pump greens stay compose **`inspect_terrain`** / **`place_preview(offshore-pump)`**.

## Why

- Water in Factorio is **tiles**, not entities/resources — entity-only `find_nearest` forced blind frontier walking for the first offshore pump.
- `inspect_terrain` max radius 16 is local refine only; map-scale nearest charted water needs the existing chunk-ring search.

## Consequences

- Skills (`power-poles-and-steam`, `coordinates-and-terrain`, `nauvis-unique-properties`) teach `water=true` then local preview — open-water hit ≠ placeable pump edge.
- Name heuristic matches `inspect_terrain` `flags.water` (lava / Vulcanus shores remain OOS for this filter).
- Mixing water with ore filters is rare but legal (unified nearest across classes).
