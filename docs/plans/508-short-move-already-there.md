# Plan: Short-move floor — ≥1 tile walks; under-1 `already_there`

**GitHub issue:** [#508](https://github.com/s1rlon/factogent/issues/508)  
**Co-close when gates pass:** [#633](https://github.com/s1rlon/factogent/issues/633) (stop-distance / undershoot / sub-2-tile vanish — **same root**; folded here)  
**After merge tip at plan write:** `ba73de5` on `main` (mod **0.3.56** / MCP **0.3.54**; mid-walk unstick [#631](https://github.com/s1rlon/factogent/pull/631) @ `ed21b89`; cliff-visibility plan [#634](https://github.com/s1rlon/factogent/pull/634)).  
**Consultant binding (2026-12-11):** moves of **≥1 tile must succeed** (1-tile goals OK); goals **under 1 tile** may short-circuit (`already_there` / clear reason) — no micro-walks below 1; document the **1-tile floor** in player/QA skills (how-only). Preference pin: store `preferences.md` (“`move` floor … #508 / #633”).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#508](https://github.com/s1rlon/factogent/issues/508) the sole `active-plan`.** Clear `active-plan` from [#630](https://github.com/s1rlon/factogent/issues/630) (cliff-visibility **plan already on `main`** via [#634](https://github.com/s1rlon/factogent/pull/634) — re-queue for audit after this slice or when PM re-pins; do not delete that plan). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#508 (this plan)** | 1-tile floor + honest under-1 short-circuit + stop-distance — **sole near-term pin** |
| [#633](https://github.com/s1rlon/factogent/issues/633) | **Folded** (same root: path arrival slack swallows ≥1 / short walks; silent settle short of goal) — close with the feature PR when live gates pass |
| [#484](https://github.com/s1rlon/factogent/issues/484) | Broader anti-micro skill thrash — **related**; floor how lands here; full “stand just short / within build distance” rewrite stays **OOS** (keep #484 open) |
| [#630](https://github.com/s1rlon/factogent/issues/630) | Cliff visibility plan on `main` — **deferred pin**; soft-brick escape still follow-on |
| [#626](https://github.com/s1rlon/factogent/issues/626) / [#627](https://github.com/s1rlon/factogent/issues/627) / [#603](https://github.com/s1rlon/factogent/issues/603) | Mid-walk unstick shipped; fog-gap; huge-rock — **OOS** |

## Goal

A player/QA agent that issues `move` for a standable goal **≥1 tile** away must get a real walk that **changes position toward the goal** and settles **near** that goal (not ~1–2 tiles short with a silent clear of `moving`). Goals **under 1 tile** may sync short-circuit with an explicit **`already_there`** reason (no fake `moving`, no micro-walk requirement). Skills + player/QA prose document the **1-tile floor** so agents re-aim for displacement instead of creeping. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on `main` (`ba73de5`):

| Constant / path | Value / behavior |
|---|---|
| `ALREADY_THERE_RADIUS` | **1.0** with **`≤`** — exact **1.0**-tile goals sync-`arrived` **without** walking (violates consultant “≥1 must succeed”) |
| `finish_arrived` | `{status:"arrived", …}` — **no** `reason` / distance → agents cannot tell no-op vs useful arrive |
| `PATH_GOAL_RADIUS` | **1.5** on `request_path` — start already within 1.5 of a **1–2 tile** goal ⇒ pathfinder can accept then **install no useful walk** (vanish / zero displacement — #633 case 3) |
| Waypoint settle | `WALK_WAYPOINT_EPS = 0.55` — compounds loose arrival; longer walks end **0.3–1.8 tiles short** (#633) |
| Docs / skills | Advertise “already within ~1 → arrived” / “sub-1-tile → arrived” but **do not** say ≥1 must path or “aim ≥1 for displacement” |

```
goal d∈[1, ~1.5] → not already_there OR borderline → request_path(radius=1.5)
  → “within radius” / trivial path → moving cleared, position unchanged or barely moved
goal d<1 → arrived with no reason → agent re-aims another sub-1 nudge (#508 / #484 thrash)
longer walk → path ends when within 1.5 of goal → systematic undershoot (#633)
```

This is **not** #626 cancel-brick (shipped), not #627 fog length, not #630 cliff blindness. Same radii explain both #508 short-goal unreliability and #633 stop-short / sub-2 vanish → **one PR**.

## Contract (binding)

### 1. One-tile floor (required)

1. **Under 1 tile** (`distance < 1.0`): may sync short-circuit — **do not** require a real micro-walk. Binding: keep named constant `move.ALREADY_THERE_RADIUS = 1.0` but compare with **strict `<`** (not `≤`). Exactly **1.0** must **path**.
2. **≥1 tile** (including 1.0): after `validate_goal`, **must** `begin_walk` / `request_path` (unless a clearer sync reject applies). Done means: sync `moving` (or equivalent), then **observed displacement toward the goal** and settle within the tightened stop radius of the requested `(x,y)` on open standable ground — **not** silent no-op.
3. **Do not** invent travel teleport to satisfy short goals. Cancel micro-unstick (#626) stays ≤2-tile recovery only.

### 2. Explicit under-1 reason (required)

On the sync short-circuit path only, extend `finish_arrived` (keep `status="arrived"`, `ok=true` — not `isError`):

| Field | Binding |
|---|---|
| `reason` | Fixed string **`already_there`** |
| `distance` | Optional but preferred: Euclidean distance at accept (number) |

Async walk completion need not add `reason` in this slice. Nested `mine.move` keeps sharing `is_already_there` (skip path → mine-in-range); do not require mine to echo `finish_arrived` shape.

### 3. Stop-distance / path arrival (#633 fold — required)

1. **Revise** `#387` “keep `PATH_GOAL_RADIUS = 1.5`” for this floor: set **`move.PATH_GOAL_RADIUS`** to a value **strictly `< 1.0`**. Binding default **`0.5`** (same order as `VALIDATE_STAND_RADIUS` / `WALK_WAYPOINT_EPS`; auditor may nudge slightly within `(0, 1)` but must leave clear margin so a **1.0**-tile goal cannot be “already within radius” at request time).
2. Walks must not systematically settle **≥ ~1 tile** short of a standable charted goal on open ground. Live gate below.
3. Do **not** widen `ALREADY_THERE` toward the old 1.5 path slack. Do **not** remove the under-1 short-circuit (returns pre-#389 lying `moving`).

### 4. Docs / skills / versions

- Patch-bump `factogent-api` + MCP `SERVER_INFO` (+1 from tip-at-implement).
- Amend `docs/factorio-api.md`, `factorio-mcp/README.md`, MCP `move` description, `player/instructions.md`, `qa/instructions.md`: **≥1 paths**; **`<1` → `arrived` + `reason=already_there`**; stop radius note; prefer integer stand aims **≥1** away when the intent is displacement (step off footprint).
- Optional thin staging note for PM backport (`docs/staging-move-short-floor.md`) — Decision/Why/Consequences only.

## In scope

1. **Mod (`move.lua`, shared helpers, bump patch):** strict `<` already-there; `reason`/`distance` on sync arrived; tighten `PATH_GOAL_RADIUS`; keep nested `mine.move` on the same helpers.
2. **MCP / docs / player+qa one-liners** for the floor + reason.
3. **Offline CI:** Lua/string guards (strict compare; `PATH_GOAL_RADIUS < 1`; `already_there` reason; docs/MCP prose); Offline CI green.
4. **Live / `FACTOGENT_LIVE` (seed `284042001`, open standable ground):**
   - Goal **~0.5** from agent → sync `arrived`, `reason=already_there`, position unchanged.
   - Goal **≈1.0** (and ≈1.2 / ≈2.0) → sync `moving`, position changes, settle within tightened stop radius of goal (no silent vanish).
   - Longer charted leg (e.g. ≥10 tiles) → final distance to goal **≪ 1** (not 1–2 short as in #633).
   - Controls: water/occupied still sync `invalid destination`; mid-walk cancel unstick (#626) not regressed.
5. **Player skills** — same implement PR (below).
6. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- [#484](https://github.com/s1rlon/factogent/issues/484) full skill-corpus anti-micro rewrite (beyond the floor how listed below).
- [#630](https://github.com/s1rlon/factogent/issues/630) cliff visibility implement / cliff soft-brick escape.
- [#627](https://github.com/s1rlon/factogent/issues/627) long fog-gap; [#603](https://github.com/s1rlon/factogent/issues/603) huge-rock; expanding continuous vision.
- Teleport-as-travel; new large error taxonomy; sync pathfinding; shrinking `VALIDATE_STAND_RADIUS` unless required for the floor.
- Closing #626 board hygiene / Projects Status writes the planner cannot perform — note only.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID / allowlist change required.

| Skill / surface | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | **1-tile floor how:** goals **`<1`** may return sync `arrived` + `reason=already_there` (no micro-walk). Goals **`≥1`** path — poll until settled; expect settle near goal (tight stop). For **displacement** (step off footprint, clear pad), aim an integer stand tile **≥1** (often ≥2 / past half-footprint) away — do **not** issue sub-1 nudges hoping for motion. Keep cancel micro-unstick + ≈9 tiles/s + poll discipline. |
| `player/instructions.md` + `qa/instructions.md` | Same floor one-liners (how-only; replace “sub-1 → arrived” with `<1` + reason; state ≥1 must move). |

Optional cross-link only if a touched skill still says “stand just short of the tile” in a way that contradicts the floor — prefer minimal edit pointing at coordinates skill; leave broad #484 rewrite out.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (#508 sole `active-plan`, Status `Todo`).
2. Strict `<` already-there + `reason`/`distance` on `finish_arrived`; set `PATH_GOAL_RADIUS` binding default **0.5**; bump mod + MCP.
3. Docs + MCP + player/qa + `coordinates-and-terrain` how-only; optional staging Decision/Why/Consequences.
4. Offline guards + Offline CI; document live gates on seed `284042001` (under-1 / ≈1 / longer undershoot).
5. Open small feature PR referencing **#508** and **#633**; different-agent review; consultant merges; close both when gates pass. Do **not** fold #630/#627/#484 corpus.

## Done when

- [ ] Goals with distance **`< 1.0`** → sync `arrived` + `reason=already_there` (optional `distance`); no path; position unchanged.
- [ ] Goals with distance **`≥ 1.0`** on open standable charted ground → real walk; position changes; settle within tightened stop radius of the requested goal (1-tile goals OK).
- [ ] Longer walks no longer systematically stop ~1–2 tiles short (#633 undershoot gate).
- [ ] Sub-~2-tile open-ground goals do not silently vanish with zero displacement.
- [ ] Water/occupied sync `invalid destination` and #626 cancel unstick unchanged in spirit.
- [ ] Nested `mine.move` shares already-there / path radius helpers.
- [ ] Docs + player/qa + `coordinates-and-terrain` match the floor; Offline CI green; versions bumped.
- [ ] #633 closed or verified still-repro only for a **distinct** residual (then new follow-on Issue linked from the PR) — not left ambiguous.
- [ ] #484 / #630 / #627 remain separate; auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

1. **`PATH_GOAL_RADIUS = 0.5` vs obstacle-adjacent goals:** Tighter arrival may increase async `unreachable` when the exact goal is standable in validate but path terminal is fussy near trees/boxes. Prefer keeping validate stand radius aligned; live-prove open-ground first; if obstacle-adjacent 1-tile fails often, auditor may allow a slightly larger stop **still `< 1.0`** — do **not** return to 1.5.
2. **Boundary float:** Use the same Euclidean metric as today; document that “1 tile” is world distance, not “one grid step orthogonally only.”
3. **Agents ignoring `reason`:** Skills must teach re-aim on `already_there` when intent is displacement; status stays `arrived` so place/mine “close enough” callers do not break.
4. **#630 pin clash:** This plan takes sole `active-plan`; cliff-visibility stays queued with its plan file on `main` — PM re-pins after #508 ships or when consultant reorders.
5. **Projects Status:** Prefer **`Todo`** on #508 when writable — else PM/consultant.

## Related

- Canonical [#508](https://github.com/s1rlon/factogent/issues/508); folded [#633](https://github.com/s1rlon/factogent/issues/633); skills thrash [#484](https://github.com/s1rlon/factogent/issues/484).
- Prior move: already-there [#389](https://github.com/s1rlon/factogent/issues/389) / polish [#387](https://github.com/s1rlon/factogent/issues/387); validate [#321](https://github.com/s1rlon/factogent/issues/321); mid-walk [#626](https://github.com/s1rlon/factogent/issues/626); FoW [#604](https://github.com/s1rlon/factogent/issues/604); stuck [#198](https://github.com/s1rlon/factogent/issues/198).
- Design notes (store, non-git): `internal/short-move-design.md` — older “keep 1.0 ≤ short-circuit + reason only” advice; **superseded** by consultant 2026-12-11 floor (≥1 must path; fold #633).

## Durable why (staged for PM backport)

Decision = `move` enforces a **1-tile floor**: distance `< 1` may sync `arrived` + `reason=already_there`; distance `≥ 1` must path and settle within a stop radius **`< 1`** (default path arrival **0.5**), replacing the old 1.5 arrival slack that no-oped short goals and undershot long ones. Why = consultant binding + QA (#508 / #633): ≤1 short-circuit and 1.5 path radius made 1-tile step-offs and sub-2 aims unreliable. Consequences = skills teach coarse ≥1 aims for displacement; #484 corpus rewrite stays separate; cliff visibility (#630) remains its own pin after this slice.
