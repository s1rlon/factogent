# Plan: Orphan Clanker FoW chart + `inspect_terrain` MCP

**GitHub issue:** [#366](https://github.com/s1rlon/factogent/issues/366)  
**Folded in same feature PR:** [#358](https://github.com/s1rlon/factogent/issues/358) (`inspect_terrain`)  
**Blocks:** [#367](https://github.com/s1rlon/factogent/issues/367) (`find_nearest` — charted-only; GitHub **blocked by** #366)  
**After merge tip at plan write:** `47ac929` on `main` (includes plan [#253](https://github.com/s1rlon/factogent/issues/253) / [#362](https://github.com/s1rlon/factogent/pull/362); orphan Clanker + chart-tag [#344](https://github.com/s1rlon/factogent/pull/344))

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan / stack recommendation

| Queue | Role |
|---|---|
| **[#253](https://github.com/s1rlon/factogent/issues/253)** | Keep sole **`active-plan`** until auditor SIGNOFF + implement cycle (recipe write is critical path). **Do not** steal the label for this FoW plan while #253 is mid-loop. |
| **#366 (this plan)** | **Next sequenced** play-visibility slice after #253 ships (or when PM nominates). FoW is the enabler for charted reads. |
| [#363](https://github.com/s1rlon/factogent/issues/363) / plan [`363-observe-entity-ports-footprint.md`](363-observe-entity-ports-footprint.md) | **Stacked next** observe-row enrichment (ports + [#354](https://github.com/s1rlon/factogent/issues/354) footprint). Independent code surface — may SIGNOFF/implement **in parallel** after this plan’s SIGNOFF if PM wants bandwidth; do **not** fold ports into the FoW/`inspect_terrain` feature PR. |
| [#367](https://github.com/s1rlon/factogent/issues/367) | **Blocked on #366** — plan/implement only after orphan vision→chart exists. |
| [#66](https://github.com/s1rlon/factogent/issues/66) | Observe FoW filter — complementary; consume charted chunks. This slice **produces** chart; #66 **filters** god-view peeks. |

## Goal

While the mod-owned orphan **Clanker** exists, keep force `player` chart roughly in step with vanilla character vision as it moves (join-and-watch FoW lifts; `is_chunk_charted` becomes true for explored area). On that foundation, ship MCP/mod **`inspect_terrain`** so agents can read tile/water/walkability in a bounded area **without** probing `move`. **Agents do not merge.**

## Why one PR (#366 + #358)

FoW charting is what makes “charted terrain” and later `#367 find_nearest` meaningful after spawn (tag pad ±16 once ≠ exploration). `inspect_terrain` should default to the same **charted-chunk** honesty as #66/#367 so we do not ship a god-view tile cheat ahead of observe FoW. One reviewable `feat:` PR: vision chart in the mod tick path + one new remote/MCP tool + docs/tests. Expected size ≪ 500 lines net (prefer ≪ 400); split only if auditor says oversize.

## Today on `main` (`47ac929`)

| Piece | Behavior |
|---|---|
| [`agent.sync_chart_tag`](../../factorio-api/mod/factogent-api/agent.lua) | On **first** tag place: `force.chart` ±16 then `add_chart_tag`. When tag exists: **move tag only** — **no** re-chart as Clanker walks. |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) | Throttled `maybe_sync_chart_tag` (~30 ticks) idle + walk settle `sync_chart_tag` — still tag-only after first place. |
| Observe / world-state | Entities + resources only — **no** tiles. |
| [`move.validate_goal`](../../factorio-api/mod/factogent-api/move.lua) | Uses `get_tile` + `collision_mask.layers.player` **internally**; agents only see accept/reject. |
| MCP | No `inspect_terrain`. |

## In scope

### A. Orphan vision → force chart (#366)

1. **Throttled `force.chart(surface, area)`** around orphan position while the character is valid — not only tag first-place.
2. **Defaults (binding unless live proves wrong):**
   - **Radius:** ±**64** tiles from character center (2 chunks; larger than tag pad; smaller than observe max).
   - **Throttle:** reuse ~**30** tick cadence (same spirit as `CHART_TAG_SYNC_TICKS`); **also** chart on walk settle (existing settle sync site).
   - Soft-fail / cheap: never block writes or raise tool errors if chart is slow.
3. Wire from existing `on_tick` / move-settle paths in `tick.lua` / `agent.lua` (prefer a small `maybe_chart_vision` helper next to chart-tag sync — do not conflate “move tag” with “chart vision”; when the tag already exists, vision chart must still run).
4. Docs: headless caveat — engine may defer chart *scan* when the force has **no** connected players (Rseding); join-and-watch with an observer on `player` is primary UX; verify live that `is_chunk_charted` advances after orphan walks.
5. Offline string/Lua guards (vision chart helper present; not only ±16 first-place); Offline CI green. Live/QA: walk away from spawn → chunks chart / minimap FoW lifts for force `player`.

### B. `inspect_terrain` MCP + mod (#358)

1. New mod remote + MCP tool **`inspect_terrain`** (name fixed unless audit renames).
2. Args: `x`, `y` required; optional `radius` (default **8**, max **16**); optional `surface` (default nauvis resolution via existing util). Force for charting predicate: always **`player`** (no force arg).
3. **Charted-only (binding):** for each sampled tile/chunk, omit or skip positions where `force.is_chunk_charted(surface, chunk)` is false. Do **not** return god-view water beyond fog. Uncharted-only query → compact empty/miss payload (stable shape), not an error.
4. **Compact payload** (sketch — implementor may rename keys; keep capped):
   - `center`, `radius`, `charted_tiles` (count examined that were charted)
   - `counts`: map tile-name → count (capped distinct names; drop/merge tail if needed)
   - `walkable` / `blocked` counts using the **same** player-collision spirit as `move.validate_goal` (`tile.prototype.collision_mask.layers.player` ⇒ blocked)
   - Optional `flags`: `{ water?, cliff? }` aggregates if cheap from tile name/prototype (do not invent a navmesh)
   - Optional capped `sample` (≤ **20** `{x,y,name,walkable}` rows) — not a full-radius dump
5. Reuse standable/water checks from `move.validate_goal` where helpful so probe and inspect agree.
6. MCP schema + docs (`factorio-mcp`, `docs/factorio-api.md`, architecture tool list, player/qa mentions as needed). Patch mod version bump; MCP `SERVER_INFO` bump if that package’s convention requires it for new tools.
7. Offline tests for arg clamp / charted filter plumbing / payload shape; live/QA on seed **284042001** (known water vs land) after FoW chart from orphan walk or a test `force.chart` fixture — assert water/blocked visible in charted area without `move` probes.

### Size

One `feat:` PR ≪ 500 lines. If vision + tool + docs threaten the budget, ship vision chart first and open a stacked follow-up PR for `inspect_terrain` **only after** auditor agrees — prefer keeping both here.

## Out of scope

- Requiring connected-player Clanker ([#340](https://github.com/s1rlon/factogent/issues/340)).
- Implementing [#66](https://github.com/s1rlon/factogent/issues/66) observe entity FoW filter (complementary).
- Implementing [#367](https://github.com/s1rlon/factogent/issues/367) `find_nearest` (blocked on this FoW work).
- Extending `observe` entity rows with tile fields (explicit non-goal for #358).
- Changing `move` validation (#321 shipped).
- Chart-tag chrome / rendering-chart blip fallback.
- Directed exploration / auto-path to uncharted.
- Observe ports / footprint ([#363](https://github.com/s1rlon/factogent/issues/363) / [#354](https://github.com/s1rlon/factogent/issues/354) — next stacked plan).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (and PM has nominated #366 — keep #253 `active-plan` until that wave clears).
2. Add `maybe_chart_vision` (or equivalent) ±64 / ~30-tick + walk-settle; keep chart-tag soft-fail semantics; bump `factogent-api` patch.
3. Add `inspect_terrain` Lua module + `remote` + MCP tool/constants/docs; charted-only filter; compact capped payload.
4. Offline guards/tests + Offline CI; note live FoW + terrain smoke (seed `284042001`).
5. Staging Decision/Why/Consequences for PM backport (orphan vision chart + separate terrain tool).
6. Open small PR referencing #366 and #358; different-agent review; consultant merges; close both Issues when shipped.

## Done when

- [ ] Orphan moves → force `player` chunks become charted beyond the initial tag pad (join-and-watch FoW lifts; `is_chunk_charted` true in explored area).
- [ ] Vision chart is ongoing (throttle + settle), not only first tag place; writes never depend on chart success.
- [ ] MCP/mod `inspect_terrain` returns compact tile/walkability summary for a bounded area **without** `move` probes.
- [ ] Terrain reads are **charted-chunk only** (no god-view beyond fog).
- [ ] Probe and inspect agree on walkable vs blocked for the same tiles (shared collision spirit).
- [ ] Docs + offline CI green; live notes for FoW + seed water/land; PR reviewably small.
- [ ] Auditor **`SIGNOFF`** consumed before coding; #367 remains blocked until this ships.

## Risks / open questions

1. **Headless chart deferral.** Engine may not refresh chart pixels with zero connected players. Primary UX = join-and-watch observer; headless must still make `is_chunk_charted` true for API consumers if the engine allows — verify live and document if chart API marks charted without minimap paint.
2. **Radius / throttle knobs.** ±64 / 30 ticks is the default; if live lag appears, shrink radius or stretch throttle — do not block the PR on zoom-parity perfection.
3. **#66 timing.** Charted-only on `inspect_terrain` may feel “empty” until FoW vision lands in the same PR — that is intentional. Do not weaken to god-view to make demos prettier.
4. **Issue Project Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip #366 (and #358 if desired) when convenient; sequencing SoT is labels + this plan.

## Related

- Shipped orphan + tag: [#341](https://github.com/s1rlon/factogent/issues/341) / [#344](https://github.com/s1rlon/factogent/pull/344); decision [#340](https://github.com/s1rlon/factogent/issues/340).
- Observe FoW filter: [#66](https://github.com/s1rlon/factogent/issues/66).
- `find_nearest`: [#367](https://github.com/s1rlon/factogent/issues/367) (**blocked by** #366).
- Destination reject (probe, not visibility): [#321](https://github.com/s1rlon/factogent/issues/321).
- Next stacked observe enrichment: [`363-observe-entity-ports-footprint.md`](363-observe-entity-ports-footprint.md).

## Durable why (staged for PM backport)

See [`docs/staging-orphan-fow-inspect-terrain.md`](../staging-orphan-fow-inspect-terrain.md) (indexed from [`docs/memory.md`](../memory.md)). PM backports Decision/Why/Consequences into ai-memory after the feature merges; amend staging if implementation knobs change.
