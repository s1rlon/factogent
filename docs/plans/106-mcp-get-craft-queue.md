# Plan: MCP tool `get_craft_queue` (full, non-truncated)

**GitHub issue:** [#106](https://github.com/s1rlon/factogent/issues/106)
**After merge:** [#109](https://github.com/s1rlon/factogent/pull/109) @ `577c41f` (freeplay starters, [#102](https://github.com/s1rlon/factogent/issues/102); mod `factogent-api` **0.3.3** on `main`). Sibling: [#105](https://github.com/s1rlon/factogent/issues/105) `get_inventory` (separate plan / PR). **Enables** [#10](https://github.com/s1rlon/factogent/issues/10).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Add a read-only Factorio MCP tool **`get_craft_queue`** that returns the mod-managed AI character's **entire** crafting queue (the character's `LuaControl.crafting_queue`), with an explicit, machine-checked completeness proof, so the player can poll crafting without the useless first-10 `get_state.agent.crafting_queue` snippet. Done means: tool listed + callable over stdio, `readOnlyHint: true`, never spawns the character, returns every queue entry (no `QUEUE_CAP` / first-N), the MCP layer **rejects** a payload whose item list is shorter than its entry count, and docs say when to use it instead of `get_state`. **Agents do not merge.**

## Today on `main` (`577c41f`)

| Piece | Behavior |
|---|---|
| `agent.craft_queue_snippet` ([`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua)) | `{size, progress, items}`; `items` = first `util.QUEUE_CAP` (=10) entries of `character.crafting_queue` with `recipe`/`count`/`index` (drops `prerequisite`) |
| Callers | `get_state.agent.crafting_queue` ([`control.lua`](../../factorio-api/mod/factogent-api/control.lua)), `craft` result ([`craft.lua`](../../factorio-api/mod/factogent-api/craft.lua)) |
| `agent.find_agent_character` | Re-finds by `storage.agent_character_unit_number`; returns `nil`, **never spawns** |
| MCP zero-arg tools | `ping` / `get_state` via `call_tool` ([`mcp_actions.py`](../../factorio-mcp/mcp_actions.py)); action tools via `call_action_tool` + `decode_action_result` |
| RCON | [`factorio-api/rcon_client.py`](../../factorio-api/rcon_client.py) (used via `factorio-mcp/mcp_rcon.py`) drains continuation packets — a multi-KB `rcon.print` is fine |

Factorio 2.x API facts the plan relies on: `CraftingQueueItem = {index, recipe, count, prerequisite}`; `crafting_queue` is `nil` when empty; `crafting_queue_size` is only documented as "Size of the crafting queue" (entry count **vs** total crafts is not stated) — so `size` is **not** used as the completeness proof (see contract).

## Tool contract

**MCP:** `get_craft_queue`, `inputSchema` `{type: object, properties: {}, additionalProperties: false}`, `annotations.readOnlyHint: true`.

**Mod:** zero-arg `remote.call("factogent", "get_craft_queue")` → JSON envelope:

```json
{"ok": true, "entries": 12, "size": 12, "progress": 0.4, "total_count": 14,
 "items": [{"index": 1, "recipe": "iron-gear-wheel", "count": 1, "prerequisite": false}, "..."]}
```

| Field | Meaning |
|---|---|
| `entries` | `#character.crafting_queue` (0 when `nil`) — **completeness denominator** |
| `items` | **every** queue entry in queue order: `index`, `recipe`, `count`, `prerequisite` |
| `size` | `character.crafting_queue_size` passthrough (same source as the `get_state` snippet; semantics recorded after the live check) |
| `progress` | `character.crafting_queue_progress` (0–1, current craft) |
| `total_count` | Σ `count` over `items` (crafts remaining incl. prerequisites) |

**Completeness invariant:** `len(items) == entries`. The MCP layer enforces it: on mismatch (or `items`/`entries` missing / wrong type) it returns `isError` **`craft queue incomplete`** — truncation can never pass silently.

**Empty queue:** `{ok:true, entries:0, size:0, progress:0, total_count:0, items:[]}`. `helpers.table_to_json` encodes an empty Lua table as `{}`, so the MCP decoder normalizes `items == {}` to `[]` when `entries == 0` (anything else non-list → `craft queue incomplete`).

**Missing character:** mod returns `{ok=false, error="no agent character"}` → MCP `isError` `no agent character`. Lookup matches `get_state` exactly: `find_agent_character(game.surfaces["nauvis"] or game.surfaces[1], game.forces["player"])` (no `surface` argument, unlike `craft`) — **never** `ensure_agent_character`. (Suggest #105 reuse the same error string; not required.)

## In scope

- **New mod module `factorio-api/mod/factogent-api/craft_queue.lua`:** `craft_queue.run()` → find with `get_state`'s surface/force (no spawn) → own uncapped loop over `character.crafting_queue` (no `QUEUE_CAP`, no first-N bound) → `util.ok_result{…}`; one info `flog` (tick, entries). Not an alias of `craft_queue_snippet`; `agent.lua` untouched (keeps #105 free to edit inventory helpers there).
- **`control.lua`:** register `get_craft_queue` in the `factogent` interface, `pcall`-wrapped like actions (`bad arguments` on throw).
- **Mod version:** `info.json` **0.3.3 → 0.3.4** (new remote function). If #105 lands first, take the next patch instead (0.3.5); docs headers follow.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: `TOOLS` entry (appended after `move`; if #105 landed first, after `get_inventory`), `ERR_QUEUE_INCOMPLETE = "craft queue incomplete"`, `SERVER_INSTRUCTIONS` mentions the read tool.
  - `mcp_actions.py`: `decode_craft_queue_result(raw)` and `call_craft_queue_tool()` (zero-arg `remote_call`, same exception map). Parse once: `json.loads(raw)` → same empty / not-JSON / `ok=false` handling as `decode_action_result` (share a small parse helper rather than re-parsing its re-encoded text) → normalize empty `items` → enforce invariant → encode the result. Never slices/clamps `items`.
  - `server.py`: dispatch `get_craft_queue`; module docstring tool list.
- **Docs:** `factorio-mcp/README.md` (tool count, table row, readOnly list, error rows `craft queue incomplete` / `no agent character`, full-vs-capped note); `docs/factorio-api.md` (zero-arg row, Remote API version, `get_state` agent paragraph + `craft` paragraph → "for the full queue use `get_craft_queue`"); `player/instructions.md` (poll `get_craft_queue` after `craft`); `docs/architecture.md` current-tools line.
- **Tests:** offline + live (below).
- **Why one reviewable PR:** one tiny Lua module + one registration + one MCP decode path + tests/docs. Expected **~250 lines net** (≪ 500); no persistence, `get_state`, or write-tool changes.

## Out of scope

- [#105](https://github.com/s1rlon/factogent/issues/105) `get_inventory` (and any inventory helper / `INV_CAP` change).
- Changing `get_state.agent.crafting_queue` or `craft` result snippets / `QUEUE_CAP` (stay capped for compact polling).
- Any write: cancel/reorder crafting tool (possible follow-up Issue), `craft` behavior changes.
- Burner skills [#10](https://github.com/s1rlon/factogent/issues/10); starter grant [#102](https://github.com/s1rlon/factogent/issues/102); combat [#97](https://github.com/s1rlon/factogent/issues/97).
- Pagination / cursors (queue is small JSON; full payload is the contract).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`**. Do not implement in the planning session.
2. Add `craft_queue.lua` per contract; register `get_craft_queue` in `control.lua` (pcall); bump `info.json`.
3. MCP: constants + `decode_craft_queue_result` / `call_craft_queue_tool` + `server.py` dispatch.
4. Offline tests (`factorio-mcp/test_offline.py`):
   - `tools/list` includes `get_craft_queue` with `readOnlyHint: true`, empty `properties`, `additionalProperties: false`; update the exact tool-order assertion.
   - Closed port → `rcon unreachable`, password sentinel never in stdout/stderr.
   - Decoder unit: **25-entry** payload → ok, output `items` length 25 (proves no MCP-side cap); `entries=25` with 10 items → `craft queue incomplete`; missing `items`/`entries` → `craft queue incomplete`; `entries=0, items={}` → ok with `items == []`; `{ok:false,error:"no agent character"}` → isError with that text.
   - Static Lua guard (same style as the #102 test): `craft_queue.lua` does not contain `QUEUE_CAP`, calls `find_agent_character`, never `ensure_agent_character`; `control.lua` registers `get_craft_queue`.
   - Update the existing `info.json` version assertion in `test_create_only_starter_contract_in_agent_lua` to the new version.
5. Live tests (`factorio-mcp/test_live.py`, `FACTOGENT_LIVE=1`, peaceful map, map-tolerant):
   - **Missing character:** `_force_recreate_agent_character()` → `get_craft_queue` isError `no agent character` → `get_state` still has no `agent` (no spawn).
   - **Empty:** `move` (creates) → `get_craft_queue` ok, `entries == 0`, `items == []`.
   - **Beyond the cap:** test-only RCON fixture inserts iron plates into the agent character (setup helper like `_force_recreate_agent_character`; never a tool path), then queue **≥ 14** alternating `craft` calls (`iron-gear-wheel` / `pipe`, `count: 1` — alternating avoids same-recipe merging) → immediately `get_craft_queue`: `entries > 10`, `len(items) == entries`, indices unique, recipes ⊆ queued set; same-tick `get_state.agent.crafting_queue.items` length ≤ 10 (shows the capped/full distinction). Log and record whether `size == entries`; document the observed `size` semantics in `docs/factorio-api.md`.
   - **Teardown:** cancel the remaining queue via test RCON (`cancel_crafting` loop) so later live tests start clean.
6. Docs per In scope.
7. `python3 -m unittest discover -s factorio-mcp -v` green offline; live run if a local server is available (Cloud: offline only, never Cloud Factorio MCP / private RCON).
8. Open a small `feat:` PR referencing #106. Different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `get_craft_queue` in stdio `tools/list` + works via `tools/call`; `readOnlyHint: true`; no arguments.
- [ ] Mod `factogent.get_craft_queue` returns `{ok, entries, size, progress, total_count, items}` with **all** entries (`index`, `recipe`, `count`, `prerequisite`); no `QUEUE_CAP` / first-N anywhere on this path; never spawns.
- [ ] MCP enforces `len(items) == entries` (→ `craft queue incomplete`) and normalizes empty `{}` → `[]`; offline test with 25 entries passes untruncated and a truncated payload fails.
- [ ] Missing character → `no agent character`; empty queue → `entries 0, items []` (offline decoder + live).
- [ ] Live: > 10 queued entries all returned while `get_state` stays capped at 10; `size` semantics documented.
- [ ] `get_state` / `craft` snippets unchanged; `agent.lua` untouched; no inventory work (#105).
- [ ] `info.json` bumped (0.3.4, or next patch if #105 landed first); `docs/factorio-api.md` Remote API header matches.
- [ ] Docs (`factorio-mcp/README.md`, `docs/factorio-api.md`, `player/instructions.md`, `docs/architecture.md`) list the tool, state full-vs-capped vs `get_state.agent.crafting_queue`, and say to prefer `get_craft_queue` when the queue matters.
- [ ] Offline suite green; no Cloud Factorio MCP / RCON leak; feature PR ≪ 500 lines net; conventional commits; agents do not merge.

## Durable why (staged for PM backport)

- **Decision:** Full craft-queue reads go through a dedicated read-only `get_craft_queue` tool with an explicit `entries` count, and the **MCP layer rejects** any payload where `len(items) != entries`. `get_state` keeps its capped snippet for compact polling.
- **Why:** The consultant called the first-10 snippet useless for play; Factorio's `crafting_queue_size` semantics are ambiguous, so completeness must be proven against the raw entry array, and enforcing it outside the mod makes a future accidental cap fail loudly instead of silently.
- **Consequences:** New mod remote function → patch bump; #105 lands independently with its own module (textual conflicts only in tool list / docs / version, resolved by whichever PR rebases second); a cancel/reorder write tool, if needed, is a separate Issue.

## Risks / open questions

- **`crafting_queue_size` meaning:** may count crafts, not entries — hence `entries` is the proof and `size` is passthrough; live run records which.
- **Queue merging / draining in live test:** same-recipe crafts may merge into one entry and the queue drains while ticking — alternate recipes, queue ≥ 14, read immediately; if a headless `auto_pause` keeps the game paused that only helps.
- **Live fixture inserts items** directly via RCON: acceptable as test setup only (like the existing destroy-character fixture); tools never grant items.
- **Parallel #105:** both touch `TOOLS`, tool-order test, `server.py` dispatch, README/api docs, `info.json`. Disjoint modules keep the logic independent; the second PR rebases and takes the next patch version.
- **Issue Status / label:** planner tokens are read-only on Issues in Cloud — **PM** sets `active-plan` on #106 (and clears it from #102 once that Issue closes) and Status `Todo`.
