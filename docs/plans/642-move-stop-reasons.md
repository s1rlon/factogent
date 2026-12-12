# Plan: Honest `move` stop reasons (stuck / trees / rocks / cliffs)

**GitHub issue:** [#642](https://github.com/s1rlon/factogent/issues/642)  
**After merge tip at plan write:** `e36240a` on `main` (mod **0.3.65** / MCP **0.3.64**; cliff-pocket escape + `unreachable (cliffs)` [#682](https://github.com/s1rlon/factogent/pull/682) / [#630](https://github.com/s1rlon/factogent/issues/630); long-fog corridor [#677](https://github.com/s1rlon/factogent/pull/677); get_item fuel [#678](https://github.com/s1rlon/factogent/pull/678)).  
**Verify (QA player-feedback rule):** Tip live check (Cloud store `internal/642-move-speed-verify.md` — **not in git**) **did not** reproduce 15–30× slow walking. Vanilla `walking_state` / `running_speed` ≈0.15 tiles/tick holds on open legs. Residual friction is **entity-collision pockets** (trees/rocks) and **opaque stuck** (`last_error=stuck`) — agents cannot tell *why* walk ended. This slice is **honesty**, not a speed knob. Related: [#603](https://github.com/s1rlon/factogent/issues/603) huge-rock mid-path stuck (expected: path around **or** name the blocker). Cliff path-fail naming + escape is **already shipped** on tip ([#682](https://github.com/s1rlon/factogent/pull/682)).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#642](https://github.com/s1rlon/factogent/issues/642) the sole `active-plan`.** Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#642 (this plan)** | Enrich **stuck-gate** `last_error` so agents know tree/rock/cliff/entity collision — **sole near-term pin** |
| [#603](https://github.com/s1rlon/factogent/issues/603) | Huge-rock stuck — **naming half** lands here; pathfinder detour / repath around rocks stays **OOS** (link; do not close until naming ships + PM hygiene) |
| [#630](https://github.com/s1rlon/factogent/issues/630) | Cliff-pocket escape + `unreachable (cliffs)` — **shipped baseline** [#682](https://github.com/s1rlon/factogent/pull/682); board hygiene / close only (PM) |
| [#627](https://github.com/s1rlon/factogent/issues/627) | Long-fog corridor — **shipped** [#677](https://github.com/s1rlon/factogent/pull/677) |
| [#626](https://github.com/s1rlon/factogent/issues/626) | Mid-walk cancel unstick — **shipped**; ≤2-tile recovery unchanged |

## Goal

When an accepted `move` ends on the **walk stuck gate** (no progress ≥ `WALK_STUCK_TICKS` inside a collision pocket), `get_state.agent.last_error` must carry a **short, stable, actionable reason** that names the local blocker class (tree / rock / cliff / entity) instead of bare `stuck`. Done means: agents can choose the next step (fell a living tree, pick a detour waypoint, rely on shipped cliff escape / `unreachable (cliffs)`) without multi-turn diagnostics; walk **speed** and pathfinder routing stay unchanged; docs + skills teach the stuck taxonomy; offline + live gates prove named stuck on tree/rock fixtures. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

Today on tip `main` (`e36240a`):

| Piece | Behavior |
|---|---|
| Walk drive | Vanilla `character.walking_state` — **no** custom speed multiplier ([`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua)) |
| Stuck gate | No progress for `WALK_STUCK_TICKS` (300) → `storage.agent_last_error = "stuck"` — **no** nearby-entity scan |
| Path fail | Nearby cliffs → `unreachable (cliffs)` + at most one bounded walk escape ([#682](https://github.com/s1rlon/factogent/pull/682); helpers `move.find_cliffs_near` / `move.has_nearby_cliffs` / `move.find_cliff_escape_stand`) |
| `inspect_terrain` | Tile walkable/blocked only — **misses** trees/rocks (cliffs sample is separate; rocks/trees need `observe`) |
| QA (#642 / #603) | Tree-pocket + huge-rock: accept → stall → bare `stuck`; felling / manual waypoint recovered — agents burned turns guessing |

```
walk into tree/rock pocket → micro-progress fails stuck gate
  → last_error=stuck (opaque)
  → agent retries / assumes “slow fog” — does not mine tree or detour
```

**Not** a `running_speed` bug. **Not** #627 fog corridor (shipped). **Not** re-implementing cliff escape (#630 / #682 already on tip). **Not** teaching a fake slower rate in skills.

## Contract (binding)

### 1. Named stuck on walk progress timeout (required)

When [`tick.lua`](../../factorio-api/mod/factogent-api/tick.lua) would set `last_error=stuck` (no progress ≥ `WALK_STUCK_TICKS`):

1. Run a **deterministic local scan** around the character (binding default radius **2** tiles — footprint neighborhood; cap entities **≤16**, collect nearest-first then classify).
2. Prefer entities whose collision layers intersect the player walk mask (same spirit as [`move.path_start_is_clear`](../../factorio-api/mod/factogent-api/move.lua): `player` / `train` / `is_object`). Skip the agent character, `item-entity`, ghosts, corpses/stumps, resources.
3. **Selection rule (binding — one offline-guardable rule):** among candidates in the radius/cap set, pick by **type priority** (tree > rock > cliff > other), **not** nearest-wins. A farther living tree beats a nearer rock. Within the winning class, use the **nearest** member for any optional prototype suffix.
4. Set `last_error` to a **stable distinguishing string** (≤120 chars; MCP clamps):

| Priority | Nearby blocker | `last_error` (exact spelling for docs/skills/offline) |
|---|---|---|
| 1 | `type=tree` (living) | **`stuck (tree)`** — optional append space + prototype when it still fits ≤120, e.g. `stuck (tree tree-05)`; binding **minimum** is the class token `stuck (tree)` |
| 2 | Rock / `simple-entity` with rock-like name (`huge-rock`, `big-rock`, `rock-*`, …) | **`stuck (rock)`** — optional `stuck (rock huge-rock)` same length rule |
| 3 | `type=cliff` | **`stuck (cliffs)`** — may reuse `move.has_nearby_cliffs` / `move.find_cliffs_near` for detection; do **not** trigger path-fail escape from the stuck gate |
| 4 | Other colliding entity | **`stuck (<prototype>)`** — nearest winner’s `name`; truncate to fit 120 |
| 5 | None found | bare **`stuck`** (unchanged fallback) |

5. Do **not** invent a large taxonomy beyond these classes. Do **not** change `WALK_STUCK_TICKS` / progress eps in this slice unless a live gate proves the gate never fires in a tree pocket (then note follow-up — default keep 300).

### 2. Compatibility with shipped #630 / #682 (required)

- Path-fail **`unreachable (cliffs)`** + bounded walk escape are **baseline on tip** — do **not** re-implement or regress them.
- Stuck naming uses **`stuck (cliffs)`**; path-fail keeps **`unreachable (cliffs)`** — tokens must stay distinct.
- Optional reuse of `move.find_cliffs_near` / `move.has_nearby_cliffs` for stuck cliff class is encouraged when it shrinks code; do **not** call `find_cliff_escape_stand` from the stuck gate.
- Path-fail tree/rock suffixes remain **OOS** (stuck-gate naming only in this slice).

### 3. No silent “moving cleared / no error” when stuck gate fires (required)

Keep current clear of `agent_walk` on stuck. After this slice, every stuck-gate finish **must** leave a non-nil `last_error` (named or bare). Do **not** expand into a full mid-walk crawl detector (partial progress that never times out) — OOS; document that crawl with micro-progress may still look slow until stuck fires or agent re-`observe`s.

### 4. Honesty / versions / docs

- Patch-bump `factogent-api` and MCP `SERVER_INFO` (+1 from tip-at-implement; tip now **0.3.65** / **0.3.64**).
- Amend [`docs/factorio-api.md`](../factorio-api.md) + move / `get_state` prose: async stuck may be `stuck (tree|rock|cliffs|<name>)`; still poll `last_error`; **not** a speed change; cliff path-fail / escape remains as shipped.
- Optional thin staging note for PM backport (`docs/staging-move-stop-reasons.md`) — Decision/Why/Consequences only.
- Issue #642 title + **body** reframed to honesty (not 15–30× speed); implement PR closes #642 when naming ships (PM may keep #603 open until naming verified on rock fixture, then comment/close or retarget detour).

## In scope

1. Mod helper (prefer small function on `move.lua` or sibling) + wire into stuck finish in `tick.lua`; patch bumps. Prefer reuse of shipped cliff-near helpers for the cliff class only.
2. Docs/README/MCP tool/`get_state` prose; Offline CI Lua/docs/string guards (class tokens present; radius/cap bounds; **type priority over nearest**; bare `stuck` fallback preserved; no travel teleport; #626 radius unchanged; #682 escape / `unreachable (cliffs)` unchanged).
3. Live / `FACTOGENT_LIVE` (seed **284042001** preferred):
   - Tree-pocket: stand character amid living trees so walk toward a goal stalls → `last_error` matches `stuck (tree)` (prototype suffix OK); felling / clear path still recovers (manual mine OK for fixture — no auto-mine).
   - Rock: hug a `huge-rock` / `big-rock` so stuck fires → `stuck (rock)` (or `stuck (rock …)`).
   - Mixed tree+nearer rock in radius → **`stuck (tree)`** (priority over nearest).
   - Control: open grass forced stuck (if cheap) or no nearby blockers → bare `stuck` or no false tree/rock suffix.
   - Control: successful open-leg `move` still arrives; sync `invalid destination` / already-there / #626 unstick unchanged; #682 cliff escape / `unreachable (cliffs)` still works; walk rate on open grass still ≈ documented (no speed “fix”).
4. **Player skills** — same implement PR (below).
5. **Size:** one `fix:` PR ≪ 400 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Changing character `running_speed`, walk multipliers, UPS assumptions, or skill ETA thumbs as a “speed fix.”
- Pathfinder repath / automatic detour around rocks or trees ([#603](https://github.com/s1rlon/factogent/issues/603) routing half).
- Re-implementing or expanding cliff-pocket walk escape / `unreachable (cliffs)` (already [#682](https://github.com/s1rlon/factogent/pull/682)).
- Path-fail suffixes for trees/rocks; expanding `inspect_terrain` walkable counts to include entity collision.
- Auto-`mine` on stuck; raising #626 unstick beyond ≤2 tiles; teleport-as-travel.
- Full crawl-bandwidth detector while micro-progress keeps resetting the stuck timer.
- Closing #603 / #630 from this plan PR alone — comment + link only (#630 close is PM hygiene after #682).
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID / allowlist change.

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Errors: split opaque `stuck` into named stuck classes; recovery — `stuck (tree)` → `observe` + `mine` living tree then re-`move`; `stuck (rock)` → intermediate waypoint / `observe` detour (do not expect auto-path); `stuck (cliffs)` → compose shipped cliff inspect / `unreachable (cliffs)` escape how already on tip; keep ≈9 tiles/s thumb — do **not** teach 15–30× slow as normal. |
| [`chop-tree`](../../skill-library/chop-tree/SKILL.md) | One-liner: if walk ends `stuck (tree)`, fell a living tree that collides the pocket, then re-`move` — not a mine-duration bug. |

## Steps

1. Tip `main` after auditor **`SIGNOFF`** (at/after `e36240a` / #682); confirm open-leg speed still ~0.15 and stuck-gate still fires in a tree/rock fixture on seed `284042001`; confirm cliff escape still green.
2. Add nearby-blocker helper; wire into stuck finish in `tick.lua`; reuse `find_cliffs_near` / `has_nearby_cliffs` for cliff class when cheap.
3. Bump mod + MCP; docs + skills; optional staging Decision/Why/Consequences.
4. Offline guards + Offline CI; document live tree/rock (+ mixed priority) gates above.
5. Open small feature PR referencing **#642** (and “partially addresses #603 naming”); different-agent review; consultant merges. Do **not** fold #603 routing or regress #682.

## Done when

- [ ] Stuck-gate finish near living trees → `last_error` matches **`stuck (tree)`** (optional prototype suffix OK).
- [ ] Stuck-gate finish near rocks → **`stuck (rock)`** (optional prototype suffix OK).
- [ ] Stuck near cliffs → **`stuck (cliffs)`**; no nearby blockers → bare **`stuck`**.
- [ ] Mixed tree + nearer rock → **`stuck (tree)`** (type priority).
- [ ] Open-leg walk rate / successful arrive unchanged; no new teleport-as-travel; #626 unstick unchanged; #682 `unreachable (cliffs)` + escape unchanged.
- [ ] Docs + both skills updated; Offline CI green; versions bumped.
- [ ] #603 routing remains separate; Issue #642 body matches honesty framing (not speed).
- [ ] Auditor **`SIGNOFF`** consumed before coding; agents did not merge.

## Risks / open questions

1. **Micro-progress crawl:** Trees that allow &lt;`WALK_PROGRESS_EPS` jitter may delay stuck forever — if live repro shows crawl without stuck, file a follow-up for a stricter no-net-displacement window; do not expand this PR into a second timer without evidence.
2. **Helper reuse:** Cliff-near helpers use a larger radius than stuck’s binding **2** — call with the stuck radius (or a thin wrapper) so stuck does not name distant cliffs.
3. **#603 close policy:** Naming may satisfy the Issue’s “OR surface the blocking entity” clause — PM closes or retitles for detour-only after live rock gate.
4. **Projects Status `Todo` / sole pin:** planner manages `active-plan` labels via `gh`; PM/consultant for Status if App cannot. #630 Issue may still be open for board close after #682.

## Related

- Canonical [#642](https://github.com/s1rlon/factogent/issues/642) (honesty reframe); rocks [#603](https://github.com/s1rlon/factogent/issues/603); cliffs shipped [#630](https://github.com/s1rlon/factogent/issues/630)/[#682](https://github.com/s1rlon/factogent/pull/682); mid-walk [#626](https://github.com/s1rlon/factogent/issues/626); fog corridor [#627](https://github.com/s1rlon/factogent/issues/627)/[#677](https://github.com/s1rlon/factogent/pull/677); place-reason precedent [#506](https://github.com/s1rlon/factogent/issues/506).

## Durable why (staged for PM backport)

Decision = when walk progress times out, `last_error` must name the local collision class (`stuck (tree|rock|cliffs|<name>)`) instead of bare `stuck`; do not change walk speed. Why = tip verify disproved the 15–30× speed bug; QA still soft-fails in tree/rock pockets because agents cannot see why `move` stopped. Consequences = agents recover with mine/detour; cliff path-fail/escape stays the #682 baseline; #603 rock routing stays separate.
