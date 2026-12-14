# Plan: Expose effective `recipe_rates` (inputs/outputs per sec) on `get_entity`

**GitHub issue:** [#844](https://github.com/s1rlon/factogent/issues/844)
**After merge:** [#834](https://github.com/s1rlon/factogent/pull/834) @ `1bc0c6e` on `main` (mod **0.3.83** / MCP **0.3.83**)

> **Queue note:** `P3, parallel`. Tiny, self-contained addition inside [`factorio-api/mod/factogent-api/entity_runtime.lua`](../../factorio-api/mod/factogent-api/entity_runtime.lua) (surfaced automatically by `get_entity.lua` in the `"visible"` tier only). Independent of `#829` (`entity_connections.lua`) and other open slices.

## Goal

Match Factorio 2.1's live crafting-machine hover tooltip on `get_entity`: whenever a crafting machine or furnace has an active recipe, return exact per-second **input consumption** and **output production** rates (`recipe_rates`), factoring in effective `crafting_speed`, `recipe.energy`, `productivity_bonus`, and catalyst `ignored_by_productivity` — so agents never have to cross-query `get_item` or do manual ratio math.

*(Note: quality chance is already exposed via `effects.quality` = `ent.quality_bonus` in `entity_runtime.lua:78` whenever non-zero.)*

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. `entity_runtime.live_state(ent)` (`factorio-api/mod/factogent-api/entity_runtime.lua`)

Inside `live_state(ent)` (already called strictly in `get_entity.lua`'s `"visible"` tier — never leaked under `"charted"` fog):

1. Resolve active recipe prototype (all `LuaObject` reads wrapped in `pcall_read`, dot-call only):
   - Try `ent.get_recipe()` (first return value is `LuaRecipePrototype` on Factorio 2.1).
   - For furnaces where `get_recipe()` is nil, fall back to `ent.previous_recipe` (handling both `{name = LuaRecipePrototype}` / string via `prototypes.recipe[name]`, matching existing `entity_runtime.recipe_of` pattern).
2. Require `rproto ~= nil`, `type(speed) == "number" and speed > 0`, and `type(energy) == "number" and energy > 0` (`energy = rproto.energy`).
   - `cycles_per_sec = speed / energy`
   - `prod_bonus = math.max(0, effects.productivity or 0)` (note: `ent.productivity_bonus` in Factorio 2.1 already includes module, beacon, machine base productivity, and force recipe productivity!).
3. **Inputs (`rproto.ingredients`):**
   - For each ingredient with string `name` and numeric `amount > 0`:
     `per_sec = amount * cycles_per_sec` (unaffected by productivity).
   - Emit `{ name = ing.name, per_sec = round4(per_sec) }`, sorted by `name`.
4. **Outputs (`rproto.products`):**
   - For each product with string `name`:
     - Expected base amount per cycle:
       - If numeric `amount`: `base = amount`
       - Else if numeric `amount_min` and `amount_max`: `base = (amount_min + amount_max) / 2`
       - Multiply by `probability` (if numeric, else `1.0`), plus `extra_count_fraction` (if numeric, else `0.0`).
     - Productivity adjustment respecting catalysts (`ignored_by_productivity`, numeric default `0`):
       - `catalyst = math.min(base, math.max(0, prod.ignored_by_productivity or 0))`
       - `effective_per_cycle = catalyst + (base - catalyst) * (1 + prod_bonus)`
     - `per_sec = effective_per_cycle * cycles_per_sec`
   - Emit `{ name = prod.name, per_sec = round4(per_sec) }`, sorted by `name`.
5. Attach `state.recipe_rates = { inputs = inputs, outputs = outputs }` (omitting `recipe_rates` completely when no active recipe or both lists empty).
   - `round4(v) = math.floor(v * 10000 + 0.5) / 10000` avoids ugly IEEE-754 tails like `0.30000000000000004` while keeping exact precision for standard Factorio rates (`0.3125`, `0.625`, `1.5`, `3.75`).

### 2. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time.
- Add concise mention of `recipe_rates` (`inputs` / `outputs` `{name, per_sec}` with speed + productivity) in `get_entity`'s description in `mcp_constants.py`.

## Scope

### In scope
- `factorio-api/mod/factogent-api/entity_runtime.lua` — compute and attach sparse `recipe_rates` inside `live_state(ent)`.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — document `get_entity` `recipe_rates` (and note `effects.quality` for quality chance).
- `docs/staging-get-entity-recipe-rates.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards for `recipe_rates`, `ignored_by_productivity`, `pcall_read` dot-calls, and visible-tier-only exposure.
- `factorio-mcp/test_live.py` (or `factorio-mcp/live_tests/test_live_production.py` if `#832` has merged) — live Factorio 2.1 checks:
  - `assembling-machine-1` (`crafting_speed = 0.5`) with `iron-gear-wheel` (`2 iron-plate -> 1 iron-gear-wheel`, `energy = 0.5`): `inputs = [{name: "iron-plate", per_sec: 2.0}]`, `outputs = [{name: "iron-gear-wheel", per_sec: 1.0}]`.
  - `assembling-machine-2` with a productivity module (e.g. `productivity-module` `+4%` prod, `-5%` speed): verify output `per_sec` reflects **both** reduced `crafting_speed` AND `+4%` `productivity_bonus`, while input `per_sec` reflects reduced `crafting_speed` only (no productivity multiplier).
  - Unconfigured assembler / chest: `recipe_rates` omitted.
  - Charted-only (fog) `get_entity`: `recipe_rates` strictly absent.

### Out of scope
- Mining drill ore/sec rate on `get_entity` (separate, and `#802` already exposes `mining_time` on `get_item` / `ore_patch_details`).
- Quality-tier probability distribution breakdown (beyond `effects.quality` = `ent.quality_bonus` already exposed on `get_entity`).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. Live Factorio 2.1 verification confirms exact `recipe_rates` without modules, with a productivity module, omitted when idle/unconfigured, and absent under `"charted"` fog.

## Risks & Notes

- **Factorio 2.1 `ent.productivity_bonus`:** verify in `test_live.py` that `ent.productivity_bonus` is a fraction (e.g. `0.04` for +4% productivity module, matching `effects.productivity` already in `entity_runtime.lua:76`) and that `rproto.products` exposes `ignored_by_productivity` cleanly under `pcall_read`.
- **Expected diff size:** ~160–240 lines net — tiny, clean PR well under the 1,000-line CI gate.
