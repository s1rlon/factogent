# Plan: Expose resource `mining_time` and `required_fluid` on `get_item` and `ore_patch_details`

**GitHub issue:** [#802](https://github.com/s1rlon/factogent/issues/802)
**After merge:** [#883](https://github.com/s1rlon/factogent/pull/883) @ `1409bbb` on `main` (mod **0.3.89** / MCP **0.3.94**)

> **Queue note:** `P3, parallel`. Reuses [`factorio-api/mod/factogent-api/prototype_stats.lua`](../../factorio-api/mod/factogent-api/prototype_stats.lua) (shipped in `#728`). Independent of the `#771`/`#772`/`#780`/`#781`/`#785`/`#786`/`#800`/`#873`/`#882`/`#891` slices.

## Goal

Give the player agent exact resource mining parameters (`mining_time`, `resource_category`, and optional `required_fluid` / `fluid_amount`) from prototypes without hardcoding wiki numbers or guessing drill throughput:

1. **`get_item`** returns a sparse `mining` block on mined resource items (`iron-ore`, `copper-ore`, `coal`, `stone`, `uranium-ore`, etc.) and omits it on non-mined items (`iron-plate`, `stone-furnace`, etc.).
2. **`ore_patch_details`** returns `mining_time` (and optional `required_fluid`, `fluid_amount`) alongside its existing `resource_category` on charted resource patches.
3. Both endpoints share one pure, `pcall`-guarded helper in `prototype_stats.lua` so field names, filtering, and prototype reads never drift.

With `machine_stats.mining_speed` (already on `get_item` for drills from `#728`) and `mining.mining_time` (this slice), the agent can compute exact drill throughput directly: `items_per_sec = mining_speed / mining_time` (times any productivity bonus) and know upfront when a resource requires mining fluid (e.g. `uranium-ore` → `sulfuric-acid`).

## Contract

### 1. Shared helper in `factorio-api/mod/factogent-api/prototype_stats.lua`

Add two pure, read-only exports reusing the file's existing `read(fn)` (`pcall` closure wrapper) and `positive(value)` helpers:

- **`prototype_stats.resource_mining_for_entity(eproto)`**
  - Returns `nil` when `eproto` is nil, `eproto.type ~= "resource"`, or `eproto.mineable_properties` is absent / `minable == false` / `mining_time` is not a positive number.
  - Otherwise returns a sparse table:
    ```lua
    {
      entity = <string>,          -- eproto.name
      category = <string>,        -- eproto.resource_category (omitted if absent/empty)
      mining_time = <number>,     -- positive seconds at mining_speed = 1
      required_fluid = <string>,  -- mineable_properties.required_fluid (omitted if absent/empty)
      fluid_amount = <number>,    -- mineable_properties.fluid_amount (omitted unless required_fluid is set and positive)
    }
    ```
  - Every `LuaObject` property access (`eproto.type`, `eproto.name`, `eproto.resource_category`, `eproto.mineable_properties`) goes through `read(function() ... end)` — never direct unguarded indexing or colon calls on `LuaObject`.

- **`prototype_stats.resource_mining_for_item(item_name)`**
  - Returns `nil` for non-string / empty `item_name`.
  - **Fast path (O(1)):** check `prototypes.entity[item_name]`; if present and `type == "resource"`, return `resource_mining_for_entity(eproto)`. This handles standard same-name ores (`iron-ore`, `copper-ore`, `coal`, `stone`, `uranium-ore`, `tungsten-ore`, `calcite`, `scrap`).
  - **Fallback (cached index):** build a lazy module-local `item_name -> sorted first matching resource entity name` map once per Lua VM load by scanning `prototypes.entity` where `type == "resource"` and inspecting `mineable_properties.products` for entries with `type == "item"` and `name == <item>`. Look up `item_name` in that map and delegate to `resource_mining_for_entity(prototypes.entity[ename])`.
  - Prototypes are immutable during a running save, so a module-local cache is safe and avoids repeated full-entity scans during paged `get_item` calls.

### 2. `get_item` (`factorio-api/mod/factogent-api/item.lua`)

In `build_item_row(...)` (right after `prototype_stats.module_stats(iproto)`):

```lua
local mining = prototype_stats.resource_mining_for_item(iname)
if mining ~= nil then
  row.mining = mining
end
```

- **Sparse by design:** non-resource items (`iron-plate`, `electronic-circuit`, `electric-mining-drill`, etc.) have **no** `mining` key — zero payload bloat for catalog browsing.
- **No FoW / character-spawn impact:** prototype metadata is global and read-only, identical to `machine_stats`, `module`, and `fuel`.
- **No schema / arg changes** to `get_item`.

### 3. `ore_patch_details` (`factorio-api/mod/factogent-api/ore_patch_details.lua`)

In `ore_patch_details.run(args)`, after `seed` is resolved on a charted chunk:

- Call `local mining = prototype_stats.resource_mining_for_entity(seed.prototype)`.
- Reuse `mining.category` (with `resource_category_of(seed)` fallback or direct replacement) for existing `payload.resource_category`.
- When `mining ~= nil`:
  - Set `payload.mining_time = mining.mining_time`.
  - If `mining.required_fluid` is set, set `payload.required_fluid = mining.required_fluid` (and `payload.fluid_amount = mining.fluid_amount` when present).
- **FoW unchanged:** `ore_patch_details` still gates on `agent.is_chunk_explored` before touching `seed` — uncharted coordinates still return `{found = false, charted = false, center = ...}` with no `mining_time` leak.

### 4. Version bumps

- Bump `factorio-api/mod/factogent-api/info.json` patch version sequentially from `main` at implementation time (currently `0.3.89` → `0.3.90`).
- Bump `factorio-mcp/mcp_constants.py` `SERVER_INFO` patch version sequentially from `main` at implementation time (currently `0.3.94` → `0.3.95`) and note `mining` / `mining_time` in the `get_item` / `ore_patch_details` tool descriptions if concise.

## Scope

### In scope
- `factorio-api/mod/factogent-api/prototype_stats.lua` — add `resource_mining_for_entity(eproto)` and `resource_mining_for_item(item_name)` with lazy product-index cache.
- `factorio-api/mod/factogent-api/item.lua` — attach sparse `row.mining` in `build_item_row`.
- `factorio-api/mod/factogent-api/ore_patch_details.lua` — attach `mining_time` (and optional `required_fluid`, `fluid_amount`) via `prototype_stats.resource_mining_for_entity(seed.prototype)`; remove duplicate `resource_category_of` if superseded cleanly.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py` — sequential `SERVER_INFO` patch bump + brief doc mention in `get_item` / `ore_patch_details` descriptions.
- `factorio-mcp/README.md` and `docs/factorio-api.md` — document `get_item` `mining` block (`entity`, `category`, `mining_time`, `required_fluid`, `fluid_amount`) and `ore_patch_details` `mining_time` / `required_fluid` / `fluid_amount`; document `fluid_amount` units only after live verification (see Risks).
- `docs/staging-resource-mining-time.md` + `docs/memory.md` — stage cloud decision/fact for PM backport into `ai-memory`.
- `factorio-mcp/test_offline.py` — static/contract checks for `prototype_stats.lua` (`resource_mining_for_entity`, `resource_mining_for_item`), `item.lua` (`row.mining`), `ore_patch_details.lua` (`mining_time`, `required_fluid`, `fluid_amount`), and `pcall`-guarded reads.
- `factorio-mcp/test_live.py` — live Factorio 2.1 verification (see Acceptance).

### Out of scope
- Non-resource mineables (trees, rocks, placed entities) — `get_item` `mining` is strictly `type == "resource"` patches.
- Hand-mining speed (`character.mining_speed`) or drill productivity bonus calculation on the server — the agent already has `get_research` / `machine_stats` and computes effective rate from the raw prototype values.
- Changing `find_patches` or `observe` payloads (keep those compact; `ore_patch_details` and `get_item` are the deep-read endpoints).

## Player skills

- `skill-library/setup-mining-drill/SKILL.md` — how-only, surface-agnostic update: read `get_item` `machine_stats.mining_speed` + `mining.mining_time` (or `ore_patch_details.mining_time`) to compute drill throughput (`mining_speed / mining_time`) and check `required_fluid` before placing drills. Ships in the **same** implement PR.
- No other skill hardcodes the old `get_item` / `ore_patch_details` response shape — the new fields are sparse/additive (`setup-mining-drill` and `coordinates-and-terrain` cite additive fields only; nothing breaks).

## Acceptance & Verification

1. **Offline tests:** `python3 -m unittest discover -s factorio-mcp -p 'test_offline.py'` (or existing repo offline suite) passes, covering:
   - `prototype_stats.resource_mining_for_entity` and `resource_mining_for_item` present and `pcall`-guarded.
   - `item.lua` wires `row.mining` sparsely.
   - `ore_patch_details.lua` wires `mining_time` / `required_fluid` / `fluid_amount` via `prototype_stats`.
   - `info.json` and `SERVER_INFO` version bump consistency.
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - `get_item(name="iron-ore")`: `mining.entity == "iron-ore"`, `mining.category == "basic-solid"`, `mining.mining_time == 1.0`, `required_fluid` absent.
   - `get_item(name="uranium-ore")`: `mining.entity == "uranium-ore"`, `mining.mining_time == 2.0`, `mining.required_fluid == "sulfuric-acid"`, `mining.fluid_amount == 10` (verify exact live 2.1 value and document unit).
   - `get_item(name="iron-plate")`: `mining` key absent.
   - `ore_patch_details(x=..., y=...)` on a charted starting ore tile: `mining_time` present and positive (`1.0` for `iron-ore`/`copper-ore`/`coal`/`stone`).
   - `ore_patch_details` on an uncharted tile: still `{found: false, charted: false}` with no `mining_time`.

## Risks & Notes

- **Factorio 2.1 `MineableProperties` field verification:** `mine.lua` already confirms `ent.prototype.mineable_properties` and `.minable` on Factorio 2.1. Confirm `mining_time`, `required_fluid`, `fluid_amount`, and `products` (specifically `prod.type == "item"` and `prod.name`) against the live 2.1 server in `test_live.py` (and `factorio-api/api_docs.py` if cached).
- **`fluid_amount` semantics (hypothesis — verify live before documenting):** the official 2.1 docs say only "The required fluid amount if any." Hypothesis: `fluid_amount` is consumed per **10** mining operations (e.g. `10` sulfuric acid per 10 `uranium-ore` = `1` per ore). The live 2.1 gate (Acceptance item 2) must confirm the exact value and unit first; only then document it in `docs/factorio-api.md`, `factorio-mcp/README.md`, and `setup-mining-drill/SKILL.md` so agents don't over-estimate acid consumption by 10x. Never write the per-10 claim into docs from memory (repo rule: never accept API shapes from memory).
- **Expected diff size:** ~220–360 lines net across mod Lua, docs, skill, and tests (well under the 1,000-line CI gate).
