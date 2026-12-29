---
name: hand-craft
description: How to hand-craft via Factorio MCP craft — page get_item filter hand-craftable (offset/limit, has_more/next_offset), confirm unlock/cost, prefer leaf ingredients when unlocked (engine allow_intermediates autocrafts), settle with wait until=craft and verify via get_inventory; surface-agnostic.
---

# Hand-craft

General how for character **`craft`** (any unlocked hand-craftable recipe). Parameterized by recipe / product — do **not** mint per-item tip skills. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `recipe` | Recipe id to queue (often same as the product item). Confirm live via **`get_item`**. |
| `count` | Queue depth (optional; default engine/MCP behavior). Not free items. |

## When

Need an item in character inventory via hand-craft (bootstrap, placement ingredients, unlock crafts). Machine production of the same product → assembler / chem skills (`craft-place-crafting-machine`, `advanced-crafting-intermediates`, `science-pack-crafting`, …). Red-pack **unlock** chain on 2.1 → also compose **`make-red-science`**.

## Workflow

### List hand-craftable catalog (optional discover)

When the product id is unknown, browse the force-`player` hand-craftable catalog with **`get_item`** list mode — **not** a full dump (`{}` → `bad arguments`). Exact MCP arguments (first page):

```json
{"filter": "hand-craftable", "offset": 0, "limit": 50}
```

Success body keys (MCP `content[0].text` JSON; `ok` true): `filter` (echo list, e.g. `["hand-craftable"]`), `detail`, optional `query`, `matched`, `offset`, `returned`, `has_more`, `next_offset`, `items`. Defaults: `offset` **0**, `limit` **50** (max **100**). Sort is by item `name` ascending.

Page until done: while `has_more` is true, call again with the same `filter` and `offset` set to **`next_offset`** (integer). Example next page when `next_offset` was `50`:

```json
{"filter": "hand-craftable", "offset": 50, "limit": 50}
```

When `has_more` is false, `next_offset` is null — stop. Optional `query` (case-insensitive substring of the item name) ANDs with the filter (narrower browse). Browse rows are **compact** by default (`detail: false`): `hand_craftable`, `unlocked` / `locked`, and `recipe_count` — no `recipes[]` details. Catalog truth, not live inventory craftable counts. Confirm ingredient / `unlock_path` details on the exact-name step below (`get_item name=<product>` → full row), or pass `detail: true` on the browse call when you need `recipes[]` on-page.

### Craft one product

1. **`get_item`** `name=<product or recipe>` — confirm **`hand_craftable`**, force unlock / `unlock_path`, and producing **`recipes[]`** (ingredients). Re-`get_research` if locked. Never invent ingredients or treat smelting recipes as hand-craftable.
2. **`get_inventory`** — hold enough **leaf** ingredients for the unlocked recipe tree (plates, ores already smelted, base items). Prefer leaf inputs when the target recipe is **unlocked** — do **not** pre-craft every gear / cable / circuit by hand.
3. **`craft`** `recipe=<recipe>` (optional `count`). Factorio MCP calls `character.begin_crafting` with engine **`allow_intermediates`** (default true): the engine **autocrafts unlocked intermediates** into the craft queue as prerequisites (visible on **`get_craft_queue`**, often with `prerequisite`). This is not a factogent multi-step planner.
4. Settle with **`wait(until="craft")`** (call it again on `reason="timeout"`), then confirm the product is held with **`get_inventory`**. Use **`get_craft_queue`** to inspect the full queue. No same-tick assumptions.

## Errors

| MCP / mod text | What to do |
|---|---|
| `recipe locked` | Force recipe disabled — unlock via tech / **`research_trigger`** path (`get_item` / `get_research`); trigger techs research **instantly** when met (no **`set_research`**). Gathering more of the same ingredients will not help |
| `not hand-craftable` | Furnace/smelting, fluid recipes, or disabled hand craft — use machine / smelt skills |
| `missing ingredients` | Recipe enabled + hand-craftable but inventory short of leaf (or intermediate) inputs — gather/smelt; never invent |
| `unknown recipe` / `bad arguments` | Wrong id / args — re-`get_item` (empty list call without `filter`/`type`/`query` is `bad arguments`) |
| `unknown item` | Exact `name` miss — re-list with `filter: "hand-craftable"` or fix the id |

## Memory

Optional: note failed craft sequences in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` / `get_item` before craft — never store counts or catalog pages as truth. Never write into delivery `factogent`.

## Out of scope

Goals / what to craft next (SI / `goal-stack`). Assembler / chem plant production (`craft-place-crafting-machine`, `set_recipe`, `advanced-crafting-intermediates`, `science-pack-crafting`). Furnace smelting (`smelting-and-furnaces`). 2.1 red-pack lab unlock narrative beyond the shared craft mechanics (`make-red-science`). Non-blocking concurrent activity while the queue drains (#359) — compose other skills; do not busy-wait as the only pattern.
