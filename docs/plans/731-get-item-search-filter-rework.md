# Plan: Rework `get_item` search & filtering (`query`, AND `filter`, batch `name`, `entity_type`/`group`/`ingredient`, compact browse)

**GitHub issue:** [#731](https://github.com/s1rlon/factogent/issues/731)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P3, parallel`. Cleanly precedes [#807](https://github.com/s1rlon/factogent/issues/807) (fluid support in `get_item`), which builds on the same `item.lua` selector pipeline. Coordinates cleanly with [#802](https://github.com/s1rlon/factogent/issues/802) (`mineable` filter checks `prototypes.entity` resource match directly or via `prototype_stats.resource_mining_for_item` if `#802` has landed).

## Goal

Make `get_item` intuitive, fast, and token-efficient for play agents:

1. **Case-insensitive substring `query`** replaces case-sensitive starts-with `prefix` (`query="drill"` finds `burner-mining-drill` and `electric-mining-drill`; `query="pole"` finds `small/medium/big-electric-pole`; `query="belt"` finds all belts).
2. **`filter` array becomes AND (intersection)** instead of OR (`filter=["unlocked", "placeable"]` returns unlocked placeables, not every unlocked item plus every locked placeable), and adds **`mineable`** (raw resources like `iron-ore`, `coal`, `stone`, `uranium-ore`) and **`module`** tokens.
3. **Batch `name` lookup:** `name` accepts either a single string or a short array (up to 10 exact item IDs) so agents can fetch 3–5 build items in 1 tool call.
4. **Useful catalog selectors:** add **`entity_type`** (`place_result.type`, e.g. `mining-drill`, `assembling-machine`, `furnace`, `transport-belt`, `inserter`, `electric-pole`), **`group`** (`iproto.group.name`, e.g. `logistics`, `production`, `intermediate-products`, `combat`, `space`), and **`ingredient`** (reverse recipe lookup: items whose producing recipes consume a given ingredient name). Keep `type` (`LuaItemPrototype.type`) for backward compatibility.
5. **Compact browse vs full exact lookup:** exact `name` calls return **full** rows by default; browse/search calls return **compact** rows (omitting heavy `collision_box`, `selection_box`, `orientation`, and full `recipes[]` details) unless `detail=true` is passed — cutting browse token cost by ~5–10x.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`126f182`)

| Surface | Today |
|---|---|
| [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) | `ALLOWED_KEYS`: `name`, `filter`, `type`, `prefix`, `offset`, `limit`. `prefix` is case-sensitive starts-with; `filter` array (`unlocked`, `locked`, `placeable`, `hand-craftable`, `fuel`) uses **OR**; `name` is string-only; browse mode emits full rows including 4-direction `orientation`, boxes, and up to 8 full recipes per row. |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `_ITEM_FILTER_ENUM` = `("unlocked", "locked", "placeable", "hand-craftable", "fuel")`; `get_item` schema exposes `name`, `filter`, `type`, `prefix`, `offset`, `limit`. |
| [`mcp_actions.py`](../../factorio-mcp/mcp_actions.py) | Forwards `get_item` arguments directly to RCON `item.get(args)`. |

## Contract

### 1. Arguments (`item.lua` + `factorio-mcp/mcp_constants.py`)

`ALLOWED_KEYS`: `name`, `query`, `filter`, `type`, `entity_type`, `group`, `ingredient`, `detail`, `offset`, `limit`.

- **`prefix` removed** (replaced outright by `query`, per consultant decision on `#731`). Unknown keys (including `prefix`) return `bad arguments`.
- **At least one selector required** (no unfiltered full-catalog dump): at least one of `name`, `query`, `filter`, `type`, `entity_type`, `group`, or `ingredient` must be provided.
- **`name`** (optional): string OR non-empty array of unique non-empty strings (max 10).
  - Single string: unknown name returns `util.err_result("unknown item")` (preserves existing single-item error contract).
  - Array of strings: returns matched items in sorted order (or requested order) plus `unknown_names: [...]` (omitted when empty) — or returns `unknown item` only if all requested names are unknown; let's return `items` for all found names and `missing: [...]` (sparse, omitted when empty) so a single typo in a batch of 5 doesn't throw away the other 4! If `name` is a single string and missing, keep `util.err_result("unknown item")` for backward compatibility.
