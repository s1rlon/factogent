# Plan: Factorio 2.1 `place.direction` (string names)

**GitHub issue:** [#197](https://github.com/s1rlon/factogent/issues/197)
**After merge:** [#212](https://github.com/s1rlon/factogent/pull/212) @ `52e439b` (inventory alias / drill ground-dump). Finding filed after [#192](https://github.com/s1rlon/factogent/pull/192) @ `d0aebbe`. Prior queue note from [#195](https://github.com/s1rlon/factogent/issues/195) plan: this is the next P0 after aliases.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#197](https://github.com/s1rlon/factogent/issues/197) the sole `active-plan`.** Do **not** combine with [#196](https://github.com/s1rlon/factogent/issues/196) / [#208](https://github.com/s1rlon/factogent/issues/208) in this feature PR.

| Ordered P0 queue | Why separate |
|---|---|
| **#197 (this plan)** | MCP/Lua `place.direction` still documents Factorio **1.1** `0/2/4/6`, so schema-adherent clients cannot face **south (`8`) / west (`12`)** and mis-send diagonals as cardinals — blocks drill→collector / belt / inserter orientation |
| **#196 next** | Partial `insert`/`take` rollback vs lying `ok=false` — inventory **transfer** contract; different file/domain |
| **#208 last** | Furnace `insert` into `output` accepts coal and jams smelting — filter/reject wrong-slot writes once transfer semantics are honest |

## Goal

Align the `place` direction contract with Factorio **2.1** `defines.direction` so MCP clients can orient directional entities on all four cardinals (and optional octants) without raw numeric drift. Done means: schema + Lua + docs use **string direction names** mapped via `defines.direction[name]`; offline schema tests reject the old `0/2/4/6` enum; live placement proves north/east/south/west set `entity.direction` correctly on a directional prototype. **Agents do not merge.**

## Today on `main` (`52e439b`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.8**; `factorio_version` **2.1** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.5**; `place.direction` number enum **`[0, 2, 4, 6]`** with 1.1 prose |
| [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) | Requires numeric `direction` (default `0`); passes raw number into `can_place_entity` / `create_entity` |
| Docs | [`factorio-mcp/README.md`](../../factorio-mcp/README.md) still says `0/2/4/6`; [`docs/factorio-api.md`](../factorio-api.md) lists `direction` without 2.1 semantics |
| Walk helper | [`util.DIR_OCTANTS`](../../factorio-api/mod/factogent-api/util.lua) already uses Factorio 2.x octant *defines* for `direction_toward` — place schema did not follow |

**Factorio 2.x facts (binding):** `defines.direction` is 16-way; cardinals are `north=0`, `east=4`, `south=8`, `west=12`. Legacy MCP `2`/`6` are **northeast** / **southeast**, not east / south.

## Contract (binding for implementor)

### MCP / remote `place.direction`

| Rule | Detail |
|---|---|
| Type | Optional **string** (not number). Omit → **`north`**. |
| Allowed values | Enum of Factorio direction **names** present on `defines.direction`. **Minimum** for done: the **eight octants** already used by walk (`north`, `northeast`, `east`, `southeast`, `south`, `southwest`, `west`, `northwest`). Prefer listing **all sixteen** 2.1 names in the schema so fine directions cannot silently reintroduce numeric enums later. |
| Reject | Any number (including old `0/2/4/6` and new `0/4/8/12`), unknown strings, empty string → `bad arguments`. |
| Lua resolve | Shared helper (prefer `util.resolve_direction(args.direction)`): `nil` → `defines.direction.north`; string → `defines.direction[name]` if that key exists; else error. **Never** multiply/legacy-migrate 1.1 integers. |
| Engine call | Pass the resolved `defines.direction` value into `can_place_entity` / `create_entity` as today. |
| Success echo | Include `direction` on `{ok=true, …}` as the **canonical string name** used (same spelling as the schema enum), so live tests do not need a second remote to assert orientation. Keep existing `name` / `position` / `inventory` fields. |

### Docs / player path

- `docs/factorio-api.md` + `factorio-mcp/README.md`: document string names + default `north`; remove every `0/2/4/6` place hint.
- Optional one-line in `player/instructions.md` or burner skills only if they currently imply numeric directions — do **not** rewrite burner skill flows (already ground-dump oriented after #195).

### Versions

- Mod `info.json` **0.3.8 → 0.3.9** (behavior/API change).
- MCP `SERVER_INFO` **0.3.5 → 0.3.6**; bump offline version asserts / doc markers that pin these versions.

## In scope

- [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) + small [`util.lua`](../../factorio-api/mod/factogent-api/util.lua) resolve helper.
- [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) `place` schema (`type: string`, enum of direction names, description).
- Docs: `docs/factorio-api.md`, `factorio-mcp/README.md` (and player/skill one-liners only if they still show `0/2/4/6`).
- Tests:
  - **Offline:** schema enum is strings (not `[0,2,4,6]`); Lua source guards (`defines.direction`, no bare `type(direction) ~= "number"` acceptance); version **0.3.9** / MCP **0.3.6**.
  - **Live (`FACTOGENT_LIVE=1`):** place a directional entity (prefer `transport-belt` or `burner-mining-drill` when inventory allows) with `direction` `north` / `east` / `south` / `west`; assert success `direction` echo and (when reachable) in-world `entity.direction` matches `defines.direction.*`. Map-tolerant skip only when placement tile/`missing items` blocks — not when orientation is wrong. Unknown direction string → `bad arguments`.
- **Why one PR:** schema + Lua resolve + docs + tests. Expected **≈ 150–300 lines net**. No inventory transfer (#196) / furnace output filter (#208).

## Out of scope

- [#196](https://github.com/s1rlon/factogent/issues/196) partial insert/take rollback vs honest partials.
- [#208](https://github.com/s1rlon/factogent/issues/208) reject coal (and other non-products) into furnace `output`.
- Changing `util.direction_toward` / walking octants (already 2.x defines).
- Blueprint stamp / rotate tools ([#96](https://github.com/s1rlon/factogent/issues/96)).
- Accepting dual string+number MCP args “for compat” (numbers stay rejected — that is the bug).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `util.resolve_direction`; wire `place.run`; echo string `direction` on success.
3. Update MCP `place` schema + `SERVER_INFO` **0.3.6**; bump mod **0.3.9**.
4. Offline schema/Lua/version tests; live four-cardinal orientation test.
5. Docs (factorio-api + MCP README; scrub `0/2/4/6`).
6. Open small `fix:` PR referencing #197. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] MCP `place.direction` is optional **string** enum of Factorio direction names (default omit = north); numbers/`0/2/4/6` are not in the schema.
- [ ] Lua maps names via `defines.direction[…]`; rejects unknown / non-string with `bad arguments`.
- [ ] Live (or documented map-tolerant) proof that **south** and **west** (and north/east) orient a directional entity correctly; success payload echoes the string name.
- [ ] Docs no longer advertise Factorio 1.1 `0/2/4/6` for place; mod **0.3.9** / MCP **0.3.6**; Offline CI green.
- [ ] Feature PR stays reviewable (≪ 500 lines net preferred); conventional commits; agents do not merge.

## Follow-ups (queue, not this PR)

1. [#196](https://github.com/s1rlon/factogent/issues/196) — atomic rollback or honest partial transfer contract for `insert`/`take`.
2. [#208](https://github.com/s1rlon/factogent/issues/208) — furnace `output` insert jam (reject non-product inserts).

## Risks / open questions

- **Entity direction support:** some prototypes ignore fine directions or snap to 4-way — cardinal live asserts are the gate; octant/16-way schema allowance is for API completeness, not a requirement that every prototype honors every name.
- **Inventory for live belts/drills:** starters grant a burner drill + furnace; belts may need craft/fixture — prefer drill if belt items are missing; do not cheat free items.
- **Issue Status / labels:** `#197` is sole **`active-plan`**, Status **`Todo`** (PM sets Project/Issue Status if token lacks write). Clear `active-plan` from any other Issue.

## Durable why (staged for PM backport)

**Target page:** `decisions/place-direction-string-names-factorio-21.md`

**Decision:** `place.direction` is Factorio **2.1 string names** resolved through `defines.direction`, not numeric enums (neither 1.1 `0/2/4/6` nor raw `0/4/8/12`).

**Why:** Hardcoded legacy numbers silently became diagonals under 16-way defines and blocked south/west facing for schema-following clients. String names cannot drift when Wube widens the enum again.

**Consequences:** #197 before #196/#208; MCP clients and skills must pass `"south"` / `"west"`, never `2`/`6` or `8`/`12`.
