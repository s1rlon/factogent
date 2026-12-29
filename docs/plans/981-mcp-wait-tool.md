# Plan: Add bounded `wait` MCP tool to replace `get_state` polling loops

**GitHub issue:** #981
**After merge:** #980 @ `c026eab`

## Goal

Eliminate multi-turn `get_state` polling loops when agents wait for async walking, mining, hand-crafting, smelting, or research to progress. Add a pure-Python, read-only, bounded **`wait`** MCP tool in `factorio-mcp/` that polls `get_state` inside the MCP server process (never blocking Factorio/RCON, zero mod changes) and returns the settled agent state in **one** tool call.

## In scope

- **`factorio-mcp/mcp_wait.py` (new pure-Python module, ~140 lines):**
  - Constants: `WAIT_UNTIL_MODES = ("move", "mine", "craft", "idle", "seconds")`, `DEFAULT_UNTIL = "idle"`, `DEFAULT_TIMEOUT_S = 30.0`, `MAX_WAIT_S = 45.0` (15 s headroom under Codex CLI's 60 s default `tool_timeout_sec`), `POLL_INTERVAL_S = 0.25`.
  - Strict argument validation (`validate_wait_args`):
    - Reject non-dict or unknown keys (`bad arguments`).
    - `until`: optional string in `WAIT_UNTIL_MODES` (default `"idle"`).
    - Finite-number helper: reject `bool`, strings, `None` (where required), non-numeric types, `nan`/`inf`, and huge ints that raise `OverflowError` on `float(...)`.
    - `seconds`: required finite number `0 < seconds <= 45` when `until == "seconds"`; rejected (`bad arguments`) when `until != "seconds"`.
    - `timeout_s`: optional finite number `1 <= timeout_s <= 45` (default `30` in Python — **no** JSON Schema `default` field so clients that auto-fill schema defaults cannot break `until == "seconds"`) when `until != "seconds"`; rejected (`bad arguments`) when `until == "seconds"`.
  - `call_wait_tool(arguments, *, state_fn=None, sleep_fn=time.sleep, monotonic_fn=time.monotonic) -> dict[str, Any]`:
    - Always returns the standard `tool_result(json.dumps(..., separators=(",", ":")))` MCP envelope (or `tool_result(..., is_error=True)` on error).
    - Defaults `state_fn` to `lambda: mcp_actions.call_tool("get_state")` (read-only, find-only, never spawns the agent character, never in `ANNOUNCE_TOOLS`).
    - Immediately propagates any `isError` / RCON transport failure from `get_state`, and fails closed (`isError=True`) if the `get_state` response body is not a JSON object with a numeric `tick` (`int`/`float`, not `bool`).
    - **Activity predicates matching live `factorio-api/mod/factogent-api/agent.lua`:**
      - `moving_active(agent)`: `isinstance(agent.get("moving"), dict)` — live `agent.moving_snippet` emits `{moving: true, goal, path_index, path_len}` or `{moving: true, goal, pathing: true}` while moving/pathing and omits `moving` when idle.
      - `mining_active(agent)`: `isinstance(agent.get("mining"), dict)` — live `agent.mining_snippet` emits `{mining: true, position, name?, remaining_ticks?, duration_ticks?}` while mining and omits `mining` when idle.
      - `crafting_active(agent)`: `cq = agent.get("crafting_queue"); isinstance(cq, dict) and isinstance(cq.get("items"), list) and len(cq["items"]) > 0` — live `agent.craft_queue_snippet` always emits an object `{size, progress, items}` where `items` is a list of up to `util.QUEUE_CAP = 10` entries when non-empty and arrives as Lua empty table `{}` when empty (because `call_tool("get_state")` does not normalize `{}` → `[]`).
    - **Event modes (`move` / `mine` / `craft` / `idle`):**
      - Polls `get_state` immediately to capture `start_tick` and whether an `agent` was present (`saw_agent`), then sleeps `min(POLL_INTERVAL_S, remaining)` between polls until the condition holds or `timeout_s` elapses.
      - If `agent` is absent on the very first poll (`not saw_agent`): return immediately with `reason: "completed"`, `agent: None` (never spawns).
      - If `agent` was present on an earlier poll (`saw_agent`) and disappears mid-wait: return immediately with `reason: "error"`, `agent: None` (surfaces a lost/destroyed character instead of hiding it as `"completed"`).
      - Completion conditions:
        - `until="move"`: done when `not moving_active(agent)` → `reason = "error"` if `agent.get("last_error")` else `"completed"`.
        - `until="mine"`: done when `not moving_active(agent) and not mining_active(agent)` → `reason = "error"` if `agent.get("last_error")` else `"completed"`. Waiting through `moving` too handles nested `mine.move` approaches cleanly because `tick.lua` transitions from walk arrival to `mine.try_start_pending_mine` in the same tick handler with zero gap.
        - `until="craft"`: done when `not crafting_active(agent)` → `reason = "completed"`.
        - `until="idle"`: done when `not moving_active(agent) and not mining_active(agent) and not crafting_active(agent)` → `reason = "error"` if `agent.get("last_error")` else `"completed"`.
      - If `timeout_s` elapses before the condition holds: return the latest snapshot with `ok: true`, `reason: "timeout"` (agent can re-call `wait` if still progressing; `ticks_elapsed == 0` signals the game is paused).
    - **Timer mode (`until="seconds"`):**
      - Reads initial `get_state` (captures `start_tick`), sleeps `seconds` via `sleep_fn`, then reads final `get_state` → `reason = "completed"` (or `"error"` if `saw_agent` and `agent` disappeared).
    - **Compact return payload:**
      - `{"ok": true, "tick": end_tick, "until": until, "reason": reason, "waited_s": round(elapsed, 2), "ticks_elapsed": max(0, end_tick - start_tick), "polls": polls, "agent": agent}` (omits `surfaces`/`forces` boilerplate to save context tokens).
- **`factorio-mcp/server.py`:**
  - Dispatch `if name == "wait": return call_wait_tool(arguments)` alongside `get_milestones` and `observe_schematic`.
- **`factorio-mcp/mcp_constants.py`:**
  - Insert `wait` tool schema into `TOOLS` **before** the last three blueprint tools (preserving `test_offline.py`'s `TOOLS[-3:]` pin). Schema uses `additionalProperties: False`, no `default` on `timeout_s`, and matches existing read tool annotations (`{"readOnlyHint": True, "idempotentHint": True}`).
  - Update `SERVER_INSTRUCTIONS` plus the `move` and `mine` tool descriptions to recommend overlapping work or calling `wait` instead of polling `get_state` in a loop; document `reason="timeout"` (re-call `wait`), `ticks_elapsed == 0` (paused), nested `mine.move` with `until="mine"`, and `last_error` persistence across non-move/mine calls.
  - Bump `SERVER_INFO["version"]` sequentially from `0.3.119` → **`0.3.120`** (mod `info.json` stays **`0.3.113`**).
- **Docs & harness instructions:**
  - `factorio-mcp/README.md`: add `mcp_wait.py` to the module table and document `wait` in the tool list and movement/mining/crafting notes.
  - `docs/architecture.md`: mention `wait` in the MCP tool list and `move` settle note.
  - `docs/factorio-api.md`: mention `wait` in the `mine` settle note.
  - `player/instructions.md` and `qa/instructions.md`: instruct agents to overlap work when useful (e.g. craft while walking, `observe_map` while mining) and otherwise call **`wait`** instead of polling `get_state` in a loop.
- **Tests:**
  - **New `factorio-mcp/test_mcp_wait.py`** (`test_schematic.py` / `test_mcp_trace.py` pattern — avoids growing the ~8,000-line `test_offline.py`): deterministic unit tests via injected `state_fn` / `sleep_fn` / `monotonic_fn` using **real `agent.lua` shapes** (`moving: {moving: true, goal, pathing: true}`, `mining: {mining: true, ...}`, `crafting_queue: {size, progress, items: {}}` and non-empty list) covering all 5 `until` modes, nested `mine.move` approach→mine transition in `until="mine"`, `error` reason on `last_error` and on mid-wait character disappearance, `timeout` reason, `ticks_elapsed == 0`, initial `agent=None`, immediate RCON error and malformed-`get_state` propagation, strict argument validation (unknown keys, invalid `until`, bool/string/huge-int/out-of-range/mismatched `seconds`/`timeout_s`), `server.py` dispatch, `readOnlyHint`/`idempotentHint`, and absence from `ANNOUNCE_TOOLS`.
  - **`factorio-mcp/test_offline.py`:** update only the exact `TOOLS` list / read-only annotations check (keeping `TOOLS[-3:]` blueprint tools intact).
  - **`factorio-mcp/live_tests/test_live_core.py`:** add a short live check (e.g. `wait(until="seconds", seconds=1)` + `wait(until="move")` after a short move, bumping `LIVE_TEST_COUNT` if adding a new test method) verifying live `get_state.agent` shape compatibility against real Factorio.
- **Reviewable PR size:** ~350–450 lines net across ~15 files (including tiny 1-line skill updates); well under the 2,000-line CI churn gate.

## Out of scope

- Factorio mod changes (`factorio-api/mod/factogent-api/` is untouched — `info.json` stays `0.3.113`, no server restart required).
- Adding blocking `wait` flags to `move` / `mine` / `craft` (keeping them async preserves action overlapping; `wait` is a clean composable primitive).
- Waiting on arbitrary production/research predicates (e.g. `wait_until_item_count`) — keep `wait` simple and bounded; agents can use `wait(until="seconds", seconds=...)` followed by `get_production_stats` / `get_milestones`.
- Editing `.codex/config.toml` timeouts (`MAX_WAIT_S = 45.0` keeps comfortable headroom under Codex CLI's 60 s default).
- Any `run-monitor` changes.

## Player skills

Update existing how-only skills in the **same** implement PR so no skill contradicts `wait` (no new skill IDs, no `player/opencode.jsonc` / `qa/opencode.jsonc` allowlist changes — `factorio_*` already covers `factorio_wait`, no `skill-library/README.md` catalog row needed):
- **Primary updates:**
  - `skill-library/coordinates-and-terrain/SKILL.md`: update every walk-settle / "Always poll" / "never skip polling" mention to prefer **`wait(until="move")`** (or overlapping crafting/reads while walking) instead of polling `get_state` in a loop.
  - `skill-library/chop-tree/SKILL.md`: update step 3 (including nested `mine.move`) and post-`mine` settle notes to prefer **`wait(until="mine")`** instead of repeated `get_state` polling.
  - `skill-library/hand-craft/SKILL.md`: update craft-queue settle guidance to prefer **`wait(until="craft")`** (while keeping `get_craft_queue` for full queue inspection and the `get_inventory` product verification check).
- **Secondary 1-line poll-reference sync (same PR):**
  - Walk/mine settle mentions: `skill-library/pickup-placed-entities/SKILL.md`, `skill-library/setup-mining-drill/SKILL.md`, `skill-library/smelting-and-furnaces/SKILL.md`, `skill-library/inserter-mechanics/SKILL.md`, `skill-library/power-poles-and-steam/SKILL.md`, `skill-library/cargo-landing-pad/SKILL.md`, `skill-library/rocket-silo-and-launch/SKILL.md`.
  - Craft-queue settle mentions: `skill-library/craft-place-crafting-machine/SKILL.md`, `skill-library/make-red-science/SKILL.md`, `skill-library/advanced-crafting-intermediates/SKILL.md` (and `cargo-landing-pad` above).

## Engine / API facts

- Verified directly against `factorio-api/mod/factogent-api/agent.lua` and `tick.lua`:
  - `agent.moving_snippet()` returns `{ moving = true, goal = ..., path_index = ..., path_len = ... }` (walking) or `{ moving = true, goal = ..., pathing = true }` (awaiting `request_path`), and `nil` (omitted) when idle.
  - `agent.mining_snippet(character)` returns `{ mining = true, position = ..., name = ..., remaining_ticks = ..., duration_ticks = ... }` while mining, and `nil` (omitted) when idle.
  - `agent.craft_queue_snippet(character)` always returns `{ size = ..., progress = ..., items = ... }` where `items` has up to `util.QUEUE_CAP = 10` entries; an empty `items` table encodes as `{}` in Lua JSON (never `[]` without Python normalization).
  - `tick.lua` transitions nested `mine.move` from walk arrival straight into `mine.try_start_pending_mine` inside the same tick handler, so waiting on `moving or mining` in `until="mine"` has zero gap between approach and mining.
  - `get_state` is read-only, find-only (never spawns), and outside `ANNOUNCE_TOOLS`.

## Steps

1. Create `factorio-mcp/mcp_wait.py` implementing `validate_wait_args` and `call_wait_tool` using the real `agent.lua` payload shapes, `MAX_WAIT_S = 45.0`, `moving or mining` for `until="mine"`, lost-character `error` detection, malformed-`get_state` fail-closed handling, and `tool_result(json.dumps(...))` envelope.
2. Wire `wait` in `factorio-mcp/server.py` (`_dispatch_tool_call`) and insert its schema in `factorio-mcp/mcp_constants.py` before the last three blueprint tools (`TOOLS[-3:]`), updating `SERVER_INSTRUCTIONS`, `move`/`mine` descriptions, and bumping `SERVER_INFO["version"]` (`0.3.119` → `0.3.120`).
3. Update `factorio-mcp/README.md`, `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `qa/instructions.md`, and the listed `skill-library/` skills.
4. Add `factorio-mcp/test_mcp_wait.py` with deterministic real-shape unit tests, update the `TOOLS` list check in `factorio-mcp/test_offline.py`, and add a short live verification in `factorio-mcp/live_tests/test_live_core.py`.
5. Verify Offline CI is green (`.github/workflows/ci.yml`) and run the live `wait` test against local/in-VM Factorio when available.

## Done when

- [ ] `wait` MCP tool is registered in `TOOLS` before `TOOLS[-3:]` (`readOnlyHint: True`, `idempotentHint: True`, no schema `default` on `timeout_s`, not in `ANNOUNCE_TOOLS`), dispatched in `server.py`, and implemented in `factorio-mcp/mcp_wait.py` with zero mod changes (`info.json` stays `0.3.113`).
- [ ] Activity checks match real `agent.lua` shapes (`moving` dict present, `mining` dict present, `crafting_queue.items` non-empty list handling Lua `{}`), `until="mine"` waits through nested `mine.move`, `MAX_WAIT_S = 45.0`, and mid-wait character loss / malformed `get_state` / RCON errors fail closed cleanly.
- [ ] `SERVER_INFO["version"]` is bumped `0.3.119` → `0.3.120`.
- [ ] `mcp_constants.py` (`move`/`mine`/`SERVER_INSTRUCTIONS`), `factorio-mcp/README.md`, `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `qa/instructions.md`, and all listed `skill-library/` skills are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`), including `factorio-mcp/test_mcp_wait.py` with real `agent.lua` fixtures.
- [ ] Live gate (local LAN/in-VM Factorio): live `wait` assertion in `test_live_core.py` passes against real `get_state`.

## Risks / open questions

- **Client timeout headroom:** Codex CLI defaults `mcp_servers.<id>.tool_timeout_sec` to 60 s (OpenCode is 12 h). Capping `MAX_WAIT_S = 45.0` (default `timeout_s = 30.0`) leaves 15 s of headroom for `get_state` RCON round-trips so Codex CLI does not abort calls while single-threaded `server.py` is still polling.
- **Persistent `last_error`:** `storage.agent_last_error` is cleared on each accepted `move` or `mine` (`move.cancel_jobs`), not on `craft`. Therefore `until="idle"` after a later `craft`, or `until="mine"` immediately after an earlier failed `move` (if no new `mine` was accepted), will report that older `last_error` (`reason: "error"`). Documented in `wait`'s description and README so agents read `agent.last_error` alongside `reason`.
- **Single-threaded `server.py`:** While `wait` is sleeping, `server.py` blocks on that one JSON-RPC request; this is expected because MCP clients issue sequential tool turns anyway, and `MAX_WAIT_S = 45.0` bounds the maximum hold time.

## Durable decision (for PM backport to `decisions/`)

- **Decision:** Add a standalone, pure-Python, read-only `wait` MCP tool (`factorio-mcp/mcp_wait.py`) with `MAX_WAIT_S = 45.0`, keeping `move`, `mine`, and `craft` asynchronous.
- **Why:** Async action tools let agents overlap work (e.g. crafting while walking, `observe_map` while mining), whereas baking blocking waits into every action tool would serialize those workflows. A dedicated `wait` primitive eliminates 5–15+ turn `get_state` polling loops without any Factorio mod changes or RCON blocking.
- **Consequences:** Single-turn settle for walking, mining (including nested `mine.move`), hand-crafting, and timed pauses; lower token burn and compaction pressure across both OpenCode and Codex CLI harnesses.
