# Staging: script-placed entity links — #732 live-run decision

**Status: INGESTED 2026-12-13** → ai-memory `decisions/script-placed-entity-links.md` (delivery scope). Safe to delete in a later docs PR; body preserved there as the record.

**Intended ai-memory path:** `decisions/script-placed-entity-links.md` (new page; complements the
`decisions/observe-live-port-targets.md` ingest target of [`staging-live-port-targets.md`](staging-live-port-targets.md)).
**Origin:** plan amendment for [#732](https://github.com/s1rlon/factogent/issues/732) — PR [#758](https://github.com/s1rlon/factogent/pull/758)
live-run evidence ([issuecomment-7668219706](https://github.com/s1rlon/factogent/pull/758#issuecomment-7668219706), commit `9892f33`);
plan signoff PR [#738](https://github.com/s1rlon/factogent/pull/738). Staged by the planner session (git-only) for PM backport.

## Decision

For Factorio 2.1 script-placed (`create_entity`) factories, the mod **reports only the link fields the engine
actually wired** (`drop_target`, `pickup_target`, `belt_neighbours`, fluid `conn.target` — sparse omission) and
**never calls `LuaEntity.update_connections()`** to force links. Live fixtures/tests place the target/neighbour
entity **before** the linking entity (target-first ordering) — the honest player path — but target-first alone
does **not** guarantee creation-time wiring (see Why: the engine computes drill/inserter links **lazily**).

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

**Target-first re-run (post-amendment, same seed/mod — option (b) binding):**

- Drill `drop_target` is **lazy**: even target-first (cover chest on the real drop tile *before* the drill), an
  **idle** script-placed drill stays `drop_target`-absent / `drop_target_kind="ground"` indefinitely. It wires
  only once the drill **actually starts mining** (fuel + ore): observed `drop_target=<cover>` within ~10 s of
  `status=working` + `mining_target` set. The live test asserts the honest idle behavior.
- Inserter links are **lazy too, but faster**: target-first `drop_target` wired within ~1 s of creation;
  `pickup_target` lagged (nil at +8 s in one probe, wired by ~2 min in another) — not deterministic in a short
  window, so the live test prints link state as evidence instead of asserting presence/absence.
- `belt_neighbours` `{inputs, outputs}` **is wired immediately at creation** — sub-shape **confirmed live**:
  arrays of `EntityLinkRef` `{unit_number, name, position}`; empty sides omitted (chain-head belt shows
  `outputs` only). The live test asserts it.
- Empirical port geometry (probes): 2×2 drill requested at `(x, y)` puts its footprint origin at
  `floor(x, y)` → north drop tile `(floor(x), floor(y)-1)`; a north-facing inserter's `pickup_position` is the
  tile it **faces** (north, `sy-1`), `drop_position` the tile **behind** (south, `sy+1`).

## Consequences

- `place.lua` must not call `update_connections()` (offline guard: `assertNotIn(".update_connections(", place_lua)`).
- Live link tests use target-first fixture ordering; `belt_neighbours` `{inputs, outputs}` sub-shape must be
  confirmed live or honestly deferred — never asserted verified while unobserved.
- Server corruption from `update_connections()` requires a server restart; agents are forbidden from restarting
  QA servers — file the restart with the operator/PM.
- Skills (`setup-mining-drill`, `inserter-mechanics`) teach: cover/belt before drill/inserter; verify via
  `drop_target`/`pickup_target`/`belt_neighbours` on `observe`/`place` — and expect **lazy** wiring: drill
  `drop_target` only after mining starts (fuel + ore), inserter `pickup_target` can lag minutes; never treat a
  short-window absence as broken wiring. Documented in `docs/factorio-api.md` + both skills.