# Plan: MCP tool `get_inventory` (full payload)

**GitHub issue:** [#105](https://github.com/s1rlon/factogent/issues/105)
**After merge:** [#109](https://github.com/s1rlon/factogent/pull/109) @ `577c41f` (freeplay starters, mod **0.3.3**, [#102](https://github.com/s1rlon/factogent/issues/102)). Sibling [#106](https://github.com/s1rlon/factogent/issues/106) (`get_craft_queue`) is a **separate** PR. **Enables** [#10](https://github.com/s1rlon/factogent/issues/10).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Add one read-only Factorio MCP tool, **`get_inventory`**, that returns the **complete** contents of every player-equivalent inventory on the mod-managed AI character (main, guns, ammo, armor, trash), with **no `INV_CAP` / top-N truncation** and a per-inventory completeness proof (`distinct` + `count`) that tests can check. It never spawns the character. `get_state.agent.inventory` keeps its capped top-20 main-only snippet for compact polling; the docs say to use `get_inventory` whenever the full contents matter.

Done means: `tools/list` shows `get_inventory` (`readOnlyHint: true`); the mod remote `factogent.get_inventory` returns the contract below; offline tests fail if rows are dropped or capped; live tests prove more than 20 distinct stacks round-trip and that gun/ammo slots are visible. **Agents do not merge.**

## Today on `main` (`577c41f`)

| Piece | Behavior |
|---|---|
| `agent.inventory_summary` ([`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua)) | main inventory only, sorted by count, cut at `util.INV_CAP = 20`; used by `get_state.agent.inventory` and write-tool results |
| Gun / ammo slots | invisible to MCP; [`factorio-mcp/test_live.py`](../../factorio-mcp/test_live.py) reads them with a raw-RCON helper (`_gun_ammo_counts`) |
| `agent.find_agent_character` | lookup by `storage.agent_character_unit_number`; never spawns (use this, **not** `ensure`) |
| MCP routing ([`server.py`](../../factorio-mcp/server.py)) | `ping`/`get_state` → `call_tool` (zero-arg, raw passthrough); `ACTION_TOOLS` → `call_action_tool` (args + `{ok}` decode) |
| RCON client ([`rcon_client.py`](../../factorio-api/rcon_client.py)) | reads length-prefixed packets of any size and drains continuation packets, so multi-KB replies already work |

## Contract (binding for implementor)

Mod remote: `remote.call("factogent", "get_inventory")` — **zero arguments**. Uses `agent.find_agent_character` on the stored surface / force `player`.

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
- **Completeness proof:** `distinct` = number of rows emitted; `count` = `LuaInventory.get_item_count()` (the engine's total, computed separately from the rows). Consumers and tests assert `len(items) == distinct` and `sum(items[].count) == count`.
- **`slots` / `free_slots`:** `#inv` and `inv.count_empty_stacks()`, so the player can plan pickups.
- **Empty `items`:** Lua `helpers.table_to_json` encodes an empty table as `{}`. The MCP layer **normalizes `{}` → `[]`** for every `items` so clients always see a list.
- **Missing character:** `{"ok": false, "error": "no agent character"}` → MCP `isError` with text `no agent character`. **Never spawn** (no `ensure_agent_character` call).
- **Lua error:** wrap in `pcall` in `control.lua` like the other handlers, but return `{"ok": false, "error": "inventory error"}` (there are no arguments, so `bad arguments` would mislead).

Out of the contract: armor **equipment grid** contents, `cursor_stack` (the mod never uses it), `character_vehicle`, per-slot indices / gun↔ammo pairing. These are documented as not included.

**Size:** naturally bounded by slot counts (worst case ~80 main + 10 small slots, a few KB). This satisfies the architecture rule "outputs compact and bounded" without an artificial cap.

## In scope

- **`factorio-api/mod/factogent-api/inventory.lua`** (new domain module, ~50 lines): `inventory.run()` builds the payload above from `agent.find_agent_character`; one local helper `full_contents(inv)` returns `{slots, free_slots, distinct, count, items}`. Keep `agent.inventory_summary` unchanged (still capped for `get_state` / write results).
- **`control.lua`:** register `get_inventory = function() ... pcall(inventory.run) ... end` (~8 lines).
- **Mod version:** `info.json` **0.3.3 → 0.3.4** (new remote function).
- **`factorio-mcp/`:**
  - `mcp_constants.py`: add `get_inventory` to `TOOLS` **right after `get_state`** (empty `inputSchema` with `additionalProperties: false`, `readOnlyHint: true`, description says full/uncapped, all five inventories, no spawn); update `SERVER_INSTRUCTIONS` read list; bump `SERVER_INFO` version **0.3.1 → 0.3.2** (matches the #89 precedent of bumping on a new tool).
  - `mcp_actions.py`: add `call_read_json_tool(fn)` = `remote_call(fn)` + `decode_action_result` + `items` normalization (`{}` → `[]`). Keep it generic so #106 can reuse it without edits.
  - `server.py`: route `get_inventory` to that helper; update the module docstring tool list.
- **Tests:**
  - **Offline ([`factorio-mcp/test_offline.py`](../../factorio-mcp/test_offline.py)):** tool list order becomes `ping, get_state, get_inventory, observe, place, mine, craft, move`; `get_inventory` is `readOnlyHint: true` with no required args. Closed port → `rcon unreachable`, password sentinel never leaks. **Truncation guard:** unit-test the helper with a stubbed `remote_call` returning a synthetic payload of **≥ 60 distinct main rows** plus gun/ammo rows (≥ 4096 bytes); assert every row survives, `len(items) == distinct`, `sum == count`, and `{}` items become `[]`. `ok=false` → `isError` `no agent character`. **Lua source guard:** `inventory.lua` does not reference `INV_CAP` / `QUEUE_CAP`, calls `find_agent_character`, never `ensure_agent_character`; `control.lua` registers `get_inventory`; `info.json` is `0.3.4`. Update the existing `test_create_only_starter_contract_in_agent_lua` version assertion to `0.3.4`.
  - **Live (`FACTOGENT_LIVE=1`, [`factorio-mcp/test_live.py`](../../factorio-mcp/test_live.py)):** (a) after `_force_recreate_agent_character()` + one `move`, `get_inventory` shows the #102 starters in the right inventories (`pistol` in `guns`, `firearm-magazine` in `ammo`, burner drill / furnace / iron plate in `main`), cross-checked against the existing `_gun_ammo_counts()` RCON helper. (b) **> 20 distinct** proof: test-only RCON fixture inserts 25 distinct common item names into main, `get_inventory` must return all of them with counts equal to RCON `get_item_count(name)`, and `main.count` equal to RCON `get_item_count()`; the fixture removes exactly what it inserted in `finally`. (c) Missing character: destroy + clear unit via the existing helper, `get_inventory` → `isError` `no agent character`, and `storage.agent_character_unit_number` is still `nil` afterwards (no spawn). Map-tolerant; never Cloud Factorio MCP / private RCON leak.
- **Docs:** `docs/factorio-api.md` (Remote API heading **v0.3.4**, zero-arg table row, contract paragraph incl. full-vs-capped vs `get_state.agent.inventory`); `factorio-mcp/README.md` (tool count eight, Tools table row, readOnly list, "prefer `get_inventory` for full contents"); `player/instructions.md` (tool list; use `get_inventory` before place/craft/fuel decisions, `get_state` for position/progress polls); `docs/architecture.md` current-tools sentence.
- **Why one reviewable PR:** one new Lua module + one remote registration + one MCP tool/route/helper + tests + doc lines. Expected **≈ 250–350 lines net** (≤ ~120 production, rest tests/docs). No persistence changes, no write paths.

## Out of scope

- [#106](https://github.com/s1rlon/factogent/issues/106) `get_craft_queue` (separate plan/PR; it may reuse `call_read_json_tool`).
- Changing or uncapping `get_state.agent.inventory` / write-tool `inventory` snippets (`INV_CAP` stays).
- Freeplay grant ([#102](https://github.com/s1rlon/factogent/issues/102), shipped) and burner skills ([#10](https://github.com/s1rlon/factogent/issues/10)).
- Armor equipment grid, cursor stack, vehicle inventory, per-slot layout, gun/ammo pairing, selected gun ([#97](https://github.com/s1rlon/factogent/issues/97) combat territory).
- Inventory writes (transfer, equip, sort, trash requests), force-bank inventories, free items in gameplay paths.
- Migrating the #102 live test off `_gun_ammo_counts` (optional cleanup later).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `inventory.lua` with `inventory.run()` per the Contract (find-only, five inventories, sorted rows, `distinct` / `count` / `slots` / `free_slots`, `quality` only when not normal). No cap constants.
3. Register `get_inventory` in `control.lua` (`pcall`, error → `inventory error`); bump `info.json` to **0.3.4**.
4. MCP: tool entry after `get_state`, `call_read_json_tool` + `items` normalization in `mcp_actions.py`, route in `server.py`, `SERVER_INSTRUCTIONS` + `SERVER_INFO` **0.3.2**.
5. Offline tests (`factorio-mcp/test_offline.py`): tool list / annotations, closed-port no-leak, ≥ 60-row truncation guard, `{}`→`[]`, `ok=false` mapping, Lua source guards, `0.3.4` version asserts.
6. Live tests (`factorio-mcp/test_live.py`): starters by inventory, > 20 distinct round-trip with exact counts + fixture cleanup, missing-character no-spawn.
7. Docs: `docs/factorio-api.md` (v0.3.4), `factorio-mcp/README.md`, `player/instructions.md`, `docs/architecture.md`.
8. Open a small `feat:` PR referencing #105. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `tools/list` includes `get_inventory` right after `get_state`, `readOnlyHint: true`, no required args; `tools/call` routes it.
- [ ] Mod `factogent.get_inventory` returns all five inventories (`main`, `guns`, `ammo`, `armor`, `trash`) with every (name, quality) row; no `INV_CAP` / top-N anywhere on this path.
- [ ] Each inventory carries `slots`, `free_slots`, `distinct`, `count`; `len(items) == distinct` and `sum(counts) == count` hold; empty `items` reach the client as `[]`.
- [ ] Missing character → `isError` `no agent character`; no spawn (find-only, proven live).
- [ ] `info.json` **0.3.4**; `docs/factorio-api.md` Remote API **v0.3.4**; `SERVER_INFO` **0.3.2**.
- [ ] Offline test fails if any row is dropped or capped (≥ 60-row payload); live test proves > 20 distinct stacks with exact counts and gun/ammo visibility; fixture cleans up.
- [ ] Docs list the tool, state full (`get_inventory`) vs capped (`get_state.agent.inventory`, top-20 main only), which inventories, empty / missing-character behavior, and when to prefer each.
- [ ] `get_state` / write-tool snippets unchanged; no craft-queue tool; no Cloud Factorio MCP / RCON leak; feature PR ≪ 500 lines net; conventional commits; agents do not merge.

## Follow-ups

- [#106](https://github.com/s1rlon/factogent/issues/106) `get_craft_queue` — same read-JSON route; plan after this lands (or in parallel; no file conflicts beyond `TOOLS` order and docs).
- [#10](https://github.com/s1rlon/factogent/issues/10) burner skills consume `get_inventory`.
- Optional: per-slot layout / gun↔ammo pairing when combat ([#97](https://github.com/s1rlon/factogent/issues/97)) needs it; armor grid read when personal roboport matters.

## Durable why (staged for PM backport)

- **Decision:** `get_inventory` is a dedicated zero-arg, read-only MCP tool returning **all** stacks of the five player-equivalent character inventories, with a per-inventory completeness proof (`distinct` = rows, `count` = engine `get_item_count()`). The `get_state` snippet stays capped for compact polling.
- **Why:** consultant: a top-20 main-only snippet is useless for play (hides low-count items and the gun/ammo slots granted by #102). Slot counts already bound the payload, so a cap adds risk without saving meaningful size. An engine-computed `count` makes silent truncation detectable by any consumer.
- **Consequences:** coarse full reads are the pattern for player-facing state tools (#106 follows it). Equipment grid / cursor / vehicle stay outside the contract until a slice needs them. The mod version moves to 0.3.4.

## Risks / open questions

- **Empty-table JSON:** `helpers.table_to_json({})` yields `{}`; the MCP normalization (and its offline test) is required, not optional.
- **`get_contents()` shape:** Factorio 2.x returns `{name, count, quality}` rows; the implementor must not use the 1.x name→count map shape. The live test catches a mismatch.
- **Trash inventory:** may be absent or 0 slots before research; the contract's zero-shape covers it, and the live test must not assume trash slots exist.
- **Live fixture inserts items:** test-only setup via raw RCON (like the existing `_force_recreate_agent_character`), never a gameplay path. It must remove what it inserted; if main is too full to insert 25 types, recreate the character first.
- **Reply size:** a full main is a few KB; the RCON client already handles multi-packet / large replies. The live > 20 test exercises this.
- **Board:** label `active-plan` on #105. #102 still carries `active-plan` after #109 merged — **PM** clears it and closes #102 if done. Cloud tokens lack Projects write — **PM/consultant** set #105 Status to `Todo`.
