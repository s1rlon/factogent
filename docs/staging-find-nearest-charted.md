# Staging: charted-only MCP `find_nearest`

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/367-find-nearest-charted.md`](plans/367-find-nearest-charted.md). Issue: [#367](https://github.com/s1rlon/factogent/issues/367). Unblocked by [#376](https://github.com/s1rlon/factogent/pull/376) (#366 / #358).

## Decision

1. Ship a dedicated MCP/mod tool **`find_nearest`** for nearest matching entity/resource across **charted** force-`player` chunks (`is_chunk_charted`), not through fog.
2. Misses return a **stable empty hit** with `ok` (none/null) — never invent or god-view peek.
3. Keep **`observe` ≤64** and **`world-state.nearest_resource`** as local in-box helpers; do not raise observe radius as a substitute for charted global nearest.

## Why

- Consultant play taste: paging 64-tile observe boxes to find ore/machines is awkward; agents need nearest-across-explored-map once orphan FoW charts chunks.
- FoW honesty must match `inspect_terrain` / planned observe FoW (#66): charted-only, prefer charted over live visibility.

## Consequences

- `#367` implement only after orphan FoW (#366/#376) — now shipped; plan → audit SIGNOFF → implement.
- `#66` remains complementary (filter god-view `observe`); `find_nearest` enforces charted-only independently.
- Callers must pass origin `(x,y)` and at least one filter (`name` / `type` / `resource_name`); empty explored area ⇒ empty hit, explore more via `move` + vision chart.

## #863: charted patch total on resource hits

Plan: [`plans/863-find-nearest-tile-amount.md`](plans/863-find-nearest-tile-amount.md). Issue: [#863](https://github.com/s1rlon/factogent/issues/863). Backport into `decisions/find-nearest-charted.md` after the feature lands.

### Decision

On `find_nearest` resource hits, `hit.amount` is the **charted patch total** of the connected patch the hit belongs to, with `hit.tile_count` and sparse `touches_fog` / `truncated`. This replaces the Issue's original proposal to rename the field to `tile_amount`.

### Why

- The nearest resource is usually a thin edge tile, so its own `LuaEntity.amount` made rich patches look nearly empty.
- The consultant chose to match Factorio's Map UI, which shows the patch total, so the number agents already read is the useful one.

### Consequences

- `find_nearest` and `ore_patch_details` share one private flood-fill in `ore_patch_details.lua`, so their totals agree. `control.lua` wires the compact `summarize_seed` wrapper into `find_nearest` to avoid a circular `require`.
- `hit.amount` never carries a single-tile value. If no summary is available, it is omitted.
- `observe` keeps its per-entity `amount`. Layout geometry (`bbox`, `centroid`, `row_runs`) stays on `ore_patch_details`.
