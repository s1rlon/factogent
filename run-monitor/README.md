# run-monitor

Read-only, zero-dependency local web dashboard for watching Factorio `qa/` `milestone-run` and `player/` sessions in a browser tab — with **zero agent visibility** and zero prompt/token overhead.

## Quickstart

Start the monitor in a separate terminal alongside your local Factorio + `qa/` or `player/` run:

```bash
# Watch progress up to red-science-automated on http://127.0.0.1:8765
python3 run-monitor/serve.py --target red-science-automated

# Watch the full shipped milestone ladder (all 21 milestones through space-science-online)
python3 run-monitor/serve.py
```

Open `http://127.0.0.1:8765` in your browser. The UI auto-refreshes every `2s`.

- **With MCP trace (`#482`):** when `FACTOGENT_TRACE_LOG=1` is enabled on `factorio-mcp`, `run-monitor` tails `.cache/mcp-events.jsonl` incrementally and displays live tool calls, latencies, errors, `THINKING` idle gaps, and `THRASHING` error streaks.
- **Without MCP trace:** if `.cache/mcp-events.jsonl` does not exist yet, `run-monitor` degrades gracefully (`trace.available: false`) and continues polling live Factorio state and `critic` milestones over RCON.

## CLI flags

| Flag | Default | Description |
|---|---|---|
| `--target <id>` | *(all milestones)* | Target milestone ID from `goal-stack/milestones.py` (validated at startup) |
| `--host <addr>` | `127.0.0.1` | Bind address (localhost default) |
| `--port <port>` | `8765` | Bind TCP port |
| `--trace <path>` | `<repo>/.cache/mcp-events.jsonl` | Path to `#482` JSONL tool trace file |
| `--interval <sec>` | `3.0` | RCON + `critic` poll interval in seconds |
| `--stall-seconds <sec>` | `300` | No milestone or world-fingerprint change threshold for `STALLED` |
| `--thinking-seconds <sec>` | `30` | Gap since last MCP trace event for `THINKING` |
| `--thrash-streak <n>` | `3` | Consecutive failing calls on the same tool for `THRASHING` |

## Health states (priority order)

Evaluated deterministically in `run-monitor/state.py`:

1. **`DISCONNECTED`** — latest RCON/MCP read failed (including `ping` reporting `rcon: "not connected"` when Factorio is unreachable).
2. **`REACHED`** — `--target` milestone is currently passing (or all shipped milestones pass when `--target` is omitted).
3. **`THRASHING`** — last `--thrash-streak` trace events all failed (`ok == false` or `is_error == true`) on the same tool while the trace is active and recent.
4. **`STALLED`** — no milestone reach and no agent position / inventory / research / entity-count fingerprint change for ≥ `--stall-seconds`.
5. **`THINKING`** — trace is available and time since the last MCP tool event is ≥ `--thinking-seconds` (while not yet `STALLED`).
6. **`ACTIVE`** — connected and progressing.

## Notes & caveats

- **Mid-run attach:** starting `run-monitor` partway through an already-running session records already-passing milestones at first-observed wall-clock time (not retroactively from game tick `0`).
- **Fast read-only polling (`entity_inventories` caveat):** v0 `collector.py` intentionally sticks to the 5 fast read-only calls (`get_state`, `get_inventory`, `get_research`, `observe`, `observe_counts`) so background polling stays lightweight and never stalls Factorio ticks. Because `critic/automation.py:check_steel_smelting_online` requires `steel_output >= 1` from `entity_inventories` (and `robotics-online` also inspects `entity_inventories` when construction robots only sit inside a roboport/chest rather than in-world), those two checks will not report passing from the 5 fast reads alone until a follow-up adds targeted `get_entity_inventory` enrichment.

## Security & isolation

- **Strictly read-only:** serves `GET`/`HEAD` on `/` and `/api/snapshot` only (`405 Method Not Allowed` on mutating HTTP methods, `404` otherwise). Never sends mutating RCON commands.
- **Localhost by default:** binds `127.0.0.1:8765`.
- **Zero agent visibility:** calls `factorio-mcp/mcp_actions.py` directly in-process, bypassing `server.py`'s trace hook (monitor polls never pollute `.cache/mcp-events.jsonl`) and staying outside `ANNOUNCE_TOOLS` (never emits in-game chat).
- **No secrets or host paths:** `/api/snapshot` never includes RCON host, port, password, or local filesystem paths. `index.html` renders all dynamic values with `textContent` / safe DOM builders (no `innerHTML`).

## Offline tests

```bash
python3 -m unittest discover -s run-monitor -v
```
