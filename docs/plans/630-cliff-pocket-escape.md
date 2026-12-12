# Plan: Cliff-pocket soft-brick — pathfinder escape + cliff-named `unreachable`

**GitHub issue:** [#630](https://github.com/s1rlon/factogent/issues/630)  
**After merge tip at plan write:** `e20b7b4` on `main` (mod **0.3.64** / MCP **0.3.63**; get_item fuel energy [#678](https://github.com/s1rlon/factogent/pull/678) @ `e20b7b4`; long-fog corridor [#677](https://github.com/s1rlon/factogent/pull/677); cliff **visibility** [#637](https://github.com/s1rlon/factogent/pull/637)).  
**Prior plan on same Issue:** [`630-cliff-visibility.md`](630-cliff-visibility.md) — **shipped**; this file is the **escape follow-on** only.  
**Verify (QA player-feedback rule):** **Real code/tool residual** — not model misuse. Visibility landed; tip `move.lua` / `tick.lua` still end path failure as bare `last_error=unreachable` with **no** cliff-aware escape repath. Issue evidence (seed **284042001**, ~(480,-15)): all-direction async `unreachable` inside cliff pocket; RCON teleport recovered. Mid-walk poison [#626](https://github.com/s1rlon/factogent/issues/626) and fog corridor [#627](https://github.com/s1rlon/factogent/issues/627) are **different** roots (shipped). Live Factorio was **not** available in this Cloud plan session (no `.cache/factorio` binary) — implementor must repro the residual on tip before coding; if tip no longer soft-bricks and only opaque `unreachable` remains, still ship cliff-named error + escape attempt per contract below.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#630](https://github.com/s1rlon/factogent/issues/630) the sole `active-plan`.** Clear stale `active-plan` from [#627](https://github.com/s1rlon/factogent/issues/627) (feature shipped in [#677](https://github.com/s1rlon/factogent/pull/677); Issue still open for PM close/board hygiene). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#630 (this plan)** | Cliff-pocket **escape** + cliff-named async path failure — **sole near-term pin** |
| [#627](https://github.com/s1rlon/factogent/issues/627) | Long-fog corridor — **shipped** [#677](https://github.com/s1rlon/factogent/pull/677); hygiene / close only |
| [#603](https://github.com/s1rlon/factogent/issues/603) | Huge-rock mid-path stuck — related entity blind spot; **OOS** |
| [#642](https://github.com/s1rlon/factogent/issues/642) | Fog **slowness** — **OOS** |
| [#626](https://github.com/s1rlon/factogent/issues/626) | Mid-walk cancel unstick — **shipped**; keep ≤2-tile recovery unchanged |

## Goal

A character that has entered a **cliff pocket** (charted grass underfoot, cliff entities nearby) must not soft-brick the play loop: path failure must **name cliffs** when they are the local enclosure signal, and `move` must attempt a **bounded walk escape** to a standable tile outside the local cliff cluster **without teleport-as-travel**. After any cliff-pocket fail/escape settle, later pathing `move` calls to open charted goals must still work. Visibility ([#637](https://github.com/s1rlon/factogent/pull/637)) stays prevention; this slice is **recovery + honesty**. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on tip `main` (`e20b7b4`):

| Piece | Behavior |
|---|---|
| Cliffs | Entities (`type=cliff`); block player pathing; grass tiles underfoot stay walkable |
| [`inspect_terrain`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) | FoW-gated `flags.cliff` + capped `cliffs` sample — **shipped** ([#637](https://github.com/s1rlon/factogent/pull/637)) |
| [`move.ensure_pathable_start`](../../factorio-api/mod/factogent-api/move.lua) | ≤2-tile micro-unstick only when **footprint** collides (#626) — no-op on clear grass inside a pocket |
| [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) path fail | After `PATH_TRY_AGAIN_MAX` → bare `storage.agent_last_error = "unreachable"` — **no** cliff scan, **no** escape repath |
| Corridor generate (#627) | Ungenerated fog middles — **orthogonal**; already shipped |

```
walk into cliff band → goal outside / through cliffs → request_path fails
  → last_error=unreachable (opaque)
  → agent retries N/S/E/W → same fail; RCON teleport was the only recovery in QA
```

**Not** #626 cancel poison (fixed), **not** #627 fog corridor (fixed), **not** skill-only misuse once already pocketed. Visibility alone does not unstick an agent already inside.

## Contract (binding)

### 1. Cliff-named path failure (required)

When a path request finishes with **no path** (after existing try-again budget) **and** at least one cliff entity is within a binding radius of the character (default **16** tiles — same spirit as observe/inspect defaults):

1. Set `last_error` to a **stable distinguishing string** that includes cliffs — binding default **`unreachable (cliffs)`** (exact spelling for docs/skills/offline guards).
2. When **no** nearby cliffs → keep bare **`unreachable`** (fog/enclosure/other).
3. Do **not** invent a large error taxonomy; one suffix is enough. Sync `invalid destination` for exact water/cliff **goals** stays unchanged (#321).

### 2. Bounded walk escape (required)

On that same no-path finish, **before** settling permanently on `unreachable (cliffs)`:

1. Attempt **one** escape path: find a **standable** candidate outside / clear of the local cliff cluster (binding search: radial samples or ring, radius default **24** tiles, candidate cap **≤16**, prefer nearest stand that is **farther from the cliff centroid** / outside the cliff bbox than the character).
2. Candidate must pass the same standability spirit as `validate_goal` (tile + character footprint) and must be on a **generated** chunk (soft-ensure neighborhood if needed — do not god-chart).
3. If a candidate exists, issue **`request_path`** to that escape stand (reuse `move.request_walk` / pending-move bookkeeping). Success → walk out; clear cliff fail for that attempt. Failure of escape → `last_error=unreachable (cliffs)`.
4. **No teleport-as-travel.** Do **not** raise `PATH_START_UNSTICK_RADIUS` into a pocket warp. ≤2-tile #626 recovery stays as-is.
5. Escape may leave the original far goal unmet — that is OK; agent re-issues `move` after exiting. Document in skills/docs.
6. Cap extra path attempts tightly (binding: **≤1** escape request after the original goal’s try-again budget) so tick path logic cannot loop forever.

### 3. No permanent soft-brick (required)

After any cliff-pocket `unreachable (cliffs)` or successful escape settle:

1. A subsequent `move` to a **charted, standable, pathable** goal (backtrack along entry, short hop inside open grass, or post-escape open land) must be able to obtain a path — permanent “all directions unreachable” with clear start is a **regression**.
2. Keep #626 cancel micro-unstick behavior; cliff escape must not break mid-walk retarget recovery.

### 4. Honesty / versions / docs

- Patch-bump `factogent-api` and MCP `SERVER_INFO` (+1 from tip-at-implement).
- Amend [`docs/factorio-api.md`](../factorio-api.md) + move tool description: cliff-pocket fail → `unreachable (cliffs)` + one bounded walk escape; still poll `last_error`; no travel teleport.
- Optional thin staging note for PM backport (`docs/staging-cliff-pocket-escape.md`) — Decision/Why/Consequences only.

## In scope

1. **Mod path-fail path** (`tick.lua` + small `move.lua` helper): nearby-cliff detect; `unreachable (cliffs)`; bounded escape candidate search + one repath; patch bump.
2. **Docs / MCP** one-liners; Offline CI Lua/string guards (error string present; escape helper + radius/cap bounds; no travel teleport; #626 radius unchanged).
3. **Live / `FACTOGENT_LIVE` (seed `284042001`):**
   - Fixture: teleport/place character into known cliff pocket (~(480,-15) or RCON-placed cliff ring on grass) → `move` toward a standable goal **outside** the pocket → either **walks to an escape stand** (position changes toward exit) **or** settles `last_error=unreachable (cliffs)` (not bare `unreachable`).
   - After fail or escape: `move` to an open charted standable goal that has a path must path (no permanent brick).
   - Control: open grass far from cliffs, force a true no-path (e.g. water island if cheap) → bare `unreachable` without `(cliffs)` when no cliffs nearby.
   - Control: water/cliff **exact** goals still sync `invalid destination`; already-there `<1` unchanged; #626 mid-walk cancel still recovers.
4. **Player skills** — same implement PR (below).
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Cliff explosives / mining / destroying cliffs; new MCP tools.
- General entity collision in `inspect_terrain` walkable counts; huge-rock escape [#603](https://github.com/s1rlon/factogent/issues/603).
- Expanding #626 unstick beyond ≤2 tiles; teleport-as-travel; god-view chart for escape search.
- Long-fog corridor [#627](https://github.com/s1rlon/factogent/issues/627) / fog slowness [#642](https://github.com/s1rlon/factogent/issues/642) — already separate.
- Rewriting cliff **visibility** ([#637](https://github.com/s1rlon/factogent/pull/637)) — already shipped.
- Large new async error taxonomy beyond the one cliff suffix.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID / allowlist change.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Terrain / Errors: compose `inspect_terrain` cliffs **before** long hops; if already pocketed, poll `last_error` — **`unreachable (cliffs)`** means enclosure; expect at most one automatic walk escape toward open stand, then re-aim; do **not** spam N/S/E/W through the band; prefer backtrack to charted open grass. Empty `cliffs` is still not an escape oracle. |
| [`nauvis-unique-properties`](../../skill-library/nauvis-unique-properties/SKILL.md) | Cliffs §: pointer to shared escape/`unreachable (cliffs)` how in terrain skill; no cliff-destruct invention. |

## Steps

1. Tip `main` after auditor **`SIGNOFF`**; live-repro residual on seed `284042001` (pocket teleport → outside goal). If permanent all-direction brick is already gone after #626 but opaque `unreachable` remains, still implement naming + escape attempt.
2. Add cliff-near helper + escape candidate search; wire into path-fail finish in `tick.lua` (one escape repath max).
3. Bump mod + MCP; docs + skills; optional staging Decision/Why/Consequences.
4. Offline guards + Offline CI; document live pocket gates above.
5. Open small feature PR referencing **#630**; different-agent review; consultant merges. Do **not** fold #603 / #642.

## Done when

- [ ] Cliff-pocket path fail on tip → `last_error` is **`unreachable (cliffs)`** when cliffs are nearby (not bare `unreachable`).
- [ ] Bounded walk escape runs at most once per failed goal; on success, character leaves the pocket by **walking** (no travel teleport).
- [ ] After fail or escape, a later pathable charted `move` works (no permanent soft-brick).
- [ ] No nearby cliffs → bare `unreachable` preserved; sync `invalid destination` / already-there / #626 unstick unchanged.
- [ ] Docs + both skills updated; Offline CI green; versions bumped.
- [ ] #603 / #642 remain separate; visibility plan stays historical.
- [ ] Auditor **`SIGNOFF`** consumed before coding; agents did not merge.

## Risks / open questions

1. **True total enclosure:** Escape search may find no stand — cliff-named `unreachable` is the honest outcome; do not teleport out.
2. **Async chaining:** Escape must reuse existing path-request id bookkeeping; stale finished events for cancelled ids stay ignored.
3. **Candidate cost:** Cap samples (≤16) and radius (24); reject AABB flood of the whole map.
4. **#603 adjacency:** Do not generalize escape to rocks/trees in this PR.
5. **Live gate dependency:** Plan session lacked Factorio binary — implementor’s first step is tip repro; if residual is only naming, still ship contract 1+2 (escape no-ops when no candidate).
6. **Projects Status `Todo` / sole pin:** planner manages `active-plan` labels via `gh`; PM/consultant for Status if App cannot.

## Related

- Canonical [#630](https://github.com/s1rlon/factogent/issues/630); visibility shipped [#637](https://github.com/s1rlon/factogent/pull/637) / plan [`630-cliff-visibility.md`](630-cliff-visibility.md); mid-walk [#626](https://github.com/s1rlon/factogent/issues/626); fog [#627](https://github.com/s1rlon/factogent/issues/627)/[#677](https://github.com/s1rlon/factogent/pull/677); rocks [#603](https://github.com/s1rlon/factogent/issues/603); tip after [#678](https://github.com/s1rlon/factogent/pull/678).

## Durable why (staged for PM backport)

Decision = on path failure near cliff entities, `move` must set **`unreachable (cliffs)`** and attempt **one bounded walk escape** to a standable tile outside the local cliff cluster — never teleport-as-travel. Why = visibility prevents blind entry but does not recover an already-pocketed agent; bare `unreachable` soft-bricks completion/QA until RCON. Consequences = agents can diagnose enclosure and often walk out; true total enclosure stays honest named failure; #603 rocks stay separate.
