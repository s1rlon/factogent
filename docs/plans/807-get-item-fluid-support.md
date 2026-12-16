# Plan: Support fluids (`prototypes.fluid`) in `get_item` catalog and recipe index

**GitHub issue:** [#807](https://github.com/s1rlon/factogent/issues/807)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P2, parallel` — **recommended to implement after [#731](https://github.com/s1rlon/factogent/issues/731)** (PR [#808](https://github.com/s1rlon/factogent/pull/808)) since both modify `factorio-api/mod/factogent-api/item.lua` heavily. If `#802` (resource `mining_time`) is also merged, pumpable fluids (`crude-oil`, `sulfuric-acid`, etc.) automatically pick up `mining` metadata via `prototype_stats`.

## Goal

Eliminate the fluid blind spot in `get_item`: today `get_item(name="petroleum-gas")`, `get_item(name="sulfuric-acid")`, `get_item(name="light-oil")`, `get_item(name="lubricant")`, and `get_item(name="crude-oil")` all fail with `unknown item`, leaving agents unable to look up oil processing, cracking, acid/sulfur, or Space Age metallurgy (`molten-iron`, `lava`) recipes from the catalog.

With this slice:
1. **`get_item` indexes `prototypes.fluid` alongside `prototypes.item`** — single/batch `name`, `query`, `filter`, `type`, `group`, and `ingredient` all work seamlessly for fluids.
2. **Fluid producing recipes are indexed** (`prod.type == "fluid"` in `build_product_index`), so `get_item(name="petroleum-gas")` returns `basic-oil-processing`, `advanced-oil-processing`, `light-oil-cracking`, etc., with `enabled`, `category`, `energy`, `ingredients`, `products`, and `unlock_path`.
3. **`filter="fluid"`** (and `type="fluid"`) lets agents list all fluids or `filter=["fluid", "unlocked"]` for unlocked fluid recipes.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`126f182`)

| Surface | Today |
|---|---|
| [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) | Only queries `prototypes.item`. `build_product_index()` (line 170) and `recipe_produces_item()` (line 158) filter strictly on `prod.type == "item"`, ignoring all fluid products (`petroleum-gas`, `light-oil`, `heavy-oil`, `sulfuric-acid`, `lubricant`, `steam`, `molten-iron`, etc.). `named_amounts()` (lines 135–151) already serializes both item and fluid recipe entries with deterministic `amount`. |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `get_item` schema/description covers item prototypes only. |

## Contract

### 1. Dual-namespace product index (`item.lua`)

- Split or prefix the producing-recipe index by product kind (`item_products[name]` for `prod.type == "item"` and `fluid_products[name]` for `prod.type == "fluid"`) so item and fluid namespaces can never collide even if a mod defines both.
- Update `recipe_produces(proto, kind, name)` to match `prod.type == kind and prod.name == name`.
- `named_amounts(entries)` already handles both item and fluid `ingredients`/`products`; keep deterministic `amount` extraction (and preserve `type` on recipe entries only if needed — existing `{name, amount}` shape stays unchanged for backward compatibility).

### 2. Fluid row builder (`build_fluid_row(fname, fproto, force, fluid_products, unlock_index, detail)`)

Every `LuaFluidPrototype` property read is `pcall`-guarded (closure wrapper):
- Common fields (both compact and full):
  - `name = fname`
  - `type = "fluid"`
  - `group = <string>` (from `fproto.group.name`, omitted if absent)
  - `unlocked`, `locked` (computed from producing fluid recipes via `item_flags`, with `hand_craftable = false` always since fluids are never hand-crafted)
  - `default_temperature` (number, when present)
  - `max_temperature` (number, when present and different from or >= `default_temperature`)
  - `fuel` (sparse `{value_j, value_mj}` when `fproto.fuel_value` is a positive number; omitted otherwise)
  - `mining` (optional sparse block from `prototype_stats` if `#802` is merged and a `type == "resource"` prototype yields this fluid, e.g. `crude-oil` → `category: "basic-fluid"`, `mining_time: 1.0`)
- Compact mode (`detail=false`): includes `recipe_count = #producing`, omits `recipes[]`.
- Full mode (`detail=true`): includes `recipes = recipe_payload_rows(producing, fname, force, unlock_index)` (same cap `RECIPES_CAP = 8`).
- Never includes `stack_size`, `place_result`, `tile_width`, `collision_box`, `orientation`, `machine_stats`, or `module`.

### 3. Lookup & filter integration (`item.lua` + `mcp_constants.py`)

- **Exact `name` lookup (single or batch):**
  - Look up `prototypes.item[n]` first; if nil, look up `prototypes.fluid[n]`.
  - Unknown in both → `"unknown item"` (single string) or added to `missing[]` (batch array from `#731`).
