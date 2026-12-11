# Plan: Charted remote `get_entity_inventory` (Nauvis)

**GitHub issue:** [#559](https://github.com/s1rlon/factogent/issues/559)  
**After merge tip at plan author:** `f2edacb` on `main` (mod **0.3.61** / MCP **0.3.59**; place ore occupied skip [#659](https://github.com/s1rlon/factogent/pull/659) for [#655](https://github.com/s1rlon/factogent/issues/655)).  
**Consultant binding (2026-12-11):** far / map-range **read** of machine inventories when the entity is **not** in fog of war (**charted** / `agent.is_chunk_explored`); **hand-reach stays** on `insert` / `take`. Same feature PR **must** update how-only skills + docs so agents compose remote **read** vs walk-to **write**.  
**Scope trim:** FAC-304 / issue title multi-surface remote ops is too broad for one reviewable PR — this plan is **Nauvis charted remote get only**; cross-surface / other-planet remote inventory is **OOS** (keep on [#193](https://github.com/s1rlon/factogent/issues/193) / reopen when multi-map lands).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#559](https://github.com/s1rlon/factogent/issues/559) the sole `active-plan`.** No other open Issue currently carries the label (tip after #659). Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Drop or ignore the stale **`future`** label for this activation wave. Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#559 (this plan)** | Charted Nauvis remote **get** — **sole pin** |
| [#560](https://github.com/s1rlon/factogent/issues/560) / [#561](https://github.com/s1rlon/factogent/issues/561) | Sibling remote ghost / rotate — **do not** fold into this PR |
| [#193](https://github.com/s1rlon/factogent/issues/193) | Multi-surface topology — deferred; multi-surface get OOS here |

## Goal

`get_entity_inventory` must read player-force machine inventories at **map / far range** when the target entity’s chunk is **charted** for force `player` (`agent.is_chunk_explored` — engine chart **or** orphan vision bookkeeping, same predicate as `inspect_terrain` / `find_nearest` / `place_preview`). Uncharted (FoW) targets must **not** leak inventory (stable deny). `insert` / `take` keep **`can_reach_entity`** → `out of range`. Docs + how-skills teach: poll machines remotely when charted; walk into hand-reach only to write. **Agents do not merge.**

## Tip confirm (`origin/main` @ `f2edacb`)

| Fact | Evidence |
|---|---|
| Shared resolve for insert/take/**get** | [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) `resolve_character_and_entity` |
| Reach gate on **all three** | `if not character.can_reach_entity(entity) then return nil, "out of range"` |
| `get` path | `entity_inventory.get` → `resolve_character_and_entity(args, false)` (find-only; never spawns) |
| Docs | [`docs/factorio-api.md`](../factorio-api.md): insert/take/get all require `can_reach_entity` else `out of range` |
| Skill SoT | [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) groups **`insert` / `take` / `get_entity_inventory`** on one `reach_distance` ≈10 row |
| Charted predicate | [`agent.is_chunk_explored`](../../factorio-api/mod/factogent-api/agent.lua) (#366 / #468) |

## Contract (binding)

### Read vs write split

1. **Writes (`insert` / `take`):** keep today’s shared resolve + **`character.can_reach_entity`** else `out of range`. Do **not** loosen reach for writes, `set_recipe`, `rotate`/`flip`, or `place`.
2. **Read (`get_entity_inventory` only):** stop requiring `can_reach_entity`. After the same aim / force / find rules:
   - Resolve agent character with **`find_agent_character` only** (still **never spawn**).
   - Same-surface Nauvis: character must exist on the target surface (default nauvis) else `no agent character` (unchanged).
   - Target must remain player-force else `wrong force`.
   - **FoW gate:** entity position’s chunk must pass `agent.is_chunk_explored(force, surface, chunk)` else return **`uncharted`** (prefer this distinct string — do **not** overload `out of range`, which stays hand-reach for writes).
3. **No teleport** for a read; no free items; no observer hijack; no nested `move`.
4. Aim / find / inventory keys / completeness payload stay as today (nearest machine within ≤1 tile of `(x,y)`; optional `name`; fuel/input/output completeness). Do **not** invent new MCP tools or keys.
5. Optional `surface` arg may remain for API symmetry, but **other-surface success paths are OOS** — if character is not on that surface, today’s `no agent character` is acceptable; do **not** add cross-surface character lookup in this slice.

### Versions / size

- Patch-bump `factogent-api` **0.3.61 → 0.3.62** and MCP `SERVER_INFO` **0.3.59 → 0.3.60** (or tip-at-implement +1).
- One `feat:` PR ≪ 400 lines net after SIGNOFF (expect ≪ 250: resolve split + FoW gate + docs/skills/tests). This plan PR is docs-only.

## In scope

1. Split read resolve so `get` uses charted FoW gate instead of hand-reach; keep write resolve on reach.
2. Docs: [`docs/factorio-api.md`](../factorio-api.md) insert/take/get paragraph + tool table; MCP tool/README one-liners that currently say all three need reach.
3. Offline CI guards (Lua/string): get path must **not** call `can_reach_entity`; get must reference `is_chunk_explored` / `uncharted`; insert/take still assert reach / `out of range`.
4. Live / `FACTOGENT_LIVE` (seed **284042001** preferred):
   - Place or use a charted player-force furnace/chest **beyond** `reach_distance` (~10+) from the orphan → `get_entity_inventory` **ok** with real inventories.
   - Same far entity → `insert` / `take` → **`out of range`** (no transfer).
   - Uncharted / FoW entity (fixture chart omit or far fog) → get → **`uncharted`** (no inventory leak).
   - In-reach charted get still works (regression).
5. **Player skills** — same implement PR (below). **Required**, not optional.

## Out of scope

- **Multi-surface / cross-planet remote get** (issue title / FAC-304 broad remote ops) — defer to [#193](https://github.com/s1rlon/factogent/issues/193) when multi-map is in wave; note in PR/Issue comment that acceptance “across surfaces” waits.
- Removing reach from `insert` / `take` / `set_recipe` / `rotate` / `flip` / hand `place`.
- Remote ghost place [#560](https://github.com/s1rlon/factogent/issues/560) / remote rotate [#561](https://github.com/s1rlon/factogent/issues/561).
- Blueprint books / bots [#96](https://github.com/s1rlon/factogent/issues/96).
- Observe FoW entity filter [#66](https://github.com/s1rlon/factogent/issues/66) (complementary; not inventory).
- Module inventory [#163](https://github.com/s1rlon/factogent/issues/163).
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID. Consultant: agents must learn that **`get_entity_inventory` reads charted / non-FoW entities at map range**; **`insert` / `take` still need hand-reach**.

| Skill / doc | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | **Primary SoT.** Split the reach table: **`get_entity_inventory`** → charted-chunk read (`agent.is_chunk_explored` / not FoW); map-range OK; deny **`uncharted`**. Keep **`insert` / `take`** (and `set_recipe` / `rotate` / `flip`) on **`can_reach_entity` → `reach_distance` ≈10** → `out of range`. Aim-radius note: ≤1 tile still picks the entity; only **writes** still need hand-reach after aim. Error table: add **`uncharted`** → explore / vision / chart first; do not treat get fails as “always move closer.” |
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) | Poll fuel/status with remote **`get_entity_inventory`** when the drill is charted; **`insert` fuel** still requires **`move`** into ≈10. |
| [`smelt-in-stone-furnace`](../../skill-library/smelt-in-stone-furnace/SKILL.md) | Poll plates via remote get when charted; **`insert`/`take`** still walk-to-reach. |
| [`machine-to-machine-feed`](../../skill-library/machine-to-machine-feed/SKILL.md) | Optional one-liner: verify chest/machine buffers with remote get; character insert/take handoff still reach-gated. |
| [`critic-check`](../../skill-library/critic-check/SKILL.md) | Where gates already use optional `get_entity_inventory`, note charted remote read is enough (no need to stand next to every machine to poll). |
| [`docs/factorio-api.md`](../factorio-api.md) + MCP prose | Same compose rule in API docs (not skill, but **same PR**). |

No allowlist churn. Touch `skill-library/README.md` only if a one-liner needs “remote charted get vs hand write.” Do **not** teach goals/strategy. Burner plate skills may keep a short “compose coordinates-and-terrain” pointer rather than duplicating the full table.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (PM: #559 sole `active-plan` + Status `Todo`).
2. Split resolve: write path keeps reach; get path uses `is_chunk_explored` → `uncharted` / success; never spawn on get.
3. Patch-bump mod + MCP; update `docs/factorio-api.md` + MCP tool/README copy.
4. Offline CI guards; live gates (far charted get ok; far write `out of range`; FoW get `uncharted`).
5. Update Player skills listed above in the **same** feature PR.
6. Open small `feat:` PR referencing #559; different-agent review; consultant merges.

## Done when

- [ ] Far charted player-force machine: `get_entity_inventory` returns inventories without standing in hand-reach.
- [ ] Same far machine: `insert` / `take` still `out of range` (no transfer).
- [ ] Uncharted / FoW target: get returns `uncharted` with no inventory leak.
- [ ] In-reach charted get + write paths still work (regression).
- [ ] Docs + **Player skills** teach remote charted **read** vs hand-reach **write** in the **same** implement PR.
- [ ] Offline CI green; live gates documented/run.
- [ ] Multi-surface remote get explicitly still open / deferred (#193) — not claimed done by this PR.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

1. **Error string `uncharted` vs reuse `out of range`:** Binding prefers **`uncharted`** so agents do not `move` into fog thinking reach will help. Auditor may rename; keep write errors unchanged.
2. **Character required for get:** Still need orphan on Nauvis for force / find-character. Acceptable for Nauvis-only; multi-surface lookup deferred.
3. **God-view temptation:** Must use `is_chunk_explored` only — never raw `find_entities` inventory past FoW.
4. **Sibling Issues #560/#561:** Do not broaden this PR into remote place/rotate even if FoW rule is the same family.
5. **Projects Status / `future` label:** Cloud may not flip Status or remove `future`; PM/consultant hygiene.

## Related

- Canonical [#559](https://github.com/s1rlon/factogent/issues/559); siblings [#560](https://github.com/s1rlon/factogent/issues/560), [#561](https://github.com/s1rlon/factogent/issues/561).
- Shared reach origin [#135](https://github.com/s1rlon/factogent/issues/135); FoW / charted [#66](https://github.com/s1rlon/factogent/issues/66), [#366](https://github.com/s1rlon/factogent/issues/366), [#468](https://github.com/s1rlon/factogent/issues/468).
- Multi-surface topology [#193](https://github.com/s1rlon/factogent/issues/193) (OOS here).
- Hand-reach instruction friction [#557](https://github.com/s1rlon/factogent/issues/557) (different family — keep write reach).

## Durable why (staged for PM backport)

**Decision:** Machine inventory **reads** follow vanilla map-view spirit on **charted** chunks (`is_chunk_explored`); machine inventory **writes** stay hand-reach. Nauvis-only until multi-surface topology lands.  
**Why:** Far polling without teleport matches map view and avoids walk-thrash for status checks; FoW honesty matches other charted reads; writes must not become god-mode logistics.  
**Consequences:** Skills/docs split get vs insert/take; multi-surface get stays a follow-up on #193; siblings #560/#561 need their own FoW decisions when planned.
