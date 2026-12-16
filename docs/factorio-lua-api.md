# Factorio Lua API URL reference

Quick URL map for the official Factorio 2.x Lua API docs at <https://lua-api.factorio.com/latest/>.

Use this when planning, implementing, reviewing, or auditing `factorio-api/mod/factogent-api/` changes. Never guess 2.x method signatures, parameter tables, return shapes, or `defines.*` names from memory — verify them against the official docs (and corroborate with live probes when needed).

> **Version pinning:** `/latest/` tracks the current Factorio release (2.1.x). To check a specific server version (from `ping` / server logs), replace `latest` with the version string, e.g. `https://lua-api.factorio.com/2.1.25/`.

## URL layout

| What you need | URL pattern | Notes |
|---|---|---|
| **Runtime class** (methods, attributes, operators) | `https://lua-api.factorio.com/latest/classes/<ClassName>.html` | Index: `classes.html` |
| **Runtime concept** (parameter tables, ID unions, struct shapes) | `https://lua-api.factorio.com/latest/concepts/<ConceptName>.html` | Index: `concepts.html` |
| **Defines / enums** (`defines.*`) | `https://lua-api.factorio.com/latest/defines.html#defines.<group>` | Single page; anchor by group |
| **Events** (`on_tick`, `on_built_entity`, …) | `https://lua-api.factorio.com/latest/events.html#<event_name>` | Single page; anchor by event |
| **Prototype stage** (data-stage definitions, inheritance) | `https://lua-api.factorio.com/latest/prototypes.html` | Per-prototype: `prototypes/<Name>.html`; types: `types/<Name>.html` |
| **Auxiliary guides** (lifecycle, libraries, furnace recipes) | `https://lua-api.factorio.com/latest/auxiliary/<topic>.html` | e.g. `data-lifecycle.html`, `libraries.html`, `furnace-recipe-selection.html`, `prototype-tree.html` |
| **Machine-readable JSON** (full runtime / prototype schema) | `https://lua-api.factorio.com/latest/runtime-api.json`<br>`https://lua-api.factorio.com/latest/prototype-api.json` | Best for exact programmatic lookup (`jq` / Python) without scraping HTML |

## Where to look for common `factogent-api` tasks

| Domain / question | Look here (under `https://lua-api.factorio.com/latest/`) |
|---|---|
| **Global entry points** (`game`, `script`, `remote`, `helpers`, `prototypes`) | `classes/LuaGameScript.html`, `classes/LuaBootstrap.html`, `classes/LuaRemote.html`, `classes/LuaHelpers.html`, `classes/LuaPrototypes.html` |
| **Live entities** (position, status, direction, mirroring, recipes, mining, crafting, ghosts, reach) | `classes/LuaEntity.html`, `classes/LuaControl.html`, `defines.html#defines.entity_status`, `defines.html#defines.direction` |
| **Inventories & item stacks** (character, machines, labs, chests) | `classes/LuaInventory.html`, `classes/LuaItemStack.html`, `defines.html#defines.inventory`, `concepts/ItemWithQualityCount.html` |
| **Belts & transport lines** | `classes/LuaTransportLine.html`, `defines.html#defines.transport_line` |
| **Fluidboxes & pipes** (connections, filters, flow direction, temperatures) | `classes/LuaEntity.html` (runtime fluidbox reads/writes — `get_fluid_contents` / `insert_fluid` / `get_fluid_count`; the 2.0 `LuaFluidBox` class was removed in 2.0), `classes/LuaFluidBoxPrototype.html`, `concepts/PipeConnectionDefinition.html`, `concepts/FluidBoxConnectionRecord.html` |
| **Item / entity / recipe / tile prototypes** (`get_item`, footprints, boxes, fuel, categories) | `classes/LuaItemPrototype.html`, `classes/LuaEntityPrototype.html`, `classes/LuaRecipePrototype.html`, `classes/LuaTilePrototype.html`, `concepts/BoundingBox.html`, `concepts/ItemToPlace.html` |
| **Forces & research** (`get_research`, `set_research`, triggers, unlocks) | `classes/LuaForce.html`, `classes/LuaTechnology.html`, `classes/LuaTechnologyPrototype.html`, `concepts/ResearchTrigger.html`, `concepts/TechnologyModifier.html` |
| **Production / flow statistics** (`get_production_stats`, `craft_stats`) | `classes/LuaFlowStatistics.html`, `concepts/FlowStatisticsID.html`, `defines.html#defines.flow_precision_index` |
| **Surfaces, terrain, charting & FoW** (`observe`, `inspect_terrain`, `find_nearest`, `place_preview`) | `classes/LuaSurface.html`, `classes/LuaTile.html`, `concepts/EntitySearchFilters.html`, `concepts/TileSearchFilters.html`, `defines.html#defines.chunk_generated_status`, `defines.html#defines.build_check_type` |
| **Pathfinding & character movement** (`move`) | `classes/LuaSurface.html#request_path`, `concepts/PathfinderFlags.html`, `concepts/PathfinderWaypoint.html`, `defines.html#defines.moving_state` |
| **Furnace vs assembling-machine recipe rules** | `auxiliary/furnace-recipe-selection.html`, `classes/LuaEntity.html#set_recipe` |
| **JSON encode/decode & runtime utilities** | `classes/LuaHelpers.html#table_to_json`, `classes/LuaHelpers.html#json_to_table`, `auxiliary/libraries.html` |

