# Plan: Charted remote `get_entity_inventory` (cross-surface)

**GitHub issue:** [#559](https://github.com/s1rlon/factogent/issues/559)  
**After merge tip at plan author:** `f2edacb` on `main` (mod **0.3.61** / MCP **0.3.59**; place ore occupied skip [#659](https://github.com/s1rlon/factogent/pull/659) for [#655](https://github.com/s1rlon/factogent/issues/655)).  
**Consultant binding (2026-12-11, amended same day):** far / map-range **read** of machine inventories when the entity is **not** in fog of war (**charted** / `agent.is_chunk_explored`) — **FoW is the only gate** for `get_entity_inventory`. Character **may be on a different surface** than the entity. **Why not same-surface:** a same-surface character gate would **always block spaceships** (and other non-Nauvis surfaces) because the orphan character often **lives elsewhere** while platforms/planets stay charted via radar/roboport/vision — map-view inventory inspect must still work. **Hand-reach stays** on `insert` / `take` (character must reach on the **entity’s surface**). Radars and roboports are the usual way FoW is cleared beyond walk vision. Same feature PR **must** update how-only skills + docs so agents compose remote **read** vs walk-to **write**.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#559](https://github.com/s1rlon/factogent/issues/559) the sole `active-plan`.** Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Drop or ignore the stale **`future`** label for this activation wave. Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#559 (this plan)** | Charted remote **get** (incl. cross-surface) — **sole pin** |
| [#560](https://github.com/s1rlon/factogent/issues/560) / [#561](https://github.com/s1rlon/factogent/issues/561) | Sibling remote ghost / rotate — **do not** fold into this PR |
| [#193](https://github.com/s1rlon/factogent/issues/193) | Multi-surface **topology / play** — related context only; **do not** park this get slice there |

## Goal

`get_entity_inventory` must read player-force machine inventories at **map / far range** and **across surfaces** (including **space platforms**) whenever the target entity’s chunk is **charted** for force `player` (`agent.is_chunk_explored` — engine chart **or** orphan vision bookkeeping, same predicate as `inspect_terrain` / `find_nearest` / `place_preview`). Uncharted (FoW) targets must **not** leak inventory (stable deny). Character location is **not** a get gate — requiring same-surface would **always block spaceships** while Clanker lives elsewhere. `insert` / `take` keep **`can_reach_entity`** on the entity’s surface → `out of range`. Docs + how-skills teach: poll charted machines remotely (any surface); clear FoW via walk vision / **radar** / **roboport**; walk into hand-reach on that surface only to write. **Agents do not merge.**

## Tip confirm (`origin/main` @ `f2edacb`)

| Fact | Evidence |
|---|---|
| Shared resolve for insert/take/**get** | [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) `resolve_character_and_entity` |
| Reach gate on **all three** | `if not character.can_reach_entity(entity) then return nil, "out of range"` |
| `get` path | `entity_inventory.get` → `resolve_character_and_entity(args, false)` (find-only; never spawns) |
| Same-surface character find | resolve finds character on target `surface` path → other-surface body can yield `no agent character` before reach |
| Docs | [`docs/factorio-api.md`](../factorio-api.md): insert/take/get all require `can_reach_entity` else `out of range` |
| Skill SoT | [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) groups **`insert` / `take` / `get_entity_inventory`** on one `reach_distance` ≈10 row |
| Charted predicate | [`agent.is_chunk_explored`](../../factorio-api/mod/factogent-api/agent.lua) (#366 / #468) |

## Contract (binding)

### Read vs write split

1. **Writes (`insert` / `take`):** keep resolve that ensures/finds the agent character **on the entity’s surface**, then **`character.can_reach_entity`** else `out of range`. Do **not** loosen reach for writes, `set_recipe`, `rotate`/`flip`, or `place`. Cross-surface write remains impossible without the character on that surface (expected).
2. **Read (`get_entity_inventory` only):** **FoW is the only gate.**
   - Stop requiring `can_reach_entity`.
   - Do **not** require the character to be on the entity’s surface (or treat other-surface character as `no agent character`). **Rationale (consultant):** same-surface-as-character would **always block spaceships** / other surfaces — Clanker commonly stays on Nauvis (or another body) while a **space platform** or planet remains charted; remote get must still read those inventories.
   - Prefer resolve that does **not** need a local character for the visibility check: force via `util.resolve_force("player")`; target must be player-force else `wrong force`; entity position’s chunk must pass `agent.is_chunk_explored(force, surface, chunk)` else **`uncharted`**. Still **never spawn** a character for get.
   - If a character lookup remains for logging/legacy, it must not fail the call solely because `character.surface ~= entity.surface`.
3. **No teleport** for a read; no free items; no observer hijack; no nested `move`.
4. Aim / find / inventory keys / completeness payload stay as today (nearest machine within ≤1 tile of `(x,y)` on the resolved `surface`; optional `name`; fuel/input/output completeness). Do **not** invent new MCP tools or keys.
5. Optional `surface` arg is **in scope** for cross-surface aims (default nauvis resolution unchanged).

### FoW / chart honesty

- Predicate: existing `agent.is_chunk_explored` (engine charted **or** vision bookkeeping) — no god-view past fog.
- Usual FoW clearers beyond walk vision: powered **`radar`** and **`roboport`** coverage (vanilla force chart). Teach that in skills/docs; this slice does **not** implement new radar/roboport tools.

### Versions / size

- Patch-bump `factogent-api` **0.3.61 → 0.3.62** and MCP `SERVER_INFO` **0.3.59 → 0.3.60** (or tip-at-implement +1).
- One `feat:` PR ≪ 400 lines net after SIGNOFF (expect ≪ 300: resolve split + FoW-only get + cross-surface find + docs/skills/tests). This plan PR is docs-only.

## In scope

1. Split read resolve so `get` uses charted FoW gate only (no hand-reach; no same-surface character requirement); keep write resolve on entity-surface reach.
2. Docs: [`docs/factorio-api.md`](../factorio-api.md) insert/take/get paragraph + tool table; MCP tool/README one-liners that currently say all three need reach.
3. Offline CI guards (Lua/string): get path must **not** call `can_reach_entity`; get must reference `is_chunk_explored` / `uncharted`; insert/take still assert reach / `out of range`; assert get does not hard-require same-surface character.
4. Live / `FACTOGENT_LIVE` (seed **284042001** preferred):
   - Charted player-force furnace/chest **beyond** `reach_distance` on same surface → `get_entity_inventory` **ok**.
   - Same far entity → `insert` / `take` → **`out of range`** (no transfer).
   - Uncharted / FoW entity → get → **`uncharted`** (no inventory leak).
   - **Cross-surface (required when a second surface exists in the fixture / Space Age save):** character on surface A, charted player-force machine on surface B → get with `surface=B` **ok**; insert/take on B without character on B still fail reach / no character as today.
   - In-reach same-surface charted get still works (regression).
5. **Player skills** — same implement PR (below). **Required**, not optional.

## Out of scope

- Removing reach from `insert` / `take` / `set_recipe` / `rotate` / `flip` / hand `place`.
- Implementing radar/roboport **placement** skills or new MCP tools (only teach that they clear FoW).
- Remote ghost place [#560](https://github.com/s1rlon/factogent/issues/560) / remote rotate [#561](https://github.com/s1rlon/factogent/issues/561).
- Blueprint books / bots [#96](https://github.com/s1rlon/factogent/issues/96).
- Observe FoW entity filter [#66](https://github.com/s1rlon/factogent/issues/66) (complementary; not inventory).
- Module inventory [#163](https://github.com/s1rlon/factogent/issues/163).
- Full multi-surface **player topology** / platform lifecycle ([#193](https://github.com/s1rlon/factogent/issues/193)) — get works whenever the target chunk is charted; topology play remains separate.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID. Consultant: agents must learn that **`get_entity_inventory` reads charted / non-FoW entities at map range (including other surfaces)**; **`insert` / `take` still need hand-reach on the entity’s surface**.

| Skill / doc | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | **Primary SoT.** Split the reach table: **`get_entity_inventory`** → **FoW-only** charted-chunk read (`agent.is_chunk_explored`); map-range OK; **cross-surface OK** when that surface’s chunk is charted; deny **`uncharted`**. Keep **`insert` / `take`** (and `set_recipe` / `rotate` / `flip`) on **`can_reach_entity` → `reach_distance` ≈10** on the **entity’s surface** → `out of range`. FoW section: beyond walk vision, powered **radar** / **roboport** chart force area (usual clearers). Error table: **`uncharted`** → explore / radar / roboport / vision first — do not treat get fails as “always move closer” or “must be on that planet.” |
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) | Poll fuel/status with remote **`get_entity_inventory`** when charted; **`insert` fuel** still requires **`move`** into ≈10 on that surface. |
| [`smelt-in-stone-furnace`](../../skill-library/smelt-in-stone-furnace/SKILL.md) | Poll plates via remote get when charted; **`insert`/`take`** still walk-to-reach. |
| [`machine-to-machine-feed`](../../skill-library/machine-to-machine-feed/SKILL.md) | Optional one-liner: verify buffers with remote get; character insert/take still reach-gated. |
| [`critic-check`](../../skill-library/critic-check/SKILL.md) | Charted remote get is enough to poll (incl. other surfaces when charted); no need to stand next to every machine. |
| [`space-platform-basics`](../../skill-library/space-platform-basics/SKILL.md) / surface skills | **Required one-liner:** remote `get_entity_inventory` works on a charted platform/planet even when Clanker is **not** on that surface (same-surface gate would always block ships); writes still need presence + reach on the entity’s surface. |
| [`docs/factorio-api.md`](../factorio-api.md) + MCP prose | Same compose rule in API docs (not skill, but **same PR**). |

No allowlist churn. Touch `skill-library/README.md` only if a one-liner needs “remote charted get (cross-surface) vs hand write.” Do **not** teach goals/strategy.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (PM: #559 sole `active-plan` + Status `Todo`).
2. Split resolve: write path keeps entity-surface reach; get path FoW-only (`is_chunk_explored` → `uncharted` / success); never spawn on get; allow entity `surface` ≠ character surface.
3. Patch-bump mod + MCP; update `docs/factorio-api.md` + MCP tool/README copy.
4. Offline CI guards; live gates (far charted get ok; far write `out of range`; FoW get `uncharted`; cross-surface charted get when fixture allows).
5. Update Player skills listed above in the **same** feature PR.
6. Open small `feat:` PR referencing #559; different-agent review; consultant merges.

## Done when

- [ ] Far charted player-force machine (same surface): `get_entity_inventory` returns inventories without hand-reach.
- [ ] Charted machine on another surface than the character: get succeeds (FoW-only); no false `no agent character` / `out of range` solely from surface mismatch.
- [ ] Same far / other-surface machine: `insert` / `take` still require character on that surface + reach (`out of range` / no character as appropriate); no transfer when out of reach.
- [ ] Uncharted / FoW target: get returns `uncharted` with no inventory leak.
- [ ] In-reach same-surface charted get + write paths still work (regression).
- [ ] Docs + **Player skills** teach FoW-only remote **read** (cross-surface; radar/roboport clear FoW) vs hand-reach **write** in the **same** implement PR.
- [ ] Offline CI green; live gates documented/run.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

1. **Error string `uncharted` vs reuse `out of range`:** Binding prefers **`uncharted`** so agents do not `move` / surface-hop thinking reach will help a fogged read. Auditor may rename; keep write errors unchanged.
2. **Get without any agent character / same-surface:** FoW-only suggests force + charted entity is enough; prefer **not** requiring a living orphan for get. **Reject** any implement that reintroduces same-surface-as-character — that permanently breaks spaceship / other-surface remote reads while Clanker lives elsewhere.
3. **Cross-surface live fixture:** Cloud/local may lack a second surface on default Nauvis-only smoke — document a Space Age / multi-surface gate; offline must still prove the resolve split.
4. **God-view temptation:** Must use `is_chunk_explored` only — never raw inventory past FoW.
5. **Sibling Issues #560/#561:** Do not broaden this PR into remote place/rotate.
6. **Projects Status:** Cloud may not flip Status; PM/consultant hygiene.

## Related

- Canonical [#559](https://github.com/s1rlon/factogent/issues/559); siblings [#560](https://github.com/s1rlon/factogent/issues/560), [#561](https://github.com/s1rlon/factogent/issues/561).
- Shared reach origin [#135](https://github.com/s1rlon/factogent/issues/135); FoW / charted [#66](https://github.com/s1rlon/factogent/issues/66), [#366](https://github.com/s1rlon/factogent/issues/366), [#468](https://github.com/s1rlon/factogent/issues/468).
- Multi-surface topology [#193](https://github.com/s1rlon/factogent/issues/193) — context only; **this get slice is in scope here**.
- Hand-reach instruction friction [#557](https://github.com/s1rlon/factogent/issues/557) (different family — keep write reach).

## Durable why (staged for PM backport)

**Decision:** Machine inventory **reads** follow vanilla map-view spirit on **charted** chunks only (`is_chunk_explored`), including **cross-surface** / spaceships; machine inventory **writes** stay hand-reach on the entity’s surface.  
**Why:** A same-surface character gate would **always block spaceships** (and other surfaces) because the orphan often lives elsewhere while those surfaces stay charted via radar/roboport/vision. Far polling without teleport matches map view; FoW honesty matches other charted reads; writes must not become god-mode logistics.  
**Consequences:** Skills/docs split get vs insert/take and call out ship/platform remote poll; get is not parked on #193; siblings #560/#561 need their own FoW decisions when planned.
