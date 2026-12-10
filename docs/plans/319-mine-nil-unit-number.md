# Plan: Mine tick re-resolve for nil `unit_number`

**GitHub issue:** [#319](https://github.com/s1rlon/factogent/issues/319)  
**After merge:** [#329](https://github.com/s1rlon/factogent/pull/329) @ `e4e28b2` (`main` tip at plan time — move destination validation). Related diagnosis: code verify + [#319](https://github.com/s1rlon/factogent/issues/319) coordinator comment (`unit_number` nil on Factorio 2.1.25 for resource / tree / item-on-ground).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Restore honest hand-`mine` for **resources, trees, and item-on-ground** by fixing per-tick target identity when `LuaEntity.unit_number` is **nil**. After this slice, a reachable ground pile (drill drop) and bare ore / tree targets keep mining through the duration window and land loot in character main — **not** a new pickup MCP verb. **Agents do not merge.**

## Today on `main`

| Piece | Behavior |
|---|---|
| [`mine.find_mine_target`](../../factorio-api/mod/factogent-api/mine.lua) | Selects nearest mineable / `resource` (includes trees + item-on-ground when minable) within `MINE_RADIUS` |
| [`mine.start_mining_job`](../../factorio-api/mod/factogent-api/mine.lua) | Sets `mining_state`; stores `job.unit_number = target.unit_number` (often **nil** on 2.1.25 for these classes) |
| [`mine.find_job_target`](../../factorio-api/mod/factogent-api/mine.lua) | **Early-returns nil** when `job.unit_number == nil` (“never blind `job.position`” from [#283](https://github.com/s1rlon/factogent/pull/283) / [#198](https://github.com/s1rlon/factogent/issues/198)) |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) mine drive | Nil / invalid target → `stop_mining` + async `last_error=no resource` ~1 tick after sync `ok`+`mining` |
| MCP `mine` | Thin remote; already documents piles as mine targets in skills — capability gap is identity, not selection |
| Skills | `setup-mining-drill` / burner plate skills say no-cover → hand-`mine` patch or piles, without “not under the drill footprint” |

**Hard constraint:** extend existing `mine` only. Do **not** add `pickup` / `collect` / ground-item MCP tools.

## In scope

1. **Mod (`mine.lua`, bump `factogent-api` patch):** `find_job_target` must resolve in-flight jobs when `unit_number` is nil:
   - Prefer `unit_number` match when present (keep anti-stale invariant for numbered entities).
   - Else fall back to **name + small area around last `job.position`** (same spirit as start-time `find_mine_target`, tight radius — not a map-wide blind search). Require the candidate still be mineable / resource / matching `job.name` when set.
   - Refresh `job.position` each successful tick (already done in `tick.lua`).
2. **Regression coverage:** live/`FACTOGENT_LIVE` (or smoke) on seed **284042001** proving at least:
   - bare `iron-ore` (or coal) hand-mine → inventory gains ore (no `last_error=no resource` mid-job);
   - reachable **item-on-ground** (fixture drop or drill drop) → inventory gains that item via **`mine`**;
   - optional but preferred: one **tree** → wood (or clear wood delta).
   Extend `smoke_mine_iron.py` / live tests so #283-style verification cannot regress this class again. Offline CI green for any string/docs/constants touched.
3. **Secondary (same PR if still ≪ reviewable; else tiny follow-up Issue):**
   - **Skills:** `setup-mining-drill`, `burner-iron-plates`, `burner-copper-plates` — no-cover fallback is **adjacent uncovered ore** or **`mine` at `drop_position` piles**, **never** “mine the tiles under the drill.” Point piles at existing `mine`, not `take`.
   - **`take` on piles:** when the caller aims at item-on-ground / non-inventory entity, prefer a clear sync error (`no entity` / `no inventory`) over snapping to a nearby empty machine and returning **`missing items`**. Docs one-liner: piles → `mine`; `take` is machine inventories only.
4. **Docs:** `docs/factorio-api.md` + `factorio-mcp/README.md` — note mine tick identity handles nil `unit_number`; ground piles / trees use `mine`.
5. **Size:** one `fix:` PR ≪ 400 lines net. Patch bump only.

## Out of scope

- New MCP pickup/collect/chop verbs (#254 ground-pickup half is this bug, not a new tool).
- **Rotate** (#254 remainder) — stays on #254.
- Sync “blocked by entity” / selection-under-drill polish beyond skill wording (optional later; under-drill still Factorio selection).
- Arrival-tolerance / move retunes (#321 secondary).
- Passive failure surfacing (sync cancel on tick-1) beyond what falls out of a correct re-resolve — nice-to-have only if cheap.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Implement nil-`unit_number` fallback in `find_job_target`; bump mod patch; keep numbered-entity path unchanged.
3. Add live/smoke coverage for resource + item-on-ground (+ tree if cheap).
4. Skill + take/docs secondary as above.
5. Open small PR referencing #319 (closes mine half of #320 when verified); different-agent review; consultant merges.

## Done when

- [ ] **`mine` on reachable item-on-ground** (drill drop / ground pile): sync `ok`+`mining`, job runs for the duration window, **character main gains the pile item**; no mid-job `last_error=no resource` from nil identity.
- [ ] **`mine` on bare resource** (and ideally a **tree**) same contract — inventory gains ore/wood.
- [ ] `find_job_target` still prefers `unit_number` when non-nil; nil path is name+near-position only (no map-wide hunt).
- [ ] **No** new pickup MCP/mod command.
- [ ] Skills no longer teach “hand-mine under the drill” as the no-cover fallback; piles → `mine`, not `take`.
- [ ] `take` aimed at a pile / non-inventory target is not misreported as **`missing items`** (or docs+skill make the machine-only contract unmistakable).
- [ ] Live/smoke gate + Offline CI green; PR reviewably small; Issue **#319** sole **`active-plan`**.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Related

| Issue | Role |
|---|---|
| [#319](https://github.com/s1rlon/factogent/issues/319) | **Delivery slice** (this plan) — nil `unit_number` tick cancel |
| [#320](https://github.com/s1rlon/factogent/issues/320) | Same mine root cause for piles/trees; keep open for take/skill verification; close or retarget after #319 ships |
| [#254](https://github.com/s1rlon/factogent/issues/254) | Ground pickup **superseded** by #319 + existing `mine`; leave **rotate** only |
| [#198](https://github.com/s1rlon/factogent/issues/198) / [#283](https://github.com/s1rlon/factogent/pull/283) | Introduced strict unit_number verify without nil fallback |
| [#195](https://github.com/s1rlon/factogent/issues/195) | Drill ground-dump / collector docs — piles already meant to use `mine` |

## Durable why (staged for PM backport)

See [`docs/staging-mine-nil-unit-number.md`](../staging-mine-nil-unit-number.md).
