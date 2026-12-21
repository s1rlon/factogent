# Plan: Rework `get_item` search & filtering (`query`, AND `filter`, batch `name`, `entity_type`/`group`/`ingredient`, compact browse)

**GitHub issue:** [#731](https://github.com/s1rlon/factogent/issues/731)
**After merge:** [#899](https://github.com/s1rlon/factogent/pull/899) @ `b00de85` on `main` (mod **0.3.94** / MCP **0.3.99**) — refreshed 2026-12-21 from the original #797 @ `126f182` (2026-12-13) citation: 14 mod / 20 MCP patch bumps later; slice-relevant merge [#893](https://github.com/s1rlon/factogent/pull/893) (implemented #802)

> **Queue note:** `P3, parallel`. Cleanly precedes [#807](https://github.com/s1rlon/factogent/issues/807) (fluid support in `get_item`), which builds on the same `item.lua` selector pipeline. [#802](https://github.com/s1rlon/factogent/issues/802) landed via #893 (merged 2026-12-16): mined-resource rows already carry a sparse `mining` block (`prototype_stats.resource_mining_for_item`, [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) lines 468–471). The `mineable` filter uses a direct `type == "resource"` check, not that helper (Contract §1).

## Goal

Make `get_item` intuitive, fast, and token-efficient for play agents:

1. **Case-insensitive substring `query`** replaces case-sensitive starts-with `prefix` (`query="drill"` finds `burner-mining-drill` and `electric-mining-drill`; `query="pole"` finds `small/medium/big-electric-pole`; `query="belt"` finds all belts).
2. **`filter` array becomes AND (intersection)** instead of OR (`filter=["unlocked", "placeable"]` returns unlocked placeables, not every unlocked item plus every locked placeable), and adds **`mineable`** (raw resources like `iron-ore`, `coal`, `stone`, `uranium-ore`) and **`module`** tokens.
3. **Batch `name` lookup:** `name` accepts either a single string or a short array (up to 10 exact item IDs) so agents can fetch 3–5 build items in 1 tool call.
4. **Useful catalog selectors:** add **`entity_type`** (`place_result.type`, e.g. `mining-drill`, `assembling-machine`, `furnace`, `transport-belt`, `inserter`, `electric-pole`), **`group`** (`iproto.group.name`, e.g. `logistics`, `production`, `intermediate-products`, `combat`, `space`), and **`ingredient`** (reverse recipe lookup: items whose producing recipes consume a given ingredient name). Keep `type` (`LuaItemPrototype.type`) for backward compatibility.
5. **Compact browse vs full exact lookup:** exact `name` calls return **full** rows by default; browse/search calls return **compact** rows (omitting heavy `collision_box`, `selection_box`, `orientation`, and full `recipes[]` details) unless `detail=true` is passed — cutting browse token cost by ~5–10x.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`b00de85`)

| Surface | Today |
|---|---|
| [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) | `ALLOWED_KEYS`: `name`, `filter`, `type`, `prefix`, `offset`, `limit`. `prefix` is case-sensitive starts-with; `filter` array (`unlocked`, `locked`, `placeable`, `hand-craftable`, `fuel`) uses **OR**; `name` is string-only; browse mode emits full rows including 4-direction `orientation`, boxes, and up to 8 full recipes per row; mined-resource rows carry a sparse `mining` block (#893 implementing #802, via `prototype_stats.resource_mining_for_item`, lines 468–471). |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `_ITEM_FILTER_ENUM` = `("unlocked", "locked", "placeable", "hand-craftable", "fuel")`; `get_item` schema exposes `name`, `filter`, `type`, `prefix`, `offset`, `limit`. |
| [`mcp_actions.py`](../../factorio-mcp/mcp_actions.py) | Forwards `get_item` arguments directly to RCON `item.get(args)`. |

## Contract

### 1. Arguments (`item.lua` + `factorio-mcp/mcp_constants.py`)

`ALLOWED_KEYS`: `name`, `query`, `filter`, `type`, `entity_type`, `group`, `ingredient`, `detail`, `offset`, `limit`.

- **`prefix` removed** (replaced outright by `query`, per consultant decision on `#731`). Unknown keys (including `prefix`) return `bad arguments`.
- **At least one selector required** (no unfiltered full-catalog dump): at least one of `name`, `query`, `filter`, `type`, `entity_type`, `group`, or `ingredient` must be provided.
- **`name`** (optional): string OR non-empty array of unique non-empty strings (max 10).
  - Single string: unknown name returns `util.err_result("unknown item")` (preserves existing single-item error contract).
  - Array of strings: returns `items` for all found names **in requested order** (deterministic — the caller maps rows to its input) plus a sparse `missing: [...]` of requested names that matched nothing (omitted when empty), so a single typo in a batch of 5 doesn't throw away the other 4. Return `util.err_result("unknown item")` only when **all** requested names are missing. `missing` is the single spelling (matches the Acceptance checks and the PR body).
- **`query`** (optional): non-empty string. Case-insensitive **plain** substring match on item name: `string.find(string.lower(iname), needle, 1, true) ~= nil` (fourth argument `true` is mandatory so `-` in `"iron-ore"` is never treated as a Lua pattern modifier).
- **`filter`** (optional): string or short array (1–7 unique tokens) from:
  - `unlocked`, `locked`, `placeable`, `hand-craftable`, `fuel`, `mineable`, `module`.
  - **Semantics: AND (intersection)** across all tokens in `filter`.
  - `mineable`: true when `prototypes.entity[iname]` exists and `type == "resource"` — **direct type check**, not `prototype_stats.resource_mining_for_item`: the #893 helper returns nil for resources lacking a positive `mining_time` or with `minable == false`, which would silently shrink the filter (vanilla ores satisfy both checks; the divergence is edge-case resources).
  - `module`: true when `iproto.type == "module"`.
- **`entity_type`** (optional): string or short array (OR within key, AND across keys). Matches `place_result.type` (e.g. `"mining-drill"`, `"assembling-machine"`, `"furnace"`, `"transport-belt"`). Items with no `place_result` never match.
- **`group`** (optional): string or short array (OR within key, AND across keys). Matches `iproto.group.name` (read under `pcall` closure).
- **`ingredient`** (optional): non-empty string. Matches items that have at least one producing recipe whose `ingredients` list contains `entry.name == ingredient` (both item and fluid ingredients).
- **`type`** (optional): unchanged (`LuaItemPrototype.type`, string or short array, OR within key).
- **`detail`** (optional boolean):
  - Default `true` when `name` is provided (exact single or batch lookup).
  - Default `false` in browse/search mode (no `name`).
  - Pass `detail=true` in browse mode to get full rows; pass `detail=false` with `name` to get compact rows.
- **`offset` / `limit`:** unchanged (default `0` / `50`, max `100`).

### 2. Row shapes (`compact` vs `full`)

- **Full row (`detail=true`):** existing full row shape (plus `group` string when present from `iproto.group.name`).
- **Compact row (`detail=false`):** omits `collision_box`, `selection_box`, `orientation`, `place_cost`, and full `recipes[]` details. Keeps:
  - `name`, `type`, `group` (when present), `stack_size`
  - `unlocked`, `locked`, `hand_craftable`
  - `place_result`, `place_result_type`, `tile_width`, `tile_height` (when placeable)
  - `recipe_count` (integer count of producing recipes, so the agent knows whether recipes exist before calling `get_item(name=...)`)
  - `fuel_mj` (or compact `fuel.value_mj` / existing `fuel` — keep `fuel` since it's already tiny, ~3 fields)
  - `machine_stats` (already sparse and compact), `module` (already tiny), and `mining` (the sparse #893 block on mined-resource rows — already tiny; keep)
- Response envelope adds `detail = is_detail` (boolean) and `query = query` (when set), plus `entity_type`, `group`, `ingredient` echo fields when set, and drops `prefix`.

### 3. Version pins

- Bump `factorio-api/mod/factogent-api/info.json` patch version sequentially from `main` at implement time.
- Bump `factorio-mcp/mcp_constants.py` `SERVER_INFO` patch version sequentially from `main` at implement time; update `get_item` tool description and `inputSchema` (replacing `prefix` with `query`, updating `_ITEM_FILTER_ENUM` to include `mineable` and `module`, documenting AND semantics, batch `name`, `entity_type`, `group`, `ingredient`, `detail`).

## Scope

### In scope
- `factorio-api/mod/factogent-api/item.lua` — implement `query`, AND `filter` + `mineable`/`module`, batch `name`, `entity_type`, `group`, `ingredient`, `detail` compact/full row builder, and `group` field on rows.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py` — update `_ITEM_FILTER_ENUM`, `get_item` schema/description, bump `SERVER_INFO`.
- `factorio-mcp/README.md` and `docs/factorio-api.md` — document the reworked `get_item` contract.
- `docs/staging-get-item-search-filter-rework.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `skill-library/hand-craft/SKILL.md` — the only skill whose text the rework changes (**Player skills** below: compact list rows + three `prefix` refs at lines 31/39/55 → `query`); grep-verified 2026-12-21 that no other skill cites the `prefix` argument (all other `prefix` hits are "planet-prefixed twins" prose) and that the other 25 skills are exact-name-lookup only → full rows preserved (how-only, surface-agnostic).
- `factorio-mcp/test_offline.py` — update any existing `prefix` assertions to `query`, add schema + Lua static guards for `query`, AND `filter`, `mineable`/`module`, batch `name`, `entity_type`, `group`, `ingredient`, and `detail`.
- `factorio-mcp/live_tests/test_live_production.py` — live Factorio 2.1 checks (see Acceptance). Post-#832 split: `factorio-mcp/test_live.py` is a ~1.9KB shim; the real `get_item` live test is `test_get_item_catalog` in `live_tests/test_live_production.py`.

### Out of scope
- Fluid prototypes (`prototypes.fluid`) — tracked in [#807](https://github.com/s1rlon/factogent/issues/807) right after this slice.
- Non-item entities like rocks/trees/biters (handled by `observe` / `find_nearest` / `get_entity`).
- Fuzzy / Levenshtein typo correction (plain case-insensitive substring `query` is predictable and zero-complexity).

## Player skills

This slice touches an MCP tool (`get_item`) that **26 skills** cite (grep-verified 2026-12-21; `skill-library/README.md` mentions it only in the contract-free `ghost-placement` description line). Classification rule: compact rows apply only to **browse/search** calls (no `name`); exact-`name` calls keep full rows by default (`detail=true`) → most skills are unaffected.

- **Affected — `hand-craft` (same-PR update, how-only):**
  1. **Compact list rows:** its list-mode flow documents browse rows as carrying "capped `recipes[]` (ingredients / `unlock_path`)" (`SKILL.md:39`). Under the `detail=false` browse default those rows carry `recipe_count` only → update the prose to the compact row shape and point recipe-detail confirmation at the skill's existing exact-name step (`get_item name=<product>` → full row); pass `detail=true` on a browse page only when ingredient details are needed on-page.
  2. **`prefix` → `query`:** three prose refs (`SKILL.md:31` success-body keys, `:39` "Optional `prefix` ANDs with the filter", `:55` bad-arguments note) rename to `query` (case-insensitive substring).
- **Verified unaffected (auditor-named):**
  - `power-poles-and-steam` — all `get_item` uses are exact-name lookups (`offshore-pump` / `boiler` / `steam-engine` / chosen pole / fuel candidates) reading full-row fields (`orientation.fluid_ports_by_direction`, `orientation.electric_pole`, `tile_width`/`tile_height`, `fuel.value_mj`) → **N/A**. Its `prefix` grep hits are "planet-prefixed twins" prose, not the argument.
  - `setup-mining-drill` — exact-name reads of `machine_stats.mining_speed` (drill) and `mining.mining_time` / `mining.required_fluid` (ore item — the #893 sparse block, kept on both row shapes), plus fuel/footprint exact-name reads → **N/A**.
- **Field-agnostic browse mention — `fulgora-unique-properties`** (`SKILL.md:58` "browse with `get_item` / `get_research`"): documents no dropped fields; recipe confirmation goes through exact-name / `get_research` → **N/A** (compact rows are the intended token win; implementor: leave as-is).
- **Remaining 22 skills — N/A (exact-name only):** advanced-crafting-intermediates, aquilo-unique-properties, belt-lanes-and-splitters, cargo-landing-pad, concrete-and-engines, coordinates-and-terrain, craft-place-crafting-machine, fluid-pipe-networks, ghost-placement, gleba-unique-properties, inserter-mechanics, lab-research-automation, logistic-chest-roles, machine-to-machine-feed, make-red-science, oil-processing-basics, rocket-silo-and-launch, science-pack-crafting, smelting-and-furnaces, space-platform-basics, turrets-and-walls, vulcanus-unique-properties — every `get_item` call is an exact-`name` lookup reading full-row fields (`recipes[]`, `orientation.*`, `machine_stats`, `fuel.value_mj`, `move_speed.*`, collision/selection boxes, `place_result`, unlock paths); the compact default never applies → no text change.
- No new skill IDs, no new MCP tools → no `player/opencode.jsonc` allowlist or README change. How-only; surface-agnostic (shared `get_item` mechanics).

## Acceptance & Verification

1. **Offline tests:** all offline suites pass; grep confirms no stale `prefix` references in `item.lua`, `mcp_constants.py`, or `skill-library/`.
2. **Live Factorio 2.1 tests (`factorio-mcp/live_tests/test_live_production.py` — extend `test_get_item_catalog` or add a sibling test):**
   - `get_item(query="drill")` returns `burner-mining-drill` and `electric-mining-drill` in compact mode (`orientation` and `recipes` omitted; `recipe_count` present).
   - `get_item(query="DRILL")` matches case-insensitively (same result as `"drill"`).
   - `get_item(filter=["unlocked", "placeable"])` returns **only** items where `unlocked == true` **and** `place_result ~= nil` (no locked placeables, no non-placeable intermediates).
   - `get_item(filter="mineable")` includes `iron-ore`, `copper-ore`, `coal`, `stone`, `uranium-ore`.
   - `get_item(filter="module")` returns only `type == "module"` items.
   - `get_item(name=["iron-ore", "stone-furnace", "nonexistent-xyz"])` returns 2 full rows **in requested order** + `missing: ["nonexistent-xyz"]`.
   - `get_item(name="nonexistent-xyz")` still returns `unknown item` error.
   - `get_item(entity_type="mining-drill")` returns mining drills only; `get_item(group="logistics", filter="unlocked")` returns unlocked logistics items.
   - `get_item(ingredient="iron-plate", filter="unlocked")` returns unlocked items crafted from `iron-plate` (e.g. `iron-gear-wheel`).
   - `get_item(query="stone-furnace", detail=True)` returns full row including `recipes` and `collision_box`.
   - `get_item(prefix="iron")` returns `bad arguments`.
   - Existing `test_get_item_catalog` asserts survive unchanged: they use exact `name=` lookups → `detail=true` default → full rows (`recipes[]` assertions intact).

## Risks & Notes

- **Lua pattern hazard:** MUST use `string.find(haystack, needle, 1, true)` (plain search) so hyphens in Factorio names (`iron-ore`, `assembling-machine-1`) are matched literally.
- **Breaking change audit:** replacing `prefix` with `query` and changing `filter` array from OR to AND may require updating existing tests in `factorio-mcp/test_offline.py` and `factorio-mcp/live_tests/test_live_production.py` plus the `skill-library/hand-craft` refs catalogued under **Player skills** (grep-verified 2026-12-21: no other skill cites the `prefix` argument). Grep the repo during implementation to catch every caller.
- **Expected diff size:** ~380–580 lines net across `item.lua`, `mcp_constants.py`, docs, skills, and tests. No CI line-count gate exists (`.github/workflows/ci.yml` runs unittest discovers only; cf. open #852 re `workflow.md`'s own "CI-enforced" wording) — the budget is the reviewable-size norm (root `AGENTS.md`: aim under 2000 lines net; 5000+ forbidden), which ~380–580 sits comfortably inside.
- **Milestone context (disclose-not-absorb):** #898/#899 tightened milestone conditions (same IDs, stricter gates); this slice does not touch milestones — offline milestone tests assert ID sets, not DAG counts (auditor non-finding, 2026-12-21).
