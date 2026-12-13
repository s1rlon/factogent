# Staging: ore_patch_details charted single-patch deep readout — #737 decisions

**Intended ai-memory path:** `decisions/ore-patch-details-single-patch-flood-fill.md` (new page;
complements `decisions/find-patches-charted-macro-regions.md`, `decisions/find-nearest-charted.md`,
`decisions/script-placed-entity-links.md`).
**Origin:** plan [#737](https://github.com/s1rlon/factogent/issues/737) — plan PR
[#749](https://github.com/s1rlon/factogent/pull/749) (signoff: Tree PASS / SIGNOFF +
must-knows 1–4). Staged by the implementor session (git-only) for PM backport.

## Decision

`ore_patch_details` is a single **read-only** single-patch deep-readout tool
(`ore_patch_details.lua`): flood-fill the **one** connected resource patch from a seed
`(x, y)` in one RCON round-trip — exact `name` / `resource_category` / `total_amount` /
`tile_count` / `min_amount` / `max_amount` / `bbox` / `centroid` / `touches_fog` /
`truncated`, plus optional `row_runs` (`include_coords`, cap 200) or fluid `spots`
(cap 400). Solid ores: 8-connected **tile BFS** over a chunk-batched cache (each visited
chunk loaded once via `find_entities_filtered{type="resource", name=target}`); fluid
resources (`is_fluid_resource` reused from `find_patches.lua`, no fork): spot clusters
within `FLUID_LINK_RADIUS=12` over a bounded seed-chunk ±2-chunk window. Caps
`TILE_CAP=2000` / `CHUNK_CAP=64`; frontier non-empty at a cap → clean stop + `truncated`.

## Why

- `find_patches` (#735) answers "how big are ALL my charted patches" (macro overview);
  it cannot answer "what is the **exact** tile sum / richness of **this one** patch I
  stand next to" without manual paging + summation. `find_nearest` gives one tile only.
  This is the deep-dive complement: macro (`find_patches`) vs single-patch exact
  (`ore_patch_details`) — clean boundary, no overlap.
- **FoW honesty (aligns #66 / #367 / #735):** seed chunk gated via
  `agent.is_chunk_explored` **before** the seed query; every neighbor chunk gated
  **before** its `find_entities_filtered` load; uncharted strictly hidden (never a
  god-view flood-fill). Fog boundary surfaces as `touches_fog: true`, never as fogged
  tiles. Same pattern as `find_nearest` / `find_patches` / `inspect_terrain`.
- **Position-chunk overhang guard** (find_nearest/find_patches pattern, plan PR #749
  auditor note): area queries return entities whose collision box overlaps the area even
  when their position sits in an adjacent chunk — every seed and every loaded entity is
  verified against its **own** `math.floor(pos/32)` chunk before counting.
- **`resource_category` read under `pcall` with a closure** (PR #749 auditor note):
  `pcall(seed.prototype.resource_category)` is shorthand — property access must be
  wrapped: `pcall(function() return ent.prototype.resource_category end)`. Fluid vs
  solid decided by the **exported** `find_patches.is_fluid_resource` (category contains
  `"fluid"`; `prototypes.entity[name]` — LuaPrototypes has no `resource` table, 2.1).
- **Chunk-batched BFS** keeps a 2,000-tile mega-patch to ~4–9 `find_entities_filtered`
  calls instead of thousands (plan §2.4); payload bounded by `TILE_CAP`.
- **#732 engine knowledge respected:** strictly read-only — **never**
  `update_connections()` (corrupted the server on 2.1.25).
- **Cap choice disclosure:** `TILE_CAP=2000` / `CHUNK_CAP=64` are plan constants;
  `FLUID_LINK_RADIUS=12` + ±2-chunk fluid window are implementor choices (plan suggested
  "e.g. 12") — a chained fluid field cannot walk the flood-fill arbitrarily far, and
  `truncated`/`touches_fog` keep the result honest when caps bind.

## Consequences

- One new read-only MCP tool (`ACTION_TOOLS` + `readOnlyHint`); schema between
  `find_patches` and `place_preview` in `TOOLS` (test-order list updated).
- Pins bumped together: mod **0.3.77** / MCP **0.3.76** (sequential from main
  0.3.76 / 0.3.75).
- `qa/instructions.md` needs **no** change — its allowlist says "All current
  `factorio_*` MCP tools" (not enumerated).
- Docs/instructions/skills (`player/instructions.md`,
  `skill-library/setup-mining-drill`) updated same PR.

## Review fix round (PR #778, second independent review — REQUEST CHANGES → fixed)

- **Counted-on-pop coordinates (finding 2):** `visited`/`visited_spots` mark on
  push; `count`/`total_amount`/`bbox`/`centroid` accumulate on pop. `row_runs`
  (solid) and `spots` (fluid) are now built from a separate **`counted`** set
  marked on pop only — truncated coordinates always match `tile_count`/`bbox`
  exactly, never unpopped frontier tiles.
- **FIFO BFS (nit, plan §2.4 compliance):** the flood queue is a `q_head` FIFO
  (radial expansion), not `table.remove(stack)` LIFO (DFS snaking).
- **Fluid spots cap off-by-one (finding 3):** `SPOTS_CAP` is checked
  **before** the append (row_runs_of pattern) — exactly-400 spots no longer
  set `coords_truncated`.
- **Fluid window-truncation honesty (nit, both reviewers):** a visited spot's
  ±`FLUID_LINK_RADIUS` box reaching an **explored** chunk outside the seed
  ±2-chunk scan window sets `truncated = true` (alongside the fog loop) —
  no silent window clipping.
- **Solid centroid guard (nit):** mirrors the fluid `if count > 0` guard.
- **Live assertion (finding 4):** row_runs sortedness now allows two disjoint
  spans per y-row (`y > last_y or (y == last_y and x_min > last_x_max + 1)`,
  plan §3 "sorted by y, then x_min"); the live suite shapes a 3x3-ring fixture
  with an empty center so a real multi-span row is exercised.
- **Gotcha (live-fixture work):** console-`create_entity` resources have
  `unit_number == nil` (probed 2026-12-13) — fixtures must be tracked and
  destroyed **by position**, not unit number. Both #737 fixtures now clean up
  on the success path too (verified 0 iron residue after the run).