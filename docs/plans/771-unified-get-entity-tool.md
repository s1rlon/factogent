# Plan: Unified `get_entity` tool (inventories, modules, recipe, live runtime, ports) superseding `get_entity_inventory`

**GitHub issue:** [#771](https://github.com/s1rlon/factogent/issues/771) (also supersedes [#136](https://github.com/s1rlon/factogent/issues/136) machine status inspect)  
**After merge:** [#765](https://github.com/s1rlon/factogent/pull/765) @ `1f9084c` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / composition note

| Slice | Shared helper / relationship |
|---|---|
| [#728](https://github.com/s1rlon/factogent/issues/728) (PR [#773](https://github.com/s1rlon/factogent/pull/773)) | Introduces `prototype_stats.lua` (`machine_stats`). `get_entity` reuses `machine_stats(ent.prototype)` (or reads `module_slots` directly if implemented before #728). |
| [#505](https://github.com/s1rlon/factogent/issues/505) (PR [#774](https://github.com/s1rlon/factogent/pull/774)) | Introduces `entity_runtime.lua` (`recipe_name`). `get_entity` extends `entity_runtime.lua` with `live_state(ent)`. |
| [#163](https://github.com/s1rlon/factogent/issues/163) (`parallel`) | Owns `insert`/`take` **writes** for `inventory="module"`. `get_entity` exposes `inventories.module` **reads** via the same `get_module_inventory()` helper so `#163` plugs in cleanly. |
| **#771 (this plan)** | **`P2, parallel`** — adds `get_entity` and marks `get_entity_inventory` deprecated (keeps `get_entity_inventory` functional as a thin alias so 37 existing caller/skill/critic files don't break or blow the 1000-line PR gate; a later mechanical cleanup PR removes the alias). |

## Goal

Give agents a single-call, deep inspect tool **`get_entity(x, y, name?, surface?)`** that returns static layout, live operational state (`recipe`, `crafting_progress`, effective `crafting_speed` + module/beacon bonuses, `mining_progress` + `mining_target`, `burner`, `energy`), live ports/links/fluidboxes/`belt_contents`, and machine `inventories` (`fuel`, `input`, `output`, `module`) — strictly gated by `#66`'s 3-tier `agent.chunk_visibility` and composed out of shared helpers (`observe_common.entity_row`, `entity_inventory.read_all`, `entity_runtime.live_state`). **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`1f9084c`)

| Surface | Today |
|---|---|
| [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | `get(args)` reads only `fuel`/`input`/`output` (no `module`, no recipe, no runtime state, no ports), gated by `agent.chunk_visibility == "visible"` (#66). |
| [`observe_common.lua`](../../factorio-api/mod/factogent-api/observe_common.lua) & [`observe_entity_detail.lua`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | `entity_row(ent, vis)` already builds layout, direction, mirroring, boxes, ports, `drop_target`/`pickup_target`, `belt_neighbours`, `fluidboxes`, `belt_contents` under `#66` 3-tier visibility. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/classes/LuaEntity.html> (Factorio 2.1.25/2.1.27; all `LuaObject` methods dot-called inside `pcall` closures):

- **`LuaEntity::get_module_inventory() → LuaInventory?`** (dot-call `ent.get_module_inventory()`): module inventory on module-capable machines (`assembling-machine`, `electric-mining-drill`, `lab`, `beacon`, `furnace`, …).
- **`LuaEntity::get_recipe() → LuaRecipe?, LuaQualityPrototype?`** (dot-call `ent.get_recipe()`).
- **`LuaEntity.crafting_progress :: RW float`**, **`LuaEntity.crafting_speed :: R double`** (live effective speed including modules & beacons).
- **`LuaEntity.speed_bonus :: R double`**, **`productivity_bonus :: R double`**, **`consumption_bonus :: R double`**, **`quality_bonus :: R double`** (live combined module + beacon bonuses; omit when nil or all zero).
- **`LuaEntity.mining_progress :: RW double`**, **`LuaEntity.mining_target :: R LuaEntity?`** (resource entity `{name, amount, position}` being mined by a `mining-drill`).
- **`LuaEntity.burner :: R LuaBurner?`** (`classes/LuaBurner.html`: `currently_burning :: LuaItemWithQuality?` → `.name`, `remaining_burning_fuel :: double`).
- **`LuaEntity.energy :: RW double`** & **`LuaEntity.electric_buffer_size :: R double?`** / **`is_connected_to_electric_network() → boolean`** (dot-call under `pcall`).

## Contract (binding)

### 1. Tool signature (`get_entity`)

Read-only (`annotations: {"readOnlyHint": True}`), find-only (never spawns agent character), registered in `ACTION_TOOLS` / `TOOLS` (`mcp_constants.py`) and `control.lua`:

```json
{
  "x": 10.5,
  "y": -4.5,
  "name": "assembling-machine-2",
  "surface": "nauvis"
}
```

- `x`, `y` (`number`, required): aim coordinate; resolves nearest valid non-character entity within `util.MINE_RADIUS` (skipping `resource`/`tree`/`item-entity` unless `name` explicitly filters to one, matching `rotate_flip.find_orient_target` / `entity_inventory.find_entity_target`).
- `name` (`string`, optional): entity prototype name filter.
- `surface` (`string`, optional, default `"nauvis"`).

### 2. 3-tier `#66` visibility contract (`agent.chunk_visibility`)

Resolve `chart_force = game.forces["player"]` (fail closed `"unknown force"`). Check `vis = agent.chunk_visibility(chart_force, surface, chunk)` (find-only, no character spawn):

- **`"uncharted"`:** return error `"uncharted"` (fail closed; never reveal whether an entity exists in fog — check seed chunk before/alongside lookup so fogged coordinates always return `"uncharted"`!).
- **`"charted"` (mapped-fog):**
  - Hide moving non-player units and `item-entity` ground piles (return `"no entity"`, matching `observe`).
  - Return static `observe_common.entity_row(ent, "charted")` (includes `visibility: "charted"`, `unit_number`, layout, `direction`, `mirroring`, `bounding_box`, `recipe` on player-force crafters) + optional static `module_slots` (`eproto.module_inventory_size` when `> 0`).
  - **Omit** `inventories` and all live runtime fields (`crafting_progress`, `mining_target`, `burner`, `effects`, `energy`, `status`, `health_ratio`, `belt_contents`, live targets).
- **`"visible"` (live vision):**
  - Base payload from `observe_common.entity_row(ent, "visible")` (plus world `bounding_box` and `unit_number`).
  - **`inventories`** (only when `ent.force == chart_force`): from shared `entity_inventory.read_all(ent)` → `{fuel?, input?, output?, module?}` (each key present only when the entity has that inventory; `module` from `ent.get_module_inventory()`; omit `inventories` entirely on belts/pipes/non-inventory entities).
  - **Live runtime** from shared `entity_runtime.live_state(ent)` (all sparse — omit when N/A):
    - Crafting machines: `crafting_progress`, `crafting_speed`, `effects` (`{speed?, productivity?, consumption?, quality?}` omitted when all zero), `module_slots` (when `> 0`).
    - Mining drills: `mining_progress`, `mining_target` (`{name, amount, position}` when present), `module_slots` (when `> 0`).
    - Burner entities: `burner: {currently_burning?, remaining_burning_fuel}`.
    - Electric entities: `connected_to_electric_network` (`boolean` when readable).

### 3. Shared helpers & `get_entity_inventory` deprecation

- **`entity_inventory.lua`:** extract and export `entity_inventory.read_all(entity)` (covering `fuel`, `input`, `output`, `module`) so `get_entity` and `get_entity_inventory` share one implementation.
- **`entity_runtime.lua`:** add `entity_runtime.live_state(entity)` alongside `recipe_name(entity)` (#505).
- **New `get_entity.lua`:** thin orchestrator (~120–160 lines) composing `agent.chunk_visibility`, `observe_common.entity_row`, `entity_inventory.read_all`, and `entity_runtime.live_state`.
- **`get_entity_inventory`:** keep functional (zero breakage to `critic/`, `smoke_*.py`, or existing skills), mark deprecated in `mcp_constants.py` description & `factorio-mcp/README.md` pointing to `get_entity`. File/track a separate mechanical cleanup Issue to migrate callers and remove the alias later.

### 4. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `entity_runtime.lua`: add `live_state(ent)` (creating `entity_runtime.lua` with `recipe_name` + `live_state` if #505 hasn't landed yet, or extending it if #505 has).
  - `entity_inventory.lua`: export `read_all(entity)` (including `module` via `get_module_inventory()`).
  - New `get_entity.lua` + registration in `control.lua`; bump `info.json`.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `"get_entity"` to `ACTION_TOOLS` and `TOOLS` (`readOnlyHint: True`), mark `get_entity_inventory` deprecated in its description, update `SERVER_INSTRUCTIONS`, bump `SERVER_INFO`.
  - `server.py` & `factorio-mcp/README.md`: document `get_entity` and deprecation note on `get_entity_inventory`.
- **Docs & staging:** `docs/architecture.md`, `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-get-entity.md`.
- **Player instructions & skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: schema/readOnlyHint/Lua guards (`get_entity.lua`, `get_module_inventory`, `chunk_visibility`, `live_state`, find-only no-spawn).
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying (a) `assembling-machine-1` returns `recipe`, `crafting_speed`, `inventories` (`input`/`output`), `unit_number`, and `bounding_box`, (b) `burner-mining-drill` returns `burner`, `mining_target`, `drop_position`/`drop_target`, and `inventories.fuel`, (c) `electric-mining-drill` or `assembling-machine-2` exposes `module_slots` and `inventories.module`, (d) charted-but-fogged entity returns `visibility: "charted"` with **no** `inventories` or live runtime, and (e) uncharted coordinate returns `"uncharted"`.

Expected size: ~550–800 lines net — clean, focused, single reviewable PR (<1000 lines).

## Out of scope

- Bulk-rewriting all 37 existing `get_entity_inventory` references across `skill-library/`, `critic/`, and `smoke_*.py` (separate mechanical cleanup follow-up).
- `insert`/`take` `inventory="module"` writes (tracked in [#163](https://github.com/s1rlon/factogent/issues/163)).
- Lookup by `unit_number` across the whole surface (Factorio has no O(1) `surface.get_entity_by_unit_number` API; `(x, y)` lookup is instant and exact).

## Player skills

**Required** (adds the primary single-entity inspect MCP tool). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `player/instructions.md` | Add `get_entity` as the primary single-machine inspect tool (inventories, modules, recipe, burner, progress, ports) and note `get_entity_inventory` is deprecated. |
| `qa/instructions.md` | Sync tool list. |
| `skill-library/coordinates-and-terrain/SKILL.md` | Document `get_entity` 3-tier visibility (`uncharted` → error; `charted` → static layout; `visible` → full runtime + `inventories`). |

## Steps

1. **Mod helpers:** implement/extend `entity_runtime.lua` (`recipe_name`, `live_state`) and export `entity_inventory.read_all(entity)` (including `module`).
2. **Mod tool:** add `get_entity.lua` + register in `control.lua`; bump `info.json`.
3. **MCP:** register `get_entity`, mark `get_entity_inventory` deprecated, update `server.py`/`README.md`, bump `SERVER_INFO`.
4. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `docs/memory.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/coordinates-and-terrain/SKILL.md`, and add `docs/staging-get-entity.md`.
5. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live 3-tier + machine-runtime tests in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `get_entity` enforces `#66` 3-tier visibility (`uncharted` → error, `charted` → static layout only, `visible` → full runtime + `inventories` including `module`) and never spawns a character.
- [ ] `get_entity_inventory` remains functional as a deprecated alias (all existing tests/critic/smoke scripts stay green).
- [ ] Live `FACTOGENT_LIVE=1` test verifies assembler, burner drill, module-capable machine, charted-fog omission, and uncharted rejection.
- [ ] Docs, staging doc (+ `docs/memory.md`), instructions, and `coordinates-and-terrain/SKILL.md` updated.

## Risks / open questions

- **No-spawn invariant on read:** Just like `#559`, `get_entity` must **never** call `agent.ensure_agent_character` — only `agent.chunk_visibility` (which uses find-only `agent.find_agent_character`). Guard with an offline test.
- **Empty `inventories` Lua `{}` encoding (#592):** Omit empty inventory sub-keys or normalize in `mcp_actions.py` if needed (empty inventory slots array → `[]`, matching `decode_entity_inventory_result`).
