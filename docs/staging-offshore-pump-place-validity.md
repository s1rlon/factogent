# Staging: engine-backed `place_preview` / offshore-pump place validity

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/369-offshore-pump-place-validity.md`](plans/369-offshore-pump-place-validity.md). Issue: [#369](https://github.com/s1rlon/factogent/issues/369). Enablers landed: [#376](https://github.com/s1rlon/factogent/pull/376) (#358/`inspect_terrain`), [#377](https://github.com/s1rlon/factogent/pull/377) (#363 ports), [#382](https://github.com/s1rlon/factogent/pull/382) (#367 `find_nearest`). Audit revise: [#385](https://github.com/s1rlon/factogent/issues/385) / [#386](https://github.com/s1rlon/factogent/issues/386).

## Decision

1. Ship a dedicated read-only MCP/mod tool **`place_preview`** (product rename from `can_place` in [#472](https://github.com/s1rlon/factogent/issues/472); hard rename, no alias) that dry-runs placement via `surface.can_place_entity` with **`build_check_type.manual`** (player green-box spirit), including a bounded scan and optional **cardinal** direction sweep for entities like `offshore-pump`.
2. **Charted-only for every candidate** (single-point and scan): force `player` `is_chunk_charted` before any `can_place_entity` call — never use the engine as a fog / god-view placeability oracle. Uncharted → `placeable: false` / omit from `valid` with `ok`.
3. Prefer engine validity over hardcoded water-edge / intake offset tables.
4. Keep spend-item **`place`** errors opaque for this slice; align `place`’s `can_place_entity` check type with the preview (not charted-only on `place` itself). Skills/coast prose belongs to [#375](https://github.com/s1rlon/factogent/issues/375).

## Why

- Consultant play: in-game pump ghost shows green coast boxes, but the agent only saw `cannot place` and burned time on blind probes.
- `#358` terrain finds water; `#363` ports explain facing after build — neither previews *where* a pump may be built.
- Boolean engine checks beat invented failure taxonomies that drift from vanilla.
- Preview already skips inventory and build reach; without a universal chart gate, single-point `place_preview` would be a fog peek — inconsistent with `inspect_terrain` / `find_nearest` / [#66](https://github.com/s1rlon/factogent/issues/66).

## Consequences

- Agents compose `inspect_terrain` → `place_preview` → `move`/`place` for steam coastline work.
- Preview ignores inventory and build reach; `place` still enforces both.
- Fogged single-point and fogged scan both return honest non-placeable / empty results without engine collision probes.
- `#375` remains the how-only skills fix (pump on coast, not “on water”; boiler not on pump slot).
- `#367` `find_nearest` already shipped; do not fold into `#369`.
