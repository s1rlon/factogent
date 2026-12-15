# Plan: #866 Tighten `electric-mining` (and `scale-mining`) to require drills dropping onto a belt

- **Issue:** #866
- **Base:** `main` (`ad54845`, `factogent-api` `0.3.85`, `factorio-mcp` `0.3.87`)

## Problem

In QA runs, agents satisfied `electric-mining` ("Place at least 4 electric or big mining drills") by placing 4 bare `electric-mining-drill` entities next to each other on an ore patch without connecting an output belt. `factorio-api/mod/factogent-api/milestone_snapshot.lua` currently only counts raw placed entities (`surface.count_entities_filtered({force = force, name = entity_name})`), so bare drills immediately pass both `electric-mining` (Tier 1, `>= 4`) and `scale-mining` (Tier 3, `>= 10`).

## Goal

Require electric/big mining drills counted by `electric-mining` (`>= 4`) and `scale-mining` (`>= 10`) to drop onto a player-force belt (`transport-belt`, `underground-belt`, or `splitter`), while keeping `milestone_snapshot.lua` quest-agnostic and safe on both base-only and Space Age saves.

## Design

### 1. Mod: `factorio-api/mod/factogent-api/milestone_snapshot.lua`

- Add `belt_fed_entities = true` to `ALLOWED_KEYS`.
- Parse `local belt_fed_entities = normalize_string_list(args.belt_fed_entities)` (optional; absent/`nil` defaults to `{}`; invalid type returns `util.err_result("bad arguments")`).
- Define module-local `BELT_ENTITY_TYPES = { "transport-belt", "underground-belt", "splitter" }`.
- For each `surface_name` in `surfaces_arg` where `game.surfaces[surface_name]` exists:
  - Build `belt_counts = {}`.
  - For each `entity_name` in `belt_fed_entities`:
    - Guard with `if prototypes.entity[entity_name] then` (base-only saves lack `big-mining-drill`; mirrors the existing `placed` loop guard).
    - Fetch `local ents = surface.find_entities_filtered({ force = force, name = entity_name })` (concrete player-force entities only — ghosts carry `name == "entity-ghost"` and are never returned).
    - For each `ent` in `ents`:
      - Read `drop_position` under `pcall`:
        ```lua
        local ok_dp, dp = pcall(function()
          return ent.drop_position
        end)
        ```
      - **Do NOT use `ent.drop_target`:** `#732` live verification (`docs/staging-732-script-path-links.md`) proved that script-placed idle/unpowered drills leave `ent.drop_target == nil` even when a belt sits directly under the chute. `ent.drop_position` is always populated on placed `mining-drill` entities regardless of power or activity.
      - When `ok_dp and dp ~= nil and type(dp.x) == "number" and type(dp.y) == "number"`:
        - Check `surface.count_entities_filtered({ force = force, position = dp, type = BELT_ENTITY_TYPES }) > 0`.
        - Because `type` is restricted to concrete belt entity types (never `"entity-ghost"`), belt ghosts never count.
        - Increment `n` when `> 0`.
    - Store `belt_counts[entity_name] = n` (or `0` when prototype is absent).
  - Store `placed_to_belt[surface_name] = belt_counts`.
- Include `placed_to_belt = placed_to_belt` in `util.ok_result({ ... })` alongside `placed`.
- Extend the `util.flog(...)` summary with `belt_fed=` count.
- **Note on ore coverage:** Factorio's engine already forbids placing an `electric-mining-drill` or `big-mining-drill` unless minable resources exist under its mining area, so no separate `mining_target` check is needed (and `mining_target` can be nil when idle/depleted).

### 2. MCP: `factorio-mcp/mcp_milestones.py`

- Add `belt_fed: bool = False` to `PlacedReq` (default `False` so all existing requirements are unchanged).
- Add a small helper `_placed_to_belt(names: tuple[str, ...], count: int, label: str) -> PlacedReq` returning `PlacedReq(entities=names, min_count=count, label=label, belt_fed=True)`.
- Update `MILESTONES`:
  - `electric-mining`:
    - `summary`: `"Place at least 4 electric or big mining drills dropping onto a belt."`
    - `check`: `MilestoneCheck(placed_all=(_placed_to_belt(ELECTRIC_DRILL_NAMES, 4, "electric drills dropping onto a belt"),))`
  - `scale-mining`:
    - `summary`: `"Place at least 10 electric or big mining drills dropping onto a belt."`
    - `check`: `MilestoneCheck(placed_all=(_placed_to_belt(ELECTRIC_DRILL_NAMES, 10, "electric drills dropping onto a belt"),))`
