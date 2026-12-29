# Plan: Add bounded `wait` MCP tool to replace `get_state` polling loops

**GitHub issue:** #981
**After merge:** #980 @ `c026eab`

## Goal

Eliminate multi-turn `get_state` polling loops when agents wait for async walking, mining, hand-crafting, smelting, or research to progress. Add a pure-Python, read-only, bounded **`wait`** MCP tool in `factorio-mcp/` that polls `get_state` inside the MCP server process (never blocking Factorio/RCON, zero mod changes) and returns the settled agent state in **one** tool call.

## In scope

- **`factorio-mcp/mcp_wait.py` (new pure-Python module, ~120 lines):**
  - Constants: `WAIT_UNTIL_MODES = ("move", "mine", "craft", "idle", "seconds")`, `DEFAULT_UNTIL = "idle"`, `DEFAULT_TIMEOUT_S = 30.0`, `MAX_WAIT_S = 60.0`, `POLL_INTERVAL_S = 0.25`.
  - Strict argument validation (`validate_wait_args`):
    - Reject non-dict or unknown keys (`bad arguments`).
    - `until`: optional string in `WAIT_UNTIL_MODES` (default `"idle"`).
    - `seconds`: required finite number `0 < seconds <= 60` (reject `bool`) when `until == "seconds"`; rejected (`bad arguments`) when `until != "seconds"`.
    - `timeout_s`: optional finite number `1 <= timeout_s <= 60` (default `30`, reject `bool`) when `until != "seconds"`; rejected (`bad arguments`) when `until == "seconds"`.
  - `call_wait_tool(arguments, *, state_fn=None, sleep_fn=time.sleep, monotonic_fn=time.monotonic)`:
    - Defaults `state_fn` to `mcp_actions.call_tool("get_state")` (read-only, never spawns the agent character, never in `ANNOUNCE_TOOLS`).
    - Immediately propagates any `isError` / RCON transport failure from `get_state` (fail-closed; never spins on a dead RCON connection).
    - **Event modes (`move` / `mine` / `craft` / `idle`):**
      - Polls `get_state` immediately to capture `start_tick`, then sleeps `min(POLL_INTERVAL_S, remaining)` between polls until the condition holds or `timeout_s` elapses:
        - `moving_active`: `isinstance(agent.get("moving"), dict) and bool(agent["moving"].get("active"))`
        - `mining_active`: `isinstance(agent.get("mining"), dict) and bool(agent["mining"].get("active"))`
        - `crafting_active`: `isinstance(agent.get("crafting_queue"), list) and len(agent["crafting_queue"]) > 0`
      - If `agent` is `None` (no character spawned yet): return immediately with `reason: "completed"`, `agent: None` (never spawns).
      - Completion reasons:
        - `until="move"`: done when `not moving_active` → `reason = "error"` if `agent.get("last_error")` else `"completed"`.
        - `until="mine"`: done when `not mining_active` → `reason = "error"` if `agent.get("last_error")` else `"completed"`.
        - `until="craft"`: done when `not crafting_active` → `reason = "completed"`.
        - `until="idle"`: done when `not moving_active and not mining_active and not crafting_active` → `reason = "error"` if `agent.get("last_error")` else `"completed"`.
      - If `timeout_s` elapses before the condition holds: return the latest snapshot with `ok: true`, `reason: "timeout"`.
    - **Timer mode (`until="seconds"`):**
      - Reads initial `get_state` (captures `start_tick`), sleeps `seconds` via `sleep_fn`, then reads final `get_state` → `reason: "completed"`.
    - **Compact return payload:**
      - `{"ok": true, "tick": end_tick, "until": until, "reason": reason, "waited_s": round(elapsed, 2), "ticks_elapsed": max(0, end_tick - start_tick), "polls": polls, "agent": agent}` (omits `surfaces`/`forces` boilerplate to save context tokens).
- **`factorio-mcp/server.py`:**
  - Dispatch `if name == "wait": return call_wait_tool(arguments)` alongside `get_milestones` and `observe_schematic`.
- **`factorio-mcp/mcp_constants.py`:**
  - Add `wait` tool schema to `TOOLS` (`additionalProperties: False`, `annotations`: `readOnlyHint: True`, `destructiveHint: False`, `idempotentHint: True`, `openWorldHint: False`).
  - Mention `wait` in `SERVER_INSTRUCTIONS` (overlap work when possible; otherwise call `wait` instead of polling `get_state` in a loop).
  - Bump `SERVER_INFO["version"]` sequentially against `origin/main` at implementation time.
- **Docs & harness instructions:**
  - `factorio-mcp/README.md`: document `wait` in the tool list and movement/mining/crafting notes.
  - `player/instructions.md` and `qa/instructions.md`: instruct agents to overlap work when useful (e.g. craft while walking, `observe_map` while mining) and otherwise call **`wait`** instead of spamming `get_state` in a loop.
