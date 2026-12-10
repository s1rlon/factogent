# Plan: Observe entity ports + footprint

**GitHub issue:** [#363](https://github.com/s1rlon/factogent/issues/363)  
**Folded in same feature PR:** [#354](https://github.com/s1rlon/factogent/issues/354) (`tile_width` / `tile_height` on observe + `get_item`)  
**Stack:** after (or parallel to) [`366-orphan-fow-inspect-terrain.md`](366-orphan-fow-inspect-terrain.md) — **different code surface**; do **not** merge into the FoW/`inspect_terrain` feature PR.  
**After merge tip at plan write:** `47ac929` on `main`

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| [#253](https://github.com/s1rlon/factogent/issues/253) | Current sole **`active-plan`** (recipe write). Leave it. |
| [#366](https://github.com/s1rlon/factogent/issues/366) | Next sequenced visibility enabler (FoW + terrain). |
| **#363 (this plan)** | Observe-row enrichment. Label **`parallel`** stays valid — may audit/implement alongside #366 after both have SIGNOFF. When PM wants a single critical path, sequence **after** #366 ships. Do **not** steal `active-plan` from #253/#366 without PM retarget. |

## Goal

Extend **`observe` entity detail rows** so agents see **orientation-aware ports** (direction + mirroring/flips, miner drop, inserter from→to, fluid boxes) and **footprint** (`tile_width` / `tile_height`), plus the same footprint on **`get_item`** when `place_result` is set. Done means agents stop guessing drill dumps, inserter handoffs, fluid faces, and 3×3-for-everything clearance. **Agents do not merge.**

## Why fold #354 here

Both Issues enrich the same `observe_common.entity_row` surface (and #354 also touches `get_item`). #363 already invites footprint in the same plan PR; #354’s comment agrees. One reviewable observe-row PR beats two serial churns on the same helper. Expected size ≪ 500 lines net.

## Today on `main` (`47ac929`)

| Surface | Today |
|---|---|
| [`observe_common.entity_row`](../../factorio-api/mod/factogent-api/observe_common.lua) | `{name, type, position, ghost, ghost_name?, force?, health_ratio?, status?}` — **no** direction/mirroring, drop/pickup, fluids, footprint |
| `observe_counts` | Aggregates only — **leave unchanged** |
| [`get_item` / `build_item_row`](../../factorio-api/mod/factogent-api/item.lua) | `place_result` + `place_cost` — **no** footprint |
| [`world-state` `EntityRef`](../../world-state/models.py) | Mirrors today’s row fields — extend parsers for new optional keys |
| Skills | Burner/inserter prose invents offsets and “assemblers are typically 3×3” |

## Contract (binding)

Keep payloads compact on **detail rows only**. Prefer **live engine values** over hardcoded prototype offset tables. Ports move with **`direction` + `mirroring` together**.

### Orientation (required when meaningful)

| Field | Source | Notes |
|---|---|---|
| `direction` | `LuaEntity.direction` → Factorio **2.1 string name** (same enum as `place`) | Omit when entity has no meaningful facing (`supports_direction == false` or equivalent) |
| `mirroring` | `LuaEntity.mirroring` (boolean) | Required flip SoT — not optional nicety |

Do **not** invent a parallel H/V boolean pair unless live proves `mirroring` insufficient.

### Miner / drill output (when applicable)

| Field | Source | Notes |
|---|---|---|
| `drop_position` | `LuaEntity.drop_position` | `{x,y}` world coords; omit when entity has no drop target |

### Inserter pickup → drop (when applicable)

| Field | Source | Notes |
|---|---|---|
| `pickup_position` | `LuaEntity.pickup_position` | **from** |
| `drop_position` | `LuaEntity.drop_position` | **to** |

Live values after direction/mirroring. Prefer this one pair (no duplicate `from`/`to` aliases). Optional `pickup_target` / `drop_target` names only if cheap. Omit on non-inserters.

### Fluid-box summary (when applicable)

Compact array; omit when no fluidboxes. Per entry (rename OK):

| Key | Meaning |
|---|---|
| `index` and/or `name` | Stable identity if available |
| `production_type` | Factorio vocabulary: `input` / `output` / `input-output` (pick engine’s names) |
| `position` | Connection in **world** space after direction + mirroring (prefer position over prototype-north) |
| `name` + `amount` (optional) | Current fluid in that box if cheap |

Do **not** dump pipe graphics prototypes.

### Footprint (#354)

| Field | Source | Notes |
|---|---|---|
| `tile_width` / `tile_height` | `LuaEntityPrototype` integers (Factorio 2.1) | Primary agent fields — **not** raw `collision_box` alone |

Attach:

1. **`observe` entity rows** — from `ent.prototype` (ghosts: prototype of `ghost_name` / ghost entity when available).
2. **`get_item` when `place_result` is set** — from place_result entity prototype; omit dims when no place_result.

Optional compact `collision_box` only if implementor needs fractional clearance — **never** instead of tile dims.

### Ghosts

Use ghost entity direction/mirroring / prototype ports when the engine exposes them; omit fields that are unavailable rather than inventing.

## In scope

- Mod `entity_row` fields above + `get_item` footprint; MCP schema/docs; `world-state` `EntityRef` + parse (optional keys; do not break old fixtures).
- Mod patch version bump; Offline CI asserts:
  - burner drill `drop_position` moves with facing
  - inserter pickup/drop swap correctly under rotate/flip (place at known facings; mirroring case if fixture allows)
  - assembler fluid faces differ under `mirroring` when easy to fixture
  - observe echoes `place.direction` string names
  - burner drill / stone furnace ≠ assembler-1 footprint; assembler-1 = 3×3
- Skills/docs: read live ports/orientation/footprint from `observe` / `get_item` instead of hardcoding tile offsets / “assume 3×3” (`inserter-mechanics`, burner drill skills, `craft-place-crafting-machine`, etc.).

## Out of scope

- Post-place **rotate** / **flip** write tools ([#254](https://github.com/s1rlon/factogent/issues/254) — grow flip writes there if rotate lands without them).
- New MCP tool for ports/footprint (rows carry this).
- `observe_counts` aggregates.
- New pickup/collect verb (drill piles → `mine`).
- Blueprint stamps ([#96](https://github.com/s1rlon/factogent/issues/96)).
- Deep machine status / recipe config ([#136](https://github.com/s1rlon/factogent/issues/136), [#253](https://github.com/s1rlon/factogent/issues/253)).
- Inserter filter / stack-size / circuit control.
- FoW / `inspect_terrain` / `find_nearest` (other Issues).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Extend `observe_common.entity_row` (orientation, ports, fluids, footprint); extend `get_item` placeable rows with footprint; bump mod patch.
3. MCP docs/schema notes + `world-state` optional fields/tests.
4. Offline asserts for known vanilla entities; Offline CI green.
5. Update skills/instructions that hardcode sizes or port offsets.
6. Staging Decision/Why for PM backport; open `feat:` PR referencing #363 and #354; different-agent review; consultant merges; close both Issues.

## Done when

- [ ] `observe` entity rows include `direction` **and** `mirroring` when meaningful.
- [ ] Mining drills (at least burner) expose live `drop_position`.
- [ ] Inserters expose live pickup → drop world positions consistent with direction/flips.
- [ ] Assemblers (and similar fluid entities in scope) expose orientation-aware fluid-box summary with input vs output and fluid when present.
- [ ] `observe` rows and `get_item` (with `place_result`) include `tile_width` / `tile_height`.
- [ ] Skills/docs stop assuming 3×3 / hardcoded port offsets for covered entities.
- [ ] Offline CI green; PR reviewably small; auditor **`SIGNOFF`** before coding.

## Risks / open questions

1. **Fluid-box API shape** varies by entity — keep the array sparse and omit unknowns; do not block the PR on every fluid machine in Space Age.
2. **Mirroring fixtures** may need a place path that sets `mirroring` — if live place cannot set flip yet (#254), offline may assert field presence/`false` and document live flip assert as follow-up once write exists.
3. **Payload growth** — detail pages already paginate; still omit N/A fields; do not put ports on `observe_counts`.
4. **Issue Project Status `Todo`:** PM/consultant flip when convenient; Cloud often lacks Projects write.

## Related

- Rotate write: [#254](https://github.com/s1rlon/factogent/issues/254).
- Footprint filing: [#354](https://github.com/s1rlon/factogent/issues/354).
- FoW + terrain (prior stack): [#366](https://github.com/s1rlon/factogent/issues/366) / [`366-orphan-fow-inspect-terrain.md`](366-orphan-fow-inspect-terrain.md).
- Place direction enum: [#197](https://github.com/s1rlon/factogent/issues/197).

## Durable why (staged for PM backport)

See [`docs/staging-observe-entity-ports-footprint.md`](../staging-observe-entity-ports-footprint.md) (indexed from [`docs/memory.md`](../memory.md)). PM backports after the feature merges; amend staging if field names change at implement.
