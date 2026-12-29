# Plan: Expose charted patch total on `find_nearest` resource hits

**GitHub issue:** #863
**After merge:** #972 @ `4f08c5e` on `main` (mod **0.3.112** / MCP **0.3.118**)

## Goal

Match Factorio's in-game Map UI on `find_nearest` resource hits: instead of returning a single outer-edge tile's `LuaEntity.amount` (~50–100 ore) as `hit.amount` (which misleads agents into thinking a rich starting patch is nearly empty), compute and return the **charted patch total** (`hit.amount` = connected patch `total_amount`, plus `hit.tile_count` and sparse FoW honesty flags `hit.touches_fog` / `hit.truncated`) by reusing `ore_patch_details.lua`'s existing bounded, charted-only flood-fill on the single winning resource hit.

## In scope

- **`factorio-api/mod/factogent-api/ore_patch_details.lua`:** one private flood-fill, used by both entry points.
  - **Private helper `flood_fill_seed(surface, force, seed)`** (a `local function`, not exported). Move the existing solid and fluid flood-fill out of `ore_patch_details.run` into it, unchanged in behavior. It derives `target_name`, `fluid` (`find_patches.is_fluid_resource`) and `seed_cx`/`seed_cy` from `seed`, and returns one full intermediate result:
    - `fluid`, `total_amount`, `tile_count`, `min_amount`, `max_amount`, `bbox`, `centroid`, `touches_fog`, `truncated`. Keep today's guards: `min_amount`/`max_amount` are absent when no tile was counted, and `centroid` is absent when `tile_count` is 0.
    - Solid: the pop-marked `counted` set and the `tiles` map.
    - Fluid: the pop-marked `counted_spots` set and the `spots` list.
    - It builds no `row_runs` and no `spots` payload.
  - **`ore_patch_details.run`** keeps argument checks, the seed fog gate, `find_seed` and the mining metadata. It calls `flood_fill_seed` once, copies the result fields onto `payload`, and when `include_coords` is set builds `row_runs` (solid) or `spots` (fluid) itself from the returned sets. Bind those sets to locals named `counted`, `tiles`, `counted_spots` and `spots`, so the literal text `row_runs_of(counted, tiles)` and `if counted_spots[i] then` stays. The output is unchanged.
  - **`ore_patch_details.summarize_seed(surface, force, seed)`** is the compact public wrapper:
    - Return `nil` when `seed` is missing or invalid, or when `agent.is_chunk_explored(force, surface, { x = cx, y = cy })` is false for the seed's position chunk (`position_chunk_of(seed.position)`). Check this before any engine query.
    - Otherwise call `flood_fill_seed` once and return only `{ total_amount, tile_count, touches_fog, truncated }`.
  - Caps stay as they are: solids are bounded by `TILE_CAP = 2000` and `CHUNK_CAP = 64`; fluids by `FLUID_WINDOW_CHUNKS = 2` and `TILE_CAP = 2000`.
- **`factorio-api/mod/factogent-api/find_nearest.lua` & `control.lua`:**
  - Retain the winning resource `LuaEntity` reference (`best._ent`) on resource hits in `consider_entity` (~L151–166), and stop populating `cand.amount` from the single edge tile's `ent.amount` during candidate scanning.
  - Add a module hook `find_nearest.set_patch_summarizer(fn)` wired once in `control.lua` (`find_nearest.set_patch_summarizer(ore_patch_details.summarize_seed)`) to avoid a circular `require` (`ore_patch_details` → `find_patches` → `find_nearest`).
  - In `find_nearest.run` (~L393–410), when `best ~= nil and best.kind == "resource"` and `best._ent` is valid:
    - Call the patch summarizer **once** with `(surface, force, best._ent)`.
    - Set `payload.hit.amount = summary.total_amount` (charted patch total, matching Factorio's Map UI) and `payload.hit.tile_count = summary.tile_count`.
    - Set sparse `payload.hit.touches_fog = true` when `summary.touches_fog` is true, and sparse `payload.hit.truncated = true` when `summary.truncated` is true. Omit each flag otherwise.
    - If the summarizer is unavailable or returns `nil`, omit `amount`, `tile_count`, `touches_fog` and `truncated`. Never fall back to the single tile's `ent.amount`. `control.lua` always wires the summarizer, so this only covers a missing hook or a rejected seed.
    - Non-resource hits (`kind="entity"`, `kind="tile"`) stay completely unchanged (zero flood-fill work; tile hits still omit `type` / `unit_number` / `amount` / `tile_count`).
- **Versions:** next values today are mod **0.3.113** (`factorio-api/mod/factogent-api/info.json`) and MCP **0.3.119** (`SERVER_INFO["version"]` in `factorio-mcp/mcp_constants.py`). Read both from `origin/main` at implement time and bump each by one patch.
- **`factorio-mcp/mcp_constants.py`:**
  - Update `find_nearest`'s tool `description` (~L1700–1720) to document that resource hits report the **charted patch total** in `hit.amount` plus `hit.tile_count` (and sparse `touches_fog` / `truncated` when bounded by fog or cap — matching Factorio's Map UI; use `ore_patch_details` for full `bbox`/`centroid`/`row_runs` or `find_patches` to compare all patches).
