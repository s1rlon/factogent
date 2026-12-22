# Plan: Support fluids (`prototypes.fluid`) in `get_item` catalog and recipe index

**GitHub issue:** [#807](https://github.com/s1rlon/factogent/issues/807)
**Baseline (binding):** `main` **after [#900](https://github.com/s1rlon/factogent/pull/900) merges** — the [#731](https://github.com/s1rlon/factogent/issues/731) **implementation** PR (APPROVED + CI-green, unmerged at audit time). Audit-time `main`: `b00de85` (mod **0.3.94** / MCP **0.3.99**).

> **Queue note:** `P2, parallel` — **BINDING merge order: [#900](https://github.com/s1rlon/factogent/pull/900) first, then this slice**, branched from the post-#900 `main`. Both heavily modify `factorio-api/mod/factogent-api/item.lua` + `factorio-mcp/mcp_constants.py`, and the implementor **cannot start on current `main`** (pre-#900 `get_item` lacks `query`/`detail`/`missing[]`). `#808` is the #731 **plan** PR, not the implementation dependency. `#802` (resource `mining_time`, via [#893](https://github.com/s1rlon/factogent/pull/893)) **is merged** — pumpable fluids (`crude-oil`, `sulfuric-acid`, etc.) pick up `mining` metadata via `prototype_stats` **unconditionally**; no conditional gate.

## Goal

Eliminate the fluid blind spot in `get_item`: today `get_item(name="petroleum-gas")`, `get_item(name="sulfuric-acid")`, `get_item(name="light-oil")`, `get_item(name="lubricant")`, and `get_item(name="crude-oil")` all fail with `unknown item`, leaving agents unable to look up oil processing, cracking, acid/sulfur, or Space Age metallurgy (`molten-iron`, `lava`) recipes from the catalog.

With this slice:
1. **`get_item` indexes `prototypes.fluid` alongside `prototypes.item`** — single/batch `name`, `query`, `filter`, `type`, `group`, and `ingredient` all work seamlessly for fluids.
2. **Fluid producing recipes are indexed** (`prod.type == "fluid"` in `build_product_index`), so `get_item(name="petroleum-gas")` returns `basic-oil-processing`, `advanced-oil-processing`, `light-oil-cracking`, etc., with `enabled`, `category`, `energy`, `ingredients`, `products`, and `unlock_path`.
3. **`filter="fluid"`** (and `type="fluid"`) lets agents list all fluids or `filter=["fluid", "unlocked"]` for unlocked fluid recipes.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Baseline surface: `main` **after #900 merges**

Audit-time `main` is `b00de85` (mod **0.3.94** / MCP **0.3.99**); [#900](https://github.com/s1rlon/factogent/pull/900) (head `eddcad7`) is APPROVED + CI-green and unmerged, so the table below describes the **post-#900** surface this contract is written against. Line cites are deliberately **omitted** (#900 shifts them) — locate each by function name.

| Surface | Post-#900 baseline |
|---|---|
| [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) | Queries **`prototypes.item` only**. `build_product_index()` and `recipe_produces_item()` filter strictly on `prod.type == "item"`, ignoring all fluid products (`petroleum-gas`, `light-oil`, `heavy-oil`, `sulfuric-acid`, `lubricant`, `steam`, `molten-iron`, …). `named_amounts()` already serializes **both** item and fluid recipe entries with deterministic `amount`. #900 adds: case-insensitive plain-substring `query`, **AND** `filter` (`FILTER_NAMES`: `unlocked`/`locked`/`placeable`/`hand-craftable`/`fuel`/`mineable`/`module`), `group`, batch exact `name` (≤ `NAME_BATCH_MAX`) with `missing[]`, `detail` compact/full (default `detail = name_list ~= nil`), `offset`/`limit` pagination via `page_rows()`, `RECIPES_CAP = 8`, and `build_ingredient_index()` reverse lookup. |
| [`prototype_stats.lua`](../../factorio-api/mod/factogent-api/prototype_stats.lua) | #893 (#802, merged) exposes resource `mining_time` + `required_fluid` as a sparse `mining` block, but the helper indexes `prod.type == "resource"` only — fluids (`crude-oil`) get **no** `mining` metadata yet. |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `get_item` schema/description covers **item** prototypes only; `_ITEM_FILTER_ENUM` has no `"fluid"`. Sparse item `fuel` (`value_j`/`value_mj`/`categories`/`burnt_result`) is documented. |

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
  - `mining` (optional sparse block from `prototype_stats`; **#802 is merged** via #893, so this is **unconditional** — extend the shared `resource_mining_for_item`/`resource_mining_for_fluid` helper to index `prod.type == "fluid"` so `crude-oil` etc. yield `category: "basic-fluid"`, `mining_time: 1.0`)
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
- `factorio-api/mod/factogent-api/prototype_stats.lua` — **unconditional** (#802 merged via #893): extend `resource_mining_for_item` (or add `resource_mining_for_fluid`) to also index `prod.type == "fluid"` so `crude-oil` gets `mining` metadata.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py` — add `"fluid"` to `_ITEM_FILTER_ENUM`, document fluid rows in `get_item` description, bump `SERVER_INFO`.
- `factorio-mcp/README.md` and `docs/factorio-api.md` — document fluid lookup and row fields (`type="fluid"`, `default_temperature`, `max_temperature`, `recipes[]`).
- `docs/staging-get-item-fluid-support.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `skill-library/oil-processing-basics/SKILL.md` + `skill-library/advanced-crafting-intermediates/SKILL.md` — short how-only, surface-agnostic notes that `get_item(name="petroleum-gas")` / `get_item(query="oil")` / `get_item(filter="fluid")` returns fluid recipes and unlock paths directly (**definitive — see [Player skills](#player-skills)** for the full affected list + justified N/A).
- `factorio-mcp/test_offline.py` — schema + Lua contract guards for `prototypes.fluid`, `filter="fluid"`, and dual product index.
- `factorio-mcp/test_live.py` — live Factorio 2.1 verification (see Acceptance).

### Out of scope
- Separate `get_fluid` MCP tool (explicitly avoided to keep the tool surface lean and let `get_item(query="oil")` / `get_item(name=["petroleum-gas", "plastic-bar"])` work in one call).
- Live fluid pipe network telemetry (handled by `observe` fluidboxes and `trace_network` `#785`).

## Player skills

Play-touching slice (MCP `get_item` catalog) → skill updates ship in the **same** implement PR. How-only, surface-agnostic; no goals/strategy. Every `get_item`-citing skill that touches fluids is listed below as **affected** (add/refresh a short note) or **justified N/A**.

**Affected — add a short how-only note (fluid rows make the existing `get_item` guidance functional):**
- `skill-library/oil-processing-basics/SKILL.md` — **definitive (relevant):** `get_item(name="petroleum-gas")` / `get_item(query="oil")` / `get_item(filter="fluid")` returns fluid rows + producing recipes (`basic-oil-processing`, `advanced-oil-processing`, `light-oil-cracking`) with `ingredients`/`products`/`energy`/`unlock_path`.
- `skill-library/advanced-crafting-intermediates/SKILL.md` — **definitive (relevant):** sulfur / sulfuric-acid / lubricant / plastic-bar intermediates are now catalog-visible via `get_item`; drop any "fluid recipes are not lookable" assumption.
- `skill-library/vulcanus-unique-properties/SKILL.md` (L53–56) — **definitive (relevant):** the "confirm fluid names live via `observe`/`get_item`" guidance for sulfuric-acid/steam (`acid-neutralisation`, `steam-condensation`) becomes functional — `get_item(name="sulfuric-acid")` / `get_item(name="steam")` now resolve.
- `skill-library/fulgora-unique-properties/SKILL.md` (L53, L58) — **definitive (relevant):** ice→water recycling recipes and **holmium-solution**/electrolyte steps can be confirmed with `get_item` instead of guesswork.
- `skill-library/aquilo-unique-properties/SKILL.md` (L8, L34) — **definitive (relevant):** "never invent … fluids" guidance for **ammoniacal-solution** / `ammoniacal-solution-separation` is checkable via `get_item`; live `fluidboxes` stays SoT for amounts/temperature.
- `skill-library/smelting-and-furnaces/SKILL.md` (L61–63) — **definitive (relevant):** foundry `molten-iron-from-lava` / `molten-copper-from-lava` + casting recipes resolve via `get_item`; lava/molten fluid names are catalog-visible.

**Justified N/A (no edit needed):**
- `hand-craft` — fluids are never hand-craftable (`hand_craftable = false` on fluid rows); #900 already updated this skill.
- `power-poles-and-steam` — uses `get_item` for item footprints (`tile_width`/`tile_height`) and `orientation.fluid_ports_by_direction`, not the fluid catalog.
- `fluid-pipe-networks` — uses `get_item` for pipe item ids / footprints / ports; live fluid identity comes from `observe` `fluidboxes`.
- `gleba-unique-properties` — uses `get_item` for spoilable/nutrient **items**, machines and recipes; no fluid-catalog dependency.

## Acceptance & Verification

1. **Offline tests:** all offline suites pass, verifying `prototypes.fluid` indexing, `filter="fluid"`, schema update, and version bump consistency.
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - `get_item(name="petroleum-gas")` returns `type == "fluid"`, `hand_craftable == False`, `default_temperature` present, and `recipes` containing `basic-oil-processing` and `advanced-oil-processing` with `energy`, `ingredients`, `products`, and `unlock_path`.
   - `get_item(name="sulfuric-acid")` returns `type == "fluid"` and `recipes` containing `sulfuric-acid`.
   - `get_item(name="crude-oil")` returns `type == "fluid"` (`recipes` may be empty on vanilla Nauvis; **`mining` present** — `crude-oil` → `category: "basic-fluid"`, `mining_time: 1.0`; #802 is merged).
   - `get_item(query="oil")` returns both items (`oil-refinery`) and fluids (`crude-oil`, `heavy-oil`, `light-oil`).
   - `get_item(filter="fluid")` returns only `type == "fluid"` rows (`water`, `steam`, `crude-oil`, `petroleum-gas`, `sulfuric-acid`, `lubricant`, …).
   - `get_item(ingredient="petroleum-gas")` includes `plastic-bar` and `sulfur`.

## Risks & Notes

- **Factorio 2.1 `LuaFluidPrototype` properties:** wrap `fproto.group`, `fproto.default_temperature`, `fproto.max_temperature`, and `fproto.fuel_value` in `pcall` closures (matching `prototype_stats.lua`) and verify exact fields in `test_live.py`.
- **Sequencing with #900 (BINDING):** both [#900](https://github.com/s1rlon/factogent/pull/900) (#731 rework) and this slice touch `item.lua` + `mcp_constants.py`. **#900 merges first** (APPROVED + CI-green, unmerged at audit time); this slice then branches from the post-#900 `main` so diffs stay tiny and conflict-free. The implementor must **not** start on pre-#900 `main`.
- **Expected diff size:** ~240–380 lines net — clean, focused PR well under the 1,000-line CI gate.