- **`query`** (optional): non-empty string. Case-insensitive **plain** substring match on item name: `string.find(string.lower(iname), needle, 1, true) ~= nil` (fourth argument `true` is mandatory so `-` in `"iron-ore"` is never treated as a Lua pattern modifier).
- **`filter`** (optional): string or short array (1–7 unique tokens) from:
  - `unlocked`, `locked`, `placeable`, `hand-craftable`, `fuel`, `mineable`, `module`.
  - **Semantics: AND (intersection)** across all tokens in `filter`.
  - `mineable`: true when `prototypes.entity[iname]` has `type == "resource"` (or, if `#802` is merged, `prototype_stats.resource_mining_for_item(iname) ~= nil`).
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
  - `machine_stats` (already sparse and compact) and `module` (already tiny) and `mining` (if `#802` is merged, already tiny)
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
- `skill-library/hand-craft/SKILL.md` (and any skill mentioning `get_item` `prefix=`) — grep `skill-library/` for `prefix` and update any references to `query` / `detail` (how-only, surface-agnostic).
- `factorio-mcp/test_offline.py` — update any existing `prefix` assertions to `query`, add schema + Lua static guards for `query`, AND `filter`, `mineable`/`module`, batch `name`, `entity_type`, `group`, `ingredient`, and `detail`.
- `factorio-mcp/test_live.py` — live Factorio 2.1 checks (see Acceptance).

### Out of scope
- Fluid prototypes (`prototypes.fluid`) — tracked in [#807](https://github.com/s1rlon/factogent/issues/807) right after this slice.
- Non-item entities like rocks/trees/biters (handled by `observe` / `find_nearest` / `get_entity`).
- Fuzzy / Levenshtein typo correction (plain case-insensitive substring `query` is predictable and zero-complexity).

## Acceptance & Verification

1. **Offline tests:** all offline suites pass; grep confirms no stale `prefix` references in `item.lua`, `mcp_constants.py`, or `skill-library/`.
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - `get_item(query="drill")` returns `burner-mining-drill` and `electric-mining-drill` in compact mode (`orientation` and `recipes` omitted; `recipe_count` present).
   - `get_item(query="DRILL")` matches case-insensitively (same result as `"drill"`).
   - `get_item(filter=["unlocked", "placeable"])` returns **only** items where `unlocked == true` **and** `place_result ~= nil` (no locked placeables, no non-placeable intermediates).
   - `get_item(filter="mineable")` includes `iron-ore`, `copper-ore`, `coal`, `stone`, `uranium-ore`.
   - `get_item(filter="module")` returns only `type == "module"` items.
   - `get_item(name=["iron-ore", "stone-furnace", "nonexistent-xyz"])` returns 2 full rows + `missing: ["nonexistent-xyz"]`.
   - `get_item(name="nonexistent-xyz")` still returns `unknown item` error.
   - `get_item(entity_type="mining-drill")` returns mining drills only; `get_item(group="logistics", filter="unlocked")` returns unlocked logistics items.
   - `get_item(ingredient="iron-plate", filter="unlocked")` returns unlocked items crafted from `iron-plate` (e.g. `iron-gear-wheel`).
   - `get_item(query="stone-furnace", detail=True)` returns full row including `recipes` and `collision_box`.
   - `get_item(prefix="iron")` returns `bad arguments`.

## Risks & Notes

- **Lua pattern hazard:** MUST use `string.find(haystack, needle, 1, true)` (plain search) so hyphens in Factorio names (`iron-ore`, `assembling-machine-1`) are matched literally.
- **Breaking change audit:** replacing `prefix` with `query` and changing `filter` array from OR to AND may require updating existing tests in `factorio-mcp/test_offline.py` and `test_live.py` plus any `skill-library/` docs referencing `prefix`. Grep the repo during implementation to catch every caller.
- **Expected diff size:** ~380–580 lines net across `item.lua`, `mcp_constants.py`, docs, skills, and tests (well under the 1,000-line CI gate).