- **Tests (`factorio-mcp/test_offline.py`):**
  - Deterministic unit tests via injected `state_fn` / `sleep_fn` / `monotonic_fn` (zero real sleeping) covering: `move`, `mine`, `craft`, `idle`, `seconds`, `error` reason (`agent.last_error`), `timeout` reason, `agent=None` (no spawn), immediate RCON error propagation, argument validation (`bad arguments` on unknown keys, invalid `until`, bool/out-of-range/mismatched `seconds`/`timeout_s`), `server.py` dispatch, `readOnlyHint: True`, and absence from `ANNOUNCE_TOOLS`.
- **Reviewable PR size:** ~250–350 lines net across ~8 files; well under the 2,000-line CI churn gate.

## Out of scope

- Factorio mod changes (`factorio-api/mod/factogent-api/` is untouched — no `info.json` bump or server restart required).
- Adding blocking `wait` flags to `move` / `mine` / `craft` (keeping them async preserves action overlapping; `wait` is a clean composable primitive).
- Waiting on arbitrary production/research predicates (e.g. `wait_until_item_count`) — keep `wait` simple and bounded; agents can use `wait(until="seconds", seconds=...)` followed by `get_production_stats` / `get_milestones` when waiting on factory output.
- Any `run-monitor` changes.

## Player skills

Update three existing how-only skills in the **same** implement PR (no new skill IDs, no `player/opencode.jsonc` / `qa/opencode.jsonc` allowlist changes — `factorio_*` already covers `factorio_wait`, and no `skill-library/README.md` catalog row needed):
- **`skill-library/coordinates-and-terrain/SKILL.md`:** update walk settle guidance to prefer **`wait(until="move")`** (or overlap crafting/reads while walking) instead of polling `get_state` in a loop.
- **`skill-library/chop-tree/SKILL.md`:** update post-`mine` settle note to prefer **`wait(until="mine")`** instead of repeated `get_state` polling.
- **`skill-library/hand-craft/SKILL.md`:** update craft-queue settle note to prefer **`wait(until="craft")`** (or `get_craft_queue` for full queue inspection) instead of polling `get_state` in a loop.

## Engine / API facts

- Pure Python over existing `factogent.get_state` (read-only, find-only, never spawns the agent character).
- `get_state.agent` exposes `moving: {active, ...}`, `mining: {active, remaining_ticks, ...}`, `crafting_queue: [...]`, and optional `last_error` (`docs/factorio-api.md`). Because `get_state.agent.crafting_queue` is capped at 10 items, `len(crafting_queue) == 0` is exact for queue-empty detection even when a queue starts with >10 items.

## Steps

1. Create `factorio-mcp/mcp_wait.py` implementing `validate_wait_args` and `call_wait_tool` with injectable `state_fn`, `sleep_fn`, and `monotonic_fn`.
2. Wire `wait` in `factorio-mcp/server.py` (`_dispatch_tool_call`) and add its schema + `SERVER_INSTRUCTIONS` guidance + sequential `SERVER_INFO["version"]` bump in `factorio-mcp/mcp_constants.py`.
3. Update `factorio-mcp/README.md`, `player/instructions.md`, `qa/instructions.md`, and the three skills (`coordinates-and-terrain`, `chop-tree`, `hand-craft`).
4. Add comprehensive deterministic unit tests in `factorio-mcp/test_offline.py` (update any exact `TOOLS` list / count assertions in `test_offline.py` if present).
5. Verify Offline CI is green (`.github/workflows/ci.yml`).

## Done when

- [ ] `wait` MCP tool is registered in `TOOLS` (`readOnlyHint: True`, not in `ANNOUNCE_TOOLS`), dispatched in `server.py`, and implemented in `factorio-mcp/mcp_wait.py` with zero mod changes.
- [ ] `until` supports `"move"`, `"mine"`, `"craft"`, `"idle"`, and `"seconds"`, with strict validation (`0 < seconds <= 60`, `1 <= timeout_s <= 60`, unknown keys rejected) and immediate RCON error propagation.
- [ ] `SERVER_INFO["version"]` is bumped sequentially against `origin/main`.
- [ ] `factorio-mcp/README.md`, `player/instructions.md`, `qa/instructions.md`, and `skill-library/{coordinates-and-terrain,chop-tree,hand-craft}/SKILL.md` are updated to prefer overlapping work or `wait` over `get_state` polling loops.
- [ ] Offline CI green (`.github/workflows/ci.yml`), including deterministic unit tests for all 5 modes, `error`/`timeout`/`agent=None`, RCON failure propagation, and argument validation.

## Risks / open questions

- **MCP client tool-call timeout:** Standard MCP clients (OpenCode, Codex CLI) allow ≥60s per tool call, and default `timeout_s=30` (hard cap `60`) stays safely under typical client timeouts while covering almost all early/mid-game walks, tree fells, and hand-crafts in a single call.
- **Stale `last_error` check:** `move` and `mine` both clear `storage.agent_last_error = nil` when starting a new job (`move.cancel_jobs`), so any `last_error` present when `moving`/`mining` settles is fresh for that job.
