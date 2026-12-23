# Staging: #842 `get_item` recipe rows carry `crafted_in` (Factoriopedia "Made in" parity)

> **PM backport note:** backport this decision into `default` / `factogent`
> `decisions/` (suggest `decisions/get-item-crafted-in.md`) on the next local
> PM session. Cloud delivery agents stay git-only and never tunnel LAN
> `ai-memory`.

## Decision (plan PR #843 round-2 SIGNOFF 2026-12-23; implemented per plan)

1. **Shared cached helper `prototype_stats.crafters_for_recipe(rproto)`.**
   Lazily builds a module-local `category -> sorted [entity_name, …]` index
   once per Lua VM load by scanning `prototypes.entity` (same immutable-
   prototype precedent as `build_resource_product_index`). Skips
   `type == "character"` (hand crafting is already surfaced via
   `hand_craftable`) and hidden / unplaceable internals: requires
   `not eproto.hidden` AND a non-empty `items_to_place_this`, so internal /
   enemy prototypes never pollute `crafted_in`. `crafting_categories` is a
   `dictionary[string → true]` (value meaningless, lookup-only — official
   2.1.25 runtime-api JSON); entries with `enabled == true` append the
   entity name. All entity-side reads stay pcall-guarded via `read()`.

2. **Categories-based derivation — real 2.1 fields only (#806 trap guard).**
   The recipe side iterates `rproto.categories` (array[string]; already the
   FULL category list incl. Space Age multi-category recipes) and returns
   the deduplicated, alphabetically sorted union of crafters, `nil` when
   empty. It **never** reads the removed 1.1 singular `rproto.category` nor
   `rproto.additional_categories` (never a member — both confirmed absent
   from the cached official 2.1.25 runtime-api JSON; repo SoT:
   `docs/factorio-lua-api.md` gotchas + `item.lua` `primary_recipe_category`
   already iterate `categories`). pcall guards remain for entity-side reads
   ONLY — a fabricated field read under pcall fails silently (empty set →
   dead field while offline guards "pass"), so the recipe-side derivation
   reads real fields with no fallback path. Banned-name discipline (#904):
   `recipe_of` stays out (offline guard asserts).

3. **Sparse wiring on full rows only (`item.lua` `recipe_payload_rows`).**
   `row.crafted_in` attaches right after the `row.energy` anchor, omitted
   when empty. Compact browse rows carry `recipe_count` only (no
   `recipes[]`), so zero compact bloat. **Fluid rows inherit automatically
   (#807/#902):** `build_fluid_row` calls the SAME `recipe_payload_rows`,
   so fluid producing recipes (e.g. petroleum-gas → basic/advanced-oil-
   processing) carry `crafted_in` with no extra wiring. **Bounded:**
   `RECIPES_CAP = 8` caps recipe rows per item — at most 8 `crafted_in`
   arrays attach per full row.

4. **Version pins re-sequenced (rule 9).** Branched from post-#907 main
   `2ea790c` (mod 0.3.100 / MCP 0.3.105): mod **0.3.101**, MCP **0.3.106**,
   sequential from main at implement time; tags `factogent-api-v0.3.101` /
   `v0.3.106` re-verified absent, no open PR claims them. `LIVE_TEST_COUNT`
   read from file at implement time: **69 → 70** (one new live test,
   `test_get_item_crafted_in`).

5. **Player skills: N/A (plan gate, audit-justified).** `crafted_in` is a
   purely additive/informational field on `recipes[]` — back-compat
   superset; every skill/test consuming `recipes[]` keeps working unchanged.
   No skill encodes a `machine_stats.crafting_categories` cross-query
   workaround (grep empty — verified by the auditor), so nothing to replace.
   Future adoption (e.g. pointing skill guidance at `crafted_in`) is a
   separate skills PR. No allowlist/README tool-count change (#907 added no
   new tool; this slice adds none — "Thirty-three tools" stands).

## Why

- `get_item` recipe rows only returned the internal `category` string; the
  agent had to guess or cross-query `machine_stats.crafting_categories`
  across buildings to know WHICH machines craft a recipe. Factorio's own UI
  answers this directly ("Made in: …"; engine `always_show_made_in` is the
  tooltip flag — cited only to justify the parity goal).
- One shared cached index keeps the per-row cost O(categories) after first
  call; prototypes are immutable during a running save.

## Consequences

- Full item rows AND full fluid rows gain sparse `crafted_in` (omitted when
  empty); compact rows and all other payloads unchanged.
- Live gates (`test_get_item_crafted_in`: iron-plate / iron-gear-wheel /
  processing-unit / plastic-bar + petroleum-gas fluid inheritance + dead-
  field non-empty assertions) deferred — LAN world stopped at implement
  time; run at next world restart.
- Out of scope (plan): unlock-state filtering (Factoriopedia shows all
  crafters regardless of unlock); `character` in `crafted_in`.

## Files

- Mod: `factorio-api/mod/factogent-api/prototype_stats.lua` (lazy
  `crafters_by_category` index + `crafters_for_recipe`), `item.lua`
  (`recipe_payload_rows` wiring), `info.json` (pin 0.3.100 → 0.3.101).
- MCP: `factorio-mcp/mcp_constants.py` (pin 0.3.105 → 0.3.106 + get_item
  description), `factorio-mcp/README.md` (table row + catalog paragraph).
- Tests: `factorio-mcp/test_offline.py` (static guard
  `test_get_item_crafted_in_contract`; `LIVE_TEST_COUNT` 69 → 70),
  `factorio-mcp/live_tests/test_live_production.py`
  (`test_get_item_crafted_in` — pending world restart).
- Docs: `docs/factorio-api.md` (get_item item + fluid regions),
  `docs/memory.md` (index row).