# Plan: Surface resource tiles on `place_preview` drill drop sites

**GitHub issue:** [#804](https://github.com/s1rlon/factogent/issues/804)
**After merge:** [#1036](https://github.com/s1rlon/factogent/pull/1036) @ `a07532bb22091694267d671d00dde3bab3382344787fbdf91ce6d22869929646` (mod **0.3.118** / MCP **0.3.128** / Factorio **2.1.28**)

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Charted `place_preview` rows for a mining drill report when the projected drop tile carries a resource, so an agent can tell ore-under-the-chute from empty ground **before** `place`. `would_drop_on` stays the catchable-receiver field (`"ground"` or an entity ref). Done means a burner-drill preview whose drop tile is coal or iron includes sparse `drop_tile_resource: {name, amount}`, a clean drop tile omits that field, and skills read the new field instead of treating `"ground"` as resource-free. **Agents do not merge.**

## Today on `main`

Verified on `a07532b` (mod **0.3.118**, Factorio **2.1.28**, QA seed `1111111111`). The preview gap in [#804](https://github.com/s1rlon/factogent/issues/804) is **still present**.

| Piece | Behavior |
|---|---|
| [`place_preview.lua`](../../factorio-api/mod/factogent-api/place_preview.lua) `PORT_TARGET_SKIP` (`:28-33`) | `resource = true`. Port lookup never returns a resource as `would_drop_on`. |
| `port_target_at` (`:172-186`) | Charted port with no catchable entity → `"ground"`. |
| `attach_projection` (`:278-283`) | Sets `would_drop_on` from that lookup. No drop-tile resource field. |
| [`would_cover_resources`](../../factorio-api/mod/factogent-api/place_preview.lua) (`:190-256`) | Aggregates ore under the **mining area**, not the drop tile. |
| Docs / MCP | `factorio-mcp/README.md` and `docs/factorio-api.md` still describe `would_drop_on` as `"ground"` or an entity ref. `json.dumps(TOOLS)` is **44_000 / 44_000**. |
| Skills | `setup-mining-drill` and `coordinates-and-terrain` already warn that `"ground"` can still be an ore tile, a pile, or a ghost, and tell the agent to `observe`. |

Live probe (same tip, in-VM headless):

- `place_preview` `burner-mining-drill` at `(18, 37)` south: `placeable: true`, `would_drop_on: "ground"`, `drop_position` `{x: 18.34765625, y: 38.296875}`. Drop tile `[18, 38]` is `coal` amount **427**.
- Same aim east: `would_drop_on: "ground"`, drop tile `[19, 36]` has **no** resource.
- Scan `radius=8` `directions=cardinals` around coal `(18.5, 37.5)`: **15 / 20** `valid[]` hits were `"ground"` with a resource on the drop tile.
- After `place` + coal fuel, **both** south (resource drop) and east (clean drop) sat `waiting_for_space_in_destination` with **one** `iron-ore` pile on `drop_position`. Live Factorio 2.1.28 **does** drop that first item onto a resource tile. The stall matches the uncovered ground-drop case already in the skills, including a clean tile.

Issue text that says resource tiles reject the first drop / yield zero output is **stale** against 2.1.28. The remaining defect is the preview contract: `"ground"` hides whether the chute tile is ore.

## Contract (binding)

Keep `#733` `would_drop_on` / `would_pickup_from` meaning. Do **not** fold resource occupancy into `would_drop_on` (`"resource-blocked"` would lie about inserters and about the live first drop).

Add sparse **`drop_tile_resource`** on **mining-drill** preview rows only:

```json
{"name": "coal", "amount": 427}
```

| When | Emit |
|---|---|
| Charted mining-drill row with projected `drop_position`, drop-tile chunk charted, resource on that tile | `drop_tile_resource` `{name, amount}` |
| Charted drill row, drop tile has no resource | **omit** the key |
| Drop-tile chunk uncharted, or single-point / scan row already omits world fields | **omit** (same FoW rule as `would_drop_on`) |
| Inserter / non-drill preview | **omit** (inserters may drop onto ore) |
| Catchable entity already on the drop tile (`would_drop_on` is a ref) | still emit `drop_tile_resource` when a resource shares that tile; occupancy of ore is independent of the receiver |

Lookup (dot-style `find_entities_filtered`; same `#760` quantized drop-tile fallback as `port_target_at`):

1. Gate on `agent.is_chunk_explored` for the drop tile. Uncharted → omit.
2. `type = "resource"` at `drop_position`, then the inset tile area `{{fx+0.01, fy+0.01}, {fx+0.99, fy+0.99}}`.
3. First valid resource: pcall `name` and [`LuaEntity.amount`](https://lua-api.factorio.com/2.1.28/classes/LuaEntity.html) (`ResourceEntity` only). Missing amount → `0`.
4. Do **not** change `placeable`, scan membership, `HIT_CAP`, `cover_tile` / `drop_at`, or `PORT_TARGET_SKIP`.

`place` stays successful on these sites. Preview remains read-only.

Lua API facts used here (Factorio **2.1.28**): [`LuaEntity.drop_position`](https://lua-api.factorio.com/2.1.28/classes/LuaEntity.html) is the drill output point; [`LuaEntityPrototype.vector_to_place_result`](https://lua-api.factorio.com/2.1.28/classes/LuaEntityPrototype.html) is the MiningDrill / CraftingMachine north-facing offset already used by preview; [`LuaSurface.find_entities_filtered`](https://lua-api.factorio.com/2.1.28/classes/LuaSurface.html) `position` / `area` + `type` has **no** fog predicate — keep the chart gate.

## In scope

One `fix:` PR, well under 400 net lines.

- **Mod:** `place_preview.lua` helper + attach on both single-point and scan paths; `info.json` patch bump.
- **MCP:** `mcp_constants.py` `place_preview` description (budget-safe); `SERVER_INFO` patch bump. No input-schema change.
- **Tests:** offline Lua/docs/skill guards; extend live `test_place_preview_enrichment` (do **not** add a method). `LIVE_TEST_COUNT` stays **91**.
- **Docs:** `docs/factorio-api.md` `place_preview`; `factorio-mcp/README.md` matching row / paragraph; `docs/architecture.md` only if the `place_preview` clause still implies `"ground"` means empty.
- **Staging:** `docs/staging-804-place-preview-drop-tile-resource.md` + `docs/memory.md` Cloud staging index.
- **Player skills:** same PR (below).

Next versions on this tip: mod **0.3.119**, MCP **0.3.129**. Read both from `main` at implement time and bump +1.

Why one PR: one Lua helper, docs/skills/tests, no new tool.

## Out of scope

- Changing vanilla drill drop rules or making `place` reject resource drop tiles.
- Rewriting `would_drop_on` to `"resource"` / `"resource-blocked"`.
- Preview fields for ground piles, `entity-ghost`, or poles ([#804](https://github.com/s1rlon/factogent/issues/804) later comments). Skills already say `"ground"` can hide a pile or ghost; `observe` / `observe_map` remain the check.
- Post-place stall-reason strings on `get_entity` / `observe` (`waiting_for_space_in_destination` stays as today).
- Filtering scan `valid[]` to drop resource-chute sites.
- [#967](https://github.com/s1rlon/factogent/issues/967), [#1033](https://github.com/s1rlon/factogent/issues/1033), [#1034](https://github.com/s1rlon/factogent/issues/1034).
- Inserter `would_drop_on` resource reporting.

## Player skills

**Required.** Same implement PR. How-only, surface-agnostic, no new skill ID, no allowlist / README catalog churn.

| Skill | Update |
|---|---|
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) | After reading `drop_position` / `would_drop_on`, read sparse `drop_tile_resource`. Present → that chute tile is ore (`name` + `amount`); `"ground"` still means no catchable receiver. Prefer a site whose drop tile is resource-free **or** cover `drop_position` with belt / chest / furnace (existing catch workflow). Keep the live 2.1.28 rule: uncovered drop (resource tile **or** clean ground) drops **one** item then `waiting_for_space_in_destination`. Keep pile / ghost honesty. |
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Same `drop_tile_resource` read. Stay ≤ **14_000** B (`SKILL.md` is **11_383** B on this tip). Update `test_miner_drop_cases_skill_contract` so the honesty tokens still hold and `drop_tile_resource` is required. |
| Other skills | **N/A.** Inserter / ghost skills do not place drills. |

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Add charted drop-tile resource lookup in `place_preview.lua`; attach sparse `drop_tile_resource` on mining-drill rows in both preview paths. Leave `PORT_TARGET_SKIP` and `would_drop_on` unchanged.
3. Patch-bump mod + MCP. Docs / README / budget-safe tool prose (`json.dumps(TOOLS)` must stay ≤ 44_000; trim other `TOOLS` text if needed; do **not** raise the ceiling).
4. Offline guards + extend `test_place_preview_enrichment`. Restart Factorio (mods do not hot-reload) and start a fresh MCP process.
5. Update the two skills and the skill contract test.
6. Open `fix:` PR referencing #804. Different-agent review. Consultant merges.

## Live proof

Extend [`test_place_preview_enrichment`](../../factorio-mcp/live_tests/test_live_vision.py) (map-tolerant, seed-agnostic):

1. Find a charted `burner-mining-drill` preview whose drop tile has a resource (discover on the live world; the `(18, 37)` south fixture above is an example on seed `1111111111`, not a pin). Assert `would_drop_on == "ground"` **and** `drop_tile_resource.name` / `amount` match a live `type=resource` read of that tile.
2. Find a charted drill preview whose drop tile has **no** resource. Assert `drop_tile_resource` is absent and `would_drop_on` is still `"ground"` or a catch ref.
3. Fogged single-point drill preview still omits `drop_tile_resource` with the other world fields.
4. Existing `#733` snapped / `drop_position` / `would_cover_resources` / `cover_tile` / inserter `drop_at` assertions stay green.

Do **not** require a fueled stall assertion in this live method; the stall is vanilla uncovered-ground behavior and is already skill-documented.

## Done when

- [ ] Charted drill preview with a resource on the drop tile returns `drop_tile_resource: {name, amount}` and still reports `would_drop_on: "ground"` when no catchable receiver is present.
- [ ] Charted drill preview with a resource-free drop tile omits `drop_tile_resource`.
- [ ] Uncharted preview / uncharted drop-tile chunk omits the field. Inserter rows omit it.
- [ ] `place` on a resource-drop site still succeeds. `would_cover_resources` unchanged.
- [ ] Offline CI green. `LIVE_TEST_COUNT` remains 91. `json.dumps(TOOLS)` ≤ 44_000. `coordinates-and-terrain` ≤ 14_000 B.
- [ ] Docs, README, skills, tool text, staging note, and both versions updated. Restart note in the PR body.
- [ ] Issue **#804** sole **`active-plan`**. Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Stale Issue engine claim.** Implementor must not document “resource tiles reject drill drops.” Live 2.1.28 dropped one item onto coal, then stalled, same as clean ground.
- **Drop-tile vs mining-area.** `would_cover_resources` is the mining square. `drop_tile_resource` is only the chute tile. Both can be present.
- **Quantized `drop_position`.** Reuse the `#760` inset tile fallback so a drop a few thousandths off the resource collision still counts.
- **Prompt / skill budgets.** `TOOLS` is already at 44_000 B; `coordinates-and-terrain` has ~2.6 KB headroom.
- **Issue Status.** Planner labels `active-plan`. Projects **Todo** needs `project` token scope; Cloud/`repo`-only tokens often cannot write Status — PM/consultant if needed.

## Durable why (staged for PM backport)

Cloud session: git + GitHub Issues only. Target ai-memory path `decisions/place-preview-drop-tile-resource.md`.

**Decision:** Keep `would_drop_on` as catchable-receiver (`"ground"` or entity ref). Add sparse mining-drill `drop_tile_resource: {name, amount}` when the charted projected drop tile holds a resource.

**Why:** `#733` skips `resource` in port lookup, so `"ground"` hid ore on the chute. Agents could not see that from preview. Live Factorio 2.1.28 still drops one item onto that ore tile and then stalls, same as clean ground; folding `"resource-blocked"` into `would_drop_on` would mis-state both inserters and the first drop.

**Consequences:** Preview stays read-only; `place` still succeeds; pile / ghost / stall-reason work stays later; skills read the new field and keep `"ground"` honesty.
