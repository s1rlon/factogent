# Plan: Expose `crafted_in` machine list on `get_item` recipe rows (Factoriopedia "Made in")

**GitHub issue:** [#842](https://github.com/s1rlon/factogent/issues/842)
**After merge:** [#834](https://github.com/s1rlon/factogent/pull/834) @ `1bc0c6e` on `main` (mod **0.3.83** / MCP **0.3.83**)

> **Queue note:** `P3, parallel`. Reuses [`factorio-api/mod/factogent-api/prototype_stats.lua`](../../factorio-api/mod/factogent-api/prototype_stats.lua). Tiny, self-contained additive field on `get_item` recipe rows; independent of `#731`/`#802`/`#807`.

## Goal

Match Factorio's in-game UI ("Made in: ...") directly on `get_item` recipe rows so agents immediately know *which buildings* can craft a recipe — without guessing which machines support `"crafting-with-fluid"`, `"chemistry"`, `"oil-processing"`, `"smelting"`, or Space Age multi-category recipes (`foundry`, `electromagnetic-plant`, `biochamber`).

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. Shared cached helper in `factorio-api/mod/factogent-api/prototype_stats.lua`

Add **`prototype_stats.crafters_for_recipe(rproto)`**:
- Lazily builds a module-local `category_to_crafters[cat] = { entity_name, ... }` map once per Lua VM load by scanning `prototypes.entity` (all `LuaObject` reads wrapped in existing `read(fn)` `pcall` closures):
  - Skip `eproto.type == "character"` (character hand-crafting is already surfaced via `hand_craftable`).
  - Skip hidden / unplaceable internal entities: require `not eproto.hidden` AND `eproto.items_to_place_this` non-empty (so internal/hidden/enemy prototypes never pollute `crafted_in`).
  - Require `eproto.crafting_categories` to be a non-empty table; for each `cat, enabled` where `enabled == true`, append `ename` to `category_to_crafters[cat]`.
- For a given `rproto`:
  - Collect categories from `rproto.category` (primary) AND any entries in `rproto.additional_categories` (Factorio 2.1 Space Age multi-category recipes; read under `pcall`).
  - Take the deduplicated union of `category_to_crafters[cat]` across all categories for `rproto`, sort alphabetically, and return the array (or `nil` if empty).
- Prototypes are immutable during a running save, so a module-local cache is O(1) after the first call.

### 2. Wire into `get_item` recipe rows (`factorio-api/mod/factogent-api/item.lua`)

In `recipe_payload_rows(...)` (`item.lua:263-276`), right after `row.energy`:
```lua
local crafted_in = prototype_stats.crafters_for_recipe(proto)
if crafted_in ~= nil then
  row.crafted_in = crafted_in
end
```
- Omitted when empty (sparse).
- Note: once `#731` lands compact browse mode (`detail=false`), `recipes[]` (and therefore `crafted_in`) is automatically omitted in compact browse and included in full `name` / `detail=true` lookups — zero token bloat.

### 3. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time.
- Add concise mention of `crafted_in` on `recipes[]` in `get_item`'s description in `mcp_constants.py`.

## Scope

### In scope
- `factorio-api/mod/factogent-api/prototype_stats.lua` — add cached `crafters_for_recipe(rproto)`.
- `factorio-api/mod/factogent-api/item.lua` — attach `row.crafted_in` in `recipe_payload_rows`.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — document `crafted_in` on `get_item` recipe rows.
- `docs/staging-get-item-crafted-in.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards for `prototype_stats.crafters_for_recipe` (`pcall` reads, skips `character` and hidden entities, handles `additional_categories`) and `item.lua` wiring.
- `factorio-mcp/test_live.py` (or `factorio-mcp/live_tests/test_live_production.py` if `#832` has merged) — live Factorio 2.1 verification (see Acceptance).

### Out of scope
- Filtering `crafted_in` by currently unlocked technologies (Factorio's Factoriopedia shows all buildings that can craft a recipe regardless of unlock state; agents can check unlock state via `get_item(name=...)` or `get_research`).
- Including `character` in `crafted_in` (already covered by `hand_craftable`).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 tests:
   - `get_item(name="iron-plate")`: `iron-plate` recipe has `crafted_in` containing `stone-furnace`, `steel-furnace`, `electric-furnace` (and NOT `character` or `assembling-machine-1`).
   - `get_item(name="iron-gear-wheel")`: `crafted_in` contains `assembling-machine-1`, `assembling-machine-2`, `assembling-machine-3` (and NOT `character`).
   - `get_item(name="processing-unit")` (or `concrete`, `crafting-with-fluid`): `crafted_in` contains `assembling-machine-2` and `assembling-machine-3`, and does **not** contain `assembling-machine-1`.
   - `get_item(name="plastic-bar")`: `crafted_in` contains `chemical-plant`.

## Risks & Notes

- **Factorio 2.1 `LuaRecipePrototype.additional_categories` and `LuaEntityPrototype.hidden`:** read via `read(function() ... end)` (`pcall` closure) so absent/renamed fields degrade cleanly; verify exact live lists in `test_live.py`.
- **Expected diff size:** ~150–250 lines net — tiny, clean PR well under the 1,000-line CI gate.
