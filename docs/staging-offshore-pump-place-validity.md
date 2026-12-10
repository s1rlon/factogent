# Staging: engine-backed `can_place` / offshore-pump place validity

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/369-offshore-pump-place-validity.md`](plans/369-offshore-pump-place-validity.md). Issue: [#369](https://github.com/s1rlon/factogent/issues/369). Enablers landed: [#376](https://github.com/s1rlon/factogent/pull/376) (#358/`inspect_terrain`), [#377](https://github.com/s1rlon/factogent/pull/377) (#363 ports).

## Decision

1. Ship a dedicated read-only MCP/mod tool **`can_place`** that dry-runs placement via `surface.can_place_entity` with **`build_check_type.manual`** (player green-box spirit), including a bounded charted scan and optional **cardinal** direction sweep for entities like `offshore-pump`.
2. Prefer engine validity over hardcoded water-edge / intake offset tables.
3. Keep spend-item **`place`** errors opaque for this slice; align `place`’s `can_place_entity` check type with the preview. Skills/coast prose belongs to [#375](https://github.com/s1rlon/factogent/issues/375).

## Why

- Consultant play: in-game pump ghost shows green coast boxes, but the agent only saw `cannot place` and burned time on blind probes.
- `#358` terrain finds water; `#363` ports explain facing after build — neither previews *where* a pump may be built.
- Boolean engine checks beat invented failure taxonomies that drift from vanilla.

## Consequences

- Agents compose `inspect_terrain` → `can_place` → `move`/`place` for steam coastline work.
- Preview ignores inventory and build reach; `place` still enforces both.
- `#375` remains the how-only skills fix (pump on coast, not “on water”; boiler not on pump slot).
- `#367` `find_nearest` stays a separate charted-search slice; do not fold into `#369`.