- **Docs sync:**
  - `docs/factorio-api.md` (`factogent.find_nearest` table row + prose, including the compact `hit` shape) and `factorio-mcp/README.md` (`find_nearest` row + summary): document patch-total `hit.amount`, `hit.tile_count`, and sparse `touches_fog` / `truncated`.
- **Tests:**
  - `factorio-mcp/test_offline.py` (`test_find_nearest_lua_contract` + schema description assertions): assert `find_nearest.set_patch_summarizer` wiring in `control.lua`, `ore_patch_details.summarize_seed` in `ore_patch_details.lua`, `payload.hit.tile_count` in `find_nearest.lua`, and updated `find_nearest` tool description. Also assert that `find_nearest.lua` no longer reads `ent.amount` and does not `require("ore_patch_details")`, and that `ore_patch_details.lua` defines `local function flood_fill_seed` once and calls it from both `ore_patch_details.run` and `ore_patch_details.summarize_seed`.
  - Keep `test_ore_patch_details_lua_contract` and `test_ore_patch_details_truncation_contract` passing unchanged by preserving their pinned names (`counted[entry.key] = true`, `counted_spots[i] = true`, `row_runs_of(counted, tiles)`, `local coord_list = {}`, `if counted_spots[i] then`, `q_head`, `win_x0`, `win_y1`).
  - `factorio-mcp/live_tests/test_live_vision.py` (`test_find_nearest_charted_only`): on the live `iron-ore` resource hit, call `ore_patch_details(hx, hy)` and assert:
    - `hit["tile_count"] >= 1` and `hit["tile_count"] == details["tile_count"]`.
    - `hit["amount"] == details["total_amount"]` (proving Map-UI patch-total parity, not single-edge-tile amount).
    - `touches_fog` and `truncated` are each `true` on the hit exactly when `details` reports that flag true, and absent from the hit otherwise.
  - `factorio-mcp/live_tests/test_live_vision.py` (`test_ore_patch_details_charted_patch`): in the existing `touches_fog` fixture (e), call `find_nearest` at the fixture tile with `resource_name="iron-ore"` and `max_radius=1`. Assert the hit is that tile, `hit["touches_fog"] is True`, `truncated` is absent, and `amount` / `tile_count` match `fix_res`. Keep every existing assertion.
  - No new live test, so `LIVE_TEST_COUNT` stays 81.
- **Reviewable PR size:** ~150–220 lines net across 9 files (`ore_patch_details.lua`, `find_nearest.lua`, `control.lua`, `info.json`, `mcp_constants.py`, `docs/factorio-api.md`, `factorio-mcp/README.md`, `test_offline.py`, `test_live_vision.py`). Keep the moved flood-fill body at its current indentation so the CI churn gate, which counts additions plus deletions, stays well under 2,000 lines.

## Out of scope

