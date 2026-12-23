# Plan: #914 Add `place_tiles` MCP tool for walkways, landfill, and Space Age platforms

- **Issue:** #914
- **Base:** `main` (`d9e77ce`, `factogent-api` `0.3.99`, `factorio-mcp` `0.3.104`)

## Problem

`place` (and planned `place_line`, #910) only place entities (`prototypes.entity` via `surface.create_entity`). In Factorio 2.1, run-speed walkways (`stone-brick` -> `stone-path`, `concrete`, `hazard-concrete`, `refined-concrete`, `refined-hazard-concrete`), `landfill`, and Space Age platforms (`ice-platform`, `foundation`) are **tiles** (`prototypes.item[name].place_as_tile_result` + `surface.set_tiles`). Agents currently have no MCP tool to lay pathways for character movement speed, landfill water, or build Aquilo ice platforms.

## Goal

Add a synchronous, honest **`place_tiles`** MCP tool (`factorio-api/mod/factogent-api/place_tiles.lua` + MCP schema/dispatch) that places a tile-placing item across an integer tile rectangle `(x1, y1) .. (x2, y2)` (covering single tiles, 1-wide/2-wide/3-wide walkways, and rectangular pads) within real `build_distance`, spending real inventory, enforcing Factorio's tile collision rules, and refunding replaced minable tiles.

## Design

### 1. Mod: `factorio-api/mod/factogent-api/place_tiles.lua` (new domain module) + `control.lua`

Register as `place_tiles = place_tiles.run` in `control.lua`.

#### Arguments & validation
- `name` (required non-empty string): **item** prototype name (`prototypes.item[name]`; e.g. `stone-brick`, `concrete`, `refined-concrete`, `landfill`, `ice-platform`).
  - Look up `place_as_tile_result` under `pcall` (same pattern as `move_speed_modifiers.lua`):
    - Unknown item -> `unknown item`.
    - Absent `place_as_tile_result` -> `item cannot be placed as tile`.
    - Extract `tile_proto = pat.result` (`tile_name = tile_proto.name`) and `condition = pat.condition`.
- `x1`, `y1`, `x2`, `y2` (required finite numbers): normalized via `math.floor` into `min_x..max_x`, `min_y..max_y` (inclusive integer tile rectangle; `x1 == x2` and `y1 == y2` places 1 tile).
- `surface` (optional string, default `"nauvis"`), `force` (optional string, default `"player"`).
- **Hard cap:** `MAX_TILES = 100`. If `(max_x - min_x + 1) * (max_y - min_y + 1) > MAX_TILES`, reject with `bad arguments: rectangle exceeds max 100 tiles`.

#### Tile legality, inventory spend, refund & placement (honest mechanics)
1. Ensure agent character via `agent.ensure_agent_character(surface, agent_force)`, fetch `inv = character.get_main_inventory()`, and `build_distance = character.prototype.build_distance or 0`.
2. Iterate tiles in deterministic row-major order (`ty = min_y..max_y`, `tx = min_x..max_x`):
   - **Reach check:** tile center `{ x = tx + 0.5, y = ty + 0.5 }` must satisfy `util.dist2(character.position, center) <= build_distance * build_distance`; otherwise record `out_of_range` (`blocked_count = blocked_count + 1`) and continue (so a rectangle clipped by the reach circle still paves reachable tiles, or stops cleanly with `stopped_reason` if nothing is reachable).
   - **Already same tile:** read `cur = surface.get_tile(tx, ty)`. If `not cur or not cur.valid` -> skip/blocked; if `cur.name == tile_name` -> `skipped_count = skipped_count + 1`, continue (never spend an item on an already-matching tile).
   - **Engine tile legality check (live-verify exact 2.1 API at implement time per <https://lua-api.factorio.com/latest/>):**
     - Check `surface.can_place_entity({ name = "tile-ghost", inner_name = tile_name, position = center, force = place_force, build_check_type = defines.build_check_type.manual })` **or** `condition.layers` against `cur.collides_with(layer)` (rejects e.g. `concrete` on `water`, `landfill` on `grass-1`, or `out-of-map` tiles). Live test pins both `concrete` on land vs water and `landfill` on water vs land.
   - **Inventory budget:** stop adding tiles once `#to_place >= available_items` (setting `stopped_reason = "missing items"` and counting remaining candidates in `remaining_count`).
   - Collect `{ name = tile_name, position = { x = tx, y = ty } }` into `to_place` and record replaced `cur.name` for minable-tile refunds.
3. **Commit atomically:**
   - If `#to_place == 0`:
     - If `skipped_count > 0` and `blocked_count == 0` and not `stopped_reason`: return `util.ok_result` with `placed_count = 0, skipped_count = skipped_count`.
     - Otherwise return `util.err_result(first_reason)` (e.g. `"missing items"`, `"out of range"`, or `"cannot place tile"` — fail-closed parity with `place`).
   - Remove `#to_place` of `name` from `inv` (verify `removed == #to_place`).
   - Call `surface.set_tiles(to_place, true)` (`correct_tiles = true` so Factorio updates transitions and edges cleanly).
   - **Refund replaced artificial tiles:** for each replaced `old_tile_name`, read `prototypes.tile[old_tile_name].mineable_properties` under `pcall`; if `minable` and `products` exist (e.g. `stone-path` -> `stone-brick` x1 when upgrading to `concrete`), insert returned items into `inv` (spilling surplus via `surface.spill_item_stack` only if `inv` is full) and summarize in sparse `refunded` (`{ [item_name] = count }`, omitted when empty).
4. Update `storage.agent_character_position`, log `util.flog("place_tiles item=... tile=... placed=... skipped=... blocked=...")`, and return:
   `{ ok = true, item = name, tile = tile_name, placed_count = #to_place, skipped_count = skipped_count, blocked_count = blocked_count, remaining_count = remaining_count, refunded = refunded?, stopped_reason = stopped_reason? }`.

### 2. MCP: `factorio-mcp/mcp_constants.py`, `factorio-mcp/mcp_actions.py`, `factorio-mcp/server.py`

- Add `place_tiles` to `TOOLS` in `mcp_constants.py` (write tool; `additionalProperties: False`) with schema for `name`, `x1`, `y1`, `x2`, `y2`, `surface`, `force`.
- Register `place_tiles` in `ACTION_TOOLS` / `ANNOUNCE_TOOLS` (or route via `mcp_actions.py`).
- Mention `place_tiles` in `SERVER_INSTRUCTIONS` alongside `place` / `place_line` ("use `place_tiles` for stone-brick/concrete run-speed walkways, landfill, and Space Age ice-platform/foundation pads within build reach").
- Update tool list in `factorio-mcp/README.md` and `docs/factorio-api.md`.

### 3. Docs & memory staging

- `docs/factorio-api.md`: add `factogent.place_tiles` row.
- `factorio-mcp/README.md`: add `place_tiles` to tool table and summary.
- `player/instructions.md` and `qa/instructions.md`: mention `place_tiles` in the writes list.
- `docs/staging-914-place-tiles.md` + link in `docs/memory.md`: record why tile placement is a separate tool (`place_as_tile_result` + `surface.set_tiles` + replaced-tile refund + rectangular walkways/pads) rather than overloading entity `create_entity`.

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` (`SERVER_INFO["version"]`) sequentially from `main` at implementation time (one patch bump each).

## Player skills

Update the relevant how-skills in the **same PR** (staying how-only and surface-agnostic where shared):
- `skill-library/concrete-and-engines/SKILL.md`: document paving `stone-brick` / `concrete` / `refined-concrete` walkways with `place_tiles` (for character movement speed).
- `skill-library/coordinates-and-terrain/SKILL.md`: mention `place_tiles` for tile walkways and `landfill`.
- `skill-library/aquilo-unique-properties/SKILL.md`: document laying `ice-platform` with `place_tiles` (resolving the prior deferred tile-placement gap on Aquilo).

## Files to modify

- `factorio-api/mod/factogent-api/place_tiles.lua` (new)
- `factorio-api/mod/factogent-api/control.lua`
- `factorio-api/mod/factogent-api/info.json`
- `factorio-mcp/mcp_constants.py`
- `factorio-mcp/mcp_actions.py`
- `factorio-mcp/server.py` (if tool dispatch table is there)
- `factorio-mcp/README.md`
- `factorio-mcp/test_offline.py`
- `factorio-mcp/live_tests/test_live_building.py`
- `docs/factorio-api.md`
- `docs/staging-914-place-tiles.md` (new)
- `docs/memory.md`
- `player/instructions.md`
- `qa/instructions.md`
- `skill-library/concrete-and-engines/SKILL.md`
- `skill-library/coordinates-and-terrain/SKILL.md`
- `skill-library/aquilo-unique-properties/SKILL.md`

## Verification plan

1. **Offline tests (`PYTHONPATH=factorio-mcp python3 -m unittest discover -s factorio-mcp -p 'test_offline.py'`):**
   - `place_tiles` registered in `TOOLS` (not `readOnlyHint`), `SERVER_INSTRUCTIONS`, and `ACTION_TOOLS`.
   - Schema enforces required `name`, `x1`, `y1`, `x2`, `y2` and `additionalProperties: False`.
   - Static Lua contract checks on `place_tiles.lua`: `place_as_tile_result`, `MAX_TILES = 100`, `build_distance`, `inv.remove`, `surface.set_tiles`, `mineable_properties` refund, and `control.lua` registration `place_tiles = place_tiles.run`.
   - `TestLiveSplitDiscovery.LIVE_TEST_COUNT` bumped +1 for the new live test.
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_building.py`):**
   - Seed `stone-brick` x10, pave a 2×3 walkway near spawn with `place_tiles` -> assert `ok=True`, `tile == "stone-path"`, `placed_count == 6`, 6 `stone-brick` spent, tiles on surface are `stone-path`.
   - Re-run same rectangle with `stone-brick` -> `placed_count == 0`, `skipped_count == 6`, 0 items spent.
   - Seed `concrete` x6, upgrade the same 2×3 walkway with `place_tiles(name="concrete")` -> assert `placed_count == 6`, `tile == "concrete"`, `refunded["stone-brick"] == 6` returned to inventory.
   - Attempt `place_tiles(name="iron-plate", ...)` -> `isError=True` (`item cannot be placed as tile`).
   - Attempt `place_tiles` on a water tile with `concrete` -> rejected (`cannot place tile`), 0 items spent.
   - Restore original tiles after test.

## Out of scope

- Removing/mining tiles back to bare terrain (separate tool if ever needed; upgrading tiles refunds automatically).
- Auto-walking beyond `build_distance` or remote ghost tile placement (`#560`).
- Hazard-concrete left/right orientation variants beyond standard item `place_as_tile_result`.
