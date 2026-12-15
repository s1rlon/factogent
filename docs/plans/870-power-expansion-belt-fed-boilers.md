# Plan: #870 Require boilers in `power-expansion` to be belt -> inserter fed

- **Issue:** #870
- **Base:** `main` (`5b2a9cf`, `factogent-api` `0.3.85`, `factorio-mcp` `0.3.88`)

## Problem

The `power-expansion` milestone (Tier 3) accepts `4 boilers + 8 steam-engines` (or `20 solar panels`, or `1 nuclear reactor`) using raw `placed` entity counts from `factorio-api/mod/factogent-api/milestone_snapshot.lua`. Agents can pass the steam branch by placing 4 un-belted / hand-fed boilers without automating coal delivery via a belt + inserter chain.

## Goal

Tighten the steam branch of `power-expansion` so only `boiler` entities fed by a player-force **belt -> inserter** chain count toward `>= 4` boilers (leaving the 20 solar panels and 1 nuclear reactor alternatives untouched), while keeping `milestone_snapshot.lua` quest-agnostic and reusable for any belt-inserter-fed entity check.

## Design

### 1. Mod: `factorio-api/mod/factogent-api/milestone_snapshot.lua`

- Add `belt_inserter_fed_entities = true` to `ALLOWED_KEYS`.
- Parse `local belt_inserter_fed_entities = normalize_string_list(args.belt_inserter_fed_entities)` (optional; absent/`nil` defaults to `{}`; invalid type returns `util.err_result("bad arguments")`).
- Reuse / define module-local `BELT_ENTITY_TYPES = { "transport-belt", "underground-belt", "splitter" }` (shared if `#866` has already landed).
- Add a small helper `is_belt_inserter_fed(surface, force, ent)`:
  - Read `bb = ent.bounding_box` under `pcall`; return `false` if missing or malformed.
  - Query nearby player-force concrete inserters (never ghosts):
    ```lua
    local search_area = {
      { bb.left_top.x - 3.5, bb.left_top.y - 3.5 },
      { bb.right_bottom.x + 3.5, bb.right_bottom.y + 3.5 },
    }
    local inserters = surface.find_entities_filtered({
      force = force,
      area = search_area,
      type = "inserter",
    })
    ```
    (`3.5` tiles covers both standard 1-tile inserters and 2-tile `long-handed-inserter`.)
  - For each inserter `ins`:
    1. Read `dp = ins.drop_position` and `pp = ins.pickup_position` under `pcall`.
       - **Do NOT use `ins.drop_target` or `ins.pickup_target`:** `#732` (`docs/staging-732-script-path-links.md`) proved that idle/unpowered script-placed entities can leave target references `nil` even when properly aligned.
       - **Do NOT require electric power on the inserter:** `burner-inserter` is the canonical, blackout-proof inserter for coal boiler lines and self-fuels from the belt.
    2. Check that `dp` lies inside `ent`'s `bounding_box`:
       ```lua
       dp.x >= bb.left_top.x and dp.x <= bb.right_bottom.x
         and dp.y >= bb.left_top.y and dp.y <= bb.right_bottom.y
       ```
       (O(1) check that guarantees the inserter drops into *this* boiler, not an adjacent entity.)
    3. Check that `pp` lands on a concrete player-force belt (never `"entity-ghost"`):
       ```lua
       surface.count_entities_filtered({
         force = force,
         position = pp,
         type = BELT_ENTITY_TYPES,
       }) > 0
       ```
    4. If both hold, return `true`.
  - Return `false` if no qualifying inserter is found.
- For each `surface_name` in `surfaces_arg` where `game.surfaces[surface_name]` exists:
  - For each `entity_name` in `belt_inserter_fed_entities`:
    - Guard with `if prototypes.entity[entity_name] then` (safe on base-only saves).
    - Count concrete player-force `surface.find_entities_filtered({ force = force, name = entity_name })` where `is_belt_inserter_fed(surface, force, ent)` is `true`.
  - Store `placed_from_belt_inserter[surface_name] = counts`.
- Include `placed_from_belt_inserter = placed_from_belt_inserter` in `util.ok_result({ ... })`.
- Extend `util.flog(...)` with `belt_ins_fed=` count.

### 2. MCP: `factorio-mcp/mcp_milestones.py`