- Changing `observe`'s per-entity `amount` field (in `observe`, each row represents one individual 1×1 resource entity).
- Changing `find_patches` or `ore_patch_details` response schemas (only moving the flood-fill into `flood_fill_seed` and adding the `summarize_seed` wrapper in `ore_patch_details.lua`, without changing `ore_patch_details.run`'s output).
- Exposing `bbox` / `centroid` / `row_runs` on `find_nearest` (keep `find_nearest` compact; callers needing layout geometry still call `ore_patch_details`).
- Any `run-monitor` changes (`run-monitor` does not call `find_nearest`).

## Player skills

- **N/A — no `skill-library/` changes required.** Existing skills (`coordinates-and-terrain`, `nauvis-unique-properties`, `fulgora-unique-properties`, `vulcanus-unique-properties`, `oil-processing-basics`) already treat `find_nearest` as the single-hit locator and compose `ore_patch_details` for layout geometry; making `hit.amount` report the actual charted patch total fixes the misleading value without changing any skill procedure or introducing a new tool/field agents must know to call.

## Engine / API facts

- Official Factorio 2.x Lua API: [`LuaEntity.amount`](https://lua-api.factorio.com/latest/classes/LuaEntity.html#amount) is a single 1×1 resource entity's remaining ore count, whereas Factorio's Map UI aggregates connected resource tiles into a patch total.
- `ore_patch_details.lua` already implements the FoW-honest, dot-called Factorio 2.1 flood-fill over `surface.find_entities_filtered({ area = ..., type = "resource", name = ... })` gated per chunk by `agent.is_chunk_explored(force, surface, chunk)` (never leaking uncharted tiles), with `TILE_CAP = 2000` / `CHUNK_CAP = 64` for solids and `FLUID_LINK_RADIUS = 12` / `FLUID_WINDOW_CHUNKS = 2` / `TILE_CAP = 2000` for fluids.
- Running `summarize_seed` **only once** on the single winning resource hit after `find_nearest` finishes its search keeps entity/tile queries untouched and adds negligible cost on resource hits.

## Steps

1. In `factorio-api/mod/factogent-api/ore_patch_details.lua`, move the solid and fluid flood-fill into the private `flood_fill_seed(surface, force, seed)`, which returns the full intermediate result. Make `ore_patch_details.run` call it once and keep building `row_runs`/`spots` in `run`. Add `ore_patch_details.summarize_seed(surface, force, seed)` as the wrapper that gates the seed's chunk, calls `flood_fill_seed` once, and returns only `{ total_amount, tile_count, touches_fog, truncated }`.
2. In `factorio-api/mod/factogent-api/find_nearest.lua`, add `find_nearest.set_patch_summarizer(fn)`, keep `best._ent` on resource candidates, and on a winning resource hit populate `payload.hit.amount = summary.total_amount`, `payload.hit.tile_count = summary.tile_count`, plus sparse `touches_fog` / `truncated`. Omit these fields when there is no summary.
3. In `factorio-api/mod/factogent-api/control.lua`, wire `find_nearest.set_patch_summarizer(ore_patch_details.summarize_seed)` right after requiring both modules.
4. In `factorio-mcp/mcp_constants.py`, `docs/factorio-api.md`, and `factorio-mcp/README.md`, update `find_nearest` descriptions to document patch-total `hit.amount`, `hit.tile_count`, and sparse `touches_fog` / `truncated`.
5. Bump `factorio-api/mod/factogent-api/info.json` to **0.3.113** and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` to **0.3.119**. Re-read both from `origin/main` at implement time and use the next patch if `main` has moved.
6. Update `factorio-mcp/test_offline.py` (`test_find_nearest_lua_contract`) and `factorio-mcp/live_tests/test_live_vision.py` (`test_find_nearest_charted_only` and the `touches_fog` fixture in `test_ore_patch_details_charted_patch`) as listed in Tests.
7. Verify Offline CI is green. Restart Factorio, start a fresh MCP process, confirm both versions with `ping`, and run `test_find_nearest_charted_only` and `test_ore_patch_details_charted_patch` against live Factorio.

## Done when

- [ ] `ore_patch_details.lua` has one flood-fill implementation, the private `flood_fill_seed`, returning the full intermediate result. `ore_patch_details.run` calls it once per call and builds `row_runs`/`spots` from its result. `ore_patch_details.summarize_seed` wraps it and returns only the four summary fields. `find_nearest.run` reaches `summarize_seed` through the hook wired in `control.lua`, with no circular `require`.
- [ ] `ore_patch_details.summarize_seed` returns `nil` for an invalid seed or a seed in an unexplored chunk.
- [ ] `find_nearest` resource hits return charted patch `total_amount` in `hit.amount`, `tile_count` in `hit.tile_count`, and sparse `touches_fog` / `truncated` when bounded by fog or caps; non-resource hits are unchanged. Without a summary, `amount` is omitted.
- [ ] `info.json` is **0.3.113** and `SERVER_INFO["version"]` is **0.3.119**, or the next patch after whatever `origin/main` holds at implement time.
- [ ] `mcp_constants.py`, `docs/factorio-api.md`, and `factorio-mcp/README.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`), with `test_ore_patch_details_lua_contract` and `test_ore_patch_details_truncation_contract` unchanged.
- [ ] Live gate (local LAN/in-VM Factorio): `test_find_nearest_charted_only` passes with `amount`, `tile_count`, `touches_fog` and `truncated` matching `ore_patch_details(hx, hy)`, and `test_ore_patch_details_charted_patch` passes including `hit["touches_fog"]` on its fog fixture.

## Durable why (staged for PM backport)

See [`docs/staging-find-nearest-charted.md`](../staging-find-nearest-charted.md) (indexed from [`docs/memory.md`](../memory.md)), which this plan PR extends with the #863 patch-total decision.

## Risks / open questions

- **FoW boundary honesty:** Because `summarize_seed` gates the seed and the flood-fill only counts tiles in explored chunks (`agent.is_chunk_explored`), a patch straddling fog reports the **charted** portion's total and sets `touches_fog = true` — identical to `ore_patch_details`, never leaking fogged ore.
- **Live `truncated` coverage:** the largest charted patch on the QA baseline is below `TILE_CAP`, so the live gate normally checks only that `truncated` is absent. The cap behavior itself stays covered by `test_ore_patch_details_truncation_contract`.
- **Mod reload reminder:** Because `find_nearest.lua`, `ore_patch_details.lua`, and `control.lua` change, operators must restart/sync the Factorio server after merge so the bumped `factogent-api` mod loads.
