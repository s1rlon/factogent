# Plan: Rename `find_nearest` resource `hit.amount` to `hit.tile_amount`

**GitHub issue:** #863
**After merge:** #975 @ `b18d0df`

## Goal

Eliminate the recurring misread where agents call `find_nearest(resource_name=...)`, receive a single edge tile's `LuaEntity.amount` (~50–100 ore) as `hit.amount`, and conclude the entire starting patch is nearly empty. Rename `hit.amount` to `hit.tile_amount` on `find_nearest` resource hits (removing bare `hit.amount`), and clearly direct agents to `ore_patch_details(x, y)` or `find_patches` for patch totals across the MCP tool schema, docs, and skills.

## In scope

- **`factorio-api/mod/factogent-api/find_nearest.lua`:**
  - In `consider_entity` (~L161–163), store `cand.tile_amount = ent.amount` instead of `cand.amount`.
  - In `find_nearest.run` (~L400–406), emit `payload.hit.tile_amount = best.tile_amount` (and update the tile-hit omit comment to `type / unit_number / tile_amount`). Bare `payload.hit.amount` is removed so no consumer can mistake a single edge tile for a patch total.
- **`factorio-api/mod/factogent-api/info.json`:**
  - Bump patch version sequentially against `origin/main` at implementation time (do not collide with other in-flight mod PRs such as #972 / #976).
- **`factorio-mcp/mcp_constants.py`:**
  - Update `find_nearest`'s tool `description` (~L1693–1712) to document `hit.tile_amount` (a single 1×1 edge tile only — **not** the patch total; call `ore_patch_details(x, y)` or `find_patches` for patch totals and tile counts) and update the tile-hit omit list (`type/unit_number/tile_amount`).
  - Bump `SERVER_INFO["version"]` sequentially against `origin/main` at implementation time.
- **Docs sync:**
  - `docs/factorio-api.md` (`factogent.find_nearest` table row + prose) and `factorio-mcp/README.md` (`find_nearest` summary): replace `amount` with `tile_amount` and note single-edge-tile semantics vs `ore_patch_details` / `find_patches`.
- **Tests:**
  - `factorio-mcp/test_offline.py` (`test_find_nearest_lua_contract` + schema description assertions): assert `find_nearest.lua` writes `tile_amount` and does **not** emit `payload.hit.amount`, and assert `find_nearest` tool description mentions `tile_amount` and `ore_patch_details`.
  - `factorio-mcp/live_tests/test_live_vision.py` (`test_find_nearest_charted_only`): on the live `iron-ore` resource hit, assert `"tile_amount"` is present (`> 0`) and `"amount"` is absent.
- **Reviewable PR size:** ~60–100 lines net across 7 files; well under the 2,000-line CI churn gate.

## Out of scope

- Computing cluster-wide patch totals inside `find_nearest` (that would duplicate `ore_patch_details` / `find_patches` flood-fill work on every single-hit lookup and regress `find_nearest` latency).
- Changing `observe`'s per-entity `amount` field (in `observe`, agents see many tiles in a patch together rather than a single outer-edge tile).
- Changing `find_patches` or `ore_patch_details` schemas (they already expose `total_amount` and `tile_count`).
- Any `run-monitor` changes (`run-monitor` does not call `find_nearest`).

## Player skills

- **`skill-library/setup-mining-drill/SKILL.md` (update in the same implement PR):** in step 2 (`Find the patch`), add one concise sentence noting that `find_nearest` resource hits return **`tile_amount`** (one outer edge tile only, not patch total) and that patch totals/richness come from `ore_patch_details` / `find_patches` (surface-agnostic, how-only).
- No new skill ID, no `player/opencode.jsonc` allowlist change, and no `skill-library/README.md` entry change required.

## Engine / API facts

- Official Factorio 2.x Lua API: [`LuaEntity.amount`](https://lua-api.factorio.com/latest/classes/LuaEntity.html#amount) is a read-only `uint?` on a single `resource` entity (1×1 tile), not an aggregate over connected resource tiles. Because `find_nearest` orders candidates by Euclidean distance from `(x, y)`, the winning resource entity is almost always on the patch perimeter where procedural richness tapers to ~50–100 ore.
- `find_nearest.lua` stays read-only, find-only (never spawns), and uses dot-call style throughout (`ent.amount` is a property read, no method call change).

## Steps

1. In `factorio-api/mod/factogent-api/find_nearest.lua`, rename `cand.amount` → `cand.tile_amount` (`consider_entity`) and `payload.hit.amount` → `payload.hit.tile_amount` (`find_nearest.run`), updating the tile-hit omit comment.
2. In `factorio-mcp/mcp_constants.py`, update `find_nearest`'s `description` to document `hit.tile_amount` as a single edge tile and direct callers to `ore_patch_details` / `find_patches` for patch totals.
3. Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` sequentially against current `origin/main`.
4. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/setup-mining-drill/SKILL.md` to match `hit.tile_amount`.
5. Update `factorio-mcp/test_offline.py` (`test_find_nearest_lua_contract` + tool description check) and `factorio-mcp/live_tests/test_live_vision.py` (`test_find_nearest_charted_only`) to assert `tile_amount` present and bare `amount` absent on resource hits.
6. Verify Offline CI is green (and run `test_find_nearest_charted_only` locally against live Factorio when available).

## Done when

- [ ] `find_nearest.lua` emits `hit.tile_amount` (never bare `hit.amount`) on resource hits, and omits `tile_amount` on entity/tile hits.
- [ ] `mcp_constants.py` `find_nearest` description explains `hit.tile_amount` is one edge tile only and points to `ore_patch_details` / `find_patches`.
- [ ] `info.json` and `SERVER_INFO["version"]` are bumped sequentially against `origin/main`.
- [ ] `docs/factorio-api.md`, `factorio-mcp/README.md`, and `skill-library/setup-mining-drill/SKILL.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`), including new `test_offline.py` assertions for `tile_amount` and absence of `payload.hit.amount`.
- [ ] Live gate (local LAN/in-VM Factorio): `test_find_nearest_charted_only` passes with `"tile_amount" in hit` and `"amount" not in hit`.

## Risks / open questions

- **Breaking field rename (`hit.amount` → `hit.tile_amount`):** Checked repo-wide (`rg "find_nearest"` across `factorio-mcp/`, `run-monitor/`, `world-state/`, `skill-library/`, `docs/`) — no Python helper, smoke script, or `run-monitor` code reads `hit["amount"]` from `find_nearest`. Removing bare `amount` cleanly prevents LLMs from seeing both fields and still misreading `amount`.
- **Mod reload reminder:** Because `find_nearest.lua` changes, operators must restart/sync the Factorio server after merge so the bumped `factogent-api` mod loads.
