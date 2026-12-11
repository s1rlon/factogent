# Plan: Opt-in redacted JSONL tool call trace log (`factorio-mcp`)

**GitHub issue:** [#482](https://github.com/s1rlon/factogent/issues/482)  
**After merge tip at plan author:** [#475](https://github.com/s1rlon/factogent/pull/475) @ `d0d799b` on `main`  
**Companion parallel slice:** [#483](https://github.com/s1rlon/factogent/issues/483) (`docs/plans/483-run-monitor-dashboard.md`) — shares the pinned JSONL contract below with zero file overlap so both slices can implement in parallel.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Keep label **`parallel`** on `#482` (and `#483`); set Issue Status **`Todo`** while awaiting auditor signoff (PM/consultant if Cloud token lacks Projects write). Do **not** steal sole `active-plan` from the play-milestone critical path (`#462`).
- Disjoint from `#483`: `#482` owns `factorio-mcp/` + OpenCode/QA configs; `#483` owns `run-monitor/` + CI entry. Both can implement, review, and merge in either order.

## Goal

Add an opt-in, env-gated JSONL activity trace sink (`FACTOGENT_TRACE_LOG`) at the `factorio-mcp/server.py` `tools/call` boundary so humans (and the `run-monitor/` dashboard in `#483`) can observe live MCP tool calls, latency, and error/thrash streaks during local QA `milestone-run` and `player/` runs — with **zero agent visibility**, zero new MCP tools, and zero token overhead. **Agents do not merge.**

## Shared contract (pinned for parallel `#483`)

### Environment variable & default path

- **`FACTOGENT_TRACE_LOG`** controls tracing:
  - Unset, empty, or `"0"` → **disabled** (default; Offline CI and bare scripts stay quiet).
  - `"1"` → resolves to `<repo-root>/.cache/mcp-events.jsonl` (computed via `Path(__file__).resolve().parent.parent / ".cache" / "mcp-events.jsonl"` so `cwd` in root, `qa/`, or `player/` all land on the same gitignored file).
  - Any other non-empty string → explicit file path (absolute as-is; relative resolved against `Path.cwd()`).

### JSONL record schema (one compact UTF-8 JSON object + `\n` per `tools/call`)

```json
{"ts":"2026-12-11T08:55:01.234Z","tool":"place","args":{"name":"stone-furnace","x":12.5,"y":-4.5},"ok":false,"is_error":false,"duration_ms":42,"error_hint":"cannot place"}
```

| Field | Type | Required | Contract |
|---|---|---|---|
| `ts` | string | yes | UTC ISO-8601 timestamp with millisecond precision and `Z` suffix |
| `tool` | string | yes | Invoked MCP tool name (`"<unknown>"` if missing/non-string) |
| `args` | object | yes | Redacted copy of tool arguments; if compact UTF-8 JSON exceeds `512` bytes, replace with `{"_truncated":true,"preview":"<redacted-prefix>…"}` |
| `ok` | bool | yes | `false` if `is_error` is `true` **or** first text content parses as a JSON dict with `ok is False`; else `true` |
| `is_error` | bool | yes | Mirrors MCP `result["isError"]` |
| `duration_ms` | int | yes | Non-negative monotonic elapsed milliseconds for the `tools/call` dispatch |
| `error_hint` | string | optional | Included **only** when `not ok` or `is_error`; redacted, single-line (`\r`/`\n` collapsed), ≤ `160` chars from JSON `error` field or `isError` text |

### Trace hook placement

- Hook exclusively inside `factorio-mcp/server.py` (`tools/call` handling), **not** inside `factorio-mcp/mcp_actions.py`. This ensures read-only in-process callers (such as `run-monitor/collector.py` in `#483`) never pollute `.cache/mcp-events.jsonl` with monitor polling reads.

## In scope

- **`factorio-mcp/mcp_trace.py`** (new domain module):
  - `trace_path()` resolving `FACTOGENT_TRACE_LOG` (`1` shorthand, explicit path, disabled default).
  - Redaction reusing secret/path helpers from `factorio-mcp/mcp_announce.py` (export/share `_redact_args` or equivalent clean public helper without duplicating regexes).
  - `build_trace_event(tool, arguments, result, duration_ms)` producing the pinned schema above.
  - `record_tool_call(tool, arguments, result, duration_ms)` — creates parent dir if needed, opens in append mode (`"a"`, UTF-8), writes one line + flush; catches all `OSError`/serialization exceptions and logs via `LOG.warning` (never fails the tool call).
- **`factorio-mcp/server.py`**:
  - Extract a small `_dispatch_tool_call(name, arguments)` helper inside `handle_request`, measure `time.monotonic()` around it, and call `record_tool_call(...)` before returning the unchanged `_rpc_result(...)`.
- **`SERVER_INFO.version` bump** in `factorio-mcp/mcp_constants.py` (**0.3.30 → 0.3.31** at plan author; bump the then-current patch if `main` moved): `tools/call` gains an opt-in JSONL side-effect, so `ping.mcp_version` must detect stale long-lived MCP processes. Keep the offline pin site (#240 / `version_pins()`) and any README / docs `v0.3.*` MCP markers in sync — no new scattered literals. (No deliberate no-bump: this is an MCP process behavior change.)
- **`factorio-mcp/test_mcp_trace.py`** (new dedicated offline unittest file — do not bloat `test_offline.py`):
  - Disabled default writes nothing.
  - `FACTOGENT_TRACE_LOG=1` resolves to `<repo-root>/.cache/mcp-events.jsonl`; explicit path honored.
  - Redacts secret keys (`password`, `token`, `secret`), env values (`FACTOGENT_RCON_PASSWORD`/`HOST`/`PORT`), and absolute host paths in both `args` and `error_hint`.
  - Truncates oversized `args` (> 512 bytes) and multi-line/long `error_hint` (> 160 chars).
  - Sets `ok=false` for both `isError=true` and `{"ok": false, "error": "..."}` payloads; `ok=true` for normal results.
  - Best-effort isolation: unwritable/directory path logs warning and still returns the normal MCP tool result.
  - Integration check via `server.handle_request({"jsonrpc":"2.0","id":1,"method":"tools/call",...})` confirming unchanged RPC response shape.
- **Harness configs & docs:**
  - Add `"FACTOGENT_TRACE_LOG": "1"` alongside `"FACTOGENT_ANNOUNCE": "1"` in `opencode.jsonc`, `qa/opencode.jsonc`, and `player/opencode.jsonc`.
  - Document `FACTOGENT_TRACE_LOG` in `factorio-mcp/README.md` and note `FACTOGENT_TRACE_LOG=1` on the Local Grok CLI attach snippet in `qa/README.md`.
- **Expected size:** ~220–300 lines net across small domain files (≪ 500 lines net).

## Out of scope

- Web dashboard / viewer UI (`#483`, separate parallel PR).
- Any new MCP tools in `tools/list` or agent-readable trace APIs.
- Log rotation / compression daemons (deferred unless local files grow unexpectedly).
- Changes to `factorio-api/` mod Lua, `goal-stack/`, `critic/`, `world-state/`, or `.github/workflows/ci.yml` (`factorio-mcp` is already discovered by Offline CI).
- Merging (agents do not merge).

## Player skills

- **N/A** — human-only observability sink. Adds no MCP tools, changes no tool schemas/behavior/responses seen by the playing model, and introduces no Factorio mechanics. No `skill-library/` or `player/instructions.md` / `qa/instructions.md` changes.

## Steps

1. Wait for auditor **`Plan signoff: SIGNOFF`** on `#482`.
2. Expose a clean public redaction helper in `factorio-mcp/mcp_announce.py` (e.g. `redact_args`) if needed, and create `factorio-mcp/mcp_trace.py` implementing the pinned schema, path resolution, bounds, and best-effort append.
3. Wire `record_tool_call` into `factorio-mcp/server.py` around `tools/call` dispatch without altering RPC responses.
4. Bump `SERVER_INFO.version` in `factorio-mcp/mcp_constants.py` (**0.3.30 → 0.3.31**, or next patch if already higher on `main`); refresh any README / docs MCP `v0.3.*` markers that pin the process version (offline `version_pins()` continues to read `SERVER_INFO` — no new hardcoded asserts).
5. Add offline unit tests in `factorio-mcp/test_mcp_trace.py`.
6. Enable `"FACTOGENT_TRACE_LOG": "1"` in `opencode.jsonc`, `qa/opencode.jsonc`, and `player/opencode.jsonc`; update `factorio-mcp/README.md` and `qa/README.md`.
7. Open a small `feat(mcp):` PR referencing `#482`, this plan, and the auditor signoff Issue; verify Offline CI green; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#482`.
- [ ] `FACTOGENT_TRACE_LOG` default is off; `1` writes `<repo-root>/.cache/mcp-events.jsonl`; explicit paths work.
- [ ] Every `tools/call` appends one valid, redacted, bounded JSONL line matching the pinned schema; trace errors never fail tool calls.
- [ ] `SERVER_INFO.version` bumped in `factorio-mcp/mcp_constants.py` (plan-author target **0.3.31**); offline pin site / any MCP `v0.3.*` doc markers stay in sync so `ping.mcp_version` detects stale MCP processes.
- [ ] OpenCode configs (`opencode.jsonc`, `qa/opencode.jsonc`, `player/opencode.jsonc`) enable `FACTOGENT_TRACE_LOG=1`; `factorio-mcp/README.md` and `qa/README.md` document it.
- [ ] `tools/list`, tool responses, and agent instructions/skills remain untouched.
- [ ] Offline CI green (`.github/workflows/ci.yml`); PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **Concurrent appends:** multiple local MCP processes writing to `.cache/mcp-events.jsonl` use small single-`write()` appends (< 1 KB, atomic under POSIX `O_APPEND` on local filesystems). If an operator runs two sessions simultaneously, passing distinct explicit `FACTOGENT_TRACE_LOG` paths keeps streams separate.
- **Unbounded file growth over days:** acceptable for v0 (`.cache/` is disposable and gitignored); operators can truncate/delete `.cache/mcp-events.jsonl` between runs, and `#483` handles truncation/missing files cleanly.

## Durable why (staged for PM backport)

**Target ai-memory page:** `decisions/human-run-monitor.md` (shared with `#483`)

- **Decision:** Log MCP tool activity to an opt-in, redacted local JSONL file at the `factorio-mcp/server.py` `tools/call` boundary (`FACTOGENT_TRACE_LOG`), completely invisible to the agent.
- **Why:** Humans watching local QA `milestone-run` and `player/` runs need live visibility into what the agent is doing and whether it is thrashing, without spending model tokens, adding prompt instructions, or relying on agent self-reporting. Hooking `server.py` covers all harnesses (Local Grok, OpenCode, `player/`) while keeping in-process read-only monitors (`#483`) out of the trace stream.
- **Consequences:** Zero prompt/MCP surface changes; Offline CI stays quiet with env unset; `#483` can tail the exact same schema independently.
