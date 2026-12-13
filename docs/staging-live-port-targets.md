# Staging: live port targets on observe + place/rotate/flip metadata

**Status: INGESTED 2026-12-13** → ai-memory `decisions/observe-live-port-targets.md` (delivery scope). Safe to delete in a later docs PR; body preserved there as the record.

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/`
(intended path: `decisions/observe-live-port-targets.md`). Plan:
[`plans/732-live-port-targets-and-place-metadata.md`](plans/732-live-port-targets-and-place-metadata.md).
Issue: [#732](https://github.com/s1rlon/factogent/issues/732).

## Decision

1. Enrich live **`observe` detail rows** with engine-computed links:
   `drop_target` / `pickup_target` (compact `EntityLinkRef`
   `{unit_number?, name, position}`), `drop_target_kind` (`"entity"` |
   `"ground"` — explicit ground-spill so a missing key never reads as "not a
   drill"), belt-family `belt_neighbours {inputs?, outputs?}`, and fluidbox
   connection `target` (2.1 `PipeConnection.target` is `LuaEntity?` directly).
2. Emit links **only on `"visible"` chunks** (gated in
   `observe_entity_detail.enrich`, like `belt_contents`); ghosts omit every
   live link field. `observe_counts` unchanged.
3. `place` / `rotate` / `flip` payloads carry `unit_number`, world
   `bounding_box`, tile dims (place), and the same live ports/links via one
   shared `observe_entity_detail.attach_live_ports(payload, entity)` — no
   duplicated extraction. Read-only: never writes `drop_target` /
   `pickup_target`; pre-placement projection stays out (#733).

## Why

Agents did mental bounding-box math for "is this miner/inserter/belt/pipe
connected?", and every `place` forced a follow-up `observe`. The engine
already computes it — exposing engine links (not agent-side geometry)
removes the guesswork and the round-trip, matching the sparse/omit
enrichment convention (#363 / #491 / #583).

## Consequences

- Keep `EntityLinkRef` strictly `{unit_number, name, position}` so dense
  belt pages stay small (~55 B/link).
- `drop_target_kind="ground"` is the honest "drill spilling — needs a
  cover" signal; skills teach it (`setup-mining-drill`).
- **No `update_connections()` on place** (dropped after the live run,
  Factorio 2.1.25): it never wires links for script-placed covers
  (`drop_target` stayed nil 10+ min after a cover landed on the drill's
  drop tile), and calling it on a drill whose drop tile holds a
  script-created entity corrupted the server — every `LuaEntity` write
  method then failed `"bad self"` until restart. The plan's risk-2
  assumption ("cover placed later updates the drill's `drop_target`") is
  **disproven for the script path**; the target-first edge is an open
  planner question (#732 live run).
- 2.1 `require_resources_to_place` (default true): a mining drill can only
  be hand-placed where its mining area touches a resource — live fixtures
  must discover ore (map-tolerant), hard-coded drill coordinates only work
  on ore-nearby seeds.
- Empty belt-neighbour sides are omitted (`{}` vs `[]` hazard #592); both
  empty → field omitted.