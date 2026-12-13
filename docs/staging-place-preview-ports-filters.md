# Staging: place_preview snapped bounds, projected ports, and cover_tile/drop_at filters — #733 decisions

**Intended ai-memory path:** `decisions/place-preview-ports-filters.md` (new page; complements
`decisions/observe-live-port-targets.md` and `decisions/script-placed-entity-links.md`).
**Origin:** plan [#733](https://github.com/s1rlon/factogent/issues/733) — plan PR
[#739](https://github.com/s1rlon/factogent/pull/739) (auditor signoff: Tree verdict PASS /
Plan signoff SIGNOFF + amendments 1–4). Staged by the implementor session (git-only) for PM backport.

## Decision

`place_preview` projects **pre-placement geometry charted-only**: snapped build centre, world
`bounding_box`, cardinal projected ports (`drop_position`/`would_drop_on`,
`pickup_position`/`would_pickup_from`, `fluid_ports`), drill `would_cover_resources`, plus
`cover_tile` / `drop_at` scan filters. Geometry helpers are **extended in
`placeable_orientation.lua`** (snap/rotate/world-box/`vector_to_place_result`) — never forked —
and `would_*` refs **reuse the #732 `entity_link_ref` shape** via the exported shared
`observe_entity_detail.entity_link_ref` (no parallel pcall chain).

## Why

- Pre-placement spatial certainty is the agent's blind spot: `place` success returns snapped
  `position`/ports only **after** the write; `observe` only sees placed entities. `place_preview`
  is the read-only moment to answer "will this cover the drill's drop tile / catch the ore /
  line up the inserter?" before spending inventory or reach.
- **FoW honesty (aligns #66):** every projection gate runs `agent.is_chunk_explored` **before**
  engine queries — candidate chunk, each port tile chunk, and per-resource-entity. Uncharted →
  fields omitted (no fog oracle). `would_*` skip moving/non-static/non-collector types
  (`unit`/`car`/`spider-vehicle`/`character`/`item-entity`/`resource`/`corpse`/`decorative`/
  turrets-in-ammo/landmines/ghosts) so charted map-fog never leaks moving units.
- **Payload bounds:** `HIT_CAP=20` / `MAX_RADIUS=16` intact; cheap pure-Lua filters +
  `can_place_entity` run first, nearest-first sort, and surface `would_*` lookups run **only on
  the final ≤20 rows** (a 33×33×4 sweep must not trigger thousands of `find_entities_filtered`).
- **Engine facts verified live (Factorio 2.1.25, QA seed `1111111111`, probes before coding):**
  even-dim snapping is round-to-nearest-integer (`floor(v+0.5)`), odd-dim is `floor(v)+0.5`,
  matching `create_entity` placement across 8 prototype/offset probes (2×2 burner drill, 1×1
  furnace/inserter/belt/pipe, 3×3 assembler/electric drill); `vector_to_place_result` /
  `inserter_*_position` Vectors may expose `[1]/[2]` instead of `.x/.y` (the existing `map_xy`
  handles both); `get_mining_drill_radius()` dot-call works (burner 0.99, electric 2.49);
  `find_entities_filtered{position=…}` matches **same-tile** entities (drop tile centers are not
  entity centers — exact-position matching would always miss); drill `drop_position` is an
  arbitrary offset (e.g. `(11.652, 28.703)`), so live assertions compare **tile floors** or
  float-equal projections, never tile-center assumptions.
- **#732 corruption guard carries over:** no `update_connections()` anywhere in `place_preview`
  (offline guard added next to the `place.lua` one); live drill tests assert projected
  `drop_position` against placed `entity.drop_position` **geometry** — never lazy `drop_target`
  links — and use `_nearest_placeable_ore` (2.1 `require_resources_to_place`).
- **Single-point filter semantics:** with `cover_tile`/`drop_at`, the single candidate's sparse
  projection fields are emitted only when its geometry matches (scan filters candidates
  instead). Malformed filter args → `bad arguments` (mod-side validation; MCP schema mirrors).

## Consequences

- `place_preview` charted rows carry `snapped_position`/`bounding_box` + sparse ports; scan
  `valid[].x, y` are now the **snapped build centres** (pass straight to `place`). Skills/docs
  updated in the same PR (`setup-mining-drill`, `inserter-mechanics`,
  `coordinates-and-terrain`, `docs/factorio-api.md`, `factorio-mcp/README.md`).
- `placeable_orientation.lua` exports `rotate_offset`/`snap_position`/`world_bounding_box`/
  `drill_drop_offset`; `observe_entity_detail.lua` exports `entity_link_ref`. Future port
  surfaces (e.g. blueprint/mirror previews) extend these helpers — no forking.
- Version pins bumped together per plan §5 (mod 0.3.75 / MCP 0.3.74, above main's 0.3.74/0.3.73).