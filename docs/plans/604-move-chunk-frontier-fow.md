# Plan: Move / vision expand generation frontier with FoW

**GitHub issue:** [#604](https://github.com/s1rlon/factogent/issues/604) (canonical; upgrades / closes dupes [#599](https://github.com/s1rlon/factogent/issues/599), [#602](https://github.com/s1rlon/factogent/issues/602))  
**After merge tip at plan write:** `2c4438e` on `main` (`docs(skills): endless map + FoW explore how` [#600](https://github.com/s1rlon/factogent/pull/600)).  
**Triage:** Project store `internal/exploration-qa-triage.md` (consultant: exploration wall ≠ broken 5×5 chart).  
**Consultant binding (this plan):** map gen must **follow player FoW removal** — walking / vision **reveals and generates** chunks, like a character; **not** a hard reject at `is_chunk_generated`.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Queue / active-plan

| Queue | Role |
|---|---|
| **#604 (this plan)** | **P0 exploration blocker.** Nominate **sole `active-plan`** for this wave (PM: clear leftover `active-plan` from [#598](https://github.com/s1rlon/factogent/issues/598) / [#605](https://github.com/s1rlon/factogent/issues/605) when retargeting). Issue Status **`Todo`**. |
| [#599](https://github.com/s1rlon/factogent/issues/599), [#602](https://github.com/s1rlon/factogent/issues/602) | **Dupes** — fold into this PR / close with #604 after comment; **no** second plan. |
| [#591](https://github.com/s1rlon/factogent/issues/591) / [#596](https://github.com/s1rlon/factogent/pull/596) | Freeplay **±200 starting chart** — complementary; **does not** expand generation past ~±200; **OOS** (still land separately). |
| [#570](https://github.com/s1rlon/factogent/issues/570) | Tile/water search — after agent can leave the pad; **OOS**. |
| [#603](https://github.com/s1rlon/factogent/issues/603) | Pathfinder stuck on huge-rock — separate move bug; **OOS**. |

## Goal

Headless orphan exploration must **not** be imprisoned in Factorio’s initial generated pad (tiles ≈`[-224,223]²` = chunks **−7…6**). As Clanker walks and vision FoW expands, the mod **requests and materializes chunk generation** for that frontier — same spirit as a connected player clearing fog — then `move` accepts standable goals there. Water / cliff / entity-blocked exact goals still sync-reject with `invalid destination`. Charted-only tools stay fog-honest; far unexplored fog stays empty until walked. **Agents do not merge.**

## Why (root cause — do not misdiagnose)

| Layer | On QA run (seed `284042001`)? | Notes |
|---|---|---|
| Continuous **5×5** `chart_vision` + `#468` explored bookkeeping | **Working** | Long charted treks inside the rect; fog goals *inside* generated chunks accepted |
| Freeplay **±200 starting chart** (#591) | Missing until #596 merges | Restores vanilla *initial fog lift* only — **not** this wall |
| Endless walk past initial gen | **Broken** | `move.validate_goal` → `surface.is_chunk_generated` **fail-closed** (#321) |

```
move.validate_goal → is_chunk_generated(chunk) → false → sync "invalid destination"
```

- `#468` bookkeeping + `force.chart` can mark / queue **vision** without **generating** new chunks. Headless orphan does not expand the engine generation frontier the way a connected player does → initial ±7-chunk pad becomes a hard prison.
- Charted-only reads can look fine near / past the edge while `move` refuses the next tile — tool contradiction in #599/#604.
- Skill already says the map is practically endless (#600); the **tool** wall is this generation + validate coupling.

**Consultant product rule (binding):** generation follows **FoW removal**. Walking / vision reveal **and** generate. Do **not** keep “ungenerated ⇒ always invalid destination” as the exploration model.

## Today on `main` (`2c4438e`)

| Piece | Behavior |
|---|---|
| [`move.validate_goal`](../../factorio-api/mod/factogent-api/move.lua) | **Hard reject** if `!surface.is_chunk_generated(chunk)`; then exact-tile `tile_blocks_player` + `VALIDATE_STAND_RADIUS` stand probe |
| [`agent.chart_vision`](../../factorio-api/mod/factogent-api/agent.lua) | 5×5 `force.chart` + `mark_vision_chunks_explored`; **no** `request_to_generate_chunks` / `force_generate_chunk_requests` |
| Nested `mine.move` | Shares `validate_goal` |
| Docs / staging [#321](https://github.com/s1rlon/factogent/issues/321) | List “ungenerated” as sync invalid — **amend** for FoW-driven generate |
| Skill `coordinates-and-terrain` | Endless map + 5×5 FoW how; still says move validates “chunk generated” / errors mention ungenerated |

## Contract (binding)

### 1. FoW expand ⇒ generate (primary — “like character”)

1. When orphan vision expands ([`agent.chart_vision`](../../factorio-api/mod/factogent-api/agent.lua) / ensure paths that already call it), for the **same** 5×5 chunk footprint (`VISION_CHART_CHUNK_RADIUS = 2` unchanged):
   - **`surface.request_to_generate_chunks`** covering that neighborhood (character position + radius that includes the vision AABB, or equivalent per-chunk requests).
   - Then **`surface.force_generate_chunk_requests()`** so headless materializes the frontier **in the same call** (do not rely on connected-player scan ticks).
   - Keep existing `#468` explored mark **before** chart; keep soft `force.chart` `pcall` — generation soft-fail / `pcall` the same way; **never** fail tool writes solely because chart/gen soft-failed.
2. Do **not** enlarge continuous vision radius. Do **not** replace this with a one-shot ±200 starting chart (#591). Do **not** invent a permanent blunt generation box larger than vision+frontier ensure.
3. Generation cadence follows vision (throttled `maybe_chart_vision` + walk-settle chart already on `main`) — frontier grows as the body moves, like vanilla FoW.

### 2. `move.validate_goal` — no hard prison on `is_chunk_generated`

1. **Remove** the fail-closed “ungenerated ⇒ false” as the sole gate for exploration.
2. **Before** exact-tile / stand probes: if the goal chunk is not generated, **ensure generation** for the goal neighborhood (small radius — binding default **0–1** chunk around the goal, or reuse a shared helper with vision) via `request_to_generate_chunks` + `force_generate_chunk_requests`, then continue.
3. After ensure: if still not generated → sync `invalid destination` (engine failure / true void). If generated: keep **exact-tile** water/cliff/void via `tile_blocks_player` + **`VALIDATE_STAND_RADIUS`** entity-stand rules (#387/#389) unchanged.
4. Shared path: standalone `move` **and** nested `mine.move` keep one helper — both get frontier ensure.
5. Sync error string stays **`invalid destination`** (no new “ungenerated” taxonomy). Optional docs clarify ungenerated-after-ensure is rare; water/cliff remain the common reject.
6. **Already-there** / `arrived` short-circuit (#389) unchanged and still runs only after validate passes.

### 3. Honesty bounds (non-goals for retarget)

- Far teleport into deep void: OK to ensure only a **small** goal neighborhood (not entire ray). Path may still async `unreachable` across bad terrain — fine.
- Charted-only tools: still empty beyond **explored** FoW; generating a chunk does **not** auto-mark explored except via existing vision/chart bookkeeping when the character’s vision covers it.
- Do **not** auto-snap water goals to land; do **not** teleport; do **not** retune stuck/path try-again except as required for the above.

## In scope

1. **Mod:** shared generate-frontier helper; wire into **`chart_vision`** (FoW path) + **`move.validate_goal`** (or `move.run` immediately before validate); nested mine inherits; bump `factogent-api` patch.
2. **Docs:** [`docs/factorio-api.md`](../factorio-api.md) move + agent FoW paragraphs; [`docs/architecture.md`](../architecture.md) orphan vision — name **generate-with-FoW**; amend [`docs/staging-move-destination-validation.md`](../staging-move-destination-validation.md) (and brief cross-note in [`docs/staging-orphan-fow-inspect-terrain.md`](../staging-orphan-fow-inspect-terrain.md) / [`docs/staging-headless-explored-chunks.md`](../staging-headless-explored-chunks.md)); optional thin `docs/staging-move-chunk-frontier-fow.md` if cleaner — index in [`docs/memory.md`](../memory.md) for PM backport.
3. **MCP:** description tweak only if move text still implies “ungenerated always invalid” without ensure; version pin per package convention.
4. **Offline CI:** Lua/string guards — helper present; `chart_vision` / validate call sites; **no** resurrected hard-only reject without ensure; still assert `VISION_CHART_CHUNK_RADIUS = 2`.
5. **Live gate (seed `284042001`):** from standing on the initial-gen edge (e.g. near **x=-224** or **x=223**), `move` one tile outside → sync **`moving`** (not `invalid destination`); confirm goal chunk **generated**; water/cliff goals still sync-reject; charted-only far fog still empty until walked/vision covers.
6. **Size:** one `fix:`/`feat:` PR ≪ 500 lines net (expect ≪ 250: helper + two call sites + docs/skill/tests). This plan PR is docs-only.

## Out of scope

- Implementing / merging [#591](https://github.com/s1rlon/factogent/issues/591) ±200 starting chart (#596).
- [#570](https://github.com/s1rlon/factogent/issues/570) water/tile search tool.
- [#603](https://github.com/s1rlon/factogent/issues/603) huge-rock pathfinder stuck.
- Raising continuous vision above 5×5; radar / camera hacks.
- Observe FoW filter [#66](https://github.com/s1rlon/factogent/issues/66).
- Second plan files for #599 / #602.

## Player skills

Update how-only (same feature PR):

- [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md) — FoW / move bullets: vision **charts and generates** as the character walks (frontier expands with FoW); `move` does **not** hard-wall at the initial gen pad; sync `invalid destination` remains for water/cliff/blocked (and rare post-ensure gen failure). Error table: drop “ungenerated” as the default player-facing explanation for the ±224 wall. No goals/strategy. No allowlist / skill-id changes unless README one-liner needs “generate with FoW” clarity (optional).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (PM: #604 `active-plan` + Status `Todo`).
2. Add shared surface generate helper; call from `chart_vision` for the vision footprint; call from `validate_goal` (or pre-validate) for goal neighborhood; remove hard-only ungenerated reject.
3. Bump mod patch; wire docs + staging amend + skill how-only.
4. Offline guards + Offline CI; document live adjacency gate on seed `284042001`.
5. Open small feature PR referencing **#604** (close #599/#602 with it); different-agent review; consultant merges.

## Done when

- [ ] From edge of initial gen pad (~±224), adjacent `move` outside → sync `moving`; chunk becomes generated; agent can keep walking outward.
- [ ] Vision path requests+forces generation for the same 5×5 FoW footprint (`VISION_CHART_CHUNK_RADIUS = 2` unchanged).
- [ ] Water / cliff / entity-blocked exact goals still sync `invalid destination`; nested `mine.move` shares behavior.
- [ ] No hard prison solely from pre-ensure `is_chunk_generated`; staging/#321 “ungenerated” wording amended for FoW-driven generate.
- [ ] Docs + skill match; Offline CI green; far fog still empty for charted-only tools until explored.
- [ ] #599 / #602 closed as dupes with #604; #591/#570/#603 remain separate.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

1. **`force_generate_chunk_requests` cost:** Vision already 5×5; force-gen that footprint every vision tick could hitch. Prefer generate-only for chunks not yet generated; keep existing vision throttle; auditor may accept generate-on-edge-only if live hitch proves real — still must pass the ±224 adjacency gate.
2. **Race before first vision tick after arriving at edge:** validate-side ensure is the belt; do not rely on throttle alone.
3. **Charted-vs-generated mismatch:** After this slice, vision must not mark explored far beyond what generate covers for the same footprint — keep mark/generate/chart on the **same** AABB.
4. **#321 staging amend:** Reviewers must see explicit “fail closed on water/cliff/blocked; generate-with-FoW replaces ungenerated-as-invalid for frontier walk” — reject any implement that only deletes the check without requesting generation.
5. **Projects Status / `active-plan`:** Cloud may not flip Projects; PM/consultant set Status `Todo` + sole `active-plan` on #604.

## Related

- Canonical [#604](https://github.com/s1rlon/factogent/issues/604); dupes [#599](https://github.com/s1rlon/factogent/issues/599), [#602](https://github.com/s1rlon/factogent/issues/602).
- Prior validate [#321](https://github.com/s1rlon/factogent/issues/321) / polish [#387](https://github.com/s1rlon/factogent/issues/387); vision [#366](https://github.com/s1rlon/factogent/issues/366) / bookkeeping [#468](https://github.com/s1rlon/factogent/issues/468); starting chart [#591](https://github.com/s1rlon/factogent/issues/591); endless skill [#600](https://github.com/s1rlon/factogent/pull/600).

## Durable why (staged for PM backport)

See new thin staging file in the feature PR (recommended name `docs/staging-move-chunk-frontier-fow.md`): Decision = generation follows FoW removal (vision + move frontier ensure); Why = headless orphan otherwise prisons in initial gen pad while charted tools lie; Consequences = amend #321 ungenerated language; #591 still complementary; endless exploration unblocked for water/steam gates.
