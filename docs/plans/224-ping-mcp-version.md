# Plan: Expose running MCP `SERVER_INFO` version on `ping`

**GitHub issue:** [#224](https://github.com/s1rlon/factogent/issues/224)
**After merge:** [#241](https://github.com/s1rlon/factogent/pull/241) @ `e2e6d37` (centralize offline mod/MCP version pins / #240). Prior play-loop slice [#235](https://github.com/s1rlon/factogent/issues/235) / [#239](https://github.com/s1rlon/factogent/pull/239) shipped craft production-stat credit. Consultant nominates **#224** next: version on **`ping` only** so `qa` can verify the running process against checkout.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#224](https://github.com/s1rlon/factogent/issues/224) the sole `active-plan`.** Clear `active-plan` from every other Issue. Remove the historical **`parallel`** label from #224 while it occupies the sequenced slot (per [`docs/workflow.md`](../workflow.md): at most one `active-plan`). Do **not** fold [#229](https://github.com/s1rlon/factogent/issues/229) / [#225](https://github.com/s1rlon/factogent/issues/225) / leftover #227 Q3b retest into this feature PR.

| Queue | Why separate |
|---|---|
| **#224 (this plan)** | Stale long-lived `factorio-mcp` Python process is undetectable; expose `SERVER_INFO.version` on `ping` for QA vs checkout |
| #227 / #235 | Craft taxonomy + stats credit shipped; Q3b retest is a post-merge `qa` dispatch, not this PR |
| #229 / #225 | Lab feed / character lifecycle — unrelated |

## Goal

Make a **running** Factorio MCP server’s identity readable through the **`ping` tool result** (not every tool, not `get_state`), so coordinator-dispatched **`qa`** can compare that value to the on-disk checkout (`mcp_constants.SERVER_INFO` / `version_pins()["mcp"]`) and file drift as a finding. Done means: successful `tools/call ping` returns compact JSON including the process-loaded `SERVER_INFO.version`; offline tests cover it; QA + review docs state the comparison and the version-bump expectation. **Agents do not merge.**

## Today on `main` (`e2e6d37`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.13** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.10** (`name`: `factorio-mcp`) — handshake `initialize.serverInfo` only |
| [`call_tool("ping")`](../../factorio-mcp/mcp_actions.py) | RCON `factogent.ping` → plain text **`pong`**; no MCP version |
| `get_state` | Reports **mod**/game state (incl. mod version indirectly via docs/markers) — **not** the Python MCP process version |
| Offline pins ([`mcp_test_support.version_pins`](../../factorio-mcp/mcp_test_support.py) / #240) | Single SoT for offline equality: mod `info.json` + `SERVER_INFO` |
| Smokes / live | Assert `tool_text(ping) == "pong"` (exact string) |
| QA ([`qa/instructions.md`](../../qa/instructions.md)) | Step 4 verify+break — **no** running-vs-checkout MCP version check |
| Review ([`review/AGENTS.md`](../../review/AGENTS.md)) | No checklist item to bump `SERVER_INFO` on MCP-affecting PRs |

### Root cause (binding)

OpenCode (and similar) attach `factorio-mcp/server.py` as a **long-lived** process. Python imports freeze at spawn; PRs merged afterward leave the process serving **stale** code while git checkout looks current. Agents cannot read `initialize.serverInfo` via tools; `ping` → `pong` only proves the **mod** answers RCON.

## Contract (binding for implementor)

### Consultant constraint

**Expose running MCP version on `ping` only.** Do **not** add `SERVER_INFO.version` to every tool result. Do **not** put it on `get_state` (that surface is game/mod state).

### Successful `ping` result shape

1. Still call RCON `factogent.ping` first. Mod body remains the string **`pong`** (no Lua / `info.json` change required for this slice).
2. On success (mod returns `pong`), MCP returns **JSON text** (compact separators), not bare `pong`:

```json
{"ok":"pong","mcp_version":"0.3.11"}
```

   - `ok` must be the string `"pong"` (mod liveness).
   - `mcp_version` must equal the **process-imported** `SERVER_INFO["version"]` (same object used in `initialize` handshake) — not a re-read from disk after spawn, not the mod `info.json` version.
3. Enrichment is **Python-side only** in `call_tool` / a tiny ping helper — do not teach the Lua mod about MCP versions.
4. Error paths (`rcon unreachable`, auth, empty reply, …) stay **unchanged short `isError` texts** — no version field on failures (keeps error table stable; QA drift check runs after a successful ping).

### Versions

- Mod `info.json`: **unchanged** (**0.3.13**).
- MCP `SERVER_INFO`: **0.3.10 → 0.3.11** (tool result contract change). Offline #240 pin site continues to read `SERVER_INFO` — no new scattered literals.

### Drift detection (docs / QA)

- **`qa/instructions.md`:** in Start or Verify+break, require: call `ping`, parse `mcp_version`, compare to checkout `factorio-mcp/mcp_constants.py` `SERVER_INFO.version` (or `version_pins()["mcp"]` via a one-liner). Mismatch → finding (stale MCP process); tell operator to `/reload` coordinator MCP or relaunch `qa` so the server respawns. Do **not** invent a new MCP tool for this.
- **`review/AGENTS.md`:** add one inspection bullet — PRs that change `factorio-mcp/` behavior or `factorio-api/rcon_client.py` imports used by MCP **must** bump `SERVER_INFO.version` (or explicitly justify why not). Missed bump = finding.
- **`factorio-mcp/README.md`** (+ short `docs/factorio-api.md` / architecture touch if the tools table lists `ping` → `pong`): document the JSON shape and that `mcp_version` is the **running process**, not the mod.

### Rejected / deferred

| Alternative | Why not |
|---|---|
| Version on every tool / `get_state` | Consultant: **ping only** |
| Git SHA / `git describe` at startup | Optional later; SemVer bump + review checklist is enough for this slice; SHA adds process/env complexity |
| New `get_mcp_info` tool | Unnecessary surface; `ping` is the existing liveness probe |
| Lua/mod version in `ping` | Already separable via mod/`get_state` docs; this slice is **Python MCP process** drift |

## In scope

- [`factorio-mcp/mcp_actions.py`](../../factorio-mcp/mcp_actions.py) (and/or tiny helper): successful `ping` → JSON with `ok` + `mcp_version` from `SERVER_INFO`.
- [`factorio-mcp/mcp_constants.py`](../../factorio-mcp/mcp_constants.py): bump `SERVER_INFO` **0.3.11**; update `ping` tool description to mention JSON + `mcp_version`.
- Smokes / demo / offline fakes that assert exact `"pong"`: accept the new JSON (shared helper preferred — e.g. parse `ok == "pong"`).
- Tests:
  - **Offline:** `tools/call ping` against closed port still hides password sentinel; with a stubbed successful remote (or unit test of the enrich path) assert JSON keys + `mcp_version == SERVER_INFO["version"]` / `version_pins()["mcp"]`. Keep #240 single pin site.
  - **Live (`FACTOGENT_LIVE=1`):** `test_ping_and_get_state` asserts parsed `ok == "pong"` and `mcp_version` matches process `SERVER_INFO`.
- Docs: README tools table; QA instructions drift step; review checklist bullet; minimal `docs/factorio-api.md` note that MCP `ping` wraps mod `pong` with `mcp_version` (mod remote still returns `"pong"`).
- **Why one PR:** one enrich path + bump + test/smoke/doc updates. Expected **≈ 80–200 lines net**.

## Out of scope

- Putting version on `get_state` or other tools.
- Auto-restart / file-watch reload of the MCP process.
- Capturing git SHA at startup.
- Changing Lua `factogent.ping` or bumping mod `info.json`.
- Closing #227 or re-running Q3b in this PR (separate `qa` dispatch).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Implement successful-`ping` JSON enrich per Contract; bump MCP **0.3.11**; update tool description.
3. Fix smokes/demo/offline fakes + offline/live asserts; keep version SoT via `version_pins`.
4. Docs: README, QA instructions (running vs checkout → finding), review checklist (bump `SERVER_INFO` on MCP-affecting PRs), short API note.
5. Open small `feat:` PR referencing #224. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Successful `tools/call ping` returns JSON with `ok: "pong"` and `mcp_version` equal to process `SERVER_INFO.version`; other tools unchanged.
- [ ] Offline CI green; live ping assert updated; smokes accept the new shape.
- [ ] `qa/instructions.md` documents running-vs-checkout comparison as a finding; `review/AGENTS.md` records the version-bump expectation.
- [ ] MCP **0.3.11**; mod stays **0.3.13**; feature PR reviewable (≪ 500 lines net); agents do not merge.

## Risks / open questions

- **Smoke churn:** every smoke/`demo` that hard-codes `"pong"` must move to JSON parse — prefer one shared `ping_ok(result) -> bool` helper under `factorio-mcp/` to avoid N divergent checks.
- **Clients that display raw ping text:** OpenCode/qa will see JSON instead of `pong` — acceptable; document in README.
- **Issue Status `Todo`:** Cloud tokens often lack Projects write — **PM/consultant** set GitHub Project Status to `Todo` if the UI still shows Backlog. Labels: `#224` is sole **`active-plan`** (planner cleared `parallel` for the sequenced slot).

## Durable why (staged for PM backport)

**Target page:** `decisions/mcp-ping-exposes-server-info-version.md`

**Decision:** The running Factorio MCP process exposes `SERVER_INFO.version` only via the **`ping` tool result** (JSON `mcp_version`), so agents/QA can detect stale long-lived MCP servers against checkout. Not on every tool; not on `get_state`.

**Why:** MCP Python imports freeze at process start; OpenCode does not reload on `.py` edits. Handshake `serverInfo` is not available as a tool result. `get_state` is game/mod state. Consultant: version on ping only for QA verification.

**Consequences:** Implementors enrich successful `ping` in Python; bump `SERVER_INFO` when MCP behavior changes; reviewers check that bump; `qa` treats mismatch as a finding and asks for MCP reload/relaunch. Git SHA identity and auto-reload stay future work.