- **Browse/search mode:**
  - Iterate `prototypes.item` (unless `filter` includes `"fluid"` or `type` is strictly `{"fluid"}`) AND iterate `prototypes.fluid` (unless `filter` includes `"placeable"`, `"hand-craftable"`, or `"module"`, or `entity_type` is set).
  - Sort merged results by `name` (deterministic; if an item and fluid ever shared a name, sort `item` before `fluid`) and paginate with existing `page_rows(matched_rows, offset, limit)`.
- **`filter` enum:** add `"fluid"` to `FILTER_NAMES` and `_ITEM_FILTER_ENUM` (works with AND semantics from `#731`: e.g. `filter=["fluid", "unlocked"]`, `filter=["fluid", "fuel"]`, `filter=["fluid", "mineable"]`).
- **`ingredient` reverse lookup (from `#731`):** works automatically in both directions — `get_item(ingredient="petroleum-gas")` returns `plastic-bar`, `sulfur`, `solid-fuel`, etc., and `get_item(ingredient="crude-oil")` returns `petroleum-gas`, `light-oil`, `heavy-oil`.

### 4. Version pins

- Bump `factorio-api/mod/factogent-api/info.json` patch version sequentially from `main` at implement time.
- Bump `factorio-mcp/mcp_constants.py` `SERVER_INFO` patch version sequentially from `main` at implement time; update `get_item` description and `_ITEM_FILTER_ENUM` to document fluid support (`prototypes.fluid`, `type="fluid"`, `filter="fluid"`).

## Scope

### In scope
- `factorio-api/mod/factogent-api/item.lua` — dual item/fluid product index, `build_fluid_row`, `FILTER_NAMES.fluid`, fluid lookup in single/batch `name` and browse modes.
- `factorio-api/mod/factogent-api/prototype_stats.lua` *(if `#802` is already merged)* — extend `resource_mining_for_item` (or add `resource_mining_for_fluid`) to also index `prod.type == "fluid"` so `crude-oil` gets `mining` metadata.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py` — add `"fluid"` to `_ITEM_FILTER_ENUM`, document fluid rows in `get_item` description, bump `SERVER_INFO`.
- `factorio-mcp/README.md` and `docs/factorio-api.md` — document fluid lookup and row fields (`type="fluid"`, `default_temperature`, `max_temperature`, `recipes[]`).
- `docs/staging-get-item-fluid-support.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `skill-library/oil-processing-basics/SKILL.md` (and `advanced-crafting-intermediates/SKILL.md` if relevant) — short how-only, surface-agnostic note that `get_item(name="petroleum-gas")` / `get_item(query="oil")` / `get_item(filter="fluid")` returns fluid recipes and unlock paths directly.
- `factorio-mcp/test_offline.py` — schema + Lua contract guards for `prototypes.fluid`, `filter="fluid"`, and dual product index.
- `factorio-mcp/test_live.py` — live Factorio 2.1 verification (see Acceptance).

### Out of scope
- Separate `get_fluid` MCP tool (explicitly avoided to keep the tool surface lean and let `get_item(query="oil")` / `get_item(name=["petroleum-gas", "plastic-bar"])` work in one call).
- Live fluid pipe network telemetry (handled by `observe` fluidboxes and `trace_network` `#785`).

## Acceptance & Verification

1. **Offline tests:** all offline suites pass, verifying `prototypes.fluid` indexing, `filter="fluid"`, schema update, and version bump consistency.
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - `get_item(name="petroleum-gas")` returns `type == "fluid"`, `hand_craftable == False`, `default_temperature` present, and `recipes` containing `basic-oil-processing` and `advanced-oil-processing` with `energy`, `ingredients`, `products`, and `unlock_path`.
   - `get_item(name="sulfuric-acid")` returns `type == "fluid"` and `recipes` containing `sulfuric-acid`.
   - `get_item(name="crude-oil")` returns `type == "fluid"` (`recipes` may be empty on vanilla Nauvis; `mining` present if `#802` is merged).
   - `get_item(query="oil")` returns both items (`oil-refinery`) and fluids (`crude-oil`, `heavy-oil`, `light-oil`).
   - `get_item(filter="fluid")` returns only `type == "fluid"` rows (`water`, `steam`, `crude-oil`, `petroleum-gas`, `sulfuric-acid`, `lubricant`, …).
   - `get_item(ingredient="petroleum-gas")` includes `plastic-bar` and `sulfur`.

## Risks & Notes

- **Factorio 2.1 `LuaFluidPrototype` properties:** wrap `fproto.group`, `fproto.default_temperature`, `fproto.max_temperature`, and `fproto.fuel_value` in `pcall` closures (matching `prototype_stats.lua`) and verify exact fields in `test_live.py`.
- **Sequencing with `#731`:** both `#731` and `#807` touch `item.lua` and `mcp_constants.py`. Implement `#731` first, then rebase/implement `#807` on top so diffs stay tiny and conflict-free.
- **Expected diff size:** ~240–380 lines net — clean, focused PR well under the 1,000-line CI gate.
