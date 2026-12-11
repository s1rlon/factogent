# Plan: Optional `insert` count → max available from hand

**GitHub issue:** [#528](https://github.com/s1rlon/factogent/issues/528)  
**After merge tip at plan author:** tip `main` @ `4f6249d` (omit-`take`-all #523 / #524 already shipped).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| **#528 (this plan)** | Small additive MCP/mod ergonomics mirroring #523. Label **`parallel`**. Thin plan shipped **in the implement PR** (consultant/coordinator authorized; do not steal `active-plan`). |
| [#269](https://github.com/s1rlon/factogent/issues/269) | Sibling — report available / clamp when **explicit** `count` exceeds stock. **Out of this PR.** |

## Goal

Make MCP / mod `insert` treat omitted `count` as “insert all available of that `item` from character main,” capped at `ENTITY_INV_COUNT_MAX` (1000). Keep `take` omit → max from the machine inventory. Done means schema, Lua, docs, skills, and offline guards agree; versions bumped past tip. **Agents do not merge.**

## Today on `main`

| Surface | Today |
|---|---|
| [`entity_inventory.lua` `insert`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | Omit → **1** via `parse_count` |
| [`entity_inventory.lua` `take`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | Omit → `min(inv.get_item_count, 1000)` (#523) |
| MCP insert schema | “default 1”; take schema already omit → all |
| Docs / player | insert omit → 1; take omit → all |

## Contract (binding)

1. **`insert`:** if `count` omitted → after inventory resolve + crafter-output gate, `count = min(main.get_item_count(item), ENTITY_INV_COUNT_MAX)`; `0` → `missing items`. Explicit `count` keeps validation + all-or-nothing rollback (#196).
2. **`take`:** unchanged (omit → max in machine inventory).
3. API stays **item-name** based (not slot index); “max available” = sum of that item in character main.
4. Bump `factogent-api` + `factorio-mcp` patch versions past tip (`0.3.41` / `0.3.37` → next).

## In scope

- Lua `insert` omit semantics; take path untouched
- MCP tool schema/description for insert count (mirror take wording)
- `docs/factorio-api.md`, `factorio-mcp/README.md`, player how-skills that fuel/load via `insert`
- Offline static + schema tests; live optional omit-count assertion when cheap

## Out of scope

- #269 available-count error payloads / clamp-on-overask
- Slot-index targeting
- Changing all-or-nothing rollback (#196)

## Player skills

Update how-skills that teach furnace/drill fuel+load so omitting `count` dumps all held (still how-only; note explicit `count` when sharing across machines):

- `skill-library/smelt-in-stone-furnace/SKILL.md`
- `skill-library/steel-and-furnaces/SKILL.md`
- `skill-library/setup-mining-drill/SKILL.md`

No allowlist / README skill-id changes.

## Steps

1. Split insert onto `parse_explicit_count` + resolve max from character main after inventory.
2. MCP schema: insert count description = omit → max from hand (≤1000); take unchanged.
3. Docs + skills + version bumps.
4. Offline tests (schema + Lua contract strings); extend live insert test with omit-count when fixture has >1 held.

## Done when

- [ ] Omitting `count` on `insert` moves all held of that item (≤1000) when the machine can accept
- [ ] Explicit `count` still all-or-nothing; `take` omit still empties that item from the machine
- [ ] Docs/skills/README match; mod + MCP versions bumped past tip
- [ ] Offline CI / `unittest discover -s factorio-mcp` green
