# Plan: Split 10,322-line `test_live.py` monolith into domain modules under `factorio-mcp/live_tests/`

**GitHub issue:** [#832](https://github.com/s1rlon/factogent/issues/832)
**After merge:** [#836](https://github.com/s1rlon/factogent/pull/836) @ `90fca2d` on `main` (mod **0.3.83** / MCP **0.3.83**)

> **Queue note:** `P2, parallel` — **unblocked** now that [#831](https://github.com/s1rlon/factogent/issues/831) (PR [#836](https://github.com/s1rlon/factogent/pull/836)) has landed on `main` with `_SharedMcpSession`, `FACTOGENT_LIVE_SPEED`, `_wait_ticks`, persistent RCON connections, and fixes for `#828`/`#793`/`#794`. Also resolves the `test_live.py` megafile item in audit [#202](https://github.com/s1rlon/factogent/issues/202).

## Goal

Break the 10,322-line `factorio-mcp/test_live.py` monolith (53 tests in one `TestLive` class) into 5 focused domain modules under `factorio-mcp/live_tests/` so:

1. Implementors can run just the relevant domain file in **~10–25 seconds** during feature work (e.g. `FACTOGENT_LIVE=1 python3 -m unittest factorio-mcp/live_tests/test_live_vision.py`) instead of running all 53 tests or typing fragile `-k` filters.
2. Every live test file stays ~1,200–2,500 lines and easy to read, review, and maintain without merge conflicts across parallel feature PRs.
3. Backward compatibility is 100% preserved: `FACTOGENT_LIVE=1 python3 -m unittest factorio-mcp/test_live.py` still discovers and runs all 53 tests via `load_tests`.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Target Layout (`factorio-mcp/live_tests/`)

1. **`factorio-mcp/live_tests/__init__.py`** — package marker.
2. **`factorio-mcp/live_tests/support.py`** — shared `LiveTestCase(unittest.TestCase)` base class + all module-level RCON/map-discovery helpers extracted from lines 1–1035 of `test_live.py`:
   - `#831`/`#836` fixtures preserved intact: `_SharedMcpSession` (with `reset_flags()` + `invoked_move_mine` tearDown settle guard), persistent RCON connection reuse, `FACTOGENT_LIVE_SPEED` (`game.speed` boost + guaranteed restore to `1.0` via `addClassCleanup` / `tearDownClass`), `_wait_ticks`, and per-test timing report.
   - Note on `setUpClass` across 5 subclasses: keeping per-class `LiveTestCase.setUpClass`/`tearDownClass` spawns `McpSession()` 5× on full-suite runs (down from 53×, still negligible) and guarantees each domain file works cleanly both standalone and in the full suite with `game.speed` always restored to `1.0`.
   - `_rcon_exec`, `_agent_resolve_prelude`, `_force_recreate_agent_character`, `_restore_baseline_starters`, `_nearest_placeable_ore`, `_discover_deep_water_tile`, `_discover_cliff_area`, etc.
3. **5 domain test modules** (each subclassing `LiveTestCase`, totaling all **53** tests):
   - **`test_live_core.py`** (7 tests): `test_ping_and_get_state`, `test_tick_on_ok_replies`, `test_character_readable_before_write_and_no_tick_respawn`, `test_project_starter_inventory`, `test_get_inventory_starters_beyond_cap_and_no_spawn`, `test_chat_unicode_and_truncate`, `test_get_production_stats`.
   - **`test_live_movement.py`** (7 tests): `test_standalone_move_without_mine`, `test_move_rejects_invalid_destination_sync`, `test_move_goal_validation_polish`, `test_move_mid_walk_retarget_unstick`, `test_move_long_fog_corridor`, `test_move_short_floor_and_stop_distance`, `test_cliff_pocket_escape_named_unreachable`.
   - **`test_live_vision.py`** (12 tests): `test_inspect_terrain_charted_only`, `test_inspect_terrain_cliff_entities`, `test_find_nearest_charted_only`, `test_find_nearest_water_charted`, `test_find_patches_macro_regions`, `test_ore_patch_details_charted_patch`, `test_place_preview_charted_only`, `test_place_preview_enrichment`, `test_observe_ports_footprint`, `test_observe_fow_3tier_visibility`, `test_observe_recipe_and_unit_number`, `test_observe_map_live`.
   - **`test_live_building.py`** (10 tests): `test_place_requires_items`, `test_place_far_tile_out_of_range`, `test_place_direction_cardinals`, `test_rotate_flip_orientation`, `test_observe_belt_contents_lanes`, `test_live_port_targets_and_place_metadata`, `test_place_vacuums_ground_piles`, `test_place_cannot_place_reasons`, `test_place_ore_not_occupied`, `test_pickup_items_ground_piles`.
   - **`test_live_production.py`** (17 tests): `test_tree_mine_default_duration`, `test_dense_tree_mine_selected_entity`, `test_mine_craft_place_smoke`, `test_mine_pile_under_machine_cover_reject`, `test_get_craft_queue_missing_empty_and_beyond_cap`, `test_craft_error_taxonomy_and_plates_only_pack`, `test_craft_lab_credits_stats_and_unlocks_pack`, `test_machine_inventory_insert_take_read`, `test_get_entity_unified_inspect`, `test_partial_insert_take_rolls_back`, `test_crafter_output_insert_rejected`, `test_lab_feed_and_set_research`, `test_get_research_effects_successors_and_levels`, `test_get_research_path_to_and_filters`, `test_set_recipe_assembler_and_furnace_reject`, `test_get_item_catalog`, `test_get_item_throughput_module_stats`.
4. **`factorio-mcp/test_live.py`** (~25 lines) — backward-compatible `load_tests` shim that discovers `live_tests/test_live_*.py` so existing `python3 -m unittest factorio-mcp/test_live.py` commands run the full 53-test suite identically.

## Scope

### In scope
- `factorio-mcp/live_tests/{__init__,support,test_live_core,test_live_movement,test_live_vision,test_live_building,test_live_production}.py`.
- `factorio-mcp/test_live.py` — `load_tests` compatibility shim.
- `factorio-mcp/README.md` — document how to run a single live domain file vs the full suite.
- `docs/staging-split-test-live-modules.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.

### Out of scope
- Changing test assertions or adding new test cases (strictly a structural split; `#831`/`#836` already landed the speed/reliability fixes).
- Splitting `test_offline.py` (already runs in 2.7s; separate follow-up if ever needed).
- Any mod Lua or MCP runtime changes (`info.json` and `SERVER_INFO` unchanged).

## Acceptance & Verification

1. **Test-count invariant:** `python3 -m unittest factorio-mcp/test_live.py` (with `FACTOGENT_LIVE=1`) discovers and passes the **exact same 53 tests** (0 skipped, 0 dropped, 0 failed).
2. **Standalone domain execution:** each of the 5 `factorio-mcp/live_tests/test_live_*.py` files runs and passes **independently** against a fresh QA world, restoring `game.speed = 1.0` on exit.
3. **Offline CI green** (lint, `test_offline.py`, `world-state`, `factorio-api`, PR-size gate).

## Risks & Notes

- **CI PR-size gate:** verify how the PR-size workflow counts pure file moves (`net lines` ≈ +50 vs `raw additions` ≈ +10,300). If the gate counts `additions - deletions` (net lines), one clean move PR passes easily; if it counts raw `additions`, split into incremental extraction PRs.
- **No test dropped:** verify `len(discovered_tests) == 53` (or exact count on `main` at implement time) in the PR checklist.
