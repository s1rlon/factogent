# Plan: Encode empty observe `belt_contents` lists as `[]`

**GitHub issue:** [#592](https://github.com/s1rlon/factogent/issues/592)
**After merge:** [#1032](https://github.com/s1rlon/factogent/pull/1032) @ `c0c75834f5be5748a10ac0048c1e446c7a787c691cade274056f6f3280cbb2b2` (mod **0.3.118** / MCP **0.3.127** / Factorio **2.1.28**)

## Goal

Live Factorio MCP `observe` (and the same `belt_contents` object on `get_entity`) returns empty lane `items` and empty `total` as JSON arrays `[]`, matching the #583 contract, docs, and `belt-lanes-and-splitters`. Occupied lanes stay `{name, count}` arrays. Empty belts still emit `belt_contents` so “API present, empty” stays distinct from “not a belt”.

## Today on `main`

Verified on `c0c7583`. Issue [#592](https://github.com/s1rlon/factogent/issues/592) is still **open**. The encoding bug is still present.

| Surface | Today |
|---|---|
| [`observe_entity_detail.contents_to_items`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) (`:334-358`) | Empty contents return Lua `{}`. |
| [`belt_contents_summary`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) (`:416-465`) | Empty lanes keep that `items` table; empty belts build `total = {}`. `util.json_encode` → `helpers.table_to_json`. |
| `observe` / `get_entity` | Both reach this summary through `observe_common.entity_row` → `observe_entity_detail.enrich` (`observe_common.lua:459`, `get_entity.lua:149`). Charted fog still omits the field. |
| [`decode_action_result`](../../factorio-mcp/mcp_actions.py) (`:380-427`) | Normalizes top-level observe lists and `trace_network` `contents.total`, **not** nested `entities[].belt_contents.lanes[].items` / `.total`, and **not** top-level `get_entity.belt_contents`. |
| Live [`test_observe_belt_contents_lanes`](../../factorio-mcp/live_tests/test_live_building.py) (`:886-1010`) | Seeds iron on the left lane, then uses `right.get("items") or []` and `bc.get("total") or []`. In Python `{}` is falsy, so those asserts **pass on the bug**. The test never observes an empty belt. |
| [`world-state` `_normalize_list`](../../world-state/parse.py) (`:85-91`) | Already maps empty Lua `{}` to `[]`. A canned empty-belt payload with `"items": {}` / `"total": {}` parses. The Issue’s “parser rejects `{}`” bullet is **stale** on current `main`. The remaining player bug is MCP JSON still showing objects. |
| `viewport_entities` | Omits `belt_contents` when the belt is empty (`viewport_entities.lua:42-73`). Different compact shape; not this Issue. |
| Skills | `belt-lanes-and-splitters` already says empty lane → `items: []`. |

Issue repro (empty `transport-belt`, then read `lanes[].items` and `total`) still matches this code path. Non-empty occupancy still encodes as arrays.

### Engine facts

- [`LuaHelpers.table_to_json`](https://lua-api.factorio.com/latest/classes/LuaHelpers.html#table_to_json) (`runtime-api.json` **2.1.28**): “Convert a table to a JSON string”. The official page does **not** document empty-array encoding. Live Issue evidence plus every existing MCP normalizer in this repo show that an empty Lua table becomes JSON `{}`.
- [`LuaEntity.get_max_transport_line_index`](https://lua-api.factorio.com/latest/classes/LuaEntity.html) / [`get_transport_line`](https://lua-api.factorio.com/latest/classes/LuaEntity.html) and [`LuaTransportLine.get_contents`](https://lua-api.factorio.com/latest/classes/LuaTransportLine.html): counts on a line as `ItemWithQualityCount[]`. #583 already aggregates those rows by name.

Do **not** add a custom Lua JSON writer in this slice. Empty-array `[]` on the player-facing MCP payload is the same decoder pattern as `get_inventory`, `get_craft_queue`, and `trace_network` `contents.total`.

## Contract (binding)

After MCP decode, every present `belt_contents` object on `observe` entity rows and on `get_entity` has:

```json
"belt_contents": {
  "lanes": [
    {"index": 1, "side": "left", "items": []},
    {"index": 2, "side": "right", "items": []}
  ],
  "total": []
}
```

when the belt is empty, and the same keys with `{name, count}` rows when occupied. One empty lane beside an occupied lane keeps `items: []` on the empty lane.

Rules:

1. Normalize only empty objects `{}` on those list fields to `[]`. Non-empty arrays stay arrays. Do not invent contents.
2. Cover **observe** `entities[].belt_contents` and **get_entity** top-level `belt_contents` in `decode_action_result` (shared helper). No-op when the field is absent (non-belt, ghost, charted fog).
3. Leave Lua aggregation, omit rules, FoW, and `observe_counts` unchanged.
4. Raw RCON `factogent.observe` may still show Lua `{}` for empty lists, same as raw inventory `items` before MCP decode. Player / QA consume MCP.
5. Do not omit empty `items` / `total`; #583 requires the empty arrays.

## In scope

One `fix:` PR, well under 400 net lines.

- **MCP:** `_normalize_belt_contents` (or equivalent) in `factorio-mcp/mcp_actions.py`; call it from `decode_action_result` for each observe entity row and for a top-level `get_entity` object. Bump `SERVER_INFO` **0.3.127 → 0.3.128**. Read the pin from `main` at implement time and bump +1.
- **Mod pin:** Lua runtime unchanged, so **no** `info.json` bump unless the implementor must touch the mod package. If a Lua comment is added, bump mod +1 as well and keep pins sequential from `main`.
- **Tests:** offline decoder cases for empty `{}` → `[]` on observe + get_entity canned payloads; keep occupied arrays unchanged. Extend `test_observe_belt_contents_lanes` (do **not** add a live method): observe the placed belt **before** seeding items; `assertIsInstance(..., list)` on each lane `items` and on `total`; empty lists equal `[]`. Replace the `or []` empty-lane / occupied-total checks with the same list-type asserts. `LIVE_TEST_COUNT` stays **91**.
- **world-state:** add a parse fixture that feeds Lua-style `"items": {}` / `"total": {}` and expects empty tuples, so the already-working `_normalize_list` path cannot regress. Parser logic stays as-is.
- **Docs / tool text:** touch-list below.
- **Player skills:** N/A (below).

Why one PR: one decoder helper, two MCP surfaces that already share `belt_contents_summary`, tests that currently hide the bug, and a short docs honesty line. No new tool.

## Out of scope

- [#804](https://github.com/s1rlon/factogent/issues/804) drill `place_preview` drop-tile resource.
- [#967](https://github.com/s1rlon/factogent/issues/967) insert/take live tests that skip.
- [#1033](https://github.com/s1rlon/factogent/issues/1033) `mine` / `rotate` / `flip` uncharted fog leak.
- [#1034](https://github.com/s1rlon/factogent/issues/1034) `test_trace_network_belt_section` vs long-fog corridor.
- Custom Lua JSON encoder, or rewriting `helpers.table_to_json` globally for every empty table in the mod.
- `viewport_entities` / `run-monitor` compact totals (empty belts already omit the field).
- `trace_network` `contents.total` (already normalized in `decode_action_result`).
- #583 Options B / C / E, quality-aware dumps, writing items onto belts.
- Changing FoW omit rules, lane `side` labels, or `observe_counts`.

## Player skills

**N/A.** The slice makes MCP `observe` / `get_entity` match the contract skills already teach. `skill-library/belt-lanes-and-splitters/SKILL.md` already says empty lane → `items: []`. `machine-to-machine-feed` and `inserter-mechanics` already point at observe `belt_contents`. No new skill IDs, no allowlist / README catalog change. How-only and surface-agnostic stay as they are.

## Docs touch-list

Implement PR updates:

- `docs/factorio-api.md` — observe `belt_contents` sentence already says empty lanes keep `items: []` and empty belts keep empty `total`; add that MCP decode turns Lua empty `{}` into those arrays (same class as inventory `items`). Mention `get_entity` visible `belt_contents` uses the same shape.
- `factorio-mcp/README.md` — `observe` and `get_entity` rows: empty `lanes[].items` / `total` are arrays.
- `world-state/README.md` — keep “Empty Lua `{}` list fields normalize to `()`”; no contract change beyond the new fixture.
- `factorio-mcp/mcp_constants.py` observe (and `get_entity` if it names `belt_contents`) description: empty lists are arrays after decode. Optional one clause; do not grow the tool blurb.

No `docs/architecture.md` change. No staging file required beyond the Decision block below.

## Steps

1. Land this plan file (`docs:` plan PR). Label #592 `active-plan` and set Status `Todo` when writes work. Hand to the auditor. **No feature coding** in the planning session.
2. After auditor **`Plan signoff: SIGNOFF`**, implementor branches from tip `main`.
3. Add the live empty-belt asserts first and keep the failing MCP JSON (`items` / `total` as objects, or list-type fail) for the feature PR.
4. Implement MCP nested normalize; offline decoder tests; world-state `{}` fixture; docs / tool text; MCP pin.
5. Restart Factorio only if the mod package changed (mods do not hot-reload). Always start a fresh MCP process. `ping` versions, then re-run the extended live belt test.
6. Open a small `fix:` PR referencing #592. Different-agent review. Consultant merges. Do not merge from this role.

## Done when

- [ ] MCP `observe` on an empty live `transport-belt` returns `belt_contents.lanes[].items` and `total` as JSON arrays `[]`, not `{}`.
- [ ] A lane with items still returns `{name, count}` arrays; the other lane is `items: []`.
- [ ] MCP `get_entity` on that same visible belt uses the same empty-array shape.
- [ ] Charted-fog / ghost / non-belt rows still omit `belt_contents`.
- [ ] Offline decoder test covers canned Lua `{}` payloads; world-state fixture parses those objects.
- [ ] Live test asserts list types (no `or []` mask) on empty and occupied belts. `LIVE_TEST_COUNT` unchanged at 91.
- [ ] Offline CI green (prefer CI over hand-rerun discovers).
- [ ] Docs / README / MCP pin updated. Player skills remain N/A as justified above.
- [ ] Auditor **`SIGNOFF`** consumed before coding. Agents do not merge.

## Risks / open questions

- **Raw RCON still `{}`.** Acceptable: player contract is MCP, matching inventory. Document that split; do not “fix” it with a Lua encoder here.
- **Live test currently hides the bug.** The `or []` asserts must become `isinstance(..., list)` or the slice can ship without proof.
- **world-state already accepts `{}`.** Keep the parser; add the fixture. Do not treat a world-state rewrite as the player fix.
- **Issue Status `Todo` / `active-plan`:** Cloud may lack Projects or label write. If those writes fail, the plan PR is still the deliverable; PM/consultant can flip the Issue.
- **Open audit Issues** #1033 / #1034 and bugs #804 / #967 stay separate slices.

## Durable why (staged for PM backport)

**Decision:** Empty observe / get_entity `belt_contents` lists stay in the payload; MCP `decode_action_result` normalizes Lua `{}` to `[]`. No custom Lua JSON encoder.  
**Why:** `helpers.table_to_json` encodes empty Lua tables as objects. #583 requires empty arrays so agents can tell an empty lane from a missing field. The repo already uses MCP normalize for the same engine encoding on inventories, craft queue, and `trace_network` totals.  
**Consequences:** Player MCP JSON matches skills and docs. Raw RCON may still show `{}`. world-state already accepts those objects. #804 / #967 / #1033 / #1034 stay out of this slice.

## Related

- Parent feature: [#583](https://github.com/s1rlon/factogent/issues/583) / plan [`583-observe-belt-contents.md`](583-observe-belt-contents.md) / [`staging-observe-belt-contents.md`](../staging-observe-belt-contents.md)
- Same empty-table class: [`105-get-inventory-tool.md`](105-get-inventory-tool.md), [`106-mcp-get-craft-queue.md`](106-mcp-get-craft-queue.md), #786 `trace_network` `contents.total`
- #732 omitted empty `belt_neighbours` sides specifically to avoid this `{}` vs `[]` trap; `belt_contents` cannot omit empty lanes
