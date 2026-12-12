# Plan: Read-only `get_production_stats` MCP tool (science/sec & item throughput)

**GitHub issue:** #717 (labeled `parallel` — `#687` currently holds `active-plan`)
**After merge:** #715 @ `c0f54c0`

## Goal

Expose Factorio 2.1's native item production and consumption statistics to MCP via a new read-only tool **`get_production_stats`**, so player/QA agents and operators can read live **science per second** (and any item's production/consumption rate and cumulative totals) directly over MCP without RCON probes or manual polling arithmetic. Done means: a dedicated mod domain module `factorio-api/mod/factogent-api/production_stats.lua` + `factogent.get_production_stats` remote, MCP tool registration + empty-list normalization in `factorio-mcp/`, offline contract/normalization tests passing in Offline CI, a `FACTOGENT_LIVE=1` live test verifying real crafting/consumption flow, updated docs and player skills, and bumped mod (`0.3.70`) + MCP (`0.3.69`) versions.

## Design (fixed — implementor follows this contract)

### Engine API facts (Factorio 2.1.25+)

- **Per-surface stats:** `force.get_item_production_statistics(surface)` returns `LuaFlowStatistics` for force `player` on that surface. Never spawns the agent character (`no require("agent")`).
- **Dot-calls only:** `stats.get_flow_count(...)`, `stats.get_input_count(...)`, and `stats.get_output_count(...)` must be dot-called (not colon-called — probed in #687).
- **Direction semantics:** for item production stats, `category = "input"` is **produced** (crafted/mined/credited), and `category = "output"` is **consumed** (including science packs burned by labs).
- **Units & windows:** `stats.get_flow_count` returns **items per minute** — divide by `60` for **per-second** (`produced_per_sec`, `consumed_per_sec`). Map `window` to `defines.flow_precision_index`:
  - `"5s"` → `five_seconds`
  - `"1m"` → `one_minute` *(default)*
  - `"10m"` → `ten_minutes`
  - `"1h"` → `one_hour`
  - *(Do **not** use `one_second` — removed in Factorio 2.1.25.)*
- **Multi-surface aggregation (Space Age):** default `surface = nil` / `"all"` sums rates and totals across every surface in `game.surfaces` (so packs produced on Vulcanus/Fulgora/Gleba/Aquilo/platforms and consumed in Nauvis labs appear together). Passing an explicit `surface` name reads only that surface (`unknown surface` if absent).
- **Quality aggregation (Space Age):** sum across normal + any non-zero qualities present in `stats.input_quality_counts` / `stats.output_quality_counts` using `{ name = item_name, quality = qname }` as `FlowStatisticsID` so quality science packs or intermediates are never silently dropped.
- **Validation:** validate explicit `name` entries against `prototypes.item` before calling `stats.*` (passing an unknown item name throws Lua `"Unknown item name"`).

### MCP input schema (`get_production_stats`, `readOnlyHint: true`)

| Parameter | Type | Default / Behavior |
|---|---|---|
| `name` | `string \| string[]` | Optional exact item prototype id(s) (OR within key; unknown id → `unknown item`). |
| `type` | `string \| string[]` | Optional `LuaItemPrototype.type` filter (e.g. `"tool"` for all science packs; OR within key). |
| `prefix` | `string` | Optional case-sensitive item name prefix (`minLength: 1`). |
| `window` | `"5s" \| "1m" \| "10m" \| "1h"` | Averaging window for `*_per_sec` (default `"1m"`). |
| `surface` | `string` | Surface name or `"all"` (default `"all"` = sum across all surfaces). |
| `include_zero` | `boolean` | Default `false` (omit items with `produced_per_sec == 0 and consumed_per_sec == 0 and produced_total == 0 and consumed_total == 0`). When explicit `name` is passed, always return requested items even if zero (or honor `include_zero` default `true` for explicit `name`). |
| `offset` / `limit` | `integer` | Pagination (default `offset=0`, `limit=50`, max `100`). |

- Unlike `get_item`, an unfiltered call (`{}` or `{"window": "1m"}`) is **allowed** because `include_zero=false` bounds output to items with actual production/consumption history; `include_zero=true` without `name`/`type`/`prefix` returns `bad arguments` (no unbounded full-catalog zero dump).
- Errors: `bad arguments`, `unknown item`, `unknown surface`.

### Response payload shape

```json
{
  "ok": true,
  "window": "1m",
  "surface": "all",
  "surfaces": ["nauvis"],
  "matched": 2,
  "offset": 0,
  "returned": 2,
  "has_more": false,
  "next_offset": null,
  "items": [
    {
      "name": "automation-science-pack",
      "type": "tool",
      "produced_per_sec": 0.5,
      "consumed_per_sec": 0.5,
      "produced_total": 120,
      "consumed_total": 115
    }
  ]
}
```

- Rows sorted alphabetically by `name`.
- `produced_total` and `consumed_total` directly expose the cumulative `input`/`output` counters needed by `#687` sustained lab verification (`flow_output`) without requiring RCON probes.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New domain module `production_stats.lua` (keeps `control.lua`, `item.lua`, and `research.lua` clean per `docs/architecture.md#code-structure-module-shape`).
  - Register `get_production_stats` in `control.lua` (wrapped in `pcall`).
  - Bump `info.json` `version`: `0.3.69` → `0.3.70`.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `"get_production_stats"` to `JSON_ARG_TOOLS`, `TOOLS` schema, `SERVER_INSTRUCTIONS`; bump `SERVER_INFO.version`: `0.3.68` → `0.3.69`.
  - `mcp_actions.py`: normalize empty Lua `{}` lists (`items`, `surfaces`, `name`, `type`) on `get_production_stats` payloads.
  - `server.py`: update module docstring tool list.
- **Tests:**
  - `factorio-mcp/test_offline.py`: schema check in `test_handshake_tools_errors`, Lua source contract guards (`production_stats.lua` uses `get_item_production_statistics`, `get_flow_count`, dot-calls, no `one_second`, no `require("agent")`, `control.lua` registers `get_production_stats`), and empty-list decode normalization test.
  - `factorio-mcp/test_live.py`: `FACTOGENT_LIVE=1` test calling `get_production_stats` (`type="tool"`, explicit `name`, invalid `window`/`surface`/`name` error paths, and verifying non-zero `produced_total` after a real craft or seeded flow).
- **Docs & skills:**
  - `docs/factorio-api.md` + `factorio-mcp/README.md`: document `get_production_stats` remote and MCP tool.
  - `player/instructions.md` + `skill-library/` updates (see **Player skills**).

Why one PR: ~300–450 net lines across ~10 files (one new Lua module, small MCP wiring, docs/skills, offline + live tests) — single cohesive read-only tool slice well under the 1000-line PR size gate.

## Out of scope

- Fluid production statistics (`get_fluid_production_statistics`), electric network statistics, kill counts, or pollution statistics (can be a follow-up `kind` or separate slice if needed).
- Effective SPM (eSPM) lab productivity/biolab multiplier adjustments or per-quality breakdown arrays (v0 sums qualities into per-item totals/rates).
- Modifying `#687`'s `critic/sustained.py` or `critic/verify_milestone.py` (separate active slice; `#687` can consume `get_production_stats` once both land).
- Adding `get_production_stats` to `run-monitor` collector/UI (separate follow-up if desired).

## Player skills

Play-touching slice (new read-only MCP tool used by player/QA to check science/item throughput):

- **Update `skill-library/lab-research-automation/SKILL.md`:** add one concise line noting how to check live science pack production/consumption rates (`get_production_stats` with `type="tool"`, `window="1m"` → `produced_per_sec` / `consumed_per_sec`, `consumed_total`). How-only; surface-agnostic.
- **Update `skill-library/science-pack-crafting/SKILL.md`:** add one concise line referencing `get_production_stats(type="tool")` to verify live pack production vs lab consumption rate. How-only; surface-agnostic.
- **Update `player/instructions.md`:** add `get_production_stats` to the read-only Factorio tools list.
- **Allowlists (`player/opencode.jsonc`, `qa/opencode.jsonc`):** no change required — both already allow `factorio_*`.
- **Ships in the same implement PR.**

## Steps

1. Create `factorio-api/mod/factogent-api/production_stats.lua` implementing `production_stats.get(args)` with `window` mapping (`5s`/`1m`/`10m`/`1h`), surface selection (`all` vs named surface), item filtering (`name`/`type`/`prefix`/`include_zero`), quality-aware summing via dot-calls (`stats.get_flow_count` ÷ 60, `stats.get_input_count`, `stats.get_output_count`), sorting, and pagination.
2. Wire `get_production_stats` in `factorio-api/mod/factogent-api/control.lua` and bump `factorio-api/mod/factogent-api/info.json` to `0.3.70`.
3. Wire `get_production_stats` in `factorio-mcp/mcp_constants.py` (bump `SERVER_INFO.version` to `0.3.69`), `factorio-mcp/mcp_actions.py` (empty Lua `{}` normalization), and `factorio-mcp/server.py` docstring.
4. Add offline tests in `factorio-mcp/test_offline.py` and live tests in `factorio-mcp/test_live.py`.
5. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, `player/instructions.md`, `skill-library/lab-research-automation/SKILL.md`, and `skill-library/science-pack-crafting/SKILL.md`.
6. Open implement PR referencing `Closes #717`, verify Offline CI green, get different-agent review, hand to consultant to merge (remembering Factorio restart post-merge for mod `0.3.70`).

## Done when

- [ ] `factorio-api/mod/factogent-api/production_stats.lua` implements `get_production_stats` using dot-calls on `LuaFlowStatistics`, supports `window` (`5s`/`1m`/`10m`/`1h`), `surface` (`all` or named), `name`/`type`/`prefix`, `include_zero`, pagination, and multi-surface + quality-aware aggregation without spawning the agent character.
- [ ] `control.lua` registers `get_production_stats`; `info.json` bumped to `0.3.70`; `mcp_constants.py` `SERVER_INFO.version` bumped to `0.3.69`.
- [ ] `get_production_stats(type="tool")` returns per-second production & consumption rates (`produced_per_sec`, `consumed_per_sec`) and cumulative totals (`produced_total`, `consumed_total`) for active science packs.
- [ ] Offline CI green (`.github/workflows/ci.yml` + `.github/workflows/pr-contract.yml` size/line checks).
- [ ] Live gate (`FACTOGENT_LIVE=1` local): `test_live.py` passes against a restarted Factorio server running mod `0.3.70`.
- [ ] Docs (`docs/factorio-api.md`, `factorio-mcp/README.md`) and Player skills (`player/instructions.md`, `skill-library/lab-research-automation/SKILL.md`, `skill-library/science-pack-crafting/SKILL.md`) updated in sync.
- [ ] PR reviewed by a different agent; **agents do not merge**.

## Risks / open questions

- **Quality iteration performance:** iterating `input_quality_counts` / `output_quality_counts` per surface and collecting only present `(item, quality)` pairs avoids `O(items × qualities)` calls on every request. Verify in live test that `input_quality_counts` / `output_quality_counts` exist on Factorio 2.1.27 (fallback cleanly to normal-quality string ID if nil on a base-only save without quality mod).
- **Empty `window` at save start:** `get_flow_count` on a brand-new save returns `0.0` (not nil/error); keep `0` safe and deterministic.
- **Factorio restart required after merge:** mod version bumps to `0.3.70`; operators must restart Factorio and sync `mods/` before live verification or QA runs.
- **PR size & line length:** keep added Lua/Python lines ≤80 chars where practical (`scripts/check_pr_contract.py lines`) and total churn well under 1000 lines.
