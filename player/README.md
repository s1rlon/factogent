# player

Workspace for the AI that plays Factorio. **Instructions + local MCP-client config only — no code.**

**Local only.** Play sessions run against private RCON on localhost/LAN. Cloud delivery agents never play and never get the Factorio MCP.

## Contents

| File | Role |
|---|---|
| `instructions.md` | Client-neutral prompt (goal, tools-only, live-state rules) |
| `opencode.jsonc` | OpenCode project config: starts `factorio-mcp`, discovers `../skill-library`, defines the `player` agent |

No model, provider, endpoint, or key is committed. The local model (preference: Qwen4-35B-A3B on the LAN host) lives in the consultant's global OpenCode config or env.

## OpenCode session

1. Start the headless Factorio server (`factorio-api/scripts/start-server.sh`).
2. From this directory:

```bash
cd player
opencode
```

OpenCode picks the `player` agent (`default_agent`), starts `factorio-mcp` over stdio, and loads client skills from `../skill-library`. Permissions: deny-`*`, then allow `factorio_*` plus allowlisted skill IDs only (`setup-burner-drill`, `smelt-in-stone-furnace`, `burner-iron-plates`, `burner-copper-plates`, `make-red-science`, `goal-stack`, `critic-check`) — not `skill` / `*` broadly. Skills are OpenCode procedures; game actions stay on Factorio MCP tools.

### Check

```bash
cd player
opencode mcp list
```

Expect `factorio` connected. On some OpenCode builds (e.g. 2.4.5) `mcp list` can show empty even when the server is attached — confirm with a real `factorio_ping` / `factorio_get_state` tool call if the list looks blank ([#56](https://github.com/s1rlon/factogent/issues/56)). Locally, confirm allowlisted skills are listed/loadable (`skill` tool → burner + red-science + `goal-stack` / `critic-check`). Cloud builds usually lack OpenCode; run this locally.

## Other MCP clients

Reuse `instructions.md` as the system prompt. Launch the server with:

```bash
python3 <repo>/factorio-mcp/server.py
```

**No-LLM reference paths:** `#89` walk-without-mine — `factorio-mcp/smoke_move.py` (`move` → `get_state.agent.position`); `#8` iron vertical — `factorio-mcp/smoke_mine_iron.py` (`observe` → world-state iron find → `mine` → `get_state` poll); `#10` burner plates — `factorio-mcp/smoke_burner_plates.py` (place/fuel drill+furnace → insert ore → take plates); `#12` goal/critic — `factorio-mcp/smoke_goal_critic.py` (ordered milestone checks over live MCP snapshots); `#13` red science — `factorio-mcp/smoke_red_science.py` (plates → gear → `automation-science-pack`). Not an RCON CLI bypass; see [`factorio-mcp/README.md`](../factorio-mcp/README.md). Skills live in [`skill-library/`](../skill-library/).

**Join-and-watch (not this harness):** consultant observes scripted move+mine demos without OpenCode — `factorio-mcp/demo_join_watch_move_mine.py` (#93). Join recipe: [`docs/operations.md`](../docs/operations.md#join-and-watch-demos-capability-gates). LLM play while a human watches remains [#50](https://github.com/s1rlon/factogent/issues/50).

Architecture: [`docs/architecture.md`](../docs/architecture.md#player-harness).
