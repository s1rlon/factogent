# Plan: Expose charted patch total on `find_nearest` resource hits

**GitHub issue:** #863
**After merge:** #975 @ `b18d0df`

## Goal

Match Factorio's in-game Map UI on `find_nearest` resource hits: instead of returning a single outer-edge tile's `LuaEntity.amount` (~50–100 ore) as `hit.amount` (which misleads agents into thinking a rich starting patch is nearly empty), compute and return the **charted patch total** (`hit.amount` = connected patch `total_amount`, plus `hit.tile_count` and sparse FoW honesty flags `hit.touches_fog` / `hit.truncated`) by reusing `ore_patch_details.lua`'s existing bounded, charted-only flood-fill on the single winning resource hit.

## In scope

- **`factorio-api/mod/factogent-api/ore_patch_details.lua`:**
  - Extract a small reusable helper `ore_patch_details.summarize_seed(surface, force, seed)` that runs the existing charted-only, bounded (`TILE_CAP = 2000`, `CHUNK_CAP = 64`) solid-or-fluid flood-fill without building `row_runs`/`spots` and returns `{ total_amount, tile_count, touches_fog, truncated }` (and keep `ore_patch_details.run` calling the exact same flood-fill logic — no duplicate BFS).
- **`factorio-api/mod/factogent-api/find_nearest.lua` & `control.lua`:**
  - Retain the winning resource `LuaEntity` reference (`best._ent`) on resource hits in `consider_entity` (~L151–166), and avoid populating `cand.amount` from the single edge tile's `ent.amount` during candidate scanning.
  - Add a module hook `find_nearest.set_patch_summarizer(fn)` wired once in `control.lua` (`find_nearest.set_patch_summarizer(ore_patch_details.summarize_seed)`) to avoid a circular `require` (`ore_patch_details` → `find_patches` → `find_nearest`).
  - In `find_nearest.run` (~L393–410), when `best ~= nil and best.kind == "resource"` and `best._ent` is valid:
    - Call the patch summarizer **once** on the winning resource hit.
    - Set `payload.hit.amount = summary.total_amount` (charted patch total, matching Factorio's Map UI) and `payload.hit.tile_count = summary.tile_count`.
    - Set sparse `payload.hit.touches_fog = true` when `summary.touches_fog` is true, and sparse `payload.hit.truncated = true` when `summary.truncated` is true.
    - Fallback if summarizer is unavailable or returns `nil`: keep `best._ent.amount` (never crashes).
    - Non-resource hits (`kind="entity"`, `kind="tile"`) stay completely unchanged (zero flood-fill work; tile hits still omit `type` / `unit_number` / `amount` / `tile_count`).
- **`factorio-api/mod/factogent-api/info.json`:**
  - Bump patch version sequentially against `origin/main` at implementation time (do not collide with in-flight mod PRs such as #972 / #976).
- **`factorio-mcp/mcp_constants.py`:**
  - Update `find_nearest`'s tool `description` (~L1693–1712) to document that resource hits report the **charted patch total** in `hit.amount` plus `hit.tile_count` (and sparse `touches_fog` / `truncated` when bounded by fog or cap — matching Factorio's Map UI; use `ore_patch_details` for full `bbox`/`centroid`/`row_runs` or `find_patches` to compare all patches).
  - Bump `SERVER_INFO["version"]` sequentially against `origin/main` at implementation time.
- **Docs sync:**
  - `docs/factorio-api.md` (`factogent.find_nearest` table row + prose) and `factorio-mcp/README.md` (`find_nearest` summary): document patch-total `hit.amount`, `hit.tile_count`, and sparse `touches_fog` / `truncated`.
- **Tests:**
  - `factorio-mcp/test_offline.py` (`test_find_nearest_lua_contract` + schema description assertions): assert `find_nearest.set_patch_summarizer` wiring in `control.lua`, `ore_patch_details.summarize_seed` in `ore_patch_details.lua`, `payload.hit.tile_count` in `find_nearest.lua`, and updated `find_nearest` tool description.
  - `factorio-mcp/live_tests/test_live_vision.py` (`test_find_nearest_charted_only`): on the live `iron-ore` resource hit, assert `hit["tile_count"] >= 1` and `hit["amount"]` equals `ore_patch_details(hx, hy)["total_amount"]` (proving Map-UI patch-total parity, not single-edge-tile amount).
- **Reviewable PR size:** ~120–180 lines net across 7 files; well under the 2,000-line CI churn gate.

## Out of scope

- Changing `observe`'s per-entity `amount` field (in `observe`, each row represents one individual 1×1 resource entity).
- Changing `find_patches` or `ore_patch_details` response schemas (only factoring `summarize_seed` out of `ore_patch_details.lua` without changing `ore_patch_details.run`'s output).
- Exposing `bbox` / `centroid` / `row_runs` on `find_nearest` (keep `find_nearest` compact; callers needing layout geometry still call `ore_patch_details`).
- Any `run-monitor` changes (`run-monitor` does not call `find_nearest`).

## Player skills

- **N/A — no `skill-library/` changes required.** Existing skills (`setup-mining-drill`, `coordinates-and-terrain`, `nauvis-unique-properties`, `fulgora-unique-properties`, `vulcanus-unique-properties`, `oil-processing-basics`) already treat `find_nearest` as the single-hit locator and compose `ore_patch_details` for layout geometry; making `hit.amount` report the actual charted patch total fixes the misleading value without changing any skill procedure or introducing a new tool/field agents must know to call.

## Engine / API facts

- Official Factorio 2.x Lua API: [`LuaEntity.amount`](https://lua-api.factorio.com/latest/classes/LuaEntity.html#amount) is a single 1×1 resource entity's remaining ore count, whereas Factorio's Map UI aggregates connected resource tiles into a patch total.
- `ore_patch_details.lua` already implements the FoW-honest, dot-called Factorio 2.1 flood-fill over `surface.find_entities_filtered({ area = ..., type = "resource", name = ... })` gated per chunk by `agent.is_chunk_explored(force, surface, chunk)` (never leaking uncharted tiles), with `TILE_CAP = 2000` / `CHUNK_CAP = 64` for solids and `FLUID_LINK_RADIUS = 12` / `FLUID_WINDOW_CHUNKS = 2` for fluids.
- Running `summarize_seed` **only once** on the single winning resource hit after `find_nearest` finishes its search keeps entity/tile queries untouched and adds negligible cost on resource hits.

## Steps

1. In `factorio-api/mod/factogent-api/ore_patch_details.lua`, factor the charted-only flood-fill summary into `ore_patch_details.summarize_seed(surface, force, seed)` (returning `{ total_amount, tile_count, touches_fog, truncated }`) and reuse it from `ore_patch_details.run` so solid/fluid flood-fill logic has a single source of truth.
2. In `factorio-api/mod/factogent-api/find_nearest.lua`, add `find_nearest.set_patch_summarizer(fn)`, keep `best._ent` on resource candidates, and on a winning resource hit populate `payload.hit.amount = summary.total_amount`, `payload.hit.tile_count = summary.tile_count`, plus sparse `touches_fog` / `truncated`.
3. In `factorio-api/mod/factogent-api/control.lua`, wire `find_nearest.set_patch_summarizer(ore_patch_details.summarize_seed)` right after requiring both modules.
4. In `factorio-mcp/mcp_constants.py`, `docs/factorio-api.md`, and `factorio-mcp/README.md`, update `find_nearest` descriptions to document patch-total `hit.amount`, `hit.tile_count`, and sparse `touches_fog` / `truncated`.
5. Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` sequentially against current `origin/main`.
6. Update `factorio-mcp/test_offline.py` (`test_find_nearest_lua_contract`) and `factorio-mcp/live_tests/test_live_vision.py` (`test_find_nearest_charted_only` — assert `hit["amount"] == ore_patch_details(...).total_amount` and `hit["tile_count"] >= 1`).
7. Verify Offline CI is green (and run `test_find_nearest_charted_only` locally against live Factorio when available).

## Done when

- [ ] `ore_patch_details.summarize_seed` is shared by both `ore_patch_details.run` and `find_nearest.run` (no duplicated flood-fill, no circular `require`).
- [ ] `find_nearest` resource hits return charted patch `total_amount` in `hit.amount`, `tile_count` in `hit.tile_count`, and sparse `touches_fog` / `truncated` when bounded by fog or caps; non-resource hits are unchanged.
- [ ] `info.json` and `SERVER_INFO["version"]` are bumped sequentially against `origin/main`.
- [ ] `mcp_constants.py`, `docs/factorio-api.md`, and `factorio-mcp/README.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`).
- [ ] Live gate (local LAN/in-VM Factorio): `test_find_nearest_charted_only` passes with `hit["amount"] == ore_patch_details(hx, hy)["total_amount"]` and `hit["tile_count"] >= 1`.

## Risks / open questions

- **FoW boundary honesty:** Because `summarize_seed` only counts tiles in explored chunks (`agent.is_chunk_explored`), a patch straddling fog reports the **charted** portion's total and sets `touches_fog = true` — identical to `ore_patch_details`, never leaking fogged ore.
- **Mod reload reminder:** Because `find_nearest.lua`, `ore_patch_details.lua`, and `control.lua` change, operators must restart/sync the Factorio server after merge so the bumped `factogent-api` mod loads.
