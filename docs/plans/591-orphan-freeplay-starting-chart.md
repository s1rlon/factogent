# Plan: Orphan/QA freeplay ±200 starting chart

**GitHub issue:** [#591](https://github.com/s1rlon/factogent/issues/591)  
**After merge tip at plan write:** `2c4a58c` on `main` (`observe` belt_contents #583 / #590).  
**Root cause:** cloud store `internal/starting-chart-radius.md` (FAC-317 / consultant water-friction).  
**Amends:** [#366](https://github.com/s1rlon/factogent/issues/366) continuous-vision pin — **carefully** (starting chart is a **separate** freeplay one-shot; do **not** replace 5×5 walk vision).  
**Related:** [#468](https://github.com/s1rlon/factogent/issues/468) explored bookkeeping; [#341](https://github.com/s1rlon/factogent/issues/341) chart-tag ±16; complementary [#570](https://github.com/s1rlon/factogent/issues/570) tile/water search (**OOS**).

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Queue / parallel note

**Do not steal `active-plan` from [#575](https://github.com/s1rlon/factogent/issues/575)** (item-conservation / mine-pile cover-reject — currently sole `active-plan`). Issue #591 already has **`parallel`**. Drafting + auditor SIGNOFF in parallel is OK. When PM retargets `active-plan` onto #591 (or consultant authorizes sole focus), set Issue Status **`Todo`**. Until then keep #575 as sole `active-plan`.

| Queue | Role |
|---|---|
| **#591 (this plan)** | One-shot freeplay ±200 starting chart + explored mark; keep continuous 5×5 |
| [#575](https://github.com/s1rlon/factogent/issues/575) | Hold `active-plan` — **do not** fold into this PR |
| [#570](https://github.com/s1rlon/factogent/issues/570) | Tile/water search tool — **complementary, OOS** (query charted water; this slice restores *explored* start) |
| [#366](https://github.com/s1rlon/factogent/issues/366) / [#468](https://github.com/s1rlon/factogent/issues/468) | Continuous 5×5 + headless bookkeeping — **keep**; amend docs/staging wording only |

## Goal

Restore **vanilla freeplay’s ±200-tile starting chart** on orphan/QA worlds that never fire `on_player_created` → `chart_starting_area()`. After orphan bootstrap / first ensure on a fresh save, charted-only tools see the starting coast/lake on seed **`284042001`** without multi-hundred-tile scouting. Continuous walk vision stays **5×5 chunks**. **Agents do not merge.**

## Why (two layers — do not conflate)

| Layer | Vanilla | Factogent today | This slice |
|---|---|---|---|
| **Starting chart** | Freeplay `chart_starting_area`: `force.chart` **±200** tiles from force spawn once on first `on_player_created` | **Missing** (headless → zero players → freeplay never charts) | **Add** one-shot ±200 + `#468` explored mark |
| **Continuous reveal** | Wiki Player/Radar: **5×5 chunks** while body exists | `#366` `chart_vision` / `VISION_CHART_CHUNK_RADIUS = 2` | **Unchanged** |
| Chart-tag chrome | N/A | First-place **±16** (`#341`) | **Unchanged** |

`#366` staging correctly rejected a *permanent* blunt tile box for **walk vision**. Freeplay’s starting pad *is* a blunt tile AABB — but it is a **one-shot freeplay parity** layer, not a replacement for continuous chunk-centered reveal. Amend staging/docs to name both layers explicitly.

## Today on `main` (`2c4a58c`)

| Piece | Behavior |
|---|---|
| [`agent.chart_vision`](../../factorio-api/mod/factogent-api/agent.lua) | 5×5 chunk `force.chart` + `mark_vision_chunks_explored`; soft-fail |
| `ensure` / `bootstrap_if_needed` | Calls `chart_vision` + chart-tag; **no** ±200 starting pad |
| Chart-tag first place | ±16 then `add_chart_tag` |
| Map-gen | Seed `284042001` + peaceful — **no** chart settings |
| Offline guards | Assert `VISION_CHART_CHUNK_RADIUS = 2`, no `VISION_CHART_RADIUS = 64` |
| Docs / skill | Encode continuous 5×5 only; “not a blunt tile box” language |

Seed note: live fixtures cite deep water near **(-64,-57)**. From spawn ~(0,0), 5×5 chunk vision covers roughly **[-64, 96)×[-64, 96)** — that lake sits on the **west edge**. Vanilla ±200 charts **[-200, 200]²** and puts it well inside the initial explored set.

## Contract (binding)

1. **One-shot per save:** storage flag (e.g. `agent_starting_chart_done`) after the attempt — same honesty spirit as `agent_starters_granted` / `agent_world_bootstrapped` (failed chart still soft-fails and sets the flag so we do not spin).
2. **When:** on orphan **bootstrap** and/or **first successful ensure** path where the character exists (once). Prefer a small helper called from `bootstrap_if_needed` and from create/ensure after the body is valid — **not** every throttled `maybe_chart_vision` tick.
3. **Geometry:** tile AABB **±200** around **force spawn** on the character’s surface (`force.get_spawn_position(surface)` when available; else character position). Match freeplay default `chart_distance` **200**. Do **not** read freeplay remote in this slice (optional later); hardcode **200** with a named constant + comment citing freeplay.
4. **Actions:** (a) mark every chunk intersecting that AABB via `#468` bookkeeping (`mark_chunk_explored` loop — not only the 5×5 helper); (b) `force.chart` the same AABB; bookkeep **before** chart (headless order from `#468`). Soft-fail / `pcall` — **never** block writes or raise tool errors.
5. **Keep continuous vision:** `VISION_CHART_CHUNK_RADIUS = 2`, `chart_vision` / `maybe_chart_vision` / walk-settle wiring **unchanged**. Do **not** enlarge continuous vision to ±200. Do **not** enlarge chart-tag pad (±16 stays chrome).
6. **Versions:** bump `factogent-api` patch (behavior change). MCP bump only if that package’s convention requires it for docs-only — prefer mod-only if no MCP schema change.

## In scope

1. Mod helper + wire from bootstrap/ensure in [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) (+ call sites already in ensure/bootstrap).
2. Offline string/Lua guards: starting-chart helper + flag present; **still** assert 5×5 pin / no resurrected permanent `VISION_CHART_RADIUS = 64`; starting radius constant **200** named distinctly from vision chunk radius.
3. Docs: [`docs/architecture.md`](../architecture.md), [`docs/factorio-api.md`](../factorio-api.md) agent FoW paragraph — name **starting chart (±200 one-shot)** vs **continuous 5×5**.
4. Staging amend: [`docs/staging-orphan-fow-inspect-terrain.md`](../staging-orphan-fow-inspect-terrain.md) (and brief cross-note in [`docs/staging-headless-explored-chunks.md`](../staging-headless-explored-chunks.md) if bookkeeping AABB grows); optional new thin staging `docs/staging-freeplay-starting-chart.md` if cleaner than overloading #366 — index in [`docs/memory.md`](../memory.md) for PM backport.
5. Player skill how-only update (below).
6. Live/QA note: fresh world seed `284042001` → after bootstrap, `inspect_terrain` (or explored predicate) sees water near (-64,-57) **without** a long walk; a point **outside** ±200 stays empty/fogged.

### Size

One `feat:` PR ≪ 500 lines net (expect ≪ 200: helper + flag + docs/skill/tests). Reviewable alone.

## Out of scope

- Implementing [#570](https://github.com/s1rlon/factogent/issues/570) tile/water search / larger `inspect_terrain` radius.
- Changing map-gen seed, peaceful, or create-time map settings as a chart substitute.
- Replacing continuous 5×5 with a permanent ±200 box; raising `VISION_CHART_CHUNK_RADIUS`.
- Enlarging chart-tag ±16; connected-player Clanker / minimap paint without observer (`#468` exception stays).
- Honoring `remote.call("freeplay","get_chart_distance")` (optional later; default remains 200).
- Observe FoW filter [#66](https://github.com/s1rlon/factogent/issues/66).

## Player skills

Update how-only FoW section (same PR as feature):

- [`skill-library/coordinates-and-terrain/SKILL.md`](../../skill-library/coordinates-and-terrain/SKILL.md) — document **two layers**: (1) once-per-save freeplay-style **±200** starting chart around spawn; (2) ongoing **5×5 chunk** walk vision. Charted-only tools still empty beyond fog; far fog still needs `move` to explore. No goals/strategy. No allowlist / README skill-id changes unless README one-liner must mention starting chart (optional clarity).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (and PM has nominated #591 — keep #575 `active-plan` until that wave clears or consultant authorizes).
2. Add named constant + `chart_starting_area` (or equivalent) helper: ±200 AABB, chunk explored loop, soft `force.chart`; set once-per-save flag; call from bootstrap/ensure when character valid.
3. Leave `chart_vision` / throttle / settle / tag pad alone; bump mod patch.
4. Amend architecture + factorio-api + staging (+ memory index) so `#366` pin still forbids *continuous* blunt boxes but **allows** freeplay starting chart as a named one-shot.
5. Update `coordinates-and-terrain` skill FoW bullets.
6. Offline guards + Offline CI; document live gate on seed `284042001` (water inside ±200; far fog empty).
7. Open small `feat:` PR referencing #591; different-agent review; consultant merges.

## Done when

- [ ] Fresh QA world seed `284042001`: after orphan bootstrap, charted-only reads see the starting lake/coast inside ±200 without multi-hundred-tile scouting.
- [ ] Continuous walk vision remains **5×5 chunks** (`VISION_CHART_CHUNK_RADIUS = 2` unchanged).
- [ ] Starting chart runs **once per save** (storage flag); soft-fail; writes never depend on chart success.
- [ ] Chart-tag first-place pad remains ±16; no permanent ±200 continuous box.
- [ ] Docs + staging + skill distinguish **starting chart** vs **continuous reveal**; `#366` pin amended carefully (not gutted).
- [ ] Offline CI green; far unexplored area still empty for charted-only tools.
- [ ] Auditor **`SIGNOFF`** consumed before coding; #570 remains separate.

## Risks / open questions

1. **Amending `#366` language.** Reviewers must see an explicit two-layer table — reject any implement that “fixes” water by bumping continuous radius to a tile ±200.
2. **Spawn vs character center.** Pin force spawn (freeplay); if orphan `find_non_colliding_position` lands far from spawn on a pathological pad, starting chart still centers on spawn (vanilla). Call out in PR if live spawn≠(0,0) on this seed.
3. **Explored map size.** ±200 tile AABB ≈ **13×13 chunks** of bookkeeping keys once — fine for v0; do not invent eviction in this slice.
4. **Issue Project Status / `active-plan`:** Cloud may not flip Projects; PM/consultant set Status `Todo` + retarget `active-plan` when ready. Plan file alone does not steal the label from #575.
5. **Headless minimap:** API Done = `is_chunk_explored` / tool payloads; observer still needed for pixel paint (`#468`).

## Related

- Issue [#591](https://github.com/s1rlon/factogent/issues/591); complementary friction [#570](https://github.com/s1rlon/factogent/issues/570).
- Continuous vision plan/staging: [`366-orphan-fow-inspect-terrain.md`](366-orphan-fow-inspect-terrain.md), [`staging-orphan-fow-inspect-terrain.md`](../staging-orphan-fow-inspect-terrain.md), [`staging-headless-explored-chunks.md`](../staging-headless-explored-chunks.md).
- Chart-tag: [`341-clanker-orphan-chart-tag.md`](341-clanker-orphan-chart-tag.md).

## Durable why (staged for PM backport)

Implement PR amends [`docs/staging-orphan-fow-inspect-terrain.md`](../staging-orphan-fow-inspect-terrain.md) and/or adds [`docs/staging-freeplay-starting-chart.md`](../staging-freeplay-starting-chart.md) with Decision/Why/Consequences: one-shot freeplay ±200 is **parity with usual Factorio starts** on headless orphan worlds; continuous 5×5 remains the walk pin; `#468` bookkeeping covers the starting AABB too. Index from [`docs/memory.md`](../memory.md).
