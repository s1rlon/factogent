# Plan: Expose recipe craft time (`energy`), machine throughput/power stats, and module specs on `get_item` via shared `prototype_stats.lua`

**GitHub issue:** [#728](https://github.com/s1rlon/factogent/issues/728)  
**After merge:** [#765](https://github.com/s1rlon/factogent/pull/765) @ `1f9084c` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`parallel`** (`P3`). Introduces a small shared **`prototype_stats.lua`** helper in `factorio-api/mod/factogent-api/` so downstream **`get_entity`** ([#771](https://github.com/s1rlon/factogent/issues/771)) can reuse `machine_stats(eproto)` without duplicating prototype extraction.

## Goal

Enable exact pre-build factory ratio, throughput, power, and module math purely from the `get_item` catalog — even for **locked** recipes before research — by adding `energy` (craft time in seconds at speed 1) to `get_item` recipe rows and attaching sparse, type-specific `place_result` machine stats (`crafting_speed`, `mining_speed`, `belt_speed`, `max_energy_usage`/`production`, `module_slots`, …) and module-item specs (`module_category`, `module_effects`) via a shared `prototype_stats.lua` helper. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`1f9084c`)

| Surface | Today |
|---|---|
| [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) | `recipe_payload_rows` emits `{name, enabled, category, ingredients, products, unlock_path}` — omits `energy`. Place-result block reads `tile_width`/`tile_height`, boxes, `orientation`, and `fuel` (#670) — omits `crafting_speed`, `mining_speed`, `belt_speed`, `max_energy_usage`/`production`, `module_slots`, and module-item `module_effects`. |
| [`placeable_orientation.lua`](../../factorio-api/mod/factogent-api/placeable_orientation.lua) | Focused on geometry/boxes/ports/poles (~550 lines); should stay geometry-only rather than becoming a catch-all. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs; all `LuaObject` methods dot-called inside `pcall` closures):

- **`LuaRecipePrototype.energy`** (`classes/LuaRecipePrototype.html`): `:: R double` — craft time in seconds at crafting speed 1.
- **`LuaEntityPrototype::get_crafting_speed(quality?) → double?`** (`classes/LuaEntityPrototype.html`): crafting speed of crafting-machine prototypes (dot-call `eproto.get_crafting_speed()`).
- **`LuaEntityPrototype.crafting_categories`** (`classes/LuaEntityPrototype.html`): `:: R dictionary[string → true]?` — supported crafting categories.
- **`LuaEntityPrototype.mining_speed`** (`classes/LuaEntityPrototype.html`): `:: R double?`; **`get_mining_drill_radius(quality?) → double?`** (already used in `place_preview.lua`); **`resource_categories :: R dictionary[string → true]?`**.
- **`LuaEntityPrototype.belt_speed`** (`classes/LuaEntityPrototype.html`): `:: R double?` (tiles/tick; Factorio 2.x full-belt items/sec = `belt_speed * 480`, e.g. yellow `0.03125 * 480 = 15/s`, red `30/s`, blue `45/s`, green `60/s`).
- **`LuaEntityPrototype.max_underground_distance`** (`classes/LuaEntityPrototype.html`): `:: R uint8?` (underground belts and `pipe-to-ground`).
- **`LuaEntityPrototype::get_max_energy_usage(quality?) → double`** & **`get_max_energy_production(quality?) → double`** (`classes/LuaEntityPrototype.html`): watts per tick × 60 = watts (Factorio internal energy/tick → multiply by 60 for W; verify units in live test: e.g. `boiler` = 1.8 MW = 1,800,000 W, `steam-engine` = 900 kW = 900,000 W, `assembling-machine-1` = 75 kW = 75,000 W!).
- **`LuaEntityPrototype.module_inventory_size`** (`classes/LuaEntityPrototype.html`): `:: R ItemStackIndex?` (slot count; omit when nil or `<= 0`).
- **`LuaEntityPrototype.pumping_speed` / `get_pumping_speed(quality?)`** (`classes/LuaEntityPrototype.html`): fluid/tick × 60 = fluid/s (probe under `pcall`; omit when nil/0).
- **`LuaItemPrototype.module_effects`** (`classes/LuaItemPrototype.html`): `:: R Effect?` (`{speed?, productivity?, consumption?, pollution?, quality?}`) and **`category :: R string?`** on `type == "module"` items.

## Contract (binding)

### 1. Recipe craft time (`item.lua`)

Add **`energy`** (`number`, seconds at speed 1, `proto.energy`) to every row returned by `recipe_payload_rows` when `type(proto.energy) == "number"`.

### 2. Shared helper (`factorio-api/mod/factogent-api/prototype_stats.lua`)

Two pure, read-only, sparse builders (all `LuaObject` reads guarded with `pcall` closures; omit any nil/zero/empty field):

- **`prototype_stats.machine_stats(eproto) → table | nil`**
  - Crafting machines: `crafting_speed` (`number`), `crafting_categories` (sorted `string[]`).
  - Mining drills: `mining_speed` (`number`), `mining_drill_radius` (`number`), `resource_categories` (sorted `string[]`).
  - Transport belts / splitters / undergrounds / `pipe-to-ground`: `belt_speed` (`number`, raw tiles/tick), `belt_items_per_sec` (`belt_speed * 480`), `max_underground_distance` (`integer`).
  - Pumps / offshore pumps: `pumping_speed_per_sec` (`pumping_speed * 60`).
  - Energy (when `> 0`): `max_energy_usage_w` (`get_max_energy_usage() * 60`), `max_energy_production_w` (`get_max_energy_production() * 60`).
  - Modules (when `> 0`): `module_slots` (`eproto.module_inventory_size`).
  - Returns `nil` when none of the above apply (e.g. chests, walls, trees).
- **`prototype_stats.module_stats(iproto) → table | nil`**
  - Only when `iproto.type == "module"`: returns `{category?, effects}` where `effects` contains only non-nil numeric keys from `iproto.module_effects` (`speed`, `productivity`, `consumption`, `pollution`, `quality`).

### 3. `get_item` payload additions (`item.lua`)

- On each `recipes[]` row: `energy` (seconds at speed 1).
- On item rows with `place_result`: when `prototype_stats.machine_stats(eproto)` is non-nil, attach **`machine_stats`** (sparse object, omitted for non-machines; keep top-level `crafting_speed` or nest inside `machine_stats` — **binding choice: emit `crafting_speed` inside `machine_stats` AND keep `machine_stats` flat/compact so `get_item` rows stay clean and `#264` payload-bounded**; document exact keys in `mcp_constants.py` and `factorio-mcp/README.md`).
- On module item rows (`type == "module"`): attach **`module`** (`{category?, effects}`) from `prototype_stats.module_stats(iproto)`.

### 4. Version pins

Bump `factogent-api` patch (**0.3.76 → 0.3.77**) and MCP `SERVER_INFO` (**0.3.75 → 0.3.76**) sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `prototype_stats.lua` (`machine_stats`, `module_stats`).
  - `item.lua`: add `energy` to `recipe_payload_rows`; require `prototype_stats` and attach sparse `machine_stats` / `module` on item rows.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `get_item` description to mention `recipes[].energy`, `machine_stats`, and `module`.
  - `README.md`: document new `get_item` fields.
- **Docs & staging:**
  - `docs/factorio-api.md`, `docs/staging-get-item-throughput-stats.md` (+ link in `docs/memory.md`).
- **Player skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: Lua/docs/schema guards for `prototype_stats.lua`, `energy`, `get_crafting_speed`, `module_effects`, `module_inventory_size`.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying: (a) `automation-science-pack` & `logistic-science-pack` (even while locked!) expose exact `recipes[].energy` (5s / 6s), (b) `assembling-machine-1` / `stone-furnace` expose `machine_stats.crafting_speed` (0.5 / 1.0) and `max_energy_usage_w`, (c) `electric-mining-drill` exposes `mining_speed` (0.5) + `module_slots` (3), (d) `transport-belt` exposes `belt_items_per_sec` (15), (e) `speed-module` exposes `module.effects.speed > 0`, and (f) non-machines like `iron-plate` / `wooden-chest` omit `machine_stats` and `module`.

Expected size: ~350–550 lines net — clean, focused, single reviewable PR (<1000 lines).

## Out of scope

- Live installed modules / beacon-adjusted speeds on placed entities (tracked in [#771](https://github.com/s1rlon/factogent/issues/771) `get_entity`).
- `insert`/`take` `inventory="module"` writes (tracked in [#163](https://github.com/s1rlon/factogent/issues/163)).
- Substring search on `get_item` (tracked in [#731](https://github.com/s1rlon/factogent/issues/731)).

## Player skills

**Required** (exposes catalog throughput/ratio fields used when sizing production lines). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/craft-place-crafting-machine/SKILL.md` | Note reading `get_item` `recipes[].energy` and `machine_stats.crafting_speed` (plus `module_slots` / `max_energy_usage_w`) to compute machine throughput (`crafting_speed * products / energy`) from the catalog. |
| `skill-library/science-pack-crafting/SKILL.md` | Mention using `get_item` `recipes[].energy` + `machine_stats.crafting_speed` for assembler-count ratio math instead of guessing craft times. |

## Steps

1. **Mod (`prototype_stats.lua` & `item.lua`):** implement `prototype_stats.machine_stats` and `module_stats`; wire `energy`, `machine_stats`, and `module` into `item.lua`; bump `info.json`.
2. **MCP (`factorio-mcp/`):** bump `SERVER_INFO`; update `get_item` description in `mcp_constants.py` and `factorio-mcp/README.md`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-get-item-throughput-stats.md`, and update the 2 `skill-library/` files.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live verification in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `get_item` returns `recipes[].energy`, sparse `machine_stats`, and sparse `module` specs via shared `prototype_stats.lua`.
- [ ] Live `FACTOGENT_LIVE=1` test verifies exact Factorio 2.1 units (watts = `* 60`, belt items/s = `* 480`, craft seconds = `energy`) on locked and unlocked items.
- [ ] Docs, staging doc (+ `docs/memory.md`), and player skills updated.

## Risks / open questions

- **Factorio 2.1 energy-per-tick vs watts:** `get_max_energy_usage()` / `get_max_energy_production()` return joules/tick (`W / 60`). Multiply by `60` for watts (`_w` suffix makes units unambiguous) and verify on `assembling-machine-1` (75,000 W) and `steam-engine` (900,000 W) in `test_live.py`.
- **`module_effects` table shape in Factorio 2.1:** Confirm exact key names (`speed`, `productivity`, `consumption`, `pollution`, `quality`) against live `speed-module` / `productivity-module` in `test_live.py` (guard all reads with `pcall`).