- Add `belt_inserter_fed: bool = False` to `PlacedReq` (orthogonal to `#866`'s `belt_fed: bool = False` so both compose cleanly regardless of merge order).
- Add helper `_placed_from_belt_inserter(names: tuple[str, ...], count: int, label: str) -> PlacedReq` returning `PlacedReq(entities=names, min_count=count, label=label, belt_inserter_fed=True)`.
- Update `power-expansion`:
  - `summary`: `"One of: 4 belt-fed boilers + 8 steam-engines, 20 solar panels, or 1 nuclear reactor."`
  - `placed_any` steam branch:
    ```python
    (_placed_from_belt_inserter(("boiler",), 4, "belt-fed boilers"),
     _placed(("steam-engine",), 8, "steam-engines")),
    ```
  - Leave `steam-power` (Tier 1 starter island: 1 boiler + 1 steam engine) untouched so early bootstrap remains simple.
  - Leave the `20 solar panels` and `1 nuclear reactor` alternatives in `power-expansion` untouched.
- Update `snapshot_request_args()`:
  - Collect `belt_inserter_fed_entities: set[str]` from every `PlacedReq` with `req.belt_inserter_fed` across `placed_all` and `placed_any`.
  - Return `"belt_inserter_fed_entities": sorted(belt_inserter_fed_entities)`.
- Update `_evaluate_check()`:
  - Extract `belt_ins_counts` from `snapshot.get("placed_from_belt_inserter", {}).get(surface)`.
  - In both `check.placed_all` and `check.placed_any`, select `belt_ins_counts` when `req.belt_inserter_fed` is `True` and emit `placed_from_belt_inserter:<label> <count>/<min_count>` in `missing[]`.

### 3. Docs & memory staging

- `docs/milestones.md`: update `power-expansion` check row (`4 belt-fed boilers + 8 steam-engines`, or 20 solar panels, or 1 nuclear reactor).
- `docs/factorio-api.md`: document optional `belt_inserter_fed_entities` argument and `placed_from_belt_inserter` response map on `milestone_snapshot`.
- `docs/staging-870-belt-inserter-fed-boilers.md` + link in `docs/memory.md` Cloud-originated staging index: record why `milestone_snapshot.lua` checks `ins.drop_position` in `ent.bounding_box` + `ins.pickup_position` on a player-force belt (instead of `drop_target`/`pickup_target`, citing `#732`) and allows burner inserters.

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` (`SERVER_INFO["version"]`) sequentially from `main` at implementation time (one patch bump each).

## Files to modify

- `factorio-api/mod/factogent-api/milestone_snapshot.lua`
- `factorio-api/mod/factogent-api/info.json`
- `factorio-mcp/mcp_milestones.py`
- `factorio-mcp/mcp_constants.py`
- `factorio-mcp/test_offline.py`
- `factorio-mcp/live_tests/test_live_core.py`
- `docs/milestones.md`
- `docs/factorio-api.md`
- `docs/staging-870-belt-inserter-fed-boilers.md` (new)
- `docs/memory.md`

## Verification plan

1. **Offline tests (`PYTHONPATH=factorio-mcp python3 -m unittest factorio-mcp/test_offline.py`):**
   - `snapshot_request_args()` includes `"belt_inserter_fed_entities": ["boiler"]`.
   - `evaluate_snapshot()` with 4 bare `boiler` + 8 `steam-engine` in `placed.nauvis` and `placed_from_belt_inserter.nauvis["boiler"] = 0` marks `power-expansion` **not done**, with `missing` citing `placed_from_belt_inserter:belt-fed boilers 0/4`.
   - `evaluate_snapshot()` with `placed_from_belt_inserter.nauvis["boiler"] = 4` + `placed.nauvis["steam-engine"] = 8` marks `power-expansion` **done**.
   - Solar (20 panels) and nuclear (1 reactor) alternatives still pass `power-expansion` independently.
   - Static Lua assertions on `milestone_snapshot.lua`: `belt_inserter_fed_entities` in `ALLOWED_KEYS`, `drop_position` + `pickup_position` + `bounding_box` read under `pcall`, `prototypes.entity` guard present, `drop_target`/`pickup_target` NOT used.
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_core.py`):**
   - Place a bare `boiler`: `placed_from_belt_inserter.nauvis["boiler"] == 0`.
   - Place a `burner-inserter` dropping into the boiler with no belt at `pickup_position`: still `0`.
   - Place a `transport-belt` at the inserter's `pickup_position` (unpowered/idle): `placed_from_belt_inserter.nauvis["boiler"] == 1`.
   - Clean up test entities.

## Out of scope

- Tightening Tier 1 `steam-power` (starter island remains 1 boiler + 1 steam engine).
- Checking water/steam pipe connectivity or coal actually riding on the belt.
- Changing solar or nuclear alternatives in `power-expansion`.
