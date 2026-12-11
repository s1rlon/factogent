# Plan: Observe fluidboxes expose `filter`, `flow_direction`, nested box→connections

**GitHub issue:** [#500](https://github.com/s1rlon/factogent/issues/500)  
**After merge tip at plan author:** [#502](https://github.com/s1rlon/factogent/pull/502) @ `648af6d` on `main` (`target_position` already shipped for [#491](https://github.com/s1rlon/factogent/issues/491))  
**Evidence:** Empty-boiler steam QA — Issue #500 RCON vs MCP table; Library [`docs/steam-power-mcp-friction.md`](../../docs/steam-power-mcp-friction.md) (Fluidbox I/O gap follow-up).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#464](https://github.com/s1rlon/factogent/issues/464) | Current sole **`active-plan`** (Tier 4 Nauvis-exit milestones). **Leave it.** |
| **#500 (this plan)** | Play-blocking observe gap for steam / fluid port identity. Label **`parallel`**. May audit / implement after `SIGNOFF` without occupying `active-plan`. Do **not** steal `active-plan` from #464. |
| [#491](https://github.com/s1rlon/factogent/issues/491) / [#502](https://github.com/s1rlon/factogent/pull/502) | **`target_position` shipped** — do **not** re-implement; keep emitting it under nested `connections[]`. PM may close #491 when hygiene catches up. |
| [#499](https://github.com/s1rlon/factogent/issues/499) | Sibling — **recipe-derived** expected fluid (empty assembler lube; prototype `filter` is nil). **Out of this PR.** |
| [#501](https://github.com/s1rlon/factogent/issues/501) | Sibling — post-place **rotate / flip** writes for fluid port facing. **Out of this PR** (write path; observe-only here). |
| [#492](https://github.com/s1rlon/factogent/issues/492) | Sibling — live fluidbox **neighbours** / topology. **Out of this PR.** |
| [#381](https://github.com/s1rlon/factogent/issues/381) | Temperature on rows. **Out of this PR.** |
| [#495](https://github.com/s1rlon/factogent/issues/495) | Water/steam isolation skill prose. **After #500** (separate skill Issue/PR); skills here only teach how to **read** the new fields. |

## Goal

Evolve **`observe` detail `fluidboxes[]`** so agents can tell, on an **empty** boiler (and similar fixed-filter machines), which box is water vs steam, which connections are in / out / through, and that two pipe ports sharing one `index` are **one box with two connections** — not two mystery inputs. Done means MCP matches RCON on prototype **`filter`**, per-connection **`flow_direction`**, and a clear **box → connections** shape, while keeping shipped **`target_position`** on each connection. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`648af6d`)

| Surface | Today |
|---|---|
| [`observe_entity_detail.lua` `fluidbox_summary`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | **Flat** one-row-per-connection: `index`, `position`, optional `target_position` (#491/#502), box-level `production_type` + live `name`/`amount` duplicated onto each connection row. **Omits** prototype `filter` and per-connection `flow_direction`. |
| Empty boiler MCP (Issue evidence) | Three flat rows — two `index:1` inputs + one `index:2` output — no fluid identity when dry |
| Empty boiler RCON (same entity) | Box1 `filter=water`, two `flow_direction=input-output` conns; box2 `filter=steam`, one `output` conn; `get_fluid` nil |
| [`world-state` `FluidBoxRef`](../../world-state/models.py) | Flat optional keys incl. `target_position`; no `filter` / `flow_direction` / nesting |
| Docs / skills | Document flat rows + abut `target_position`; skills still cannot distinguish water vs steam ports when empty |

### Proven gap (QA / RCON)

Isolated empty boiler ~`(10.5,-30)`: engine exposes fixed filters and connection flow directions with **no** fluid present. MCP cannot show “water through the arms, steam out the stem” without hardcoded entity knowledge. Same *class* of empty-port blindness as [#499](https://github.com/s1rlon/factogent/issues/499), but boilers prove **`get_fluid_box_prototype(i).filter` is available when the prototype locks it** — #499’s recipe-derived case stays separate.

## Contract (binding)

**Replace** the flat connection-duplicated `fluidboxes[]` list with **one object per fluid box**, each carrying optional **`connections[]`**. Breaking shape change for parsers/skills — intentional and scoped to this Issue (called out as OOS in #502).

### Box object (one per `fluids_count` index that emits)

| Key | Meaning | Required when |
|---|---|---|
| `index` | 1-based fluidbox index (existing) | Always |
| `production_type` | Box-level Factorio vocabulary (`input` / `output` / `input-output`, …) | When known (same sources as today) |
| **`filter`** | Locked / prototype expected fluid name (`water`, `steam`, …) | When `get_fluid_box_prototype(i).filter` (or equivalent string on the prototype / merged proto list) is a non-empty string — **omit** when nil/absent (**do not** invent from recipe — that is [#499](https://github.com/s1rlon/factogent/issues/499)) |
| `name` / `amount` | Live fluid in the **box** (not per connection) | When `get_fluid(i)` has a name (same sparse rules as today) |
| **`connections`** | Array of pipe-connection objects | When `get_fluid_box_pipe_connections(i)` yields ≥1 mappable connection; omit or `[]` only if the box is still reported without ports (today’s no-conn fallback) |

### Connection object (inside `connections[]`)

| Key | Meaning | Required when |
|---|---|---|
| `position` | Port / connection world position (existing) | When engine provides mappable `conn.position` |
| `target_position` | Abut / placeable pipe tile (already shipped #491/#502) | When engine provides it — **omit** when absent; do not invent |
| **`flow_direction`** | Per-connection Factorio vocabulary: `input` / `output` / `input-output` (engine string) | When `conn.flow_direction` is a non-empty string — **omit** when absent |

Rules:

1. Source of truth: live `ent.fluids_count` loop + `get_fluid_box_prototype(i)` + `get_fluid(i)` + `get_fluid_box_pipe_connections(i)` (extend today’s helper; do not hardcode boiler layout tables).
2. **`filter` is box-scoped** (once per index), not repeated only on connections. Optional cheap fallbacks `fluidbox.get_locked_fluid(i)` / `get_filter(i)` **only** when they return a string and prototype filter is nil — still **no** recipe walk (#499).
3. **`flow_direction` is connection-scoped**; keep box `production_type` (coarse) — do not drop it.
4. Preserve **`target_position`** semantics from #502 under the nested connection object.
5. Do **not** invent offsets, neighbours ([#492](https://github.com/s1rlon/factogent/issues/492)), or temperature ([#381](https://github.com/s1rlon/factogent/issues/381)).
6. `observe_counts` unchanged (no fluidboxes).
7. Bump `factogent-api` patch; keep shared MCP/mod version pins.

### Empty-boiler acceptance shape (illustrative)

```json
[
  {
    "index": 1,
    "production_type": "input",
    "filter": "water",
    "connections": [
      {"position": {"x": 9.5, "y": -29.5}, "target_position": {"x": 8.5, "y": -29.5}, "flow_direction": "input-output"},
      {"position": {"x": 11.5, "y": -29.5}, "target_position": {"x": 12.5, "y": -29.5}, "flow_direction": "input-output"}
    ]
  },
  {
    "index": 2,
    "production_type": "output",
    "filter": "steam",
    "connections": [
      {"position": {"x": 10.5, "y": -30.5}, "target_position": {"x": 10.5, "y": -31.5}, "flow_direction": "output"}
    ]
  }
]
```

(Exact abut coords follow live facing; numbers above are schematic.)

## In scope

- Mod: rewrite `fluidbox_summary` to nested box→connections; emit `filter` + `flow_direction`; keep `target_position`; patch bump (`0.3.38` → next).
- MCP: `SERVER_INFO` patch bump; observe tool / instructions text that enumerate fluidbox keys.
- `world-state`: nested model (e.g. `FluidBoxRef` + `FluidBoxConnectionRef` or equivalent), parse, fixtures for nested present/omitted/`filter`/`flow_direction`/`target_position`.
- Docs: `docs/factorio-api.md`, `factorio-mcp/README.md`, `world-state/README.md`.
- Offline CI: extend `factorio-mcp/test_offline.py` Lua/docs guards; `world-state` parse round-trips.
- **Player skills** how-only updates for the new shape/fields (below).
- Short staging Decision/Why for PM backport ([`docs/staging-observe-fluidbox-filter-flow.md`](../staging-observe-fluidbox-filter-flow.md)).

Expected size: small–medium (≪ 500 lines preferred; nesting + model/tests/skills may approach ~400–700 — keep one PR; if implementor blows past review budget, **fallback** signed by auditor: ship nested Lua + parse/docs first, skills in a same-day follow-up Issue named in the signoff — default remains **one PR**).

## Out of scope

- Recipe-expected / crafting-machine fluid when prototype `filter` is nil ([#499](https://github.com/s1rlon/factogent/issues/499)); entity `recipe` on observe; `get_item` ingredient `type`.
- Post-place rotate / flip writes ([#501](https://github.com/s1rlon/factogent/issues/501) / [#254](https://github.com/s1rlon/factogent/issues/254)).
- Live neighbours / owner graph ([#492](https://github.com/s1rlon/factogent/issues/492)).
- Fluid temperature ([#381](https://github.com/s1rlon/factogent/issues/381)).
- Re-deriving or changing `#491` abut semantics (already on `main`).
- Water/steam isolation tutorial depth ([#495](https://github.com/s1rlon/factogent/issues/495)).
- New MCP tool; `observe_counts` growth; blueprint stamps.

## Player skills

**Required** (MCP observe surface + steam/pipe how).

| Skill | Change in **this** feature PR |
|---|---|
| `skill-library/power-poles-and-steam/SKILL.md` | How-only: on empty boilers, read box **`filter`** (`water` / `steam`) and connection **`flow_direction`**; treat nested `connections[]` as ports of one box; keep piping on **`target_position`**. Do not hardcode boiler port layout. |
| `skill-library/fluid-pipe-networks/SKILL.md` | How-only: ports-first reads nested boxes — `filter` / `production_type` / per-conn `flow_direction` + `position`/`target_position`; same index = one box with many ports. Empty still omits live `name`/`amount`. |

Rules: how-only; surface-agnostic; no goal/strategy. No new skill IDs / allowlist churn unless a path moves (it should not).

**Named follow-ups (not this PR):** [#499](https://github.com/s1rlon/factogent/issues/499) (recipe fluid), [#495](https://github.com/s1rlon/factogent/issues/495) (isolation prose), [#501](https://github.com/s1rlon/factogent/issues/501) (rotate/flip after agents can *see* wrong facing).

## Steps

1. Land this plan file + staging stub (`docs:` PR); label `#500` **`parallel`**; Status **`Todo`** when Projects write works (else PM). Hand to auditor. **No feature coding** in the planning session. Do **not** take `active-plan` from #464.
2. After auditor **`Plan signoff: SIGNOFF`**, implementor branches from tip `main`.
3. Nest `fluidbox_summary`; add `filter` + `flow_direction`; bump mod/MCP pins; update `world-state` + docs + offline asserts.
4. Update `power-poles-and-steam` + `fluid-pipe-networks` per Player skills.
5. Offline CI green; open small `feat:` PR referencing #500; different-agent review; consultant merges; close #500 when shipped.

## Done when

- [ ] Empty fixed-filter machine (boiler) observe shows box-level **`filter`** for water/steam without requiring live fluid.
- [ ] Each connection that exposes engine `flow_direction` emits it; water arms vs steam stem distinguishable without entity hardcoding.
- [ ] `fluidboxes[]` is **nested** box→`connections[]` (not duplicated flat rows that look like two boxes); `target_position` still present when the engine provides it.
- [ ] `world-state` parses the nested shape; docs list `filter` / `flow_direction` / nesting.
- [ ] Offline CI green (prefer CI over hand-rerun discovers).
- [ ] Skills teach reading the new fields (how-only); #499 / #501 / #492 / #381 / #495 untouched.
- [ ] Auditor **`SIGNOFF`** consumed before coding; agents do not merge.

## Risks / open questions

1. **Breaking shape** — flat→nested breaks any client that assumed one row per connection. Bound the blast: update `world-state` + the two skills + docs in the same PR; call out in PR body.
2. **Merged crafting-machine prototypes** — today’s `production_type_of` already walks array-ish prototypes; `filter` extraction must use the same care (first non-nil string filter, or omit).
3. **#499 boundary** — if an assembler fluidbox has nil prototype filter, this PR correctly omits `filter`; do not silently close #499.
4. **Payload size** — nesting should *reduce* duplication of `name`/`amount`/`production_type`; watch pipe entities with many cardinal connections.
5. **Issue Status `Todo`:** Cloud often lacks Projects write — PM/consultant flips Backlog → Todo if needed.

## Related

- Shipped abut tile: [#491](https://github.com/s1rlon/factogent/issues/491) / [#502](https://github.com/s1rlon/factogent/pull/502) / [`491-observe-fluidbox-target-position.md`](491-observe-fluidbox-target-position.md)
- Recipe-expected fluid: [#499](https://github.com/s1rlon/factogent/issues/499)
- Rotate/flip writes: [#501](https://github.com/s1rlon/factogent/issues/501), [#254](https://github.com/s1rlon/factogent/issues/254)
- Neighbours: [#492](https://github.com/s1rlon/factogent/issues/492)
- Temperature: [#381](https://github.com/s1rlon/factogent/issues/381)
- Isolation skills: [#495](https://github.com/s1rlon/factogent/issues/495)
- Prior fluidbox contract: [#363](https://github.com/s1rlon/factogent/issues/363) / [`363-observe-entity-ports-footprint.md`](363-observe-entity-ports-footprint.md)
