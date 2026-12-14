# Plan: Include game `tick` on every `ok` MCP tool response (`util.ok_result` + `ping`)

**GitHub issue:** [#800](https://github.com/s1rlon/factogent/issues/800)  
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`P3, parallel`** — tiny, self-contained 2-line mod change in `util.lua` + `ping` passthrough; zero conflict with in-flight feature slices.

## Goal

Give agents continuous awareness of elapsed in-game time (`60 ticks = 1s`) across every tool call — especially after context compaction, during async `move`/`mine`/`craft`/research polling, and for stall detection between consecutive `observe` calls — by attaching `tick = game.tick` inside `util.ok_result` and `ping` at a cost of ~4 tokens per reply. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`126f182`)

| Surface | Today |
|---|---|
| [`util.lua`](../../factorio-api/mod/factogent-api/util.lua) | `util.ok_result(extra)` (lines 45–48) sets `extra.ok = true` and JSON-encodes — does not attach `tick`. Used by every mod endpoint except `ping` and `get_state`. |
| [`inventory.lua`](../../factorio-api/mod/factogent-api/inventory.lua), [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | Both call `util.ok_result(...)` and manually pass `tick = game.tick` (`inventory.lua:45`, `entity_inventory.lua:458`) — redundant once `util.ok_result` injects `tick`. |
| [`control.lua`](../../factorio-api/mod/factogent-api/control.lua) | `get_state` (line 69) encodes directly with `util.json_encode` and already includes `tick = game.tick`; `ping` (lines 36–39) returns `{ok = "pong", mod_version = ...}` without `tick`. |
| [`mcp_actions.py`](../../factorio-mcp/mcp_actions.py) | `ping_success_payload` (line 102) reconstructs the `ping` dict in Python (`ok`, `mcp_version`, `mod_version`, `seed`, `seed_source`, optional `rcon`); does not forward `tick`. |

## Factorio 2.x Lua API verification

- **`LuaGameScript.tick :: R MapTick`** (`classes/LuaGameScript.html`): current game tick (uint32, 60 ticks/sec) — already read on `control.lua:34` (`util.flog("ping tick=" .. tostring(game.tick))`) and `get_state`.

## Contract (binding)

1. **`util.ok_result(extra)` (`factorio-api/mod/factogent-api/util.lua`):**
   - Set `if extra.tick == nil and game then extra.tick = game.tick end` before `util.json_encode(extra)`.
   - Automatically adds integer `tick` to every `ok` response across all ~25 tools routed through `util.ok_result`.
2. **Remove redundant per-endpoint `tick = game.tick`:**
   - Remove `tick = game.tick` from `inventory.lua:45` and `entity_inventory.lua:458` so `util.ok_result` is the single source of truth for `ok_result` callers (wire-format unchanged).
3. **`ping` (`control.lua` + `factorio-mcp/mcp_actions.py`):**
   - In `control.lua:36-39`, include `tick = game.tick` in the `ping` JSON payload.
   - In `mcp_actions.py`, extract optional integer `tick` in `decode_ping_result` and forward it through `ping_success_payload(..., tick=tick)` (include `"tick": tick` when `tick is not None`; omit when `None` / plain-pong / RCON-down so existing RCON-down and plain-pong tests stay 100% compatible).
4. **`util.err_result(msg)`:** unchanged (keep plain-text error messages intact so existing error assertions never break).
5. **`get_state`:** unchanged (encodes directly without `util.ok_result`, so it keeps its explicit `tick = game.tick`).
6. **Version pins:** bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `util.lua`: attach `extra.tick = game.tick` in `util.ok_result`.
  - `inventory.lua`, `entity_inventory.lua`: remove redundant `tick = game.tick` inside `util.ok_result({...})`.
  - `control.lua`: add `tick = game.tick` to `ping`.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_actions.py`: forward optional `tick` in `decode_ping_result` → `ping_success_payload`.
  - `mcp_constants.py`: bump `SERVER_INFO`; add 1-line note in `SERVER_INSTRUCTIONS` (`Every ok tool reply includes tick (60 ticks = 1s).`).
  - `README.md`: note `tick` on all ok responses.
- **Docs & instructions:** `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-tick-on-ok-replies.md`, `player/instructions.md`.
- **Tests:**
  - `factorio-mcp/test_offline.py`: guards verifying `util.ok_result` attaches `game.tick`, `control.lua` `ping` includes `tick = game.tick`, and `decode_ping_result` / `ping_success_payload` forwards `tick` (and omits when `None` / RCON-down).
  - `factorio-mcp/test_live.py`: live assertion verifying `ping`, `observe_counts`, and `get_inventory` all return a monotonic integer `tick >= 0`.

Expected size: ~120–220 lines net — tiny, clean, single reviewable PR (<1000 lines).

## Out of scope

- Attaching `tick` to `util.err_result` error responses.
- Modifying `world-state` required fields (`Observation` / `ObservationCounts` ignore unknown keys cleanly; optional `tick` field on `world-state` models is not required here).

## Player skills

**N/A —** `tick` is an additive top-level metadata field on all existing `ok` tool envelopes (matching `get_state.tick`); no mechanic or procedure changes in `skill-library/`. A 1-line note in `SERVER_INSTRUCTIONS` and `player/instructions.md` suffices.

## Steps

1. **Mod (`util.lua`, `inventory.lua`, `entity_inventory.lua`, `control.lua`, `info.json`):** attach `game.tick` in `util.ok_result` and `ping`, remove redundant `tick = game.tick` from `inventory.lua` and `entity_inventory.lua`, and bump `info.json`.
2. **MCP (`mcp_actions.py`, `mcp_constants.py`, `README.md`):** forward optional `tick` on `ping`, add 1-line `SERVER_INSTRUCTIONS` note, bump `SERVER_INFO`.
3. **Docs:** update `docs/factorio-api.md`, `docs/memory.md`, `player/instructions.md`, and add `docs/staging-tick-on-ok-replies.md`.
4. **Tests:** add offline unit/contract guards in `factorio-mcp/test_offline.py` and a live monotonic `tick` check in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] Every `ok` response from `util.ok_result` and RCON-connected `ping` carries integer `tick` (`60 ticks = 1s`); error responses and RCON-down `ping` stay unchanged.
- [ ] Live `FACTOGENT_LIVE=1` test confirms `tick` across `ping`, `observe_counts`, and `get_inventory`.
- [ ] Docs, `player/instructions.md`, and `docs/staging-tick-on-ok-replies.md` (+ `docs/memory.md`) updated.

## Risks / open questions

- **Existing offline tests asserting exact `ping` dict equality:** Check `factorio-mcp/test_offline.py` for any `assertEqual(payload, {...})` on `ping` when `tick` is present vs omitted; omitting `"tick"` when `tick is None` keeps all existing mock-pong and RCON-down tests passing untouched.
