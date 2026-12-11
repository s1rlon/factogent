# Plan: Mid-walk `move` retarget must not permanently brick pathing

**GitHub issue:** [#626](https://github.com/s1rlon/factogent/issues/626)  
**After merge tip at plan write:** `d81022f` on `main` (mod **0.3.55** / MCP **0.3.53**; place reasons [#623](https://github.com/s1rlon/factogent/pull/623) @ `b855199`; generate-with-FoW [#615](https://github.com/s1rlon/factogent/pull/615)).  
**Consultant:** sole near-term fix while [#627](https://github.com/s1rlon/factogent/issues/627) waits on 1000-tile QA.  
**QA evidence:** #626 body (seed **284042001**, ~20:11–20:18Z 2026-12-11) — mid-walk retarget → async `unreachable` → every later pathing `move` from the cancel tile also `unreachable`; only sub-1-tile sync `arrived` works.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#626](https://github.com/s1rlon/factogent/issues/626) the sole `active-plan`.** Cleared leftover `active-plan` from [#506](https://github.com/s1rlon/factogent/issues/506) (feature shipped in [#623](https://github.com/s1rlon/factogent/pull/623); Issue still open for PM close). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#626 (this plan)** | Mid-walk retarget permanently bricks pathing — **sole near-term pin** |
| [#627](https://github.com/s1rlon/factogent/issues/627) | Long uncharted / 1000-tile fog-gap `unreachable` — **wait on QA**; **OOS** this PR |
| [#603](https://github.com/s1rlon/factogent/issues/603) | Pathfinder stuck on huge-rock — related walk jam, different symptom; **OOS** |
| [#506](https://github.com/s1rlon/factogent/issues/506) | Place reasons shipped — board hygiene / close only |

## Goal

A completion / QA player that re-issues **`move`** with a new goal while already walking must **not** leave the orphan character permanently unable to path. Done means: mid-walk cancel + re-path either walks toward the new goal **or** fails without poisoning later moves; after any cancel/fail, a fresh pathing `move` from the same tile to a just-walked charted corridor succeeds; docs + skill teach cancel / poll `last_error`. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on `main` (`d81022f`):

| Piece | Behavior |
|---|---|
| [`move.run`](../../factorio-api/mod/factogent-api/move.lua) | Validate goal → **`cancel_jobs`** (stop `walking_state`, clear `agent_walk` / path id / pending) → already-there **or** `begin_walk` → sync `status=moving` |
| [`move.request_walk`](../../factorio-api/mod/factogent-api/move.lua) | `surface.request_path` from **live** `character.position` (`entity_to_ignore` = character) |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) path finish | No path (after `PATH_TRY_AGAIN_MAX`) → async `last_error=unreachable`; success installs `agent_walk` waypoints |
| Docs / skill | Cancel-in-flight is intentional; poll `last_error`; no cancel-recovery / unstick how |

Live #626 pattern (not a normal fog trap):

1. Walking east on a valid path; mid-walk `move(200,0)` → sync `moving`.
2. Next poll: **byte-identical** position, `last_error=unreachable` (zero steps after cancel).
3. Retraces of the **just-walked charted** corridor and short same-side hops also accept then async-`unreachable`.
4. Sub-1-tile goals sync-`arrived` (no path). One nearby east aim sync-`invalid destination` (local water/cliff pocket) — does **not** explain failed retraces.

That points at **cancel / re-path from a bad start** (character overlapping collision after mid-stride stop, stale walk/path bookkeeping, or pathfinder start-inside-mask) — **not** at #627 fog-gap length, and not at “goal invalid” (#321 already sync-rejects water/cliff before cancel).

```
mid-walk move → cancel_jobs → request_path(start=live pos) → no path → unreachable
later moves from same start → still no path → permanently stuck without RCON
```

## Contract (binding)

### 1. Cancel + re-path must leave a pathable start (required)

After stop-walk / clear jobs and **before** `request_path` (shared by standalone `move` and nested `mine.move`):

1. **Ensure the path start is standable for a character.** If the live position is not a valid path origin (character footprint collides with world / entities other than self — same spirit as place footprint checks), run a **bounded recovery** to the nearest non-colliding stand within a small radius (binding default **≤2 tiles**, step ≤0.25). Prefer engine `find_non_colliding_position` + a **micro `teleport` only for this unstick** (≤2 tiles; not travel). Document explicitly: product “no teleport” still forbids teleport-as-travel; cancel recovery is allowed.
2. If no stand exists within the radius → fail **without** leaving poisoned state: clear walk/path pending as today; prefer sync error when detectable on the issue call, else keep async `unreachable` but leave the character such that a later move from a known-good neighbor can succeed after operator/agent steps via already-there / short goals if possible. Do **not** invent RCON-only recovery as the happy path.
3. **Idempotent:** applying ensure on every `begin_walk` (including first move from stationary) is OK if the no-op path is cheap when already clear.
4. Stale `on_script_path_request_finished` for cancelled ids must remain ignored (keep id-match gate). Do not require Factorio path-request cancel API (none).

### 2. Post-cancel / post-unreachable: later pathing must work

After a mid-walk retarget that yields `unreachable`, a subsequent `move` to a **charted, previously walked** standable goal from the cancel neighborhood must be able to get a path (live gate below). Permanent brick (all pathing moves fail; only sub-1-tile `arrived`) is a **regression**.

### 3. Honesty / errors (small — do not expand taxonomy)

- Keep sync `invalid destination` for bad **goals** (#321 / #387).
- Keep async `unreachable` / `stuck` strings unless a **cheap** distinguishing suffix is obviously available (e.g. start vs goal). Prefer **fix the brick** over renaming errors in this slice.
- Issue response may still be sync `moving` then async fail when the engine pathfinder answers off-tick — OK; skill/docs already require polling `last_error`.

### 4. Versions / docs

- Patch-bump `factogent-api` and MCP `SERVER_INFO` (+1 from tip-at-implement).
- Amend [`docs/factorio-api.md`](../factorio-api.md) move cancel paragraph: mid-walk retarget clears walk, ensures pathable start (micro-unstick), then re-paths; still poll `last_error`.
- Optional thin staging note for PM backport (`docs/staging-move-mid-walk-retarget.md`) — Decision/Why/Consequences only.

## In scope

1. **Mod:** path-start ensure / micro-unstick on cancel→`begin_walk` (and any shared call site); keep nested `mine.move` on the same helper; patch bump.
2. **Docs / MCP description** one-liners for cancel recovery; Offline CI Lua/string guards (helper present; call before `request_path`; radius bound; no travel teleport).
3. **Live / `FACTOGENT_LIVE` (seed `284042001`):**
   - Start a multi-tile walk; mid-walk retarget to a different standable charted goal → either arrives / keeps walking toward new goal, **or** fails once **without** permanent brick.
   - After any cancel/`unreachable`, `move` back along the just-walked charted corridor (or a short same-side hop) must path (position changes; not immediate `unreachable` with zero displacement).
   - Control: stationary `move` to standable goal still works; water/cliff goals still sync `invalid destination`; already-there ≤1 tile still sync `arrived`.
4. **Player skills** — same implement PR (below).
5. **Size:** one `fix:` PR ≪ 350 lines net after SIGNOFF (expect helper + call site + docs/skill/tests). This plan PR is docs-only.

## Out of scope

- [#627](https://github.com/s1rlon/factogent/issues/627) long fog / 1000-tile corridor ensure (waiting on QA).
- [#603](https://github.com/s1rlon/factogent/issues/603) huge-rock stuck mid-path.
- Expanding continuous vision, corridor pre-generation, or changing `#604` goal-chunk ensure radius.
- Replacing async `unreachable` with a large new error taxonomy; sync pathfinding; teleport-as-travel.
- Auto-repath loops beyond existing `PATH_TRY_AGAIN_MAX` / try_again_later.
- Closing #506 / Projects Status writes the planner cannot perform — note only.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID / allowlist change.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Move/cancel how: mid-walk retarget is supported; after cancel the mod ensures a pathable start (micro-unstick ≠ travel teleport). Errors: `unreachable` after retarget → poll `last_error`, re-issue `move` to a standable charted goal (should not stay bricked). Keep ≈9 tiles/s + poll discipline. |

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (#626 sole `active-plan`, Status `Todo`).
2. Add shared path-start ensure / micro-unstick; call from `begin_walk` (or immediately before `request_walk` after cancel in `run` / mine shim — one helper, all callers).
3. Bump mod + MCP patch; docs + skill how-only; optional staging Decision/Why/Consequences.
4. Offline guards + Offline CI; document live mid-walk retarget gate on seed `284042001`.
5. Open small feature PR referencing **#626**; different-agent review; consultant merges. Do **not** fold #627.

## Done when

- [ ] Mid-walk retarget no longer leaves the character permanently unable to path (live gate on seed `284042001`).
- [ ] After cancel / async `unreachable`, a charted retrace or short same-side `move` can obtain a path and change position.
- [ ] Stationary moves, sync `invalid destination`, and already-there `arrived` unchanged.
- [ ] Nested `mine.move` shares the same start-ensure helper.
- [ ] Docs + `coordinates-and-terrain` match; Offline CI green; versions bumped.
- [ ] #627 / #603 remain separate; no corridor/fog work smuggled in.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

1. **Teleport vs no-teleport product rule:** Micro-unstick (≤2 tiles) is framed as cancel recovery, not travel. Auditor must reject any implement that teleports to the **goal** or across long gaps.
2. **True terrain pocket:** If the cancel tile is a real island of collision with no stand in ≤2 tiles, recovery may still fail once — must not poison later moves after the agent reaches any clear neighbor (including via already-there / operator). Prefer documenting the radius over inventing larger teleports.
3. **Race with in-flight path id:** Keep ignoring mismatched `event.id`; ensure cancel clears walk **and** pending before the new request id is stored.
4. **#627 confusion:** Same async `unreachable` shape — do not “fix” #626 by pre-generating fog corridors. Gate tests use **charted** retraces.
5. **Projects Status / sole pin:** `#626` is sole **`active-plan`**; Status **`Todo`** when writable — else PM/consultant.

## Related

- Canonical [#626](https://github.com/s1rlon/factogent/issues/626); wait [#627](https://github.com/s1rlon/factogent/issues/627); rock stuck [#603](https://github.com/s1rlon/factogent/issues/603).
- Prior move: validate [#321](https://github.com/s1rlon/factogent/issues/321) / polish [#387](https://github.com/s1rlon/factogent/issues/387); FoW generate [#604](https://github.com/s1rlon/factogent/issues/604); stuck ticks [#198](https://github.com/s1rlon/factogent/issues/198); standalone move [#89](https://github.com/s1rlon/factogent/issues/89).

## Durable why (staged for PM backport)

Decision = mid-walk `move` cancel must restore a pathable character start (bounded micro-unstick) before re-`request_path`, so async `unreachable` cannot permanently brick pathing. Why = QA showed cancel-at-stride left every later charted retrace unreachable while sub-1-tile `arrived` still worked — start/collision bookkeeping, not fog length (#627). Consequences = tiny teleport allowed only as ≤2-tile recovery; travel remains walk-only; #627 stays a separate fog-corridor slice after QA.
