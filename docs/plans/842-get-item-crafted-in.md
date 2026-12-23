# Plan: Expose `crafted_in` machine list on `get_item` recipe rows (Factoriopedia "Made in")

**GitHub issue:** [#842](https://github.com/s1rlon/factogent/issues/842)
**After merge:** [#904](https://github.com/s1rlon/factogent/pull/904) @ `a35a347` on `main` (mod **0.3.98** / MCP **0.3.103**)

> **Queue note:** `P3, parallel`. Reuses [`factorio-api/mod/factogent-api/prototype_stats.lua`](../../factorio-api/mod/factogent-api/prototype_stats.lua). Tiny, self-contained additive field on `get_item` recipe rows. The original "independent of `#731`/`#802`/`#807`" claim was re-verified against the post-#900/#902 row shapes: all three merged and all three reshaped `item.lua`, but this slice touches only the shared `recipe_payload_rows` (full item rows `item.lua:582` + full fluid rows `item.lua:685` — its only two callers) and `prototype_stats.lua`. #904's `get_factory_overview` `recipes` are per-machine `entity_runtime.recipe_name` strings — a different payload that does **not** reuse `recipe_payload_rows` — no overlap. No file collisions with the current stack (#905 map_tag tool, #830 `get_entity.lua`, #845 `entity_runtime.lua`, #877 run-monitor). Shared sites (`mcp_constants.py` description, README, `docs/factorio-api.md`, `test_offline.py`, `docs/memory.md` staging) follow standard sequential-pin discipline; open audit finding **#839** (split MCP tool schemas out of the constants module) is a shared-site risk when editing the `get_item` description — not a gate for this ~150–250-line slice.

## Goal

Match Factorio's in-game UI ("Made in: ...") directly on `get_item` recipe rows so agents immediately know *which buildings* can craft a recipe — without guessing which machines support `"crafting-with-fluid"`, `"chemistry"`, `"oil-processing"`, `"smelting"`, or Space Age multi-category recipes (`foundry`, `electromagnetic-plant`, `biochamber`).

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. Shared cached helper in `factorio-api/mod/factogent-api/prototype_stats.lua`

Add **`prototype_stats.crafters_for_recipe(rproto)`**:
- Lazily builds a module-local `category_to_crafters[cat] = { entity_name, ... }` map once per Lua VM load by scanning `prototypes.entity` (all `LuaObject` reads wrapped in existing `read(fn)` `pcall` closures):
  - Skip `eproto.type == "character"` (character hand-crafting is already surfaced via `hand_craftable`).
  - Skip hidden / unplaceable internal entities: require `not eproto.hidden` AND `eproto.items_to_place_this` non-empty (so internal/hidden/enemy prototypes never pollute `crafted_in`). (`hidden` + `type` live on `LuaPrototypeBase`; `crafting_categories` + `items_to_place_this` on `LuaEntityPrototype` — all verified against the cached official 2.1.25 runtime-api JSON and already used in-repo: `prototype_stats.machine_stats`, `place.lua`, `set_recipe.lua`.)
  - Require `eproto.crafting_categories` to be a non-empty table; for each `cat, enabled` where `enabled == true`, append `ename` to `category_to_crafters[cat]`. (Real 2.1 field: `dictionary[string → true]` — "the value in the dictionary is meaningless and exists just to allow for easy lookup".)
- For a given `rproto`:
  - Collect categories from **`rproto.categories`** — the real 2.1 field, `array[string]`, already containing **every** category of the recipe including Space Age multi-category recipes; there is no "additional" concept to union in. **Never read `rproto.category` (singular — removed in 2.x) or `rproto.additional_categories` (never a member).** Repo SoT: `docs/factorio-lua-api.md` gotchas ("`LuaRecipePrototype.category` → removed; use `categories` / `has_category(...)`"), `docs/factorio-api.md` get_item section ("never the removed 1.1 `.category` key"), and `item.lua:277-297` `primary_recipe_category()` which already iterates `proto.categories` + `proto.has_category("crafting")`. Verified against the cached official 2.1.25 runtime-api JSON: `LuaRecipePrototype.categories` + `has_category()` present; singular `category` / `additional_categories` absent.
  - Take the deduplicated union of `category_to_crafters[cat]` across all categories for `rproto`, sort alphabetically, and return the array (or `nil` if empty).
  - Optional context (not part of the derivation): `LuaRecipePrototype.always_show_made_in` is the engine's own "Made in" tooltip flag — cited only to justify the Factoriopedia parity goal.
- Prototypes are immutable during a running save, so a module-local cache is O(1) after the first call (matches the `build_resource_product_index` precedent in the same file).
- **#806 trap guard:** the `read(fn)` pcall pattern exists so *entity-side* reads degrade cleanly on absent/renamed fields. A **fabricated** field read under pcall fails **silently** (empty set → dead field while offline guards "pass" by testing the invented path) — so every field read here is the verified 2.1 shape above; offline guards must assert the real `categories` iteration (not a pcall-fallback path), and the live gates must assert `crafted_in` is **non-empty** where expected.

### 2. Wire into `get_item` recipe rows (`factorio-api/mod/factogent-api/item.lua`)

In `recipe_payload_rows(...)` (`item.lua:299-337`), right after the `row.energy` anchor (`item.lua:328-332`):
```lua
local crafted_in = prototype_stats.crafters_for_recipe(proto)
if crafted_in ~= nil then
  row.crafted_in = crafted_in
end
```
- Omitted when empty (sparse).
- **Full rows only — zero compact bloat (verified, no longer conditional):** since #731/#900 landed, compact browse rows (`detail=false`) carry `recipe_count` only (`item.lua:575-582`); `recipes[]` exists on full rows only (`item.lua:582`). `crafted_in` therefore attaches to full rows only.
- **Fluid rows inherit automatically (#807/#902):** `build_fluid_row` (`item.lua:651-685`) calls the **same** `recipe_payload_rows` (`item.lua:685`), so fluid recipe rows (e.g. `get_item(name="petroleum-gas")` → `basic-oil-processing` / `advanced-oil-processing`) carry `crafted_in` with no extra wiring.
- **Bounded:** `RECIPES_CAP = 8` (`item.lua:28`) caps recipe rows per item, so at most 8 `crafted_in` arrays attach per full row — no unbounded payload.

### 3. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` (currently **0.3.98**) and `factorio-mcp/mcp_constants.py` `SERVER_INFO` (currently **0.3.103**) sequentially from `main` at implement time — read both files at implement time, no literals. Current stack: **#905 open** (map_tag impl, CHANGES_REQUESTED in fix, claims 0.3.99/0.3.104), **#830** plan SIGNOFF'd (impl not started), **#845/#877** unaudited plans — this slice's numbers depend on merge order at implement time.
- Add concise mention of `crafted_in` on `recipes[]` in `get_item`'s description in `mcp_constants.py`.

## Player skills

**N/A — no skill-library changes.** `crafted_in` is a purely additive/informational field on `recipes[]` (back-compat superset — every skill/test consuming `recipes[]` keeps working unchanged); no skill workflow changes, and no skill currently encodes a `machine_stats.crafting_categories` cross-query workaround (grep of `skill-library/` is empty — verified), so there is nothing to replace. Verified against the skill set: 26 of 33 skill bodies mention `get_item`, 16 mention `recipes`. Candidates that would naturally adopt it (each verified against its skill body): `craft-place-crafting-machine`, `science-pack-crafting`, `setup-mining-drill` (the three mentioning `machine_stats` — for throughput math `crafting_speed`/`mining_speed`, not a "which machines craft X" cross-query), plus `smelting-and-furnaces`, `hand-craft`, `advanced-crafting-intermediates`, `make-red-science`, `oil-processing-basics`, `concrete-and-engines`, `fluid-pipe-networks`, `lab-research-automation`. Any future adoption (e.g. pointing skill guidance at `crafted_in`) is a separate skills PR, not this slice. No allowlist/README changes.

## Scope

### In scope
- `factorio-api/mod/factogent-api/prototype_stats.lua` — add cached `crafters_for_recipe(rproto)` (categories-based; verified 2.1 shapes).
- `factorio-api/mod/factogent-api/item.lua` — attach `row.crafted_in` in `recipe_payload_rows` (full item rows + fluid full rows via the shared builder).
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump (read at implement time).
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — document `crafted_in` on `get_item` recipe rows (item **and fluid** row regions).
- `docs/staging-get-item-crafted-in.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards for `prototype_stats.crafters_for_recipe` (real `rproto.categories` iteration — **no fabricated fields behind pcall**; skips `character` and hidden entities) and `item.lua` wiring; bump `LIVE_TEST_COUNT` (`test_offline.py:6737`) **read-from-file at implement time** — currently **67**; open **#905** takes it to **68** when merged, so the implement-time value is whatever `main` holds then (never a literal).
- `factorio-mcp/live_tests/test_live_production.py` (#832 merged; `test_live.py` is a shim) — live Factorio 2.1 verification (see Acceptance).

### Out of scope
- Filtering `crafted_in` by currently unlocked technologies (Factorio's Factoriopedia shows all buildings that can craft a recipe regardless of unlock state; agents can check unlock state via `get_item(name=...)` or `get_research`).
- Including `character` in `crafted_in` (already covered by `hand_craftable`).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 tests (LAN stopped → offline now, live gates defer — consistent with current ops state; exact lists verified live):
   - `get_item(name="iron-plate")`: `iron-plate` recipe has `crafted_in` containing `stone-furnace`, `steel-furnace`, `electric-furnace` (and NOT `character` or `assembling-machine-1`).
   - `get_item(name="iron-gear-wheel")`: `crafted_in` contains `assembling-machine-1`, `assembling-machine-2`, `assembling-machine-3` (and NOT `character`).
   - `get_item(name="processing-unit")` (or `concrete`, `crafting-with-fluid`): `crafted_in` contains `assembling-machine-2` and `assembling-machine-3`, and does **not** contain `assembling-machine-1`.
   - `get_item(name="plastic-bar")`: `crafted_in` contains `chemical-plant`.
   - **Fluid gate (#807/#902 inheritance):** `get_item(name="petroleum-gas")` full rows → producing `recipes[]` carry `crafted_in` (refinery machines for `basic-oil-processing` / `advanced-oil-processing`; exact lists live-verified) — proves fluid rows inherit the shared builder.
   - **Dead-field assertion:** `crafted_in` non-empty on the item gates above — the #806 trap would ship an empty/absent field while offline guards pass.

## Risks & Notes

- **Field shapes are verified, not guessed:** `categories` / `has_category()` / `always_show_made_in` (`LuaRecipePrototype`) and `crafting_categories` / `items_to_place_this` (`LuaEntityPrototype`) + `hidden` / `type` (`LuaPrototypeBase`) all confirmed against the cached official 2.1.25 runtime-api JSON and repo SoT (`docs/factorio-api.md` get_item section, `docs/factorio-lua-api.md` gotchas, `item.lua` `primary_recipe_category`). pcall guards remain for entity-side reads only; the recipe-side derivation reads real fields with no silent-fallback path.
- **Expected diff size:** ~150–250 lines net — tiny, clean PR well under the 1,000-line CI gate.
