# Staging: #802 resource `mining_time` / `required_fluid` metadata

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/resource-mining-time-metadata.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #803 SIGNOFF; implemented per plan)

1. **Shared pure helpers in `prototype_stats.lua`.**
   `resource_mining_for_entity(eproto)` returns nil unless the prototype is a
   mineable resource (`type == "resource"`, `mineable_properties` present,
   `minable ~= false`, positive `mining_time`); otherwise a sparse
   `{entity, category?, mining_time, required_fluid?, fluid_amount?}`.
   `resource_mining_for_item(item_name)` adds an O(1) same-name fast path
   (`prototypes.entity[item_name]`) plus a **lazy module-local
   item→resource-entity product index** (built once per Lua VM load;
   prototypes are immutable during a running save; sorted entity names keep
   "first match" deterministic). Every LuaObject property read goes through
   the existing pcall-guarded `read()` closure — property reads only, never
   colon calls (#891 dot-call discipline).
2. **Sparse `mining` block on `get_item`.** `build_item_row` attaches
   `row.mining` only for mined resource items (iron-ore, copper-ore, coal,
   stone, uranium-ore, …); non-mined items keep the exact old row shape
   (sparse/additive — no response-shape breakage, quest-agnostic).
3. **`ore_patch_details` mining fields.** After the seed FoW gate, the seed
   prototype is read under a pcall closure (#749 pattern) and fed to the
   shared helper: `mining_time` (+ `required_fluid` / `fluid_amount` when the
   resource needs mining fluid) joins the payload; `mining.category` reuses
   the existing `resource_category` key with `resource_category_of` kept as
   fallback. Uncharted seeds keep the exact
   `{ok, found:false, charted:false, center, tick}` envelope — no leak.
4. **`fluid_amount` hypothesis rule (binding audit item).** The official 2.1
   docs say only "The required fluid amount if any." The per-**10**
   mining-operations semantics stayed a **hypothesis**: the live gate
   (fresh local world, Factorio 2.1.25) confirmed the prototype **value**
   (`uranium-ore` → `mining_time 2.0`, `required_fluid "sulfuric-acid"`,
   `fluid_amount 10`; `iron-ore` → `mining_time 1.0`,
   `category "basic-solid"`, no fluid), and that value is what the docs /
   README / skill carry. The per-10 consumption claim was **not** verifiable
   in this slice (no uranium patch on Nauvis) and is therefore documented
   **nowhere** — repo rule: never accept API shapes from memory.
5. **Version pins bumped (rule 9):** mod `info.json` 0.3.89 → 0.3.90
   (`prototype_stats.lua` / `item.lua` / `ore_patch_details.lua` genuinely
   change) and MCP `SERVER_INFO` 0.3.94 → 0.3.95 (`get_item` /
   `ore_patch_details` surface changes), sequentially from `main` @
   `1409bbb` at implementation time.
6. **Player skills (plan gate, same PR).** `setup-mining-drill` how-only /
   surface-agnostic update: read `get_item` `machine_stats.mining_speed` +
   `mining.mining_time` (or `ore_patch_details.mining_time`) → drill
   throughput ≈ `mining_speed / mining_time`; check `required_fluid` before
   placing drills (uranium-ore → sulfuric-acid). No other skill hardcodes
   the old response shape (additive fields only).

## Why

- QA-loop context: the coordinator-led milestone-run loop is paused at
  `oil-processing` (radar-first resume queued); exact drill throughput
  (`mining_speed / mining_time`) and the uranium acid-feed case (#882's
  nuclear leaf leans on `required_fluid`) are directly useful for the drill
  / oil phases.
- Agents previously had no prototype-level answer to "how long does this ore
  take / does it need fluid" — only hand-mining `mine` durations and wiki
  numbers. Prototype reads keep the agent honest (no hardcoded counts,
  #885/#886 lessons).

## Consequences

- `get_item` mined-resource rows and charted `ore_patch_details` payloads
  carry the sparse mining fields; existing consumers are unaffected
  (additive/sparse; FoW gate unchanged).
- `fluid_amount` semantics: document the live-confirmed prototype value
  only; a future slice that actually mines uranium (Vulcanus) must live-verify
  consumption before any per-N-operations claim lands in docs/skills.
- The lazy product-index pattern (scan once, module-local cache) is reusable
  for any future item→entity prototype lookup.

## Files

- Mod: `factorio-api/mod/factogent-api/prototype_stats.lua` (helpers),
  `item.lua` (sparse `row.mining`), `ore_patch_details.lua` (mining fields +
  pcall seed-prototype read), `info.json` (pin).
- MCP: `mcp_constants.py` (pin + tool descriptions), `README.md`.
- Tests: `factorio-mcp/test_offline.py` (Lua contract + live-count guards),
  `factorio-mcp/live_tests/test_live_production.py` (get_item mining gate),
  `factorio-mcp/live_tests/test_live_vision.py` (ore_patch_details mining
  gate + fog no-leak).
- Docs/skills: `docs/factorio-api.md`, `docs/memory.md` (index row),
  `skill-library/setup-mining-drill/SKILL.md`.