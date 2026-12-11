# Plan: Actionable `place` cannot-place reasons

**GitHub issue:** [#506](https://github.com/s1rlon/factogent/issues/506)  
**After merge tip at plan author:** `1c513bf` on `main` (mod **0.3.54** / MCP **0.3.52**; #604 generate-with-FoW [#615](https://github.com/s1rlon/factogent/pull/615) + #598 place vacuum [#613](https://github.com/s1rlon/factogent/pull/613) + #605 plan [#608](https://github.com/s1rlon/factogent/pull/608)).  
**Consultant:** sole next `active-plan` after [#545](https://github.com/s1rlon/factogent/issues/545) WAI / not-planned close.  
**Related:** [#369](https://github.com/s1rlon/factogent/issues/369) / [#472](https://github.com/s1rlon/factogent/issues/472) `place_preview` (boolean + charted; product rename from `can_place`); [#468](https://github.com/s1rlon/factogent/issues/468) charted-only preview (shipped); [#575](https://github.com/s1rlon/factogent/issues/575) `blocked by entity` naming precedent; store research `internal/place-can-place-failure-reasons.md` (engine `can_place_entity` is **boolean-only**).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#506](https://github.com/s1rlon/factogent/issues/506) the sole `active-plan`.** Clear leftover `active-plan` from [#604](https://github.com/s1rlon/factogent/issues/604) (feature already on `main` via [#615](https://github.com/s1rlon/factogent/pull/615) — PM close when ready) and any other Issues. Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#506 (this plan)** | Opaque `cannot place` — classify character / terrain / occupied |
| [#545](https://github.com/s1rlon/factogent/issues/545) | **Closed WAI** (steam-engine rotate engine no-op) — not this slice |
| [#604](https://github.com/s1rlon/factogent/issues/604) | **Shipped** generate-with-FoW — board hygiene only |
| [#468](https://github.com/s1rlon/factogent/issues/468) | **Shipped** charted bookkeeping — do **not** reopen; preview fog stays `charted:false` |
| Fluid-mix / invisible fluid-port rejects | Stay fallback bare `cannot place` (engine gives no reason) — **OOS** rich fluid taxonomy |

## Goal

When MCP/mod **`place`** fails the engine `can_place_entity` / `create_entity` gate, return a **short, stable, actionable error** that distinguishes at least: **character standing on the footprint**, **terrain** (prefer **water** / **cliff** when detectable), and **occupied by another entity** — instead of collapsing everything into bare `cannot place`. Done means: agents can choose the next step (step off pad / pick land tile / mine or move clear) without blind probe-and-retry; unclassified engine rejects (fluid-mix, offshore wrong-edge, …) still fall back to bare `cannot place`; docs + skills teach the taxonomy; Offline CI + live gates prove the three named classes. **Agents do not merge.**

## Today on `main` (`1c513bf`)

| Piece | Behavior |
|---|---|
| [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) | Inventory + `build_distance` + `can_place_entity` `manual` → success (+ #598 vacuum) or opaque **`cannot place`** / `missing items` / `out of range` |
| [`place_preview.lua`](../../factorio-api/mod/factogent-api/place_preview.lua) | Charted-only boolean `placeable`; **no** failure reason field (#369 deliberately avoided invented taxonomy) |
| Engine | `LuaSurface.can_place_entity` → **boolean only** — no failed-check list / fluid-mix string |
| Skills | `coordinates-and-terrain` / `ghost-placement` already teach “stand outside footprint” but recovery still hangs on opaque `cannot place` |
| Live #506 | Character on 3×3 pad → bare fail, move off → ok; coast / occupied / live tree → same bare string |

## Contract (binding)

### 1. Heuristic classifier (required — after engine false)

`can_place_entity` stays the placeability SoT (still call it first). When it returns **false** (and when `create_entity` returns nil after a true check — same classifier), run a **deterministic local diagnose** on the predicted footprint and return the **first** matching class below. Do **not** invent engine reason codes the API does not expose.

**Predicted footprint:** entity prototype **collision** extent at `(x,y)` + resolved `direction` (reuse / share [`placeable_orientation`](../../factorio-api/mod/factogent-api/placeable_orientation.lua) box rotation or equivalent). Prefer engine area filters over hand-rolled tile grids that drift. Same spirit as #575 / #598 (collision truth).

| Priority | Condition | Error string (≤120 chars; MCP clamps) |
|---|---|---|
| 1 | Agent character (valid) **collides** with the predicted place footprint (position / `bounding_box` overlap) | **`cannot place: character on footprint`** |
| 2 | A **blocking** entity overlaps the footprint (see exclusions) | **`cannot place: occupied by <prototype>`** — first / nearest blocker `name`; truncate to fit 120 |
| 3 | Footprint tiles include water/cliff/blocked land that explains reject | Prefer **`cannot place: water`** or **`cannot place: cliff`** when tile-name flags match (same spirit as `inspect_terrain`); else **`cannot place: terrain`** |
| 4 | None of the above | **`cannot place`** (unchanged fallback) |

**Occupied exclusions (binding):** do **not** count as occupied: the agent **character**, **`item-entity` / item-on-ground** (non-blocking for `manual` place / vacuum path), **`entity-ghost` / `tile-ghost`**, and **`corpse`** (incl. tree stumps). Living **trees**, rocks, machines, belts, poles, pipes, **do** count. If character and a machine both overlap, **character wins** (priority 1) — matches #506 pad repro.

Keep existing non-placeability errors unchanged: `bad arguments`, `unknown entity` / surface / force, `missing items`, `out of range`.

### 2. `place_preview` (same PR if cheap — preferred)

Reuse the **same** classifier helper for **single-point** charted checks when `placeable: false`: add optional per-check **`reason`** string (same fixed vocabulary **without** requiring the `cannot place:` prefix on the JSON field — e.g. `character on footprint` / `occupied by …` / `water` / `cliff` / `terrain`, or omit when unclassified). Rules:

- Uncharted → keep `charted: false`, `placeable: false`, **no** reason (fog is not a placeability class).
- Scan (`radius` > 0) → **omit** reasons (keep `valid[]` small).
- Preview stays **read-only**; still no items/reach gate.

If the helper churns preview too much for one reviewable PR, ship **place-only** and name a follow-up Issue for preview `reason` — prefer same PR.

### 3. Docs / versions

- Document the taxonomy in [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) / tool description: bare `cannot place` = unclassified; named suffixes are actionable.
- Product preview name stays **`place_preview`** (retired `can_place` only as migration).
- Patch-bump `factogent-api` **0.3.54 → 0.3.55** and MCP `SERVER_INFO` **0.3.52 → 0.3.53** (or tip-at-implement +1); follow shared pin convention.

## In scope

1. Mod classifier helper + wire into `place` (and preferred `place_preview` single-point); patch bumps.
2. Docs/README/MCP prose for the new strings; Offline CI Lua/docs/string guards (≤120; priority order; exclusions).
3. Live / `FACTOGENT_LIVE` (seed **284042001** preferred):
   - Character on furnace/lab/AM1 footprint → **`cannot place: character on footprint`**; after `move` clear → place ok (or preview green).
   - Aim into water / coast invalid → **`water`** / **`terrain`** (map-tolerant exact suffix).
   - Aim overlapping an existing machine / live tree → **`occupied by <name>`**.
   - Control: clear pad off-character → success unchanged; `missing items` / `out of range` unchanged.
4. **Player skills** — same implement PR (below).
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Engine-level reason API / fluid-mixing specific strings / offshore “not water edge” / wrong-facing taxonomy beyond fallback `cannot place`.
- Changing `can_place_entity` check type, spend-item rules, vacuum (#598), or charted-only preview fog policy (#468).
- Auto-move-off-footprint / auto-clear blockers on `place`.
- Rewriting historical plans that said “no invented preview taxonomy” beyond this Issue’s deliberate override for actionable place failures.
- Closing #604 / board Status writes the planner cannot perform — note only.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Errors table: split opaque `cannot place` into the three classes + fallback; recovery = step off pad / `inspect_terrain` / `observe`+mine or re-aim; keep stand-outside-footprint how. |
| [`ghost-placement`](../../skill-library/ghost-placement/SKILL.md) | Same taxonomy; preview optional `reason` if shipped; green ≠ success still. |
| Place-touching craft/build skills (`craft-place-crafting-machine`, `steel-and-furnaces`, `power-poles-and-steam`, …) | One-liner errors-table touch **only** where they list bare `cannot place` as the sole recovery — point at the new strings / coordinates skill. Do not rewrite full loops. |

Update `skill-library/README.md` only if a one-liner requires it. No allowlist churn.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Add shared diagnose helper (predicted collision + character / occupied / terrain checks); call from `place` on engine false / create nil; optionally from `place_preview` single-point.
3. Patch-bump mod + MCP; docs/README/tool copy; Offline CI guards.
4. Update skills listed above.
5. Live/smoke cases for character / terrain / occupied (+ controls).
6. Open small `fix:` PR referencing #506; different-agent review; consultant merges.

## Done when

- [ ] Character-on-footprint place fail → **`cannot place: character on footprint`**; stepping off allows success.
- [ ] Terrain reject → **`water`** / **`cliff`** / **`terrain`** suffix as specified; occupied → **`occupied by <name>`**.
- [ ] Unclassified engine rejects still **`cannot place`**; `missing items` / `out of range` unchanged.
- [ ] Preview: either single-point `reason` shipped or a named follow-up Issue exists; uncharted still reason-less.
- [ ] Skills teach the taxonomy; Offline CI green; live/smoke recorded; PR ≪ 400 lines net.
- [ ] Issue **#506** sole **`active-plan`**; auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Heuristic ≠ engine:** Classifier can mis-label (e.g. fluid-mix near a pipe looks “occupied”). Prefer under-claim → fallback bare `cannot place` over wrong actionable advice. Live-tune exclusions if ghosts/stumps false-positive.
- **Box prediction:** Multi-tile / rotated / 16-way entities — use the same orientation helpers as `get_item`/`observe`; if non-cardinal boxes are north-reference only today, document and prefer cardinal live fixtures in tests.
- **String churn:** Keep the `cannot place:` prefix so existing skill greps still match; suffixes are the new signal.
- **Issue Status / close #604:** Planner labeled `active-plan` via App token; Projects **Todo** / closing shipped #604 may need PM/consultant.

## Durable why (staged for PM backport)

See [`docs/staging-place-cannot-place-reasons.md`](../staging-place-cannot-place-reasons.md).
