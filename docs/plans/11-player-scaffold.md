# Plan: Factorio MCP server + `player/` workspace (local, OpenCode-ready)

**GitHub issue:** #11 (title/body still say `repl` + `agent` — see [Board cleanup](#board-cleanup-localconsultant))
**After merge:** #39 @ `daf1b71`
**Status:** done
**Supersedes:** the #39 plan (Python `repl/` `exec` runner + `FilePolicy` loop), its closed revision PR #43, and the first revision of PR #44 (a Node/TS Agent SDK scaffold). The consultant rejected both shapes. The Agent SDK is out because it only runs Cursor-hosted models, and the player's model runs locally on the local model host (role label; no private hostname in git). Audit findings #40 (exit codes) and #41 (sandbox wording), and signoff #42 (`REQUEST CHANGES`), target the old design and are **obsolete** under this plan.

## Goal

Land the player's **game interface** and its **workspace**, both local only:

- **`factorio-mcp/`**: a local **Factorio MCP server** over `factorio-api`/RCON, with two read-only tools, `ping` and `get_state`. Any local MCP client can launch it over stdio.
- **`player/`**: the instructions for the AI that plays, plus an OpenCode project config. That config starts the Factorio MCP server and defines a `player` agent that may use only those tools. OpenCode is the consultant's harness for talking to the model on the local model host. The instructions are plain Markdown, so any other local MCP client can reuse them.

Done means the MCP server passes its stdlib tests without Factorio and answers `ping` → `pong` and `get_state` → a live `tick` against a local headless server. From `player/`, `opencode mcp list` shows `factorio` connected.

