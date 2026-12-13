# Staging: place_preview snapped bounds, projected ports, cover_tile/drop_at filters — #733 decisions

**Status: INGESTED 2026-12-13** → ai-memory `decisions/place-preview-ports-filters.md` (delivery scope). Safe to delete in a later docs PR; body preserved there as the record.

**Intended ai-memory path:** `decisions/place-preview-ports-filters.md` (new page; complements
`decisions/observe-live-port-targets.md`, `decisions/script-placed-entity-links.md`).
**Origin:** plan [#733](https://github.com/s1rlon/factogent/issues/733) — plan PR
[#739](https://github.com/s1rlon/factogent/pull/739) (signoff: Tree PASS / SIGNOFF + amendments 1–4).
Staged by the implementor session (git-only) for PM backport.

## Decision

`place_preview` projects **pre-placement geometry charted-only**: snapped build centre, world
`bounding_box`, cardinal projected ports (`drop_position`/`would_drop_on`,
`pickup_position`/`would_pickup_from`, `fluid_ports`), drill `would_cover_resources`, plus
`cover_tile` / `drop_at` scan filters. Geometry helpers extended in `placeable_orientation.lua`
(snap/world-box/`vector_to_place_result`/offset quantization) — never forked; `would_*` refs
reuse the #732 `entity_link_ref` shape via exported `observe_entity_detail.entity_link_ref`.

## Why

- Pre-placement spatial certainty is the agent's blind spot: `place` returns snapped
  position/ports only **after** the write; `place_preview` answers "will this cover the
  drill's drop tile / catch the ore / line up the inserter?" read-only.
- **FoW honesty (aligns #66):** every gate runs `agent.is_chunk_explored` **before** engine
  queries — candidate chunk, port-tile chunk, per-resource-entity; uncharted → fields omitted.
  `would_*` skips moving/non-collector types (`unit`/`car`/`character`/`item-entity`/…) so
  charted map-fog never leaks moving units.
- **Bounds:** HIT_CAP=20 / MAX_RADIUS=16 intact; cheap pure-Lua filters + `can_place_entity`
  first, nearest-first sort, surface `would_*` lookups **only on the final ≤20 rows**.
- **Engine facts verified live (Factorio 2.1.25, QA seed `1111111111`):** even-dim snap
  `floor(v+0.5)`, odd `floor(v)+0.5`; Vectors may expose `[1]/[2]`;
  `find_entities_filtered{position=…}` is same-tile; **port-offset components are truncated
  toward zero to a 1/256 grid** (0.35→89/256, 1.3→332/256, 1.85→473/256, 1.2→307/256 —
  placed `drop_position` matches bit-exact), so projections must quantize
  (`placeable_orientation.engine_offset`) or exact equality drifts.
- **#732 corruption guard carries over:** no `update_connections()` (offline guard); live drill
  tests assert projected `drop_position` against placed geometry — never lazy `drop_target`
  links — via `_nearest_placeable_ore` (2.1 `require_resources_to_place`).

- **Single-point filters:** with `cover_tile`/`drop_at`, sparse projection fields emit only when
  the single candidate's geometry matches. Malformed args → `bad arguments`.

## Consequences

- Charted rows carry `snapped_position`/`bounding_box` + sparse ports; scan `valid[].x, y` are
  the **snapped build centres** (pass straight to `place`). Skills/docs updated in the same PR.
- `placeable_orientation.lua` exports `rotate_offset`/`snap_position`/`world_bounding_box`/
  `drill_drop_offset` (+ `engine_offset` quantization); `observe_entity_detail.lua` exports
  `entity_link_ref` — no forking. Pins bumped together (mod 0.3.75 / MCP 0.3.74).