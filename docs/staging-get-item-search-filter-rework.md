# Staging: #731 `get_item` search & filtering rework (`query`, AND `filter`, batch `name`, compact browse)

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/get-item-search-filter-rework.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #808 SIGNOFF; implemented per plan `docs/plans/731-get-item-search-filter-rework.md`)

1. **`prefix` removed, `query` replaces it** (consultant decision on #731). `query` is a
   case-insensitive **plain** substring match — `string.find(string.lower(iname), needle, 1, true)`;
   the fourth argument is mandatory so hyphens (`iron-ore`) are never Lua pattern modifiers.
   Unknown keys (including `prefix`) → `bad arguments` via the existing `ALLOWED_KEYS` guard.
2. **`filter` array is AND (intersection)**, not OR. Tokens: `unlocked`, `locked`,
   `placeable`, `hand-craftable`, `fuel`, plus new **`mineable`** and **`module`**.
   `mineable` uses a **direct** `prototypes.entity[iname].type == "resource"` check — NOT
   `prototype_stats.resource_mining_for_item` (#893), which returns nil for resources without a
   positive `mining_time` or with `minable == false` and would silently shrink the filter
   (vanilla ores satisfy both; divergence is edge-case resources only).
3. **Batch `name`**: string OR array (≤10, unique, non-empty). Rows come back **in requested
   order** (deterministic — the caller maps rows to its input) with a sparse `missing: [...]`
   (single spelling; omitted when empty) of names that matched nothing. `unknown item` only when
   **ALL** requested names are missing; a single-string miss keeps the old error contract.
   Exact-`name` lookups default to **full** rows (`detail=true`).
4. **New catalog selectors**: `entity_type` (`place_result.type`), `group`
   (`iproto.group.name`, pcall-guarded — Factorio 2.x userdata `__index` raises for absent
   fields), `ingredient` (reverse recipe lookup: items whose producing recipes consume that
   item/fluid ingredient name). OR within each key, AND across keys. `type` kept for
   backward compat. At least one selector remains required (no full-catalog dump).
5. **Compact browse rows** (`detail=false`, the browse/search default): omit
   `collision_box` / `selection_box` / `orientation` / `place_cost` / `move_speed` / full
   `recipes[]`; keep `name`/`type`/`group`/`stack_size`, unlock flags, `place_result` +
   `place_result_type`, `tile_width`/`tile_height`, sparse `fuel`/`machine_stats`/`module`/
   `mining` (#893 block kept), and the new **`recipe_count`** hint so agents know whether
   producing recipes exist before a detail lookup. `detail=true` restores full rows anywhere.
   Envelope adds `detail` (always) + `query`/`entity_type`/`group`/`ingredient` echoes (when
   set); `prefix` echo dropped.
6. **Back-compat**: exact-`name` full rows keep every field the 25 unaffected skills read
   (`recipes[]`, `orientation.*`, `machine_stats`, `fuel.value_mj`, boxes, `move_speed`);
   additive/sparse fields only; no hardcoded counts.
7. **Version pins bumped (rule 9):** mod `info.json` 0.3.94 → 0.3.95 and MCP `SERVER_INFO`
   0.3.99 → 0.3.100, sequentially from `main` @ `b00de85` at implementation time (slice
   touches mod + MCP → both pins; shared pin sites only, no literals).

## Why

- Token cost: full browse rows (4-direction `orientation`, boxes, up to 8 full recipes) made
  catalog browsing expensive for play agents; compact defaults cut browse payload ~5–10x while
  exact lookups keep full fidelity.
- Intuitiveness: `query="drill"` finding `burner-mining-drill` + `electric-mining-drill` and
  `filter=["unlocked","placeable"]` meaning "unlocked placeables" matches how agents think;
  batch `name` fetches 3–5 build items in one tool call without losing the others on a typo.
- `mineable` direct check (not the #893 helper) keeps the filter honest for edge-case resources
  (plan Contract §1, auditor-verified).

## Consequences

- `prefix` is a breaking removal for `get_item` callers (consultant-mandated);
  `get_production_stats` keeps its own `prefix` (untouched, #717).
- Browse-mode row shape changes (compact default) — callers needing `recipes[]` on a browse page
  pass `detail=true` or use the exact-name step (documented in `hand-craft` SKILL.md, the only
  affected skill; the other 25 are exact-name-lookup only → full rows → unaffected).
- `mcp_actions.py` `_normalize_item_lists` needed no change (no-ops on absent keys; compact rows
  pass through; `missing` serialization covered by an offline decode test).
- Live gates for the rework (`test_get_item_search_filter_rework` + updated `prefix`→`query`
  asserts in `test_get_item_catalog`) were **pending world restart** at implement time (LAN
  world stopped per consultant stop order) — run them when the world is back.

## Files

- Mod: `factorio-api/mod/factogent-api/item.lua` (selectors, AND filters, batch name,
  compact/full row builder, `group` field), `factorio-api/mod/factogent-api/info.json` (pin).
- MCP: `factorio-mcp/mcp_constants.py` (`_ITEM_FILTER_ENUM`, `get_item` schema/description,
  `SERVER_INFO` pin), `factorio-mcp/README.md`.
- Tests: `factorio-mcp/test_offline.py` (schema + Lua static guards, compact/`missing` decode
  test, `LIVE_TEST_COUNT` 64→65), `factorio-mcp/live_tests/test_live_production.py`
  (`test_get_item_search_filter_rework` + `prefix`→`query` asserts).
- Docs/skills: `docs/factorio-api.md`, `docs/memory.md` (index row),
  `skill-library/hand-craft/SKILL.md` (compact list rows + `prefix`→`query`).