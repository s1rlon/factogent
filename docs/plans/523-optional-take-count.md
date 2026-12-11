# Plan: Optional `take` count → max available

**GitHub issue:** [#523](https://github.com/s1rlon/factogent/issues/523)  
**After merge tip at plan author:** tip `main` @ `092f9c9` (`observe` fluidbox nest #500 already shipped).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| **#523 (this plan)** | Small additive MCP/mod ergonomics. Label **`parallel`**. Thin plan shipped **in the implement PR** (consultant/coordinator authorized; do not steal `active-plan`). |
| [#269](https://github.com/s1rlon/factogent/issues/269) | Sibling — report available / clamp when **explicit** `count` exceeds stock. **Out of this PR.** |

## Goal

Make MCP / mod `take` treat omitted `count` as “take all available of that `item` in the targeted machine inventory,” capped at `ENTITY_INV_COUNT_MAX` (1000). Keep `insert` omit → default **1**. Done means schema, Lua, docs, skills, and offline guards agree; versions bumped. **Agents do not merge.**

## Today on `main`

| Surface | Today |
|---|---|
| [`entity_inventory.lua` `parse_count`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | Omit → **1** for both insert and take |
| MCP `_ENTITY_INV_WRITE_PROPERTIES` | Shared `count` text “default 1”; not in `required` |
| Docs | `take` = “same args as `insert`” (implies default 1) |

## Contract (binding)

1. **`take`:** if `count` omitted → after inventory resolve, `count = min(inv.get_item_count(item), ENTITY_INV_COUNT_MAX)`; `0` → `missing items`. Explicit `count` keeps validation + all-or-nothing rollback (#196).
2. **`insert`:** unchanged (omit → 1).
3. API stays **item-name** based (not slot index); “max available” = sum of that item in the chosen inventory key.
4. Bump `factogent-api` + `factorio-mcp` patch versions.

## In scope

- Lua `take` omit semantics; insert path untouched
- MCP tool schema/description for `take` vs `insert` count
- `docs/factorio-api.md`, `factorio-mcp/README.md`, player how-skills that unload via `take`
- Offline static + schema tests; live optional omit-count assertion when cheap

## Out of scope

- `insert` omit → max
- #269 available-count error payloads / clamp-on-overask
- Slot-index targeting

## Player skills

Update how-skills that teach furnace/assembler unload so omitting `count` takes all available (still how-only):

- `skill-library/smelt-in-stone-furnace/SKILL.md`
- `skill-library/steel-and-furnaces/SKILL.md`
- `skill-library/science-pack-crafting/SKILL.md`
- `skill-library/concrete-and-engines/SKILL.md`

No allowlist / README skill-id changes.

## Steps

1. Split explicit vs default count parsing; `take` resolves max after inventory.
2. MCP schema: take count description = omit → max available (≤1000); insert keeps default 1.
3. Docs + skills + version bumps.
4. Offline tests (schema + Lua contract strings); extend live take test with omit-count when fixture has >1 plates.

## Done when

- [ ] Omitting `count` on `take` moves all available of that item (≤1000) when character main can accept
- [ ] Explicit `count` still all-or-nothing; `insert` omit still defaults to 1
- [ ] Docs/skills/README match; mod + MCP versions bumped
- [ ] Offline CI / `unittest discover -s factorio-mcp` green
