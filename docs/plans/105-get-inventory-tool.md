# Plan: MCP tool `get_inventory` (full payload)

**GitHub issue:** [#105](https://github.com/s1rlon/factogent/issues/105)
**After merge:** [#110](https://github.com/s1rlon/factogent/pull/110) @ `2d11eb5` (tree includes sibling [#106](https://github.com/s1rlon/factogent/issues/106) `get_craft_queue`, shipped in [#115](https://github.com/s1rlon/factogent/pull/115) as mod **0.3.4**). Amended for audit [#143](https://github.com/s1rlon/factogent/issues/143) / [#144](https://github.com/s1rlon/factogent/issues/144) (signoff [#145](https://github.com/s1rlon/factogent/issues/145) REQUEST CHANGES). **Enables** [#10](https://github.com/s1rlon/factogent/issues/10).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Add one read-only Factorio MCP tool, **`get_inventory`**, that returns the **complete** contents of every player-equivalent inventory on the mod-managed AI character (main, guns, ammo, armor, trash), with **no `INV_CAP` / top-N truncation** and a per-inventory completeness proof (`distinct` + `count`) that tests can check. It never spawns the character. `get_state.agent.inventory` keeps its capped top-20 main-only snippet for compact polling; the docs say to use `get_inventory` whenever the full contents matter.

Done means: `tools/list` shows `get_inventory` (`readOnlyHint: true`); the mod remote `factogent.get_inventory` returns the contract below; the MCP decoder rejects a payload whose rows do not match its completeness proof; offline tests fail if rows are dropped or capped; live tests prove more than 20 distinct stacks round-trip and that gun/ammo slots are visible. **Agents do not merge.**

## Today on `main` (`2d11eb5`)

| Piece | Behavior |
|---|---|
| Mod version ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.4** (bumped by #115 for `get_craft_queue`); `factorio-mcp/test_offline.py` asserts `0.3.4`; `docs/factorio-api.md` and `factorio-mcp/README.md` carry `v0.3.4` markers |
| MCP tools ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | eight, in order `ping, get_state, observe, place, mine, craft, move, get_craft_queue`; `SERVER_INFO` **0.3.1** (#115 did not bump it); `SERVER_INSTRUCTIONS` read list `ping, get_state, observe, get_craft_queue`; README says "Eight tools" |
| `agent.inventory_summary` ([`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua)) | main inventory only, sorted by count, cut at `util.INV_CAP = 20`; used by `get_state.agent.inventory` and write-tool results |
| Gun / ammo slots | invisible to MCP; [`factorio-mcp/test_live.py`](../../factorio-mcp/test_live.py) reads them with a raw-RCON helper (`_gun_ammo_counts`) |
| `agent.find_agent_character(surface, force)` | lookup by `storage.agent_character_unit_number`; the stored surface wins over the passed one; never spawns (use this, **not** `ensure`) |
| Full-read precedent ([`craft_queue.lua`](../../factorio-api/mod/factogent-api/craft_queue.lua)) | `surface = game.surfaces["nauvis"] or game.surfaces[1]`, `force = game.forces["player"]`; either missing or no character → `util.err_result("no agent character")` |
| MCP decode ([`mcp_actions.py`](../../factorio-mcp/mcp_actions.py)) | shared `_parse_ok_envelope(raw)`; tool-specific `decode_craft_queue_result` (`{}`→`[]`, rejects `len(items) != entries` with `ERR_QUEUE_INCOMPLETE`); `call_craft_queue_tool()` wraps `remote_call` + that decoder |
| MCP routing ([`server.py`](../../factorio-mcp/server.py)) | `ping`/`get_state` → `call_tool`; explicit `if name == "get_craft_queue"` → `call_craft_queue_tool()`; `ACTION_TOOLS` → `call_action_tool`. Underscore aliases (`_decode_craft_queue_result`, …) for offline tests |
| RCON client ([`rcon_client.py`](../../factorio-api/rcon_client.py)) | reads length-prefixed packets of any size and drains continuation packets, so multi-KB replies already work |

## Contract (binding for implementor)

Mod remote: `remote.call("factogent", "get_inventory")` — **zero arguments**. Surface / force lookup copies `craft_queue.lua`: `game.surfaces["nauvis"] or game.surfaces[1]` and `game.forces["player"]`, then `agent.find_agent_character(surface, force)` (the stored surface already wins inside it). Missing surface, force, or character → `no agent character`.

Success:

```json
{
  "ok": true,
  "unit_number": 42,
  "tick": 12345,
  "inventories": {
    "main":  {"slots": 80, "free_slots": 75, "distinct": 4, "count": 20,
              "items": [{"name": "burner-mining-drill", "count": 1}, {"name": "iron-plate", "count": 8}, "..."]},
    "guns":  {"slots": 3, "free_slots": 2, "distinct": 1, "count": 1,  "items": [{"name": "pistol", "count": 1}]},
    "ammo":  {"slots": 3, "free_slots": 2, "distinct": 1, "count": 10, "items": [{"name": "firearm-magazine", "count": 10}]},
    "armor": {"slots": 1, "free_slots": 1, "distinct": 0, "count": 0,  "items": []},
    "trash": {"slots": 0, "free_slots": 0, "distinct": 0, "count": 0,  "items": []}
  }
}
```

- **Inventory set:** `main` = `defines.inventory.character_main`, `guns` = `character_guns`, `ammo` = `character_ammo`, `armor` = `character_armor`, `trash` = `character_trash`. All five keys are **always present**. If `get_inventory(...)` returns `nil` (for example trash before logistics research), emit `slots=0, free_slots=0, distinct=0, count=0, items=[]`.
- **`items`:** one row per (name, quality) from `LuaInventory.get_contents()`, **every** row, sorted by `name` then `quality` for deterministic output. Add a `quality` field only when it is not `"normal"`. No cap constant may be read on this path.
- **Completeness proof:** `distinct` = number of rows emitted; `count` = `LuaInventory.get_item_count()` (the engine's total, computed separately from the rows). The **MCP decoder enforces it** (like `decode_craft_queue_result` does for `entries`): for each of the five keys it requires `len(items) == distinct` and `sum(items[].count) == count`.
- **`slots` / `free_slots`:** `#inv` and `inv.count_empty_stacks()`, so the player can plan pickups.
- **Empty `items`:** Lua `helpers.table_to_json` encodes an empty table as `{}`. The MCP decoder **normalizes `{}` → `[]`** for every `items` so clients always see a list.
- **Incomplete payload:** missing `inventories`, any of the five keys missing, `items` not a list after normalization, non-integer `distinct` / `count`, or either equality failing → MCP `isError` with fixed text **`inventory incomplete`** (new `ERR_INVENTORY_INCOMPLETE`). Never pass a partial payload through.
- **Missing character:** `{"ok": false, "error": "no agent character"}` → MCP `isError` with text `no agent character`. **Never spawn** (no `ensure_agent_character` call).
- **Lua error:** wrap in `pcall` in `control.lua` like the other handlers, but return `{"ok": false, "error": "inventory error"}` (there are no arguments, so `bad arguments` would mislead).

Out of the contract: armor **equipment grid** contents, `cursor_stack` (the mod never uses it), `character_vehicle`, per-slot indices / gun↔ammo pairing. These are documented as not included.

**Size:** naturally bounded by slot counts (worst case ~80 main + 10 small slots, a few KB). This satisfies the architecture rule "outputs compact and bounded" without an artificial cap.

## In scope

- **`factorio-api/mod/factogent-api/inventory.lua`** (new domain module, ~50 lines): `inventory.run()` resolves surface / force exactly like `craft_queue.run()`, then builds the payload above from `agent.find_agent_character`; one local helper `full_contents(inv)` returns `{slots, free_slots, distinct, count, items}`. Keep `agent.inventory_summary` unchanged (still capped for `get_state` / write results).
- **`control.lua`:** register `get_inventory = function() ... pcall(inventory.run) ... end` beside `get_craft_queue` (~8 lines).
- **Mod version:** `info.json` **0.3.4 → 0.3.5** (new remote function; 0.3.4 is already `get_craft_queue`).
- **`factorio-mcp/`:**
  - `mcp_constants.py`: add `get_inventory` to `TOOLS` **right after `get_state`** (empty `inputSchema` with `additionalProperties: false`, `readOnlyHint: true`, description says full/uncapped, all five inventories, no spawn). Add `get_inventory` to the `SERVER_INSTRUCTIONS` read list alongside `get_craft_queue`, plus a "prefer `get_inventory` over the capped `get_state.agent.inventory`" clause. Add `ERR_INVENTORY_INCOMPLETE = "inventory incomplete"`. Bump `SERVER_INFO` version **0.3.1 → 0.3.2** (#89 precedent of bumping on a new tool; also covers #115, which added a tool without a bump).
  - `mcp_actions.py`: add **`decode_inventory_result(raw)`** built on the existing `_parse_ok_envelope` (per inventory: `{}`→`[]`, then the Contract's completeness checks → `ERR_INVENTORY_INCOMPLETE`) and **`call_inventory_tool()`** (`remote_call("get_inventory")` + that decoder, same exception mapping as `call_craft_queue_tool`). Export both in `__all__`. Do **not** add a generic helper and do **not** touch `decode_craft_queue_result` / `call_craft_queue_tool`.
  - `server.py`: explicit `if name == "get_inventory": return ... call_inventory_tool()` branch beside the `get_craft_queue` branch; underscore aliases `_decode_inventory_result` / `_call_inventory_tool` for offline tests; import `ERR_INVENTORY_INCOMPLETE`; module docstring tool list becomes `ping, get_state, get_inventory, observe, place, mine, craft, move, get_craft_queue`.
- **Tests:**
  - **Offline ([`factorio-mcp/test_offline.py`](../../factorio-mcp/test_offline.py)):** the existing tool-list assertion (and its comment) becomes `ping, get_state, get_inventory, observe, place, mine, craft, move, get_craft_queue`; `get_inventory` is `readOnlyHint: true` with empty `properties` and `additionalProperties: false`. Closed port → `rcon unreachable`, password sentinel never leaks (mirror `test_get_craft_queue_closed_port_hides_sentinel`). **Decoder unit test** (mirror `test_craft_queue_decoder_unit`, via `mod._decode_inventory_result`): a synthetic payload of **≥ 60 distinct main rows** plus gun/ammo rows (≥ 4096 bytes) survives with every row; `{}` items become `[]`; **mismatch → `isError` `inventory incomplete`** for each of: one row dropped (`len != distinct`), one count off (`sum != count`), one of the five keys missing; `ok=false` → `isError` `no agent character`. **Lua source guard:** `inventory.lua` does not reference `INV_CAP` / `QUEUE_CAP`, calls `find_agent_character`, never `ensure_agent_character`; `control.lua` registers `get_inventory`. Update the existing version assertion in `test_create_only_starter_contract_in_agent_lua` from `0.3.4` to **`0.3.5`**.
  - **Live (`FACTOGENT_LIVE=1`, [`factorio-mcp/test_live.py`](../../factorio-mcp/test_live.py)):** (a) after `_force_recreate_agent_character()` + one `move`, `get_inventory` shows the #102 starters in the right inventories (`pistol` in `guns`, `firearm-magazine` in `ammo`, burner drill / furnace / iron plate in `main`), cross-checked against the existing `_gun_ammo_counts()` RCON helper. (b) **> 20 distinct** proof: test-only RCON fixture inserts 25 distinct common item names into main, `get_inventory` must return all of them with counts equal to RCON `get_item_count(name)`, and `main.count` equal to RCON `get_item_count()`; the fixture removes exactly what it inserted in `finally`. (c) Missing character: destroy + clear unit via the existing helper, `get_inventory` → `isError` `no agent character`, and `storage.agent_character_unit_number` is still `nil` afterwards (no spawn). Map-tolerant; never Cloud Factorio MCP / private RCON leak.
- **Docs:**
  - `docs/factorio-api.md`: every `v0.3.4` marker → **`v0.3.5`** (Remote API heading, `get_state` `agent` paragraph, Argument-carrying calls heading, Agent character paragraph); zero-arg table row for `factogent.get_inventory`; contract paragraph incl. full-vs-capped vs `get_state.agent.inventory`, beside the `get_craft_queue` paragraph.
  - `factorio-mcp/README.md`: "Eight tools" → **"Nine tools"** (list `get_inventory` after `get_state`); Tools table row; readOnly list `ping / get_state / get_inventory / observe / get_craft_queue`; "Full vs capped inventory" note like the craft-queue one; error rows `inventory incomplete` and `no agent character` for `get_inventory`; "`factogent-api` v0.3.4" → **v0.3.5**.
  - `player/instructions.md`: today's tools list; use `get_inventory` before place/craft/fuel decisions, `get_state` for position/progress polls.
  - `docs/architecture.md`: current-tools sentence only (the full-payload carve-out already names `get_inventory`; drop its "later").
- **Why one reviewable PR:** one new Lua module + one remote registration + one MCP tool/decoder/route + tests + doc lines. Expected **≈ 300–400 lines net** (≤ ~140 production, rest tests/docs). No persistence changes, no write paths.

## Out of scope

- Refactoring the shipped [#106](https://github.com/s1rlon/factogent/issues/106) `get_craft_queue` decoder / route into a shared read helper (not needed; both tools follow the same pattern side by side).
- Changing or uncapping `get_state.agent.inventory` / write-tool `inventory` snippets (`INV_CAP` stays).
- Freeplay grant ([#102](https://github.com/s1rlon/factogent/issues/102), shipped) and burner skills ([#10](https://github.com/s1rlon/factogent/issues/10)).
- Armor equipment grid, cursor stack, vehicle inventory, per-slot layout, gun/ammo pairing, selected gun ([#97](https://github.com/s1rlon/factogent/issues/97) combat territory).
- Inventory writes (transfer, equip, sort, trash requests), force-bank inventories, free items in gameplay paths.
- Migrating the #102 live test off `_gun_ammo_counts` (optional cleanup later).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `inventory.lua` with `inventory.run()` per the Contract (`craft_queue.lua` surface/force lookup, find-only, five inventories, sorted rows, `distinct` / `count` / `slots` / `free_slots`, `quality` only when not normal). No cap constants.
3. Register `get_inventory` in `control.lua` (`pcall`, error → `inventory error`); bump `info.json` **0.3.4 → 0.3.5**.
4. MCP: tool entry after `get_state`; `ERR_INVENTORY_INCOMPLETE`; `decode_inventory_result` + `call_inventory_tool` in `mcp_actions.py` on `_parse_ok_envelope`; explicit `get_inventory` branch + aliases in `server.py`; `SERVER_INSTRUCTIONS` + `SERVER_INFO` **0.3.2**.
5. Offline tests (`factorio-mcp/test_offline.py`): nine-tool list / annotations, closed-port no-leak, decoder unit test (≥ 60-row payload, `{}`→`[]`, three mismatch → `inventory incomplete` cases, `ok=false` mapping), Lua source guards, version assert **0.3.5**.
6. Live tests (`factorio-mcp/test_live.py`): starters by inventory, > 20 distinct round-trip with exact counts + fixture cleanup, missing-character no-spawn.
7. Docs: `docs/factorio-api.md` (all markers **v0.3.5**), `factorio-mcp/README.md` (nine tools, **v0.3.5**), `player/instructions.md`, `docs/architecture.md`.
8. Open a small `feat:` PR referencing #105. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `tools/list` is exactly `ping, get_state, get_inventory, observe, place, mine, craft, move, get_craft_queue`; `get_inventory` is `readOnlyHint: true` with no args; `tools/call` routes it via the explicit `server.py` branch.
- [ ] Mod `factogent.get_inventory` returns all five inventories (`main`, `guns`, `ammo`, `armor`, `trash`) with every (name, quality) row; no `INV_CAP` / top-N anywhere on this path.
- [ ] Each inventory carries `slots`, `free_slots`, `distinct`, `count`; the MCP decoder (`decode_inventory_result` on `_parse_ok_envelope`) enforces `len(items) == distinct`, `sum(counts) == count`, and all five keys, returning `isError` `inventory incomplete` otherwise; empty `items` reach the client as `[]`.
- [ ] Missing character → `isError` `no agent character`; no spawn (find-only, proven live).
- [ ] `info.json` **0.3.5**; offline version assert **0.3.5**; every `docs/factorio-api.md` version marker and the `factorio-mcp/README.md` "`factogent-api`" marker read **v0.3.5**; `SERVER_INFO` **0.3.2**; README says **nine** tools.
- [ ] Offline test fails if any row is dropped or capped (≥ 60-row payload) and covers the three mismatch → `inventory incomplete` cases; live test proves > 20 distinct stacks with exact counts and gun/ammo visibility; fixture cleans up.
- [ ] Docs list the tool, state full (`get_inventory`) vs capped (`get_state.agent.inventory`, top-20 main only), which inventories, empty / missing-character / incomplete behavior, and when to prefer each.
- [ ] `get_state` / write-tool snippets unchanged; shipped `get_craft_queue` code untouched apart from shared lists (tool order, docs, instructions); no Cloud Factorio MCP / RCON leak; feature PR ≪ 500 lines net; conventional commits; agents do not merge.

## Follow-ups

- [#10](https://github.com/s1rlon/factogent/issues/10) burner skills consume `get_inventory`.
- Optional: per-slot layout / gun↔ammo pairing when combat ([#97](https://github.com/s1rlon/factogent/issues/97)) needs it; armor grid read when personal roboport matters.

## Durable why (staged for PM backport)

- **Decision:** `get_inventory` is a dedicated zero-arg, read-only MCP tool returning **all** stacks of the five player-equivalent character inventories, with a per-inventory completeness proof (`distinct` = rows, `count` = engine `get_item_count()`). The `get_state` snippet stays capped for compact polling.
- **Why:** consultant: a top-20 main-only snippet is useless for play (hides low-count items and the gun/ammo slots granted by #102). Slot counts already bound the payload, so a cap adds risk without saving meaningful size. An engine-computed `count` makes silent truncation detectable, and the MCP decoder rejects it, matching how shipped #106 enforces `entries`.
- **Consequences:** coarse full reads with an MCP-side completeness check are the pattern for player-facing state tools (#106 set it; #105 follows it with its own decoder rather than a generic helper). Equipment grid / cursor / vehicle stay outside the contract until a slice needs them. The mod version moves to 0.3.5.

## Risks / open questions

- **Empty-table JSON:** `helpers.table_to_json({})` yields `{}`; the MCP normalization (and its offline test) is required, not optional. Normalize before the `len(items) == distinct` check so an empty inventory does not trip `inventory incomplete`.
- **Version collision:** if another mod-touching PR merges first, re-check `info.json` and bump from whatever `main` has; never ship a new remote under an unchanged version.
- **`get_contents()` shape:** Factorio 2.x returns `{name, count, quality}` rows; the implementor must not use the 1.x name→count map shape. The live test catches a mismatch.
- **Trash inventory:** may be absent or 0 slots before research; the contract's zero-shape covers it, and the live test must not assume trash slots exist.
- **Live fixture inserts items:** test-only setup via raw RCON (like the existing `_force_recreate_agent_character`), never a gameplay path. It must remove what it inserted; if main is too full to insert 25 types, recreate the character first.
- **Reply size:** a full main is a few KB; the RCON client already handles multi-packet / large replies. The live > 20 test exercises this.
- **Board:** #105 has no `active-plan` / `parallel` label yet (#145 board note) — **PM** labels it. Cloud tokens lack Projects write — **PM/consultant** set #105 Status to `Todo`.
