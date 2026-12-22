# Staging: #807 fluid support (`prototypes.fluid`) in `get_item`

> **PM backport note:** backport this decision into `default` / `factogent`
> `decisions/` (suggest `decisions/get-item-fluid-support.md`) on the next
> local PM session. Cloud delivery agents stay git-only and never tunnel LAN
> `ai-memory`.

## Decision (plan PR #809 SIGNOFF; implemented per plan)

1. **Dual-namespace product index (`item.lua`).** `build_product_index()`
   returns two tables — `item_products[name]` for `prod.type == "item"` and
   `fluid_products[name]` for `prod.type == "fluid"` — so item and fluid
   namespaces can never collide even if a mod defines both.
   `recipe_produces(proto, kind, name)` matches `prod.type == kind`.
   `named_amounts` `{name, amount}` shape unchanged (back-compat).
2. **Fluid row builder (`build_fluid_row`).** Sparse additive fields only:
   `name`, `type='fluid'`, `group` (from `fproto.group.name` — `LuaItemGroup`
   on `LuaPrototypeBase`, pcall-guarded, omitted when absent), unlock flags
   (`hand_craftable` always false — fluids are never hand-crafted),
   `default_temperature` / `max_temperature` (°C; `max_temperature` omitted
   when equal to default), sparse `fuel` (`value_j`/`value_mj` when
   `fuel_value` > 0 — vanilla fluids have none), and sparse `mining` from the
   shared #802 helper. Compact rows carry `recipe_count`; full rows carry
   `recipes[]` (same `RECIPES_CAP = 8` + `unlock_path` payload). Fluid rows
   never carry `stack_size` / `place_result` / `tile_width` / `collision_box`
   / `orientation` / `machine_stats` / `module`. Every `LuaFluidPrototype`
   read is pcall-guarded (#721/#891 dot-call discipline).
3. **Unconditional fluid `mining` (#802 helper extended).**
   `prototype_stats` `build_resource_product_index` now indexes
   `prod.type == "item" or prod.type == "fluid"` products, and
   `resource_mining_for_fluid(name)` delegates to the same name-based lookup
   (O(1) same-name resource-entity fast path covers `crude-oil` →
   `category: "basic-fluid"`, `mining_time: 1.0`; the extended product index
   covers fluids whose resource entity has a different name). No conditional
   gate — #802 merged via #893.
4. **Lookup / filter integration.** Exact `name` (single or batch) checks
   `prototypes.item` first, then `prototypes.fluid`; unknown in both →
   `missing[]` / `unknown item` as before. Browse/search merges fluid rows
   (sorted by name; item before fluid on a hypothetical shared name),
   skipped when a filter can never match a fluid row (`placeable` /
   `hand-craftable` / `module`) or `entity_type` is set. `filter="fluid"` /
   `type="fluid"` select fluid rows only (AND semantics preserved).
   `build_ingredient_index` matches fluid products too —
   `get_item(ingredient="crude-oil")` returns `petroleum-gas` / `light-oil` /
   `heavy-oil`; `get_item(ingredient="petroleum-gas")` returns `plastic-bar`
   / `sulfur` / `solid-fuel`.
5. **API facts verified against official 2.1 docs (not memory).**
   `LuaFluidPrototype`: `default_temperature` (float, mandatory),
   `max_temperature` (optional, defaults to default), `fuel_value`
   (Energy, defaults 0J); `group` + `type` inherited from `LuaPrototypeBase`;
   `prototypes.fluid` exists on `LuaPrototypes`. Vanilla fluids have no
   `fuel_value > 0` — the live test deliberately does not assert fluid fuel.
6. **Version pins re-sequenced (rule 9):** #901 merged mid-flight (#810);
   branched from post-#901 `main` `cac3890` (mod 0.3.96 / MCP 0.3.101) →
   mod `info.json` 0.3.96 → 0.3.97 and MCP `SERVER_INFO` 0.3.101 → 0.3.102,
   sequential from `main` at implement time; shared pin site, no literals.
7. **Player skills (plan gate, same PR).** 6 affected how-only /
   surface-agnostic notes: `oil-processing-basics`,
   `advanced-crafting-intermediates` (definitive),
   `vulcanus-unique-properties` (sulfuric-acid/steam),
   `fulgora-unique-properties` (water/holmium-solution),
   `aquilo-unique-properties` (ammoniacal-solution),
   `smelting-and-furnaces` (molten-iron/copper-from-lava). 4 justified N/A:
   `hand-craft` (fluids `hand_craftable=false`), `power-poles-and-steam`,
   `fluid-pipe-networks`, `gleba-unique-properties` (item-catalog usage only).

## Why

- `get_item(name="petroleum-gas")` / `sulfuric-acid` / `light-oil` /
  `lubricant` / `crude-oil` all failed with `unknown item` — agents could not
  look up oil processing, cracking, acid/sulfur, or Space Age metallurgy
  (`molten-iron`, `lava`) recipes from the catalog.
- One tool surface kept lean: no separate `get_fluid` tool;
  `get_item(query="oil")` / batch `name` work across both namespaces in one
  call (plan out-of-scope decision, auditor-verified).
- Additive sparse fields on existing rows preserve back-compat for the 26
  skills + live tests (same pattern as #893's sparse `mining` block).

## Consequences

- Fluid rows appear in `get_item` browse/search results (`filter="fluid"` /
  `type="fluid"` isolates them); existing item-only consumers unaffected
  (additive; item rows unchanged; `named_amounts` shape unchanged).
- `crude-oil` fluid rows carry `mining` metadata (basic-fluid / 1.0);
  non-mined fluids keep the row sparse.
- Live gates (`test_get_item_fluid_catalog`) deferred — LAN world stopped at
  implement time; offline suite green on the branch head.

## Files

- Mod: `factorio-api/mod/factogent-api/item.lua` (dual index,
  `build_fluid_row`, fluid lookup/filter integration),
  `prototype_stats.lua` (fluid product index + `resource_mining_for_fluid`),
  `info.json` (pin).
- MCP: `mcp_constants.py` (pin, `_ITEM_FILTER_ENUM` + descriptions),
  `README.md`.
- Tests: `factorio-mcp/test_offline.py` (schema/Lua guards, live-count
  65→66), `factorio-mcp/live_tests/test_live_production.py`
  (`test_get_item_fluid_catalog` — pending world restart).
- Docs/skills: `docs/factorio-api.md`, `docs/memory.md` (index row), the 6
  affected `skill-library/*/SKILL.md`.