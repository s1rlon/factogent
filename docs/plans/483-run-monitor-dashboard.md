# Plan: Local read-only single-page web dashboard (`run-monitor/`)

**GitHub issue:** [#483](https://github.com/s1rlon/factogent/issues/483)  
**After merge tip at plan author:** [#475](https://github.com/s1rlon/factogent/pull/475) @ `d0d799b` on `main`  
**Companion parallel slice:** [#482](https://github.com/s1rlon/factogent/issues/482) (`docs/plans/482-mcp-trace-log.md`) — shares the pinned JSONL schema below with zero file overlap so both slices can implement in parallel.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Keep label **`parallel`** on `#483` (and `#482`); set Issue Status **`Todo`** while awaiting auditor signoff (PM/consultant if Cloud token lacks Projects write). Do **not** steal sole `active-plan` from the play-milestone critical path (`#462`).
- Disjoint from `#482`: `#483` owns the new root tool directory `run-monitor/` + one Offline CI discover step in `.github/workflows/ci.yml` + `docs/architecture.md` top-level dirs table row. It degrades gracefully when `.cache/mcp-events.jsonl` does not yet exist, so `#482` and `#483` can implement, review, and merge in either order.

## Goal

Ship a self-contained, Python 3 stdlib local web dashboard under `run-monitor/` so a human can open `http://127.0.0.1:8765` in a browser tab and immediately see **status** (`ACTIVE` / `THINKING` / `STALLED` / `THRASHING` / `REACHED` / `DISCONNECTED`), **milestone ladder progress & split timings** (from live read-only RCON + `goal-stack` / `critic`), **agent/factory state**, and **recent MCP tool calls** (from `#482`'s JSONL trace) — with **zero agent visibility** and zero third-party build/runtime dependencies. **Agents do not merge.**

## Shared contract (pinned for parallel `#482`)

- **Default trace path:** `<repo-root>/.cache/mcp-events.jsonl` (overridable via `--trace <path>`).
- **Expected JSONL line shape** (produced by `#482`):
  `{"ts": str, "tool": str, "args": dict, "ok": bool, "is_error": bool, "duration_ms": int, "error_hint"?: str}`
- **Graceful degradation:** if the trace file is missing, empty, truncated/recreated between runs, or contains a partial/malformed trailing line, `run-monitor` skips bad lines, keeps serving live RCON/critic world state, and marks `trace_available: false` (or `true` once readable) without crashing.

## Architecture & module shape (no megafile)

New self-contained top-level tool directory `run-monitor/` (matching peer tool layout per `docs/architecture.md`):

| File | Responsibility |
|---|---|
| `run-monitor/__init__.py` | Package marker / version |
| `run-monitor/collector.py` | Read-only Factorio snapshot fetch via in-process `factorio-mcp/mcp_actions.py` (`ping`, `get_state`, `get_inventory`, `get_research` with `{"filter":["researched","current"]}`, `observe` radius `64` / limit `100`, `observe_counts`) + ordered evaluation over `goal-stack/api.py` and `critic/predicates.py`. **In-process calls bypass `server.py`'s trace hook** so monitor polling never pollutes `.cache/mcp-events.jsonl` and never emits `FACTOGENT_ANNOUNCE` chat. |
| `run-monitor/trace_tail.py` | Incremental JSONL tailer keeping a bounded ring buffer (default last `100` events), handling missing files, file truncation/inode rotation, and malformed lines safely. |
| `run-monitor/state.py` | Thread-safe in-memory run tracker: records `started_at`, first-reached UTC timestamp + split `duration_s` per milestone, extracts concise agent/factory summary (tick, pos, moving/mining/crafting, `last_error`, current research + %, top inventory items, key entity counts), computes health status (`REACHED`, `DISCONNECTED`, `THRASHING`, `STALLED`, `THINKING`, `ACTIVE`), and produces the sanitized JSON dict for `/api/snapshot`. |
| `run-monitor/serve.py` | CLI (`--target`, `--host` default `127.0.0.1`, `--port` default `8765`, `--trace`, `--interval` default `3.0`, `--stall-seconds` default `300`, `--thinking-seconds` default `30`, `--thrash-streak` default `3`) + background poll thread + stdlib `ThreadingHTTPServer` serving `GET /` and `GET /api/snapshot` (`405` on non-GET/HEAD; `404` otherwise). |
| `run-monitor/index.html` | Self-contained single-page dark-theme HTML/CSS/JS dashboard (zero CDN/npm deps): polls `/api/snapshot` every `2s`, renders header status badge + progress bar + elapsed/tick, milestone ladder (`✓` + split timing, `→` active gate + `critic` missing-signal detail, upcoming gates), agent/factory card, and live MCP tool feed with highlighted error/thrash streaks. Escapes all dynamic text (`textContent` / safe DOM builders — no unsafe `innerHTML`). |
| `run-monitor/test_run_monitor.py` | Offline `unittest` suite (injected fake collector + tmp trace files + live localhost ephemeral-port HTTP smoke) — no Factorio/RCON required. |
| `run-monitor/README.md` | Quickstart, CLI flags, health-state definitions, and security note (read-only, localhost default, no RCON secrets exposed). |

### Health classification rules (deterministic, unit-tested)

Evaluated in priority order inside `run-monitor/state.py`:

1. **`DISCONNECTED`** — latest RCON/MCP read failed (Factorio unreachable / auth error).
2. **`REACHED`** — `--target` milestone is currently passing (or all shipped milestones pass when `--target` is omitted).
3. **`THRASHING`** — last `N` (default `3`) trace events all have `ok == false` (or `is_error == true`) on the same `tool` (only when trace is available and recent).
4. **`STALLED`** — no milestone reach **and** no agent position/inventory/research/entity-count fingerprint change for ≥ `--stall-seconds` (default `300s`).
5. **`THINKING`** — trace is available and time since last MCP event is ≥ `--thinking-seconds` (default `30s`) while not yet `STALLED`.
6. **`ACTIVE`** — otherwise (live world connected and progressing / calling tools).

## In scope

- All files in `run-monitor/` listed above (stdlib Python 3 + vanilla HTML/CSS/JS).
- Add a `run-monitor offline suites` step (`python3 -m unittest discover -s run-monitor -v`) to `.github/workflows/ci.yml`.
- Add one `run-monitor/` row to the top-level dirs table in `docs/architecture.md`.
- **Expected size:** ~420–480 lines net across clean domain modules (≪ 500 lines net; keep HTML/CSS compact and crisp).

## Out of scope

- MCP trace writer itself (`#482`, separate parallel PR).
- Any write/control buttons in the web UI (start/stop Factorio, send RCON, pause agent) — strictly **read-only**.
- In-game Factorio Lua HUD overlay or mod changes.
- Polling GitHub Issues (`gh issue list`) from the monitor server (deferred follow-up if desired).
- Any changes to `factorio-mcp/`, `factorio-api/`, `goal-stack/`, `critic/`, `qa/`, or `player/`.
- Merging (agents do not merge).

## Player skills

- **N/A** — human-only read-only local dashboard. Adds no MCP tools, modifies no game/mod behavior, and is completely invisible to `player/` and `qa/` agents.

## Steps

1. Wait for auditor **`Plan signoff: SIGNOFF`** on `#483`.
2. Implement `run-monitor/trace_tail.py` and `run-monitor/state.py` (milestone timing capture, world-change fingerprinting, health classification, sanitized snapshot builder).
3. Implement `run-monitor/collector.py` calling `factorio-mcp/mcp_actions.py` directly in-process + `goal-stack` / `critic` evaluation (validating `--target` against `MILESTONE_IDS` at startup).
4. Implement `run-monitor/serve.py` and `run-monitor/index.html` (read-only `GET /` and `GET /api/snapshot`, `127.0.0.1:8765` default, safe DOM rendering).
5. Add offline unit tests in `run-monitor/test_run_monitor.py` covering: milestone first-reach + split duration tracking, all 6 health states, trace tailing (missing, append, truncate/rotate, malformed JSON), secret-free `/api/snapshot` output, and HTTP `GET /`, `GET /api/snapshot`, `404`, `405`.
6. Add `run-monitor/README.md`, wire `run-monitor` into `.github/workflows/ci.yml`, and add the `run-monitor/` row in `docs/architecture.md`.
7. Open a small `feat(run-monitor):` PR referencing `#483`, this plan, and the auditor signoff Issue; verify Offline CI green; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#483`.
- [ ] `python3 run-monitor/serve.py --target <id>` binds `127.0.0.1:8765` by default and serves a working single-page UI + `/api/snapshot` JSON.
- [ ] Works both with `#482`'s `.cache/mcp-events.jsonl` present and cleanly without it (`trace_available: false`).
- [ ] Monitor polling calls `mcp_actions` in-process and never writes to `.cache/mcp-events.jsonl` or triggers in-game `announce` chat.
- [ ] `/api/snapshot` never includes RCON host/port/password or host paths; UI renders dynamic strings safely (no XSS via `innerHTML`).
- [ ] Offline CI green (`.github/workflows/ci.yml`, including the new `run-monitor` suite); PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **PR line budget (~420–480 LOC):** `index.html` + 5 Python modules + tests can easily creep past 500 lines if CSS/markup gets verbose. Keep CSS concise and modularize cleanly; if tests + HTML threaten > 550 lines, keep `index.html` lean (~130 lines) without dropping any required panel.
- **Post-assembler `entity_inventories`:** `critic` automation predicates (`assembler-producing`, `red-science-automated`, `logistic-science-automated`, `steel-smelting-online`) can already verify via `observe` status/fluidboxes and `get_research`; v0 `collector.py` intentionally sticks to the 5 fast reads (`get_state`, `get_inventory`, `get_research`, `observe`, `observe_counts`) so polling stays lightweight and never stalls Factorio ticks. Targeted `get_entity_inventory` enrichment can be a tiny follow-up if needed.
- **Mid-run attach:** starting `run-monitor` partway through an already-running QA session marks already-passing milestones as reached at first-observed time (not retroactively from game tick 0) — document this clearly in `run-monitor/README.md`.

## Durable why (staged for PM backport)

**Target ai-memory page:** `decisions/human-run-monitor.md` (shared with `#482`)

- **Decision:** Build a separate, stdlib-only, read-only local web dashboard (`run-monitor/`) that combines in-process RCON/`critic` polling with `#482`'s JSONL MCP trace log, with zero agent visibility.
- **Why:** Humans running local QA `milestone-run` or `player/` sessions had no glanceable way to see milestone progress, timing, live actions, or stalls without scrolling raw CLI output or opening a desktop Factorio client. Keeping the monitor outside the agent's MCP/prompt surface preserves token budgets and keeps milestone timings trustworthy even if the agent stalls or crashes.
- **Consequences:** Adds one self-contained root tool directory (`run-monitor/`) + Offline CI suite; zero runtime dependencies; works for both `qa/` and `player/` runs.
