# Plan: Early sync reject for invalid `move` destinations

**GitHub issue:** [#321](https://github.com/s1rlon/factogent/issues/321)  
**Parallel:** yes — do **not** take `active-plan` from [#133](https://github.com/s1rlon/factogent/issues/133). Own plan-signoff Issue after this file lands.

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Goal

Reject **invalid** `move` goals **before** pathing starts, with a clear **sync** `{ok:false, error:…}` on the MCP/mod call, instead of always returning `status=moving` and failing later via async `last_error=unreachable` / opaque no-ops. Keep async `unreachable` / `stuck` for standable-but-unreachable / mid-walk jam cases. **Agents do not merge.**

## Today on `main`

| Piece | Behavior |
|---|---|
| [`move.lua`](../../factorio-api/mod/factogent-api/move.lua) `move.run` | Validates `x`/`y` numbers + surface/force/character; **no** tile/collision check; always `begin_walk` → `{ok:true, status:"moving"}` |
| [`move.request_walk`](../../factorio-api/mod/factogent-api/move.lua) | `surface.request_path` with character box, player/train/is_object layers, `radius=1.5`, `entity_to_ignore=character` |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) path finish | No path → `last_error=unreachable` (after `PATH_TRY_AGAIN_MAX`); no progress → `stuck` (`WALK_STUCK_TICKS`) |
| MCP `move` | Thin remote; description says poll `last_error`; no pre-check |
| Docs | Sync errors: `bad arguments` (+ surface/force/character). Async: `unreachable` / `stuck` |

## In scope

1. **Mod (`move.lua`, bump `factogent-api` patch):** before `begin_walk` / after cancel policy, validate goal is **standable** for a character:
   - Chunk generated / in map bounds (fail closed if tile/chunk APIs say otherwise).
   - Not water / void / cliff (or other non-walkable tile collision for the character mask).
   - Not permanently occupied for the character footprint — prefer Factorio APIs already used nearby (`find_non_colliding_position` near goal within a small radius matching path `radius` ≈ 1.5, or equivalent collision probe). If the nearest standable point is farther than that radius from the requested `(x,y)`, treat as invalid.
2. **Sync error:** `{ok:false, error:"invalid destination"}` (fixed short string). Do **not** start path request; clear any cancel leftovers consistently so no pending walk remains.
3. **Shared path:** nested `mine.move` goes through the same helper so both entry points reject identically.
4. **Docs:** `docs/factorio-api.md`, `factorio-mcp/README.md` — list sync `invalid destination` beside async `unreachable` / `stuck`; one-line MCP tool description note.
5. **Tests:** offline string/docs if present; live/smoke or QA fixture on seed **284042001** — at least one known-bad goal (water) → sync error; one nearby land goal → still `moving`.
6. **Size:** one small `fix:`/`feat:` PR ≪ 400 lines net. No teleport; no auto-repath-after-stuck change.

## Out of scope

- Retuning arrival / waypoint epsilon (#319 secondary note) except as needed to define “standable within path radius”.
- Replacing async `unreachable`/`stuck` for goals that pass the local standable check.
- #133 Clanker bind, #286 mid-walk vanish/logging, #66 fog, combat.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Add `move.validate_goal` (or equivalent) in `move.lua`; call from `move.run` (and any mine-nested entry that skips `run`). Bump mod patch; wire docs + MCP description.
3. Add regression coverage (invalid water / out-of-map or cliff; happy path land).
4. Open small PR referencing #321; different-agent review; consultant merges.

## Done when

- [ ] Invalid destinations rejected sync with `invalid destination` (no `status=moving`).
- [ ] Valid land goals unchanged (`moving` → walk; no teleport).
- [ ] Nested `mine.move` shares validation.
- [ ] Docs list the new error; offline/live gate covers bad + good goal.
- [ ] PR reviewably small; **`parallel`** (does not displace #133 `active-plan`).
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Related

- Issue [#321](https://github.com/s1rlon/factogent/issues/321); arrival-tolerance note [#319](https://github.com/s1rlon/factogent/issues/319); stuck reliability [#198](https://github.com/s1rlon/factogent/issues/198); mid-walk vanish [#286](https://github.com/s1rlon/factogent/issues/286); standalone move [#89](https://github.com/s1rlon/factogent/issues/89).

## Durable why (staged for PM backport)

See [`docs/staging-move-destination-validation.md`](../staging-move-destination-validation.md).
