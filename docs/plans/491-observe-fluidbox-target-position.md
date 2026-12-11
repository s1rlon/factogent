# Plan: Observe fluidboxes expose `target_position` (abut / pipe tile)

**GitHub issue:** [#491](https://github.com/s1rlon/factogent/issues/491)  
**After merge tip at plan author:** [#487](https://github.com/s1rlon/factogent/pull/487) @ `b796ab9` on `main`  
**Evidence:** QA steam-power friction (seed `284042001`) — Library `docs/steam-power-mcp-friction.md`; Issue body RCON vs MCP table.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#464](https://github.com/s1rlon/factogent/issues/464) | Current sole **`active-plan`** (Tier 4 Nauvis-exit milestones). **Leave it.** |
| **#491 (this plan)** | Play-blocking MCP gap for steam piping. Label **`parallel`**. May audit / implement after `SIGNOFF` without occupying `active-plan`. Do **not** steal `active-plan` from #464. |
| [#492](https://github.com/s1rlon/factogent/issues/492) | Sibling — live fluidbox **neighbours** / topology. **Out of this PR.** |
| [#493](https://github.com/s1rlon/factogent/issues/493) | Skill text still steers onto port `position` tiles. **Ship with this feature PR** (Player skills below). |
| [#495](https://github.com/s1rlon/factogent/issues/495) | Pipe adjacency + water/steam isolation skill prose. **After #491** (separate skill Issue/PR); do not expand this slice into mixing/adjacency tutorial. |

## Goal

Extend **`observe` detail `fluidboxes[]` rows** so each pipe connection that already emits world **`position`** also emits engine **`target_position`** — the abut / placeable pipe tile outside the machine footprint. Done means agents (and skills) can `place` / `place_preview` pipes on the correct tiles for boilers, offshore pumps, steam engines, and other fluid machines without guessing offsets or thrashing on `cannot place` / `placeable: false` inside the footprint. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`b796ab9`)

| Surface | Today |
|---|---|
| [`observe_entity_detail.lua` `fluidbox_summary`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | Maps `conn.position` only from `ent.get_fluid_box_pipe_connections(i)`; **omits** `conn.target_position` |
| MCP `observe` rows | Sparse `fluidboxes[]`: `index`, optional `production_type`, world `position`, optional fluid `name`/`amount` |
| [`world-state` `FluidBoxRef`](../../world-state/models.py) | Same optional keys; no `target_position` |
| Docs | [`docs/factorio-api.md`](../factorio-api.md) fluidboxes list matches above |
| Skills | `power-poles-and-steam` / `fluid-pipe-networks` say connect along live fluidbox **port positions** — matches today’s MCP but steers onto unplaceable footprint tiles ([#493](https://github.com/s1rlon/factogent/issues/493)) |

### Proven gap (QA / RCON)

North-facing boiler (seed `284042001`): MCP/RCON connection `position` sits **inside** the boiler footprint; RCON `target_position` is the abut tile (`place`/`place_preview` succeed there). Same pattern for `offshore-pump` land outlet (`position` on pump vs land `target_position`).

## Contract (binding)

Keep the existing sparse row shape. **Additive only** — do not rename or drop `position`.

| Key | Meaning | Required when |
|---|---|---|
| `position` | Connection position in world space (existing; often inside machine footprint) | Already emitted when present |
| **`target_position`** | Pipe abut tile in world space from `PipeConnection.target_position` / `get_fluid_box_pipe_connections` | Emit when the engine connection object has a mappable `target_position` (`{x,y}`); **omit** when absent rather than inventing |

Rules:

1. Source of truth is live **`ent.get_fluid_box_pipe_connections(i)`** (same loop as today) — map `conn.target_position` with the existing `map_position` helper.
2. One row per connection that already emits `position` (unchanged cardinality); attach `target_position` on that same entry when available.
3. Do **not** invent offsets from `tile_width` / facing tables when the engine omits the field.
4. Do **not** dump full pipe-connection prototypes, neighbour owners, or fluid temperature here ([#492](https://github.com/s1rlon/factogent/issues/492), [#381](https://github.com/s1rlon/factogent/issues/381) stay separate).
5. `observe_counts` stays unchanged (no fluidboxes).
6. Bump `factogent-api` patch; keep shared MCP/mod version pins.

## In scope

- Mod: `fluidbox_summary` emits optional `target_position` per connection row; patch bump.
- `world-state`: optional `FluidBoxRef.target_position` + parse + unittest fixture coverage.
- Docs: `docs/factorio-api.md`, `factorio-mcp/README.md` (and any schema/description strings that enumerate fluidbox keys).
- Offline CI asserts that detail Lua / docs mention `target_position` (extend existing fluidboxes guards in `factorio-mcp/test_offline.py`); parse round-trip in `world-state/test_world_state.py`.
- **Player skills** for port-vs-abut (#493) in the **same** implement PR (see below).
- Short staging Decision/Why for PM backport ([`docs/staging-observe-fluidbox-target-position.md`](../staging-observe-fluidbox-target-position.md)).

Expected size: small (≪ 500 lines) — one Lua helper change, model/parse/docs, two skill files, tests.

## Out of scope

- Live fluid **neighbours** / owner graph ([#492](https://github.com/s1rlon/factogent/issues/492)).
- Fluid **temperature** on rows ([#381](https://github.com/s1rlon/factogent/issues/381)).
- Opaque `cannot place` / placeable=false taxonomy ([#369](https://github.com/s1rlon/factogent/issues/369) / [#472](https://github.com/s1rlon/factogent/issues/472) OOS).
- Broader pipe-adjacency / water-vs-steam isolation skill rewrite ([#495](https://github.com/s1rlon/factogent/issues/495)) — follow-up after this lands.
- New MCP tool; `observe_counts` growth; blueprint stamps; rotate/flip writes.

## Player skills

**Required** (MCP observe surface + steam/pipe how).

| Skill | Change in **this** feature PR |
|---|---|
| `skill-library/power-poles-and-steam/SKILL.md` | How-only: pipe to boiler / pump / engine using live fluidbox **`target_position`** (abut tile) for `place` / `place_preview`; keep `position` as port identity inside the footprint — **not** the pipe tile. Closes the #493 wrong-instructions gap for steam coast. |
| `skill-library/fluid-pipe-networks/SKILL.md` | How-only: ports-first step reads `position` **and** `target_position` when present; place pipe segments on **`target_position`** (or orthogonal adjacency from that abut), never assume port `position` is placeable. |

Rules: how-only; surface-agnostic shared mechanics; no goal/strategy. Allowlist / README only if paths already registered (no new skill IDs).

**Same implement PR** ships the two skill edits above and may close **#493** with **#491**.

**Named follow-up (not this PR):** [#495](https://github.com/s1rlon/factogent/issues/495) — orthogonal adjacency + water/steam network isolation prose (after or immediately after #491 merges; optional separate plan). Do **not** wait on #495 to ship `target_position`.

## Steps

1. Land this plan file (`docs:` PR); label `#491` **`parallel`**; Status **`Todo`** when Projects write works (else PM). Hand to auditor. **No feature coding** in the planning session.
2. After auditor **`Plan signoff: SIGNOFF`**, implementor branches from tip `main`.
3. Extend `fluidbox_summary` to map `conn.target_position`; bump mod patch; update `FluidBoxRef` / parse / docs / offline asserts.
4. Update `power-poles-and-steam` + `fluid-pipe-networks` per Player skills; keep how-only.
5. Offline CI green; open small `feat:` PR referencing #491 (+ #493); different-agent review; consultant merges; close Issues when shipped.

## Done when

- [ ] `observe` fluidbox connection rows that expose `position` also expose `target_position` when the engine provides it (omit when absent).
- [ ] `world-state` parses optional `target_position`; docs list the field.
- [ ] Offline CI green (Lua/docs guards + parse tests) — prefer CI over hand-rerun discovers.
- [ ] Skills teach abut/`target_position` for pipe place (not port `position` as the pipe tile); #493 addressed in-PR or explicitly still open only if auditor narrows scope.
- [ ] #492 / #381 / #495 / opaque place errors remain untouched.
- [ ] Auditor **`SIGNOFF`** consumed before coding; agents do not merge.

## Risks / open questions

1. **Engine omit cases** — some connections or entity types may lack `target_position`; omit the key (sparse contract). Do not block the PR on every Space Age fluid machine.
2. **Skill timing** — shipping #493 with #491 avoids a window where MCP is fixed but skills still thrash; if auditor prefers skills-only follow-up, name #493 as the sole skill PR and keep a one-line “prefer `target_position` when present” note in MCP docs until then (default remains **same PR**).
3. **Payload noise** — pipe entities already emit multiple cardinal connection rows; adding `target_position` does not change cardinality (row-shape nit from QA friction stays OOS).
4. **Issue Status `Todo`:** Cloud often lacks Projects write — PM/consultant flips Backlog → Todo if needed.

## Related

- Neighbours: [#492](https://github.com/s1rlon/factogent/issues/492)
- Skills port-vs-tile: [#493](https://github.com/s1rlon/factogent/issues/493) (with this PR)
- Skills adjacency / isolation: [#495](https://github.com/s1rlon/factogent/issues/495) (after)
- Temperature: [#381](https://github.com/s1rlon/factogent/issues/381)
- Prior fluidbox contract: [#363](https://github.com/s1rlon/factogent/issues/363) / [`363-observe-entity-ports-footprint.md`](363-observe-entity-ports-footprint.md)
- Steam thrash context: [#484](https://github.com/s1rlon/factogent/issues/484), [#486](https://github.com/s1rlon/factogent/issues/486)

## Durable why (staged for PM backport)

See [`docs/staging-observe-fluidbox-target-position.md`](../staging-observe-fluidbox-target-position.md). PM backports after the feature merges.