- Update `snapshot_request_args()`:
  - Collect `belt_fed_entities: set[str]` from every `PlacedReq` with `req.belt_fed` across `placed_all` and `placed_any` (and only include non-`belt_fed` `PlacedReq` entities in `entities`, or include both — keeping `entities` for plain `placed` and `belt_fed_entities` for `belt_fed` avoids duplicate work in Lua).
  - Return `"belt_fed_entities": sorted(belt_fed_entities)` alongside `items`, `entities`, `surfaces`.
- Update `_evaluate_check()`:
  - Extract `belt_fed_counts` from `snapshot.get("placed_to_belt", {}).get(surface)` (mirroring `placed_counts`).
  - For each `req` in `check.placed_all` (and inside `check.placed_any`):
    - Select `belt_fed_counts` when `req.belt_fed` else `placed_counts`.
    - Format `missing[]` prefix as `placed_to_belt:` when `req.belt_fed` else `placed:` (e.g. `placed_to_belt:electric drills dropping onto a belt 0/4`).

### 3. Docs & memory staging

- `docs/milestones.md`: update `electric-mining` and `scale-mining` check descriptions in the quest table (`placed ≥4 electric/big mining drills dropping onto a belt`, `placed ≥10 electric/big mining drills dropping onto a belt`).
- `docs/factorio-api.md`: document optional `belt_fed_entities` argument and `placed_to_belt` response map on `milestone_snapshot`.
- `docs/staging-866-belt-fed-drills.md` + link in `docs/memory.md` Cloud-originated staging index: record why `milestone_snapshot.lua` checks `ent.drop_position` + `count_entities_filtered{position = dp, type = {"transport-belt", "underground-belt", "splitter"}}` instead of `ent.drop_target` (citing `#732`).

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` (`SERVER_INFO["version"]`) sequentially from `main` at implementation time (one patch bump each; do not hardcode numbers that may drift before merge).

## Files to modify

- `factorio-api/mod/factogent-api/milestone_snapshot.lua`
- `factorio-api/mod/factogent-api/info.json`
- `factorio-mcp/mcp_milestones.py`
- `factorio-mcp/mcp_constants.py`
- `factorio-mcp/test_offline.py`
- `factorio-mcp/live_tests/test_live_core.py`
- `docs/milestones.md`
- `docs/factorio-api.md`
- `docs/staging-866-belt-fed-drills.md` (new)
- `docs/memory.md`

## Verification plan

1. **Offline tests (`python3 -m unittest factorio-mcp/test_offline.py`):**
   - `snapshot_request_args()` includes `"belt_fed_entities": ["big-mining-drill", "electric-mining-drill"]`.
   - `evaluate_snapshot()` with `placed.nauvis["electric-mining-drill"] = 4` and `placed_to_belt.nauvis["electric-mining-drill"] = 0` marks `electric-mining` **not done**, `progress == 0.0`, and `missing` containing `placed_to_belt:electric drills dropping onto a belt 0/4`.
   - `evaluate_snapshot()` with `placed_to_belt.nauvis["electric-mining-drill"] = 4` (and `>= 10` for `scale-mining`) marks `electric-mining` (and `scale-mining`) **done**.
   - Static Lua contract assertions on `milestone_snapshot.lua`: `belt_fed_entities` in `ALLOWED_KEYS`, `drop_position` read under `pcall`, `prototypes.entity` guard present, `drop_target` NOT used in `milestone_snapshot.lua`.
2. **Live Factorio 2.1 test (`factorio-mcp/live_tests/test_live_core.py`):**
   - Spawn/ensure ore tile, place a bare `electric-mining-drill` (unpowered, no belt at `drop_position`), call `factogent.milestone_snapshot` with `belt_fed_entities = ["electric-mining-drill", "big-mining-drill"]`: assert `placed_to_belt.nauvis["electric-mining-drill"] == 0` (and base-only save does not error on `big-mining-drill`).
   - Place a `transport-belt` at the drill's `drop_position` (still unpowered/idle to prove we do not depend on `drop_target`), re-call `factogent.milestone_snapshot`: assert `placed_to_belt.nauvis["electric-mining-drill"] == 1`.
   - Clean up test entities.

## Out of scope

- Requiring drills to be powered or actively outputting items (covered downstream by `iron-smelt-line`, `copper-smelt-line`, and `scale-iron`/`scale-copper` production checks).
- Requiring burner drills or inserter-fed machines to use belts.
- Changing any prerequisite edges in the quest DAG.
