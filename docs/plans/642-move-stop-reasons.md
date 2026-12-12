# Plan: Honest `move` stop reasons (stuck / trees / rocks / cliffs)

**GitHub issue:** [#642](https://github.com/s1rlon/factogent/issues/642)  
**After merge tip at plan write:** `fed191b` on `main` (mod **0.3.64** / MCP **0.3.63**; long-fog corridor [#677](https://github.com/s1rlon/factogent/pull/677); cliff visibility [#637](https://github.com/s1rlon/factogent/pull/637); cliff-escape plan [#679](https://github.com/s1rlon/factogent/pull/679); get_item fuel [#678](https://github.com/s1rlon/factogent/pull/678)).  
**Verify (QA player-feedback rule):** Tip live check (`internal/642-move-speed-verify.md`) **did not** reproduce 15–30× slow walking. Vanilla `walking_state` / `running_speed` ≈0.15 tiles/tick holds on open legs. Residual friction is **entity-collision pockets** (trees/rocks) and **opaque early stops** (`last_error=stuck` / bare `unreachable`) — agents cannot tell *why* walk ended. This slice is **honesty**, not a speed knob. Related: [#603](https://github.com/s1rlon/factogent/issues/603) huge-rock mid-path stuck (expected: path around **or** name the blocker); [#630](https://github.com/s1rlon/factogent/issues/630) cliff-pocket escape + `unreachable (cliffs)` (separate plan already written).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#642](https://github.com/s1rlon/factogent/issues/642) the sole `active-plan`.** Clear `active-plan` from [#630](https://github.com/s1rlon/factogent/issues/630) for this pin (its escape plan file [`630-cliff-pocket-escape.md`](630-cliff-pocket-escape.md) stays valid — re-pin after this honesty slice or when PM sequences cliff escape next). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#642 (this plan)** | Enrich early-stop `last_error` so agents know collision/stuck/tree/rock/cliff — **sole near-term pin** |
| [#603](https://github.com/s1rlon/factogent/issues/603) | Huge-rock stuck — **naming half** lands here; pathfinder detour / repath around rocks stays **OOS** (link; do not close until naming ships + PM hygiene) |
| [#630](https://github.com/s1rlon/factogent/issues/630) | Cliff-pocket **escape** + `unreachable (cliffs)` — plan ready; **not** this PR; keep string compatible |
| [#627](https://github.com/s1rlon/factogent/issues/627) | Long-fog corridor — **shipped** [#677](https://github.com/s1rlon/factogent/pull/677) |
| [#626](https://github.com/s1rlon/factogent/issues/626) | Mid-walk cancel unstick — **shipped**; ≤2-tile recovery unchanged |

## Goal

When an accepted `move` **ends early** (stuck timeout, mid-walk collision pocket, or path failure that already surfaces `unreachable`), `get_state.agent.last_error` must carry a **short, stable, actionable reason** that names the local blocker class (tree / rock / cliff / entity) instead of bare `stuck` / silent crawl. Done means: agents can choose the next step (fell a living tree, pick a detour waypoint, inspect cliffs) without multi-turn diagnostics; walk **speed** and pathfinder routing stay unchanged; docs + skills teach the taxonomy; offline + live gates prove named stuck on tree/rock fixtures. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on tip `main` (`fed191b`):

| Piece | Behavior |
|---|---|
| Walk drive | Vanilla `character.walking_state` — **no** custom speed multiplier ([`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua)) |
| Stuck gate | No progress for `WALK_STUCK_TICKS` (300) → `storage.agent_last_error = "stuck"` — **no** nearby-entity scan |
| Path fail | After try-again budget → bare `"unreachable"` (cliff suffix + escape owned by [#630](https://github.com/s1rlon/factogent/issues/630)) |
| `inspect_terrain` | Tile walkable/blocked only — **misses** trees/rocks/cliffs-as-entities (cliffs sample is separate; rocks/trees need `observe`) |
| QA (#642 / #603) | Tree-pocket + huge-rock: accept → stall → bare `stuck`; felling / manual waypoint recovered — agents burned turns guessing |

```
walk into tree/rock pocket → micro-progress fails stuck gate
  → last_error=stuck (opaque)
  → agent retries / assumes “slow fog” — does not mine tree or detour
```

**Not** a `running_speed` bug. **Not** #627 fog corridor (shipped). **Not** cliff escape (#630). **Not** teaching a fake slower rate in skills.

## Contract (binding)

### 1. Named stuck on walk progress timeout (required)

When [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) would set `last_error=stuck` (no progress ≥ `WALK_STUCK_TICKS`):

1. Run a **deterministic local scan** around the character (binding default radius **2** tiles — footprint neighborhood; cap entities **≤16**, nearest-first).
2. Prefer entities whose collision layers intersect the player walk mask (same spirit as [`move.path_start_is_clear`](../../factorio-api/mod/factogent-api/move.lua): `player` / `train` / `is_object`). Skip the agent character, `item-entity`, ghosts, corpses/stumps, resources.
3. Set `last_error` to a **stable distinguishing string** (≤120 chars; MCP clamps) using this priority:

| Priority | Nearby blocker | `last_error` (exact spelling for docs/skills/offline) |
|---|---|---|
| 1 | `type=tree` (living) | **`stuck (tree)`** — optional append space + prototype when it still fits ≤120, e.g. `stuck (tree tree-05)`; binding **minimum** is the class token `stuck (tree)` |
| 2 | Rock / `simple-entity` with rock-like name (`huge-rock`, `big-rock`, `rock-*`, …) | **`stuck (rock)`** — optional `stuck (rock huge-rock)` same length rule |
| 3 | `type=cliff` | **`stuck (cliffs)`** |
| 4 | Other colliding entity | **`stuck (<prototype>)`** — first/nearest `name`; truncate to fit 120 |
| 5 | None found | bare **`stuck`** (unchanged fallback) |

4. Do **not** invent a large taxonomy beyond these classes. Do **not** change `WALK_STUCK_TICKS` / progress eps in this slice unless a live gate proves the gate never fires in a tree pocket (then note follow-up — default keep 300).

### 2. Compatibility with #630 unreachable cliffs (required)

- Path-fail **`unreachable` / `unreachable (cliffs)`** + walk escape remain **#630** — do **not** implement escape here.
- If this PR ships before #630: bare `unreachable` may stay; optional **cheap** path-fail suffix for trees/rocks is **OOS** unless it shares the same helper and stays ≪ review budget — prefer stuck-only if size grows.
- String tokens must not collide: stuck uses `stuck (cliffs)`; path-fail uses `unreachable (cliffs)` (#630).

### 3. No silent “moving cleared / no error” when stuck gate fires (required)

Keep current clear of `agent_walk` on stuck. After this slice, every stuck-gate finish **must** leave a non-nil `last_error` (named or bare). Do **not** expand into a full mid-walk crawl detector (partial progress that never times out) — OOS; document that crawl with micro-progress may still look slow until stuck fires or agent re-`observe`s.

### 4. Honesty / versions / docs

- Patch-bump `factogent-api` and MCP `SERVER_INFO` (+1 from tip-at-implement).
- Amend [`docs/factorio-api.md`](../factorio-api.md) + move / `get_state` prose: async stuck may be `stuck (tree|rock|cliffs|<name>)`; still poll `last_error`; **not** a speed change.
- Optional thin staging note for PM backport (`docs/staging-move-stop-reasons.md`) — Decision/Why/Consequences only.
- Retitle/body of #642 already reframes away from “15–30× slower”; implement PR closes #642 when naming ships (PM may keep #603 open until naming verified on rock fixture, then comment/close or retarget detour).

## In scope

1. Mod helper (prefer small function on `move.lua` or sibling) + wire into stuck finish in `tick.lua`; patch bumps.
2. Docs/README/MCP tool/`get_state` prose; Offline CI Lua/docs/string guards (class tokens present; radius/cap bounds; bare `stuck` fallback preserved; no travel teleport; #626 radius unchanged).
3. Live / `FACTOGENT_LIVE` (seed **284042001** preferred):
   - Tree-pocket: stand character amid living trees so walk toward a goal stalls → `last_error` matches `stuck (tree)` (prototype suffix OK); felling / clear path still recovers (manual mine OK for fixture — no auto-mine).
   - Rock: hug a `huge-rock` / `big-rock` so stuck fires → `stuck (rock)` (or `stuck (rock …)`).
   - Control: open grass forced stuck (if cheap) or no nearby blockers → bare `stuck` or no false tree/rock suffix.
   - Control: successful open-leg `move` still arrives; sync `invalid destination` / already-there / #626 unstick unchanged; walk rate on open grass still ≈ documented (no speed “fix”).
4. **Player skills** — same implement PR (below).
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Changing character `running_speed`, walk multipliers, UPS assumptions, or skill ETA thumbs as a “speed fix.”
- Pathfinder repath / automatic detour around rocks or trees ([#603](https://github.com/s1rlon/factogent/issues/603) routing half).
- Cliff-pocket walk escape / `unreachable (cliffs)` ([#630](https://github.com/s1rlon/factogent/issues/630)).
- Expanding `inspect_terrain` walkable counts to include entity collision (separate product choice).
- Auto-`mine` on stuck; raising #626 unstick beyond ≤2 tiles; teleport-as-travel.
- Full crawl-bandwidth detector while micro-progress keeps resetting the stuck timer.
- Closing #603 / #630 from this plan PR alone — comment + link only.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID / allowlist change.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Errors: split opaque `stuck` / `unreachable` into named stuck classes; recovery — `stuck (tree)` → `observe` + `mine` living tree then re-`move`; `stuck (rock)` → intermediate waypoint / `observe` detour (do not expect auto-path); `stuck (cliffs)` → compose cliff inspect / await #630 escape how; keep ≈9 tiles/s thumb — do **not** teach 15–30× slow as normal. |
| [`chop-tree`](../../skill-library/chop-tree/SKILL.md) | One-liner: if walk ends `stuck (tree)`, fell a living tree that collides the pocket, then re-`move` — not a mine-duration bug. |

## Steps

1. Tip `main` after auditor **`SIGNOFF`**; confirm open-leg speed still ~0.15 and stuck-gate still fires in a tree/rock fixture on seed `284042001`.
2. Add nearby-blocker helper; wire into stuck finish in `tick.lua` only (unless shared helper is trivial for future #630).
3. Bump mod + MCP; docs + skills; optional staging Decision/Why/Consequences.
4. Offline guards + Offline CI; document live tree/rock gates above.
5. Open small feature PR referencing **#642** (and “partially addresses #603 naming”); different-agent review; consultant merges. Do **not** fold #630 escape or #603 routing.

## Done when

- [ ] Stuck-gate finish near living trees → `last_error` matches **`stuck (tree)`** (optional prototype suffix OK).
- [ ] Stuck-gate finish near rocks → **`stuck (rock)`** (optional prototype suffix OK).
- [ ] Stuck near cliffs → **`stuck (cliffs)`**; no nearby blockers → bare **`stuck`**.
- [ ] Open-leg walk rate / successful arrive unchanged; no new teleport-as-travel; #626 unstick unchanged.
- [ ] Docs + both skills updated; Offline CI green; versions bumped.
- [ ] #630 escape remains separate; #603 routing remains separate; Issue #642 reframed away from speed.
- [ ] Auditor **`SIGNOFF`** consumed before coding; agents did not merge.

## Risks / open questions

1. **Micro-progress crawl:** Trees that allow &lt;`WALK_PROGRESS_EPS` jitter may delay stuck forever — if live repro shows crawl without stuck, file a follow-up for a stricter no-net-displacement window; do not expand this PR into a second timer without evidence.
2. **Multiple blockers:** Nearest-first + type priority (tree &gt; rock &gt; cliff &gt; other) must be deterministic for offline guards.
3. **#630 ordering:** If #630 merges first, keep `stuck (cliffs)` vs `unreachable (cliffs)` distinct; share scan helper only if both PRs stay small.
4. **#603 close policy:** Naming may satisfy the Issue’s “OR surface the blocking entity” clause — PM closes or retitles for detour-only after live rock gate.
5. **Projects Status `Todo` / sole pin:** planner manages `active-plan` labels via `gh`; PM/consultant for Status if App cannot.

## Related

- Canonical [#642](https://github.com/s1rlon/factogent/issues/642) (reframed); rocks [#603](https://github.com/s1rlon/factogent/issues/603); cliffs [#630](https://github.com/s1rlon/factogent/issues/630) / plan [`630-cliff-pocket-escape.md`](630-cliff-pocket-escape.md); mid-walk [#626](https://github.com/s1rlon/factogent/issues/626); fog corridor [#627](https://github.com/s1rlon/factogent/issues/627)/[#677](https://github.com/s1rlon/factogent/pull/677); place-reason precedent [#506](https://github.com/s1rlon/factogent/issues/506); tip after [#679](https://github.com/s1rlon/factogent/pull/679).

## Durable why (staged for PM backport)

Decision = when walk progress times out, `last_error` must name the local collision class (`stuck (tree|rock|cliffs|<name>)`) instead of bare `stuck`; do not change walk speed. Why = tip verify disproved the 15–30× speed bug; QA still soft-fails in tree/rock pockets because agents cannot see why `move` stopped. Consequences = agents recover with mine/detour/cliff inspect; #603 naming lands; #630 escape and rock routing stay separate.
