# Staging: script-placed entity links — #732 live-run decision

**Intended ai-memory path:** `decisions/script-placed-entity-links.md` (new page; complements the
`decisions/observe-live-port-targets.md` ingest target of [`staging-live-port-targets.md`](staging-live-port-targets.md)).
**Origin:** plan amendment for [#732](https://github.com/s1rlon/factogent/issues/732) — PR [#758](https://github.com/s1rlon/factogent/pull/758)
live-run evidence ([issuecomment-7668219706](https://github.com/s1rlon/factogent/pull/758#issuecomment-7668219706), commit `9892f33`);
plan signoff PR [#738](https://github.com/s1rlon/factogent/pull/738). Staged by the planner session (git-only) for PM backport.

## Decision

For Factorio 2.1 script-placed (`create_entity`) factories, the mod **reports only the link fields the engine
actually wired** (`drop_target`, `pickup_target`, `belt_neighbours`, fluid `conn.target` — sparse omission) and
**never calls `LuaEntity.update_connections()`** to force links. Live fixtures/tests place the target/neighbour
entity **before** the linking entity (target-first ordering), because the engine does not wire links for
neighbour entities created later on an existing script-placed entity.

## Why

Live evidence (Factorio 2.1.25, mod 0.3.74, QA seed `1111111111`):

- `update_connections()` on a drill whose drop tile holds a script-created entity **corrupts the server** —
  every `LuaEntity` write method (`destroy`, `mine`, all forces, incl. freshly created entities) then fails
  `"bad self"` persistently until restart.
- The engine never wired drop/pickup links for a script-placed cover: `drop_target` stayed nil 10+ min /
  thousands of ticks after a chest landed on the drill's drop tile. The plan's original assumption
  ("cover placed later updates `drop_target`; `update_connections()` as fallback") is **disproven for the
  script path**.
- The `place` tool's manual gate (`can_place_entity(build_check_type=manual)`) is the honest player-path check;
  the player path computes links at placement, so target-first ordering is the hypothesis the live re-run must
  confirm — not a pre-asserted fact. If it fails, docs/skills document the script-placement limitation
  honestly instead of asserting links exist.
- 2.1 `require_resources_to_place` (default `true`): drills can only be hand-placed touching ore; live drill
  fixtures must discover ore (`_nearest_placeable_ore`, map-tolerant) — hard-coded drill coordinates only work
  on ore-nearby seeds.

## Consequences

- `place.lua` must not call `update_connections()` (offline guard: `assertNotIn(".update_connections(", place_lua)`).
- Live link tests use target-first fixture ordering; `belt_neighbours` `{inputs, outputs}` sub-shape must be
  confirmed live or honestly deferred — never asserted verified while unobserved.
- Server corruption from `update_connections()` requires a server restart; agents are forbidden from restarting
  QA servers — file the restart with the operator/PM.
- Skills (`setup-mining-drill`, `inserter-mechanics`) teach: cover/belt before drill/inserter; verify via
  `drop_target`/`pickup_target`/`belt_neighbours` on `observe`/`place`.