## High-signal Factorio 2.1 gotchas (check docs first)

- **`find_entities(area?)` vs `find_entities_filtered{filter}`.** `LuaSurface.find_entities` takes only an optional `area` (BoundingBox) — it has **no** `name`/`radius` filter. Find by name with `find_entities_filtered{name=…, position=…, radius=…, limit=…}` (all `EntitySearchFilters` keys optional; there is **no** `unit_number` key — scan with `limit` and filter `e.unit_number` yourself). Call it **dot-style** — `surface.find_entities_filtered{…}`; a colon-call passes self as a 2nd argument and fails Factorio's arity check ("Expected 1 argument but 2 were given", verified 2.1.25).
- **`wooden-power-pole` was renamed `small-electric-pole`** in Factorio 2.x — the old name fails in `create_entity` / `find_entities_filtered{name=…}`.
- **`get_health()` does not exist** — use `get_health_ratio()` (returns `nil` for entities without health).
- **`to_be_deconstructed()` is a zero-arg method**, not an attribute: `e.to_be_deconstructed()` → boolean.
- **ALL LuaObject methods are dot-called** (Factorio 2.x binds them as self-baked closures — the receiver is bound at `__index`; verified live 2.1.25 + the repo's own mod): `e.get_health_ratio()`, `e.to_be_deconstructed()`, `proto.get_supply_area_distance()`, `surf.find_entities_filtered{…}` — never `e:get_x()`. A colon/self-explicit call only "works" on 0-param methods (extra arg ignored) and **silently breaks every getter with an optional first param** (`get_fluid_count(fluid?)`, `get_item_count(item?)`, `get_logistic_point(index?)`, `get_max_health(quality?)` …): the receiver shifts into that param, the call raises a type error, and a `pcall`-guarded probe loses the member without a trace.
- **`rcon.print(table)` fails on tables containing string values** — console probes must serialize explicitly (a bounded JSON writer, or `helpers.table_to_json` on pre-sanitized tables) before printing.
- **Follow concept links for parameter tables.** Factorio silently ignores unknown keys in table arguments (e.g. `LuaFlowStatistics::get_flow_count` takes `name :: FlowStatisticsID`, not a separate top-level `quality` key — passing `quality` at top level silently queries `"normal"` quality). Always open the `concepts/<Concept>.html` page for any non-primitive parameter type.
- **Check key ordering on nested dictionaries.** For example, `LuaFlowStatistics.input_quality_counts` and `output_quality_counts` are **quality-first** (`dictionary[quality -> dictionary[item -> count]]`), not item-first.
- **Strict userdata indexing.** Indexing a missing/unsupported key on a C++ `LuaObject` raises a Lua error instead of returning `nil`. Guard optional or mod/version-dependent property reads with `pcall`.
- **Factorio 1.1 → 2.1 removals already hit here:**
  - `LuaRecipePrototype.category` → removed; use `categories` / `has_category(...)`.
  - `LuaItemPrototype.fuel_category` → removed; use `fuel_categories`.
  - `LuaItemPrototype.place_result` → `LuaEntityPrototype` userdata (read `.name`), not a string.
  - `defines.flow_precision_index.one_second` → removed in 2.1.25; use `five_seconds`, `one_minute`, `ten_minutes`, `one_hour`, etc.
  - `LuaForce.get_item_production_statistics(surface)` is per-surface (not force-global).
