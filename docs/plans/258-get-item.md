# Plan: MCP `get_item` (item browser + unlock + craft/build cost)

**GitHub issue:** [#258](https://github.com/s1rlon/factogent/issues/258)
**After merge:** [#257](https://github.com/s1rlon/factogent/pull/257) @ `c5a3fad` (lab research loop / #252). Related open: [#134](https://github.com/s1rlon/factogent/issues/134) (`list_craftable` live counts — complementary, not this slice). Tech peer already shipped: `get_research` (#229 / #251).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#258](https://github.com/s1rlon/factogent/issues/258) the sole `active-plan`.** Clear `active-plan` from every other Issue if any appear. Do **not** fold [#134](https://github.com/s1rlon/factogent/issues/134) (`list_craftable`), [#253](https://github.com/s1rlon/factogent/issues/253) (`set_recipe`), or [#254](https://github.com/s1rlon/factogent/issues/254) (rotate/pickup) into this feature PR.

| Queue | Why separate |
|---|---|
| **#258 (this plan)** | Prototype/item browser: unlock path + craft/build cost with optional filters |
| #134 | Live `get_craftable_count` map for *currently craftable* recipes — inventory-dependent; not a catalog |
| #253 / #254 | Machine recipe write / rotate-pickup — play writes, not introspection |

## Goal

Give the player a read-only Factorio MCP **`get_item`** so it can **list/query item prototypes** with optional filters and, per match, see **unlock path** plus **craft / build (place) ingredients & cost** — without hardcoding vanilla ids or probing with failing `craft`/`place`. Done means: mod remote + MCP schema/dispatch + offline (and optional live) gates + docs; peer shape to `get_research`. **Agents do not merge.**

## Today on `main` (`c5a3fad`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.16** — remotes: ping, get_state, observe*, place, move, mine, craft, get_craft_queue, get_inventory, insert/take/get_entity_inventory, get_research, set_research. **No item browser.** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.13**; `TOOLS` has no `get_item` |
| Held items | `get_inventory` / capped `get_state.agent.inventory` — counts only |
| Tech costs | `get_research` rows include `science_cost.ingredients` — technologies only |
| Craft / place | Writes: `craft` taxonomy (#227); `place` spends inventory via `items_to_place_this` ([`place.lua`](../../factorio-api/mod/factogent-api/place.lua)) — no catalog |
| Prototype reads in mod | `craft_stats.lua` / `craft.lua` touch `prototypes.recipe` products for stats/errors only; nothing remoted for agents |

### Root cause (binding)

Missing **item/recipe introspection surface**. Closest tools answer different questions (`get_research` = techs; `get_inventory` = held stacks; #134 would = craftable *now*). QA already asked for recipe introspection ([#227](https://github.com/s1rlon/factogent/issues/227) suggested fix #2).

## Contract (binding for implementor)

### 1. Tool: `get_item` (read-only)

| Field | Rule |
|---|---|
| MCP name | **`get_item`** (`annotations.readOnlyHint: true`) |
| Mod remote | `factogent.get_item` → domain module prefer new [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) (do **not** grow `control.lua` / `server.py` into megafiles) |
| Force | Always force **`player`** (no force arg) |
| Character | **Never spawn**; tool is prototype + force-recipe/tech read only |

### 2. Args

| Arg | Semantics |
|---|---|
| `name` | Optional string — exact item prototype id. If set: return that one row or `{ok:false, error:"unknown item"}`. Ignores paging. |
| `filter` | Optional string or short array (**OR** across values): `unlocked` / `locked` / `placeable` / `hand-craftable`. Unknown filter token → `bad arguments`. |
| `prefix` | Optional non-empty string — item `name` must start with this (case-sensitive Factorio ids). Use for list/query without dumping the whole catalog. |
| `offset` | List mode only; default **0** (non-negative int) |
| `limit` | List mode page size; default **50**, hard max **100** |

**List vs single:**

- **`name` present:** single-item mode (no `offset`/`limit` required; echo them only if useful — prefer omit paging fields).
- **`name` absent:** list mode. Require **at least one** of `filter` or `prefix` (else `bad arguments`) so agents cannot request an unbounded full dump. Sort matches by `name` ascending, then apply `offset`/`limit`.

Unknown keys → MCP `additionalProperties: false` (+ mod `bad arguments` if something slips through).

### 3. Filter semantics (post-prototype match)

Evaluate on force `player` after resolving the item’s **primary craft recipes** (below):

| Filter | Include when |
|---|---|
| `placeable` | Item has a non-nil `place_result` (or equivalent cheap place-entity signal already used by `place.lua`) |
| `hand-craftable` | ≥1 recipe that produces this item is force-enabled **and** hand-craftable by the same rules as `craft` taxonomy (#227): character crafting categories / no fluids / not `force.get_hand_crafting_disabled_for_recipe` — **without** requiring ingredients present (catalog, not `get_craftable_count`) |
| `unlocked` | ≥1 producing recipe exists on the force with `enabled == true` |
| `locked` | Item has ≥1 producing recipe prototype **and** every such force recipe is missing/`enabled ~= true` (raw ores with **no** craft recipe are **neither** unlocked nor locked — exclude from both) |

OR across filter values. AND with `prefix` / `name`.

### 4. Success payload

```json
{
  "ok": true,
  "filter": ["placeable"],
  "prefix": "iron-",
  "matched": 12,
  "offset": 0,
  "returned": 12,
  "has_more": false,
  "next_offset": null,
  "items": [
    {
      "name": "iron-gear-wheel",
      "stack_size": 100,
      "place_result": null,
      "place_cost": null,
      "unlocked": true,
      "locked": false,
      "hand_craftable": true,
      "recipes": [
        {
          "name": "iron-gear-wheel",
          "enabled": true,
          "category": "crafting",
          "ingredients": [{"name": "iron-plate", "amount": 2}],
          "products": [{"name": "iron-gear-wheel", "amount": 1}],
          "unlock_path": []
        }
      ]
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `matched` / `offset` / `returned` / `has_more` / `next_offset` | List paging (same spirit as `observe`). Single-`name` mode: `matched` 0\|1; may omit paging or set `returned` 0\|1 with `has_more=false`. |
| `place_result` | Entity prototype id when the item places an entity; else `null` / omit |
| `place_cost` | `{name, amount}` item cost to place that entity (reuse `place.lua`’s `items_to_place_this` / fallback logic); `null` when not placeable |
| `recipes` | Recipes whose **products** include this item (item-type products only; skip fluid-only). Cap **per item** at a small constant (plan default **8**, document; prefer recipes whose `name` equals the item, then alphabetical). Each row: sorted `ingredients` / `products` as `{name,amount}` (omit probability when 1 / absent). |
| `unlock_path` | Sorted technology prototype ids that have an `unlock-recipe` effect for that recipe. Empty when the recipe starts enabled / has no tech unlock. Do **not** expand full tech prerequisite trees here (compose `get_research` for prereqs/science_cost). |
| `unlocked` / `locked` / `hand_craftable` | Booleans on the **item** row using the filter semantics above (cheap summary for list UIs) |

**Errors (stable strings):** `bad arguments`, `unknown item`.

**Forbidden in this slice:** live inventory counts; `get_craftable_count` maps (#134); mutating recipes/techs; unbounded full-catalog dump; embedding full `get_research` science_cost trees on every recipe.

### 5. Wiring / versions / docs

- Register remote in [`control.lua`](../../factorio-api/mod/factogent-api/control.lua); MCP tool in `TOOLS` + `ACTION_TOOLS` (or dedicated read path peer to `get_research`); server instructions one sentence: browse items with `get_item` (filters / prefix / name); unlock + craft/place cost; compose `get_research` for tech prereqs.
- Bump mod **0.3.16 → 0.3.17** and MCP **0.3.13 → 0.3.14** (new remote + tool).
- Docs: [`docs/factorio-api.md`](../factorio-api.md), [`docs/architecture.md`](../architecture.md) one-liner in tools list, [`factorio-mcp/README.md`](../../factorio-mcp/README.md) / player instructions pointer as needed.
- Optional staging Decision/Why/Consequences for PM backport (item browser vs #134 craftable list).

## In scope

- New `item.lua` (+ tests) + remote + MCP schema/dispatch.
- Offline unittest: schema presence; Lua source guards; decoder/envelope for paging + `unknown item` / `bad arguments`; fixture JSON for a placeable item (e.g. `stone-furnace`) and a hand-craft item (e.g. `iron-gear-wheel`) with ingredients + unlock_path shape.
- Optional live (`FACTOGENT_LIVE=1`): `get_item` `name=iron-gear-wheel` returns plate ingredients; `name=burner-mining-drill` (or `stone-furnace`) returns `place_result` + `place_cost`; locked early recipe item shows `locked`/`unlock_path` non-empty where Factorio 2.1 data has a tech gate; missing name → `unknown item`. Map-tolerant.
- Docs + version bumps.
- One reviewable feature PR (~200–450 lines expected; split if ≫500).

## Out of scope

- [#134](https://github.com/s1rlon/factogent/issues/134) `list_craftable` / ingredient-held counts.
- Changing `craft` / `place` behavior or rich “missing: xN” error payloads.
- `set_recipe` / rotate / pickup (#253 / #254).
- Full tech prerequisite expansion inside `get_item` (use `get_research`).
- Auto-crafting / goal policy.
- Join-and-watch demo script (follow-up OK).

## Steps

1. Add `item.lua` with arg normalize, prototype scan, recipe product index, unlock-recipe → tech map, filter + prefix + paging; wire `control.lua`.
2. MCP: schema, instructions, dispatch/decode peer to `get_research`; bump versions.
3. Offline tests (schema + Lua guards + envelope). Live tests behind `FACTOGENT_LIVE=1` if cheap.
4. Update `docs/factorio-api.md` + architecture/README one-liners; optional staging page for PM memory backport.
5. Open feature PR referencing #258; different-agent review; **consultant merges**.

## Done when

- [ ] Auditor `Plan signoff: SIGNOFF` on this plan (implementor waits).
- [ ] `get_item` remote + MCP tool on main after consultant merge.
- [ ] Single-`name` and filtered/prefix list modes match the contract (paging bounded).
- [ ] Rows expose unlock_path + craft ingredients + place_cost when applicable.
- [ ] Offline CI green; optional live cases documented.
- [ ] Docs list the tool; #134 still separate / open.
- [ ] Different-agent PR Verdict; agents did not merge.

## Risks / open questions

- **Recipe→item indexing cost:** scanning all recipes once per call is OK for early/mid game if capped; if live latency bites, cache a static product→recipes map in `storage` on first call / configuration_changed (implementor may add; keep correct on mod changes).
- **Multiple recipes / expensive products:** per-item recipe cap **8**; probabilistic products — include `amount` only when deterministic; skip or omit probability when absent.
- **`hand-craftable` without character:** use force + prototype category rules consistent with `craft.lua`; do not require an existing agent character.
- **Issue Status `Todo`:** `#258` labeled **`active-plan`** in this planning session. Cloud/project tokens often lack Status write — **PM/consultant** set GitHub Project Status to `Todo` if the UI still shows Backlog.
- **Parallel with #134:** if both ship near-term, docs must state clearly: `get_item` = catalog/unlock/cost; `list_craftable` = live craftable counts.