A real play turn on Qwen4-35B-A3B is a follow-up Issue ([Player model](#player-model-follow-up-issue)). This slice does not need a model.

## In scope

- **`factorio-mcp/`** (new tool dir, Python 3 **stdlib only**, no pip/venv):
  - `server.py`: an MCP server on the **stdio** transport. It reads newline-delimited JSON-RPC 2.0 on stdin and writes responses on stdout. Logs go to stderr only.
    - Methods: `initialize`, `notifications/initialized` (no reply), `ping`, `tools/list`, `tools/call`. Any other request gets JSON-RPC `-32601`, so OpenCode's `server/discover` probe falls back fast. Notifications never get a reply. Bad JSON gets `-32700`.
    - `initialize` negotiation: it echoes the client's `protocolVersion` if that version is in its supported set (`2025-11-25`, `2025-06-18`, `2025-03-26`, `2024-11-05`), and otherwise answers with `2025-11-25`. It returns `capabilities: {tools: {}}`, `serverInfo`, and a one-line `instructions` ("Read-only Factorio tools over local RCON; trust live state.").
    - Tools (no input; `inputSchema` is an empty object; `annotations.readOnlyHint: true`):
      - `ping`: calls `remote.call("factogent","ping")` and returns text `pong`.
      - `get_state`: calls `remote.call("factogent","get_state")` and returns the compact JSON text (`tick`, `speed`, `surface_count`, `player_count`, `forces`).
    - Names match the `factogent` remote API. OpenCode exposes them as `factorio_ping` / `factorio_get_state` (`<server>_<tool>`).
    - RCON: it imports `RconClient`, `RconError`, and `load_password` from `../factorio-api/rcon_client.py` (path from `__file__`, not cwd). It reimplements neither RCON nor password loading. It honors `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT` (defaults `127.0.0.1:27015`). It opens one connection per call, and retries once on an empty body, like `rcon_client.py --ping/--state`.
    - Failures never crash the server and never become JSON-RPC errors. They return `isError: true` with one fixed, short text: `rcon unreachable`, `rcon auth failed`, `rcon password file missing`, `empty reply (is factogent-api loaded?)`, or `get_state reply was not JSON`. That includes catching `SystemExit` from `load_password`. The text **never** contains the password, its length, or an absolute host path.
  - `test_server.py` (`unittest`, no Factorio needed). It spawns `server.py` as a subprocess and checks:
    - the handshake and version echo;
    - that `tools/list` returns exactly `ping` and `get_state`;
    - `-32601` for an unknown method, and no reply to a notification;
    - that `tools/call ping` against a closed port (with `FACTOGENT_RCON_PASSWORD` set to a sentinel) returns `isError: true`, and the sentinel never appears on stdout or stderr.
    - A live case runs only when `FACTOGENT_LIVE=1`: `ping` returns `pong`, and `get_state` returns an integer `tick`.
  - `README.md`: what it is and the **local-only** rule (RCON private; Cloud delivery agents never get it). It also covers how to run the tests, how to wire it into any MCP client (`python3 <repo>/factorio-mcp/server.py`, stdio), and the env vars.
- **`player/`** (new top-level dir; instructions and client config only, no code):
  - `instructions.md`: the client-neutral prompt for the AI that plays, kept short. Contents:
    - Goal: complete Factorio, with the Space Age victory path and all four official expansion mods.
    - Act only through the Factorio MCP tools, and trust live game state over assumptions or memory. Win and progress checks come from live state, never achievements.
    - Today's tools are read-only (`ping`, `get_state`). When the AI needs a capability it does not have, it says which one and stops; it does not improvise raw Lua or shell.
    - Keep tool calls and replies terse, because the context budget is finite ([runtime](#player-model-follow-up-issue)).
  - `opencode.jsonc`: OpenCode project config (V2 schema, `$schema: https://opencode.ai/config.json`):
    - `mcp.servers.factorio`: `type: "local"`, `command: ["python3", "../factorio-mcp/server.py"]`, `protocol: "legacy"`, `codemode: false`. Codemode is off so the small local model sees plain tools.
    - `agents.player`: `mode: "primary"`, `system: "{file:./instructions.md}"`. Its `permissions` deny `*` and then allow `factorio_*`. The player cannot edit, run shell commands, or fetch from the web.
    - `default_agent: "player"`.
    - **No `model`, provider, endpoint, or key.** The local model-host provider lives in the consultant's global OpenCode config or local env, never in git.
  - `README.md`: what `player/` is, and the **local only** rule. It covers how to start a session (start the Factorio server, then `cd player && opencode`, which picks the `player` agent and the local model), and the `opencode mcp list` check. It also says how another MCP client reuses `instructions.md` and the server command, and links [`docs/architecture.md`](../architecture.md#player-harness).
- **Docs touch-ups at implement time** (the binding rename and shape already landed in this plan PR):
  - In `docs/architecture.md` and `docs/overview.md`, mark `player/` and `factorio-mcp/` as "exists (v0)".
  - Update `factorio-api/README.md` and `docs/factorio-api.md` to name `factorio-mcp/` as a consumer.
- **Why one reviewable PR:** about 8 small authored files. Expected size is **about 300–400 lines net** (server about 150, tests about 80, two READMEs about 80, instructions about 25, config about 25, docs about 10). There is no lockfile and no dependency. `factorio-api/` code is unchanged. If the implementor runs past 500 lines, the tests and live case stay, and the PR splits the `player/` files into their own PR.

## Out of scope

- **The model.** Configuring the local model-host provider, choosing a model id, and running a real play turn on Qwen4-35B-A3B all belong to the follow-up Issue (below / #50).
- Action tools (place, mine, craft) and multi-arg remote calls (#6), the world-state model (#7), goal-stack and critic (#12), and skills for burner or red science (#10, #13). The Factorio MCP server grows to carry #6 and #7.
- A persistent RCON connection, Streamable HTTP or LAN listeners, and MCP protocol `2026-07-28`. Stdio plus the legacy handshake is enough for local clients.
- Any **Agent SDK / Node / TypeScript** harness (`package.json`, lockfile, `tsconfig.json`, `bot/`). It is dropped, not deferred.
- Any in-process code-exec REPL. The old `repl/` design is dropped. If code synthesis is needed later, it becomes an isolated MCP tool in its own Issue.
- Changing `factorio-api/` code, including the runtime save name `.cache/saves/agent.zip`.
- Adding the Factorio MCP to `.cursor/` or any Cloud MCP config. Cloud delivery agents never get it.
- Editing GitHub Issues from cloud (403), ai-memory writes from cloud, and any MCP tunnel to the LAN memory server.

## Steps

1. Branch from `main`. Add `factorio-mcp/server.py` with the handshake, `tools/list`, and error mapping.
2. Add `factorio-mcp/test_server.py`. `python3 -m unittest discover -s factorio-mcp -v` passes with no Factorio running.
3. Live smoke on a host with Factorio (local machine, or a cloud Build that has the binary):
   - Start the server with `factorio-api/scripts/start-server.sh`.
   - `FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -v` passes: `ping` returns `pong`, and `get_state` returns an integer `tick`.
   - Stop the server, then run the suite again without `FACTOGENT_LIVE`. The `isError` case still passes, and the password never appears.
   - Paste the redacted output into the PR.
4. Add `player/instructions.md`, `player/opencode.jsonc`, `player/README.md`, and `factorio-mcp/README.md`, plus the doc touch-ups.
5. **Local OpenCode check** (consultant or local reviewer, before merge; cloud lacks OpenCode and the LAN model). From `player/`:
   - `opencode mcp list` shows `factorio` connected.
   - Optionally, a one-line session with the local model ("call ping and get_state, report the tick") shows that the tools are reachable. This is evidence only, not a gate.
   - If the local OpenCode version rejects a V2 field, fix the config to match that version and note it in the PR.
6. Run `rg -n -i 'agent.sdk|bot/(agent|tools|lib)|\brepl/|package\.json|tsconfig' -g '!docs/plans/**'`. The only expected hit is the "dropped" note at the end of `docs/architecture.md`.
7. Open a PR with a `feat:` commit referencing #11. A different agent reviews, and the consultant merges.

## Done when

- [ ] `factorio-mcp/` and `player/` exist with the files above. No `agent/`, `repl/`, `package.json`, `tsconfig.json`, or `bot/` exists anywhere.
- [ ] `python3 -m unittest discover -s factorio-mcp -v` passes without Factorio. The live run (`FACTOGENT_LIVE=1`) passes against a local server, and its output is recorded on the PR.
- [ ] The server uses only the stdlib plus `factorio-api/rcon_client.py`. Stdout carries only JSON-RPC. Tool failures are `isError` results with fixed text. No path ever puts the password in an argument, an output, or a log.
- [ ] `player/opencode.jsonc` starts `factorio-mcp` over stdio and restricts the `player` agent to `factorio_*`. It holds no model, endpoint, key, or host. `opencode mcp list` from `player/` shows `factorio` connected (local check, on the PR).
- [ ] `player/instructions.md` states the complete-the-game goal, the tools-only and live-state rules, and the "say what is missing" rule.
- [ ] `factorio-api/` code is unchanged, and no `.cursor/` change exposes the MCP to Cloud.
- [ ] Docs match: the root `AGENTS.md` and `docs/overview.md`/`architecture.md` describe `player/` + `factorio-mcp/` (from this plan PR, plus the implement-time touch-ups).
- [ ] The PR is ≪ 500 lines net and uses conventional commits. Auditor **`Plan signoff: SIGNOFF`** comes before coding.

## Player model (follow-up Issue)

The PM opens a new Issue, `feat: player model on the local model host (Qwen4-35B-A3B via OpenCode)` — filed as **#50**. It is **not** a gate for this slice.

- **Preference:** a locally hosted **Qwen4-35B-A3B** on the **local model host**, driven from **OpenCode** with `player/` as the workspace. Cloud catalog models are for delivery-loop agents (PM, planner, implementor, …) only, never the player.
- **Expected runtime characteristics** (consultant, 2026-12-08): about **128k-token context** and about **90 tok/s** generation. They are design inputs, not acceptance gates:
  - MCP tool outputs must stay compact; `get_state` and later observations are bounded.
  - Long sessions need history clipping or summarization (OpenCode `compaction`, later `context/`) well before 128k.
  - At about 90 tok/s, a 2k-token reply takes roughly 20 s, so favor short, tool-heavy turns over long prose.
- **That Issue's scope:**
  - The provider and model setup stays in local or global OpenCode config, never committed.
  - A first real turn: ping, then get_state, then report the tick.
  - Compaction settings for about 128k.
  - Whether the root delivery `AGENTS.md` leaking into player sessions (see Risks) needs a fix.

## Board cleanup (local/consultant)

Cloud agents get **403** on Issue edits, so these steps are queued for a local session. The PR body repeats them.

- Retitle #11 to `feat: factorio MCP server + player workspace (local)`. Change the body's done-when to: "`factorio-mcp/` serves `ping`/`get_state` over stdio to local RCON, with stdlib tests; `player/` has instructions and an OpenCode config that connects to it; no model turn required."
- After a new auditor `SIGNOFF` on this plan, close #40, #41, and #42 as **obsolete** (superseded by this plan), and close #38 if the new signoff Issue replaces it.
- After `SIGNOFF`, open the [player model](#player-model-follow-up-issue) Issue. Retarget #6's slice so its action surface ships as Factorio MCP tools (backed by `factorio-api`), not script-only.
- The earlier to-open Issue `feat: factorio MCP server (local RCON)` is **not** needed; #11 is now that slice.

## Durable why (staged for PM backport)

Target ai-memory page: **`decisions/player-harness-local-mcp.md`**. Cloud harness, git-only; the PM ingests it when a local session can reach ai-memory ([`docs/memory.md`](../memory.md)). It complements the staged `decisions/player-package-name.md` from #39 and supersedes that plan's REPL design and PR #44's first-revision SDK design.

- **Decision:**
  - The player's game interface is a local-only **Factorio MCP server** (`factorio-mcp/`, Python stdlib, stdio) over `factorio-api`/RCON.
  - `player/` holds client-neutral instructions plus an OpenCode project config. OpenCode is the consultant's harness for the local model.
  - The model is a locally hosted Qwen4-35B-A3B on the local model host (about 128k context, about 90 tok/s), never a Cloud catalog model. Do not commit private hostnames.
  - No Agent SDK is used.
- **Why:**
  - The Agent SDK only runs Cursor-hosted models, and the player's model is local (consultant review on PR #44).
  - MCP is the protocol every local harness speaks, so one server serves OpenCode and any other client. It also keeps the RCON password server-side.
  - Stdlib Python reuses `rcon_client.py` directly and needs no npm, pip, or lockfile.
  - Cloud Agents cannot and should not reach private LAN RCON.
- **Consequences:**
  - The `repl/` tool, the `exec` plan, and the Node/TS SDK scaffold are dropped. #40, #41, and #42 are obsolete.
  - New game capabilities (#6, #7) ship as Factorio MCP tools.
  - Cloud delivery agents never get the Factorio MCP.
  - Observations must be designed for a 128k window.

## Risks / open questions

- **OpenCode config version.** This plan targets OpenCode's V2 schema as documented at opencode.ai (`mcp.servers`, `agents`, `permissions`, `{file:}`). An older local OpenCode uses V1 keys (`mcp.<name>`, `agent`, `permission`). Step 5 catches this; the fix is a config-only edit.
- **Root `AGENTS.md` loads into player sessions.** OpenCode loads every `AGENTS.md` from the workspace up to the project root, so a session in `player/` also sees the delivery-loop rules. That costs a few thousand tokens of a 128k window and adds off-topic rules. It is tolerable for v0, since the `player` agent can only call `factorio_*` tools. The model Issue decides on a fix, such as running the player from a separate checkout or adding a short "player sessions ignore the rules below" line.
- **Hand-rolled MCP subset.** A stdlib server can drift from the spec. Mitigations: implement only the tools subset, test the handshake, pin `protocol: "legacy"`, and switch to the official Python SDK only if a later Issue needs HTTP or `2026-07-28`.
- **One RCON connection per call.** This is fine at two read-only tools. #6 is the place for a persistent connection.
- **First-Lua-reply swallow.** It is handled by the same retry-once as `rcon_client.py`.
- **Cloud verification gap.** Cloud can run the unit tests, and the live tests too when the Build has Factorio, but it cannot run OpenCode against the local model host. Step 5 is a local check before merge.
