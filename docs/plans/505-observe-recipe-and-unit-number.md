# Plan: Expose `recipe` and `unit_number` on `observe` entity rows via shared `entity_runtime.lua`

**GitHub issue:** [#505](https://github.com/s1rlon/factogent/issues/505)  
**After merge:** [#765](https://github.com/s1rlon/factogent/pull/765) @ `1f9084c` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`parallel`** (`P2`). Introduces the small **`entity_runtime.lua`** helper (`recipe_name(ent)`) so **`get_entity`** ([#771](https://github.com/s1rlon/factogent/issues/771)) reuses the exact same recipe extraction and extends `entity_runtime.lua` with live machine runtime state.

## Goal

Keep `observe` area scans lean while fixing two high-friction omissions on entity rows: (1) expose **`recipe`** (string recipe name, via `ent.get_recipe()`) on crafting machines (assembling machines, furnaces, chem plants, refineries, etc.) so agents don't have to guess or re-probe what each machine is set to, and (2) expose **`unit_number`** on `observe` entity rows so they cross-reference cleanly with `drop_target`, `pickup_target`, `belt_neighbours`, `place`, and `observe_map` legend entries. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`1f9084c`)

| Surface | Today |
|---|---|
| [`observe_common.lua`](../../factorio-api/mod/factogent-api/observe_common.lua) | `entity_row(ent, visibility)` emits `name`, `type`, `position`, `ghost`, `ghost_name`, `force`, `health_ratio`, `status`, `visibility` — omits `unit_number` and `recipe`. |
| [`world-state/models.py`](../../world-state/models.py) & [`parse.py`](../../world-state/parse.py) | `EntityRef` omits `unit_number` and `recipe`. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/classes/LuaEntity.html> (Factorio 2.1.25/2.1.27):

- **`LuaEntity::get_recipe() → LuaRecipe?, LuaQualityPrototype?`** (dot-call `ent.get_recipe()` inside `pcall` closure; valid on `assembling-machine`, `furnace`, `rocket-silo`, and entity ghosts of crafting machines — returns `nil` when no recipe is set).
- **`LuaEntity.unit_number :: R uint64?`** (integer on entities with unit numbers; `nil` on trees/rocks/cliffs/resources — omit when nil).

## Contract (binding)

### 1. Shared helper (`factorio-api/mod/factogent-api/entity_runtime.lua`)

- **`entity_runtime.recipe_name(ent) → string | nil`**
  - Calls `pcall(function() return ent.get_recipe() end)` (dot-call).
  - If `recipe` is non-nil, reads `recipe.name` under `pcall`; returns string name or `nil` when unset / unsupported.
  - Works for crafting machines (assembling-machine, furnace, rocket-silo, chem plant, foundry, etc.) and crafting-machine ghosts.

### 2. `observe` entity row additions (`observe_common.lua`)

- **`unit_number`**: emit integer when `type(ent.unit_number) == "number"` (both `"charted"` and `"visible"` — entity identity). Omit when nil.
- **`recipe`**: emit string from `entity_runtime.recipe_name(ent)` when non-nil (and omit when unset / non-crafter — sparse payload, matching repo convention).
  - **3-tier FoW (`#66`) alignment:**
    - `"uncharted"`: entity excluded (unchanged).
    - `"charted"` (mapped-fog): emit `recipe` for **player-force** crafting machines / ghosts (matches vanilla Alt-mode map view where your own factory's configured recipes are static layout info; omit on non-player forces).
    - `"visible"`: emit `recipe` whenever `recipe_name(ent)` is non-nil.
- **`observe_counts`**: unchanged.

### 3. `world-state` & version pins

- `world-state/models.py` & `parse.py`: add optional `unit_number: int | None = None` and `recipe: str | None = None` on `EntityRef`; add parse unit tests.
- Bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `entity_runtime.lua` (`recipe_name(ent)`).
  - `observe_common.lua`: require `entity_runtime`; attach sparse `unit_number` and `recipe` in `entity_row`.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `observe` description to mention `unit_number` and `recipe`.
  - `README.md`: document `unit_number` and `recipe` on `observe`.
- **`world-state/`:** `models.py`, `parse.py`, `test_world_state.py`.
- **Docs & staging:** `docs/factorio-api.md`, `docs/staging-observe-recipe.md` (+ link in `docs/memory.md`).
- **Player skills** (below).
- **Tests:** `factorio-mcp/test_offline.py` guards + `factorio-mcp/test_live.py` verifying `assembling-machine-1` (unset → omitted, after `set_recipe` → `recipe` matches, `unit_number` matches `place.unit_number`) and `stone-furnace` (smelting → `recipe` present).

Expected size: ~220–360 lines net — tiny, clean, single reviewable PR (<1000 lines).

## Out of scope

- Heavy runtime state (`inventories`, `crafting_progress`, `burner`, `mining_target`, `modules`, `effects`) — belongs on `get_entity` ([#771](https://github.com/s1rlon/factogent/issues/771)), **not** `observe`.
- Recipe ingredient/fluid summaries on `observe` rows (already available from `get_item` + `#728`).

## Player skills

**Required** (adds `recipe` verification on `observe` for crafting machines). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/craft-place-crafting-machine/SKILL.md` | Note that `observe` now returns `recipe` (and `unit_number`) on placed crafting machines so agents can verify configured recipes directly without re-calling `set_recipe`. |

## Steps

1. **Mod (`entity_runtime.lua` & `observe_common.lua`):** implement `entity_runtime.recipe_name`, attach sparse `unit_number` and `recipe` in `observe_common.entity_row`, bump `info.json`.
2. **MCP & `world-state/`:** bump `SERVER_INFO`, update `mcp_constants.py`/`README.md`, parse `unit_number` and `recipe` in `world-state/`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-observe-recipe.md`, and update `skill-library/craft-place-crafting-machine/SKILL.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py`, `world-state/test_world_state.py`, and live test in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, lint, and PR-size gate (<1000 net lines).
- [ ] `observe` emits `unit_number` (when present) and `recipe` (for configured crafting machines / active furnaces, respecting `#66` FoW).
- [ ] Live `FACTOGENT_LIVE=1` test verifies `recipe` before/after `set_recipe` and `unit_number` parity with `place`.
- [ ] Docs, staging doc (+ `docs/memory.md`), and `craft-place-crafting-machine/SKILL.md` updated.

## Risks / open questions

- **Furnace `get_recipe()` when idle vs smelting:** In Factorio 2.1, `furnace.get_recipe()` returns the currently smelting recipe (or `previous_recipe` after finish — `get_recipe()` returns `nil` when idle). Live test should assert `get_recipe()` on an `assembling-machine-1` after `set_recipe` (deterministic) and optionally on a smelting `stone-furnace`.
