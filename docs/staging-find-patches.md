# Staging: find_patches charted macro region/patch finder — #735 decisions

**Status: INGESTED 2026-12-13** → ai-memory `decisions/find-patches-charted-macro-regions.md` (delivery scope). Safe to delete in a later docs PR; body preserved there as the record.

**Intended ai-memory path:** `decisions/find-patches-charted-macro-regions.md` (new page;
complements `decisions/find-nearest-charted.md`, `decisions/find-nearest-water.md`,
`decisions/script-placed-entity-links.md`, `decisions/place-preview-ports-filters.md`).
**Origin:** plan [#735](https://github.com/s1rlon/factogent/issues/735) — plan PR
[#750](https://github.com/s1rlon/factogent/pull/750) (signoff: Tree PASS / SIGNOFF +
must-knows 1–6). Staged by the implementor session (git-only) for PM backport.

## Decision

`find_patches` is a single **read-only** charted macro-survey tool (`find_patches.lua`):
`kind="resources"` (default; optional `resource_name` filter), `"water"`, `"factory"` —
grid-bucket 8-connected clustering (solid ore 4-tile cells, fluid resources 16, water 8,
factory 16) over force-`player` **explored chunks only**, nearest-first chunk scan capped at
`CHUNK_SCAN_CAP=400` (`scan_truncated`), `WATER_TILE_CAP=20000` clean stop, cluster cap
`limit` (default 20, max 30; `truncated`), deterministic `(distance, name, centroid)` sort,
compact per-cluster `bbox`/`centroid`/`nearest_*`/`distance`/8-way `bearing`.

## Why

- Agents had no single-call way to **compare multiple** ore patches (size/richness/
  distance/bearing), locate nearby water bodies, or jump between factory clusters —
  `find_nearest` returns one hit; `observe` is local (≤64) and token-heavy when paged.
- **FoW honesty (aligns #66 / #367):** `agent.is_chunk_explored` gates **every** scanned
  chunk **before** any engine query (per-chunk `find_entities_filtered` / tile sampling —
  never a whole-area query); uncharted strictly hidden; `charted_chunks_scanned` +
  `scan_truncated` make the gate observable. Same pattern as `find_nearest` /
  `inspect_terrain` / `place_preview`.
- **Bounded by design:** `CHUNK_SCAN_CAP=400` nearest-first (max_radius 512 spans ~33×33
  chunks); O(N) cell-bucket clustering (no O(N²) pairwise scans); payload ~30 clusters ×
  compact fields (~300–700 tokens).
- **#732/#733 engine knowledge respected:** strictly read-only — **never**
  `update_connections()` (corrupted the server; removed from `place.lua` with an offline
  guard). Factory clusters carry **no live link fields** (`drop_target` etc.): link wiring
  is **lazy** (an idle drill's `drop_target` is legitimately absent) and #753's 3-tier rule
  keeps live transient fields off charted paths — clusters stay static layout +
  `top_entities` (top 5 `{name,count}`); ghosts counted in `ghost_count`, not clustered.
- **Water query reuses the proven helper:** `find_nearest.lua`'s tile-name water predicate
  (`string.find(name, "water", 1, true)`, exported + reused — no fork); the plan's
  `collision_mask="water_tile"` mask id is **not** verifiable from runtime docs and was
  deliberately not used (silent-empty-mask risk).
- **Fluid cell sizing** via `LuaEntityPrototype.resource_category` under
  `prototypes.entity[name]` (LuaPrototypes has **no** `resource` table; the
  data-stage `.category` name is not a runtime field — PR #765 review fix,
  verified against the 2.1 docs cache). Fluid categories contain `fluid`
  (e.g. `basic-fluid` crude-oil vs `basic-solid` ores) — one oilfield per
  fluid spot, no hardcoded prototype list.
- **Chunk-ownership guard on every area hit** (`in_chunk`): `find_entities_*
_filtered{area}` returns box-overlapping entities whose position may sit in
  an adjacent chunk — uncharted-neighbor overhang leak and 2x–4x
  double-counting of multi-tile entities (crude-oil 3×3, assemblers 3×3,
  ghosts). Each entity is only counted when `position` is inside the scanned
  explored chunk (find_nearest.lua pattern, plan PR #750 auditor note).
- Shared scan helpers (`normalize_string_filter`, `filter_list_to_query`,
  `chunk_min_dist2`, `matches_set`, `tile_matches`) are **exported from `find_nearest.lua`
  and reused** — domain-module reuse, not forks (module-shape decision).

## Consequences

- One new read-only MCP tool (`ACTION_TOOLS` + `readOnlyHint`); origin defaults to the
  agent character (find-only, fallback `{0,0}`) when `x`/`y` omitted.
- `find_patches` = macro overview; `ore_patch_details` (#737) stays the single-patch exact
  tile deep dive (parallel slice; shared `control.lua` / `mcp_constants.py` touchpoints —
  land sequentially if both in flight).
- Docs/instructions/skills (`coordinates-and-terrain`) updated same PR; pins bumped
  together (mod 0.3.76 / MCP 0.3.75).