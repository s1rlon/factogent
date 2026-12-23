# Plan: #910 Add `place_line` MCP tool for axis-aligned drag placement

- **Issue:** #910
- **Base:** `main` (`2ea790c`, `factogent-api` `0.3.100`, `factorio-mcp` `0.3.105`)
- **Commit type:** `feat(mcp):` — new MCP tool + mod module (Issue #910's title already carries `feat(mcp):`; 822/823-plan precedent; #913 amended the #876 plan for exactly this drift).

> **Post-#907 rebase note (disclose, don't absorb):** #907 merged 2026-12-23T10:00:04Z and its merged territory overlaps this plan's touch list — `factorio-mcp/README.md`, `test_offline.py`, `mcp_constants.py`, `docs/factorio-api.md`, `docs/memory.md`, `info.json`, the `fluid-pipe-networks` / `inserter-mechanics` / `smelting-and-furnaces` `SKILL.md` files, and `player/instructions.md` + `qa/instructions.md` — rebase from the then-current `main` at implement time. #912/#909 were docs-only commits touching the same two instructions files (no write-list conflict).

## Problem

Laying automated factory lines currently costs 10–30 separate `place` calls one tile at a time (belts, pipes, walls, power poles, furnace/inserter columns), whereas `craft` (with `allow_intermediates`) and `insert` are 1 call each. That tool-call asymmetry pushes both `qa` and `player` agents toward hand-crafting and isolated hand-fed islands instead of belted lines.

## Goal

Add a synchronous, honest **`place_line`** MCP tool (mirroring Factorio's in-game drag-to-build) that places an axis-aligned line of entities from `(x1, y1)` to `(x2, y2)` in a single call, obeying every `place` invariant: real `build_distance`, real inventory spend, real `can_place_entity(..., manual)`, `ground_items.collect_in_area`, and no `update_connections()` (`#732`).

## Design

### 1. Mod: `factorio-api/mod/factogent-api/place_line.lua` (new domain module) + `control.lua`

Keep `place.lua` focused on single-entity placement; extract any shared tiny helper (`place_item_for_entity`) if needed or export it from `place.lua`, and put the line placement loop in a dedicated `place_line.lua` registered as `place_line = place_line.run` in `control.lua`.

#### Arguments & validation
- `name` (required non-empty string): concrete entity prototype name (`prototypes.entity[name]`; unknown -> `unknown entity`).
- `x1`, `y1`, `x2`, `y2` (required finite numbers): start and end entity-center coordinates.
  - **Axis-aligned only:** require `math.abs(x2 - x1) < 1e-6` OR `math.abs(y2 - y1) < 1e-6` (reject diagonal lines with `bad arguments: place_line requires an axis-aligned line (x1 == x2 or y1 == y2)`).
  - Single point (`x1 == x2` and `y1 == y2`) is valid (1 site).
- `direction` (optional string):
  - When provided: resolve via `util.resolve_direction(args.direction)` (invalid -> error).
  - When omitted:
    - If `proto.type == "transport-belt"` and the line has non-zero length: auto-infer travel direction (`x2 > x1` -> `"east"`, `x2 < x1` -> `"west"`, `y2 > y1` -> `"south"`, `y2 < y1` -> `"north"`), matching Factorio belt drag!
    - If `proto.type == "straight-rail"` and the line has non-zero length: auto-infer track orientation (`y1 == y2` horizontal -> `"east"`, `x1 == x2` vertical -> `"north"`) so straight rail runs connect cleanly instead of placing sideways pieces.
    - Otherwise default to `"north"` (via `util.resolve_direction(nil)`).
- `step` (optional positive number):
  - Must be `> 0` when provided (else `bad arguments`).
  - When omitted: default to the entity's oriented footprint span along the travel axis — `proto.tile_width` along X or `proto.tile_height` along Y (accounting for East/West 90-degree rotation swapping width/height, fallback `1`). Examples: `transport-belt` / `pipe` / `stone-wall` / `inserter` -> `1`; `stone-furnace` / `straight-rail` (`build_grid_size = 2`) -> `2`; `electric-mining-drill` / `assembling-machine-1` -> `3`.
  - Explicit `step` supports spaced layouts in one call (e.g., `small-electric-pole` with `step=7`, `inserter` along 2-wide furnaces with `step=2`, `electric-mining-drill` with `step=3`).
  - Nit disclosure: the `straight-rail` → `2` example above is justified by `build_grid_size = 2`, but the mechanism reads `tile_width`/`tile_height` — consistent under 1×2 tiling + direction swap (either axis yields 2), and the new live test gates the data claim; the implementor confirms straight-rail tile dims at live time (or special-cases `build_grid_size` for rails) rather than assuming.
- `skip_existing` (optional boolean, default `false`): if `true`, when a concrete `place_force` entity of the exact same `name` already exists at `pos` (`surface.count_entities_filtered({ force = place_force, name = ename, position = pos }) > 0`), increment `skipped_count` and continue without spending an item.
- `surface` (optional string, default `"nauvis"`), `force` (optional string, default `"player"`).
- **Hard cap:** `MAX_SITES = 50`. Compute candidate positions from `(x1, y1)` toward `(x2, y2)` in increments of `step` (inclusive of endpoint when within `1e-6` of a step multiple; stops once distance exceeds `len + 1e-6`). If `#sites > MAX_SITES`, reject with `bad arguments: line exceeds max 50 placements`.

#### Placement loop (honest, no teleport, no reach cheat)
1. Ensure agent character via `agent.ensure_agent_character(surface, agent_force)` and resolve `item_name, item_count` + `inv = character.get_main_inventory()` + `build_distance = character.prototype.build_distance or 0`.
2. Iterate `i = 1 .. #sites` at `pos = sites[i]`:
   - If `skip_existing` and same-name `place_force` entity already sits at `pos`: `skipped_count = skipped_count + 1`, continue.
   - Check reach: `util.dist2(character.position, pos) > build_distance * build_distance` -> stop with `reason = "out of range"`.
   - Check inventory: `not inv or inv.get_item_count(item_name) < item_count` -> stop with `reason = "missing items"`.
   - Check engine placeability: `surface.can_place_entity({ name = ename, position = pos, direction = direction, force = place_force, build_check_type = defines.build_check_type.manual })` -> if false, stop with `reason = place_cannot_place.place_error(surface, ename, pos, direction_name, character)`.
   - Spend items (`inv.remove`), call `surface.create_entity({ name = ename, position = pos, direction = direction, force = place_force })` (refund on nil), vacuum footprint via `ground_items.collect_in_area(surface, inv, entity.bounding_box)`.
   - **Never call `update_connections()`** (`#732` corruption guard).
   - Append `{ x = entity.position.x, y = entity.position.y, unit_number = entity.unit_number }` (sparse `unit_number`) to `placed`.
3. Update `storage.agent_character_position` and log a single `util.flog("place_line name=... placed=... skipped=... stopped=...")` line.
4. **Return contract:**
   - If `#placed == 0 and skipped_count == 0` and `stopped_at ~= nil`: return `util.err_result(stopped_at.reason)` (fail-closed parity with `place`).
   - Otherwise return `util.ok_result({ name = ename, direction = direction_name, placed_count = #placed, skipped_count = skipped_count, remaining_count = remaining_count, placed = placed, stopped_at = stopped_at })` (omit `stopped_at` when all sites completed; normalize empty `placed` array on Python side if `skipped_count > 0` and `placed_count == 0`).

### 2. MCP: `factorio-mcp/mcp_constants.py`, `factorio-mcp/mcp_actions.py`, `factorio-mcp/server.py`

- Add `place_line` to `TOOLS` in `mcp_constants.py` (write tool: `readOnlyHint` omitted / not read-only; `additionalProperties: False`) with schema for `name`, `x1`, `y1`, `x2`, `y2`, `direction`, `step`, `skip_existing`, `surface`, `force`.
- Add `place_line` to `ACTION_TOOLS` / `ANNOUNCE_TOOLS` (or route via `mcp_actions.py`, normalizing empty `placed` `{}` -> `[]` like other Lua array fields).
- Mention `place_line` in `SERVER_INSTRUCTIONS` alongside `place` ("use `place_line` for axis-aligned runs of belts, pipes, walls, poles, or rows of machines/inserters within build reach").
- Update tool count references in `factorio-mcp/README.md` and `test_offline.py`.

### 3. Docs & memory staging

- `docs/factorio-api.md`: add `factogent.place_line` row.
- `factorio-mcp/README.md`: add `place_line` to tool table and tool list.
- `player/instructions.md` and `qa/instructions.md`: mention `place_line` in the writes list as the preferred tool for axis-aligned belt/pipe/wall/pole/machine runs.
- `docs/staging-910-place-line.md` + link in `docs/memory.md`: record why `place_line` is synchronous within `build_distance` (no auto-walk/teleport), auto-infers belt travel direction, stops with partial progress on blockers, and avoids `update_connections()`.

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` (`SERVER_INFO["version"]`) sequentially from `main` at implementation time (one patch bump each).
- **Pin-chain disclosure (disclose, don't absorb):** main @ `2ea790c` is mod **0.3.100** / MCP **0.3.105**; open PR **#917** claims **0.3.101/0.3.106**, open **#918** claims **0.3.102/0.3.107** (both verified in their diffs; #916 is run-monitor-only — no pin claim, no overlap). This plan's implementor takes **0.3.103/0.3.108 — or whatever is left at implement time**: read pins from `info.json` + `mcp_constants.py` at implement time (never the Base-line literals) and keep every open claim distinct (#901 silent-collapse lesson; `docs/memory.md` "re-sequenced from post-#NNN main" precedent, #807/#823 rows).

## Player skills

Update the relevant how-skills in the **same PR** (staying how-only and surface-agnostic):
- `skill-library/belt-lanes-and-splitters/SKILL.md`: prefer `place_line` for straight belt runs (auto-infers travel direction when `direction` is omitted; `skip_existing=true` when extending).
- `skill-library/fluid-pipe-networks/SKILL.md`: mention `place_line` for straight `pipe` runs.
- `skill-library/turrets-and-walls/SKILL.md`: mention `place_line` for straight `stone-wall` segments.
- `skill-library/power-poles-and-steam/SKILL.md`: mention `place_line` with explicit `step` (e.g. `step=7` for `small-electric-pole`) for pole lines.
- `skill-library/inserter-mechanics/SKILL.md` and `skill-library/smelting-and-furnaces/SKILL.md`: mention `place_line` for aligned rows of furnaces/inserters (`step=2` or default entity width).

## Files to modify

- `factorio-api/mod/factogent-api/place_line.lua` (new)
- `factorio-api/mod/factogent-api/place.lua` (optional export of `place_item_for_entity`)
- `factorio-api/mod/factogent-api/control.lua`
- `factorio-api/mod/factogent-api/info.json`
- `factorio-mcp/mcp_constants.py`
- `factorio-mcp/mcp_actions.py`
- `factorio-mcp/server.py` (if tool dispatch table is there)
- `factorio-mcp/mcp_announce.py` (add `place_line` to `ANNOUNCE_TOOLS` — write-tool announce parity with `place`)
- `factorio-mcp/README.md`
- `factorio-mcp/test_offline.py`
- `factorio-mcp/live_tests/test_live_building.py`
- `docs/factorio-api.md`
- `docs/staging-910-place-line.md` (new)
- `docs/memory.md`
- `player/instructions.md`
- `qa/instructions.md`
- `skill-library/belt-lanes-and-splitters/SKILL.md`
- `skill-library/fluid-pipe-networks/SKILL.md`
- `skill-library/turrets-and-walls/SKILL.md`
- `skill-library/power-poles-and-steam/SKILL.md`
- `skill-library/inserter-mechanics/SKILL.md`
- `skill-library/smelting-and-furnaces/SKILL.md`

## Verification plan

1. **Offline tests (`PYTHONPATH=factorio-mcp python3 -m unittest discover -s factorio-mcp -p 'test_offline.py'`):**
   - `place_line` registered in `TOOLS` (not `readOnlyHint`), `SERVER_INSTRUCTIONS`, and `ACTION_TOOLS` / dispatch.
   - Schema rejects missing required args / unknown args (`additionalProperties: False`).
   - Static Lua contract checks on `place_line.lua`: axis-aligned validation, `MAX_SITES = 50`, `build_distance` check, `inv.remove`, `can_place_entity`, `ground_items.collect_in_area`, `place_cannot_place.place_error`, and NO `update_connections` in code.
   - Registered in `control.lua` as `place_line = place_line.run`.
   - `assertIn("place_line", mcp_announce.ANNOUNCE_TOOLS)` offline guard in `test_offline.py` (write-tool announce parity with `place`).
   - `TestLiveSplitDiscovery.LIVE_TEST_COUNT` bumped +1 for the new live test.
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_building.py`):**
   - Seed `transport-belt` x10, call `place_line` from `(px+1.5, py+0.5)` to `(px+5.5, py+0.5)` with `direction` omitted -> assert `ok=True`, `placed_count == 5`, `direction == "east"`, 5 belts spent from inventory, all 5 concrete belts present facing east.
   - Re-run overlapping line `(px+3.5, py+0.5)` to `(px+7.5, py+0.5)` with `skip_existing=True` -> assert `skipped_count == 3`, `placed_count == 2`.
   - Test partial stop on `missing items` (seed 2 belts, request 5) -> assert `ok=True`, `placed_count == 2`, `remaining_count == 3`, `stopped_at.reason == "missing items"`.
   - Test diagonal line rejection (`x1 != x2` and `y1 != y2`) -> `isError=True`.
   - Test `out of range` on first tile (> `build_distance`) -> `isError=True`, 0 items spent.
   - Seed `straight-rail` x4 (via `rail` item), call `place_line` horizontally on odd 2×2 rail grid coords with `direction` omitted -> assert `ok=True`, `direction == "east"`, `placed_count >= 2` (step 2).
   - Clean up test entities.

> **Live-gate deferral:** offline guards + static Lua checks land with the PR; the live Factorio gate above is **deferred until the LAN world is available** (LAN world currently stopped; precedent: #807/#823 "live gates pending world restart").

## Out of scope

- Auto-walking along lines longer than `build_distance` (character movement stays explicit via `move`; no silent teleport or async job queueing in `place_line`).
- Blueprint stamping, L-shaped auto-turns, curved/diagonal rails, or automatic underground-belt weaving over obstacles.
- Tile placement (stone-brick / concrete pathways, landfill, ice-platform, foundation — handled by a dedicated `place_tiles` slice using `place_as_tile_result` + `surface.set_tiles`).
- Ghost placement (`#560` remote ghost place is separate).
