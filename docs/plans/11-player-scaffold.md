# Plan: player + repl scaffold (thin loop over factorio-api)

**GitHub issue:** #11 (title/body still say `agent/` — see [Issue wording](#issue-wording))
**After merge:** #36 @ `99e0c32`
**Status:** awaiting-audit
**Gates:** resolves the plan gap in #37 (signoff tracker #38). No other `audit:` Issue blocks this slice.

## Goal

Land the first runnable code path from a policy to the game: a **`repl/`** tool that executes a Python policy snippet with a bound `api` object backed by `factorio-api`, and a **`player/`** package (the Factorio-playing program, formerly planned as `agent/`) that runs a thin step loop over that REPL. Done means `python3 -m player --policy player/policies/smoke.py` connects over RCON, calls `factogent.ping` and `factogent.get_state` from inside a policy, prints per-step results, and exits 0. Offline unit tests cover the REPL and the loop without a server. Project docs and layout name the product package **`player/`** everywhere. Delivery-loop role names (PM, planner, implementing agent, reviewer, auditor, Cloud Agent) stay as they are.

## In scope

- **`repl/`** (new top-level tool, stdlib Python 3.12, importable package):
  - `repl/bridge.py`: `FactorioBridge` wraps `factorio-api/rcon_client.py`. Because `factorio-api/` has a hyphen, it adds that directory to `sys.path` in this one module and imports `RconClient`, `RconError`, and `load_password`. Host and port come from `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT`, with the same defaults as the CLI. Methods:
    - `rcon(cmd) -> str`: raw command.
    - `remote(fn) -> str`: zero-arg `remote.call("factogent", fn)` via `/silent-command rcon.print(...)`. Retries once on an empty body, as the CLI does for the first-Lua-command swallow. Raises `RconError` if the body is still empty.
    - `state() -> dict`: `json.loads(remote("get_state"))`.
    - Context manager that closes the client.
  - `repl/runner.py`: `run(source, api, *, filename="<policy>") -> ExecResult(ok, stdout, error)`. Compiles and `exec`s the source in a fresh namespace `{"api": api}`, captures stdout with `contextlib.redirect_stdout`, and turns any exception into `ok=False` plus a formatted traceback.
  - `repl/README.md`: what the namespace exposes, and that this is **not a security sandbox** (it runs trusted, repo-authored policies in-process only).
  - `repl/test_runner.py`: unittest cases for stdout capture, an exception becoming `ok=False` with a traceback, the `api` binding being visible, and namespace isolation between runs. A fake `api` stands in, so no network is needed.
- **`player/`** (new top-level package, the orchestration loop; replaces planned `agent/`):
  - `player/loop.py`:
    - `Policy` protocol: `next_code(history) -> str | None`.
    - `FilePolicy(path, steps)`: returns the file contents up to `steps` times, then `None`.
    - `run_loop(policy, api, max_steps) -> list[StepRecord]`: calls `repl.runner.run` each step and stops on `None`, on the first `ok=False`, or at `max_steps`.
    - The `Policy` seam is where #12 (goal-stack) and a later LLM policy plug in. No LLM in this slice.
  - `player/__main__.py`: CLI `python3 -m player --policy FILE [--steps N] [-v|-vv]`. Prints one JSON line per step (`step`, `ok`, `stdout`, `error`). Logging uses factorio-api's `configure_logging`, so `-v` / `-vv` / `FACTOGENT_LOG_LEVEL` behave the same. Exit codes:
    - `0`: all steps ok.
    - `1`: a policy step failed.
    - `2`: connect, auth, or RCON failure.
  - `player/policies/smoke.py`: `print(api.remote("ping"))`, then `print(api.state()["tick"])`.
  - `player/README.md`: run instructions, smoke, exit codes, and the `Policy` seam.
  - `player/test_loop.py`: unittest cases with a fake api and a scripted policy. They cover step count, stop-on-error, stop-on-`None`, and `max_steps`.
- **Docs: rename the product from `agent` to `player`** (layout and product naming only):
  - Root `AGENTS.md`:
    - The project layout bullet becomes `player/` — the Factorio-playing program; all player code lives here.
    - The north-star sentence becomes "we give the **player** a goal".
    - The one-line project description ("An AI agent that plays Factorio") may stay as generic English.
  - `docs/architecture.md`:
    - The "Agent loop (planned)" heading becomes "Player loop".
    - The tools table row becomes `player/` | Orchestration loop.
    - Mark `repl/` and `player/` as existing (v0).
  - `docs/overview.md`:
    - North star: "Give the **player** one goal".
    - Add `repl/` and `player/` to the repo map.
    - Replace the "`agent/` is planned" sentence.
    - Also add the tracked `.grok/` dir to the map (#38 nit; one line).
  - `docs/README.md`: the architecture row reads "Player loop, …".
  - `docs/roadmap.md`: the #11 row reads `feat: repl + player skeleton` with an Issue-title-pending note.
  - `docs/factorio-api.md`: one line saying `repl/bridge.py` is the in-repo consumer.
- **Why one reviewable PR:** two small stdlib packages, their tests and READMEs, plus about 10 doc lines. Expected size is **about 300–400 lines net** (code about 150, tests about 80, READMEs and docs about 100). No changes to `factorio-api/` code or the mod.

## Out of scope

- Real skills or a skill library, goal-stack, critic (#12), world-state model (#7), burner-path skills (#10), action surface or multi-arg remote calls (#6), Antigravity (#19).
- Any LLM call, API keys, or prompt plumbing. The policy is a repo file.
- Sandboxing, resource limits, or per-step timeouts for `exec`. The REPL is trusted-code only (see Risks).
- Changing `factorio-api/` (client, mod, `start-server.sh`), including the runtime save name `.cache/saves/agent.zip` and the "disposable agent save" wording. That is a runtime artifact, not the package name. Rename it in a later `factorio-api` slice if the consultant wants.
- Renaming delivery-loop roles or role dirs (`implement/` stays the "implementing agent", etc.) or "Cloud Agent" product terms.
- Editing GitHub Issues from cloud (403). Board edits go to the cleanup log (below).
- ai-memory writes from cloud, and any MCP tunnel to the LAN memory server.

## Steps

1. Branch from `main`. Add `repl/runner.py` and `repl/test_runner.py`. `python3 -m unittest repl.test_runner` passes from the repo root.
2. Add `repl/bridge.py` (sys.path shim to `factorio-api/`, `remote` with retry-once on an empty body, `state`), and `repl/README.md`.
3. Add `player/loop.py`, `player/__main__.py`, `player/policies/smoke.py`, `player/test_loop.py`, and `player/README.md`. `python3 -m unittest repl.test_runner player.test_loop` passes.
4. Live smoke, where a headless server is available (Cloud Build with Factorio, or local):
   - Run `factorio-api/scripts/start-server.sh`, then `python3 -m player --policy player/policies/smoke.py`.
   - Expect exit 0, a `pong` line, and an integer tick.
   - Paste the redacted output into the PR body. If no binary is available in the implementing harness, say so in the PR, and a reviewer or consultant with a server runs the same command before merge.
5. Docs rename pass (list above). Then run `rg -n '\bagent/' -g '!docs/plans/**'` and expect only delivery-loop or role-contract hits, no product-package references.
6. Open a PR with a `feat:` commit referencing #11. Include the [cleanup log](#issue-wording) and the [staged decision](#durable-why-staged-for-pm-backport) pointer in the PR body. A different agent reviews, and the consultant merges.

## Done when

- [ ] `repl/` and `player/` exist as top-level dirs with READMEs. No `agent/` dir exists.
- [ ] `python3 -m unittest repl.test_runner player.test_loop` passes offline, with no server or network.
- [ ] `python3 -m player --policy player/policies/smoke.py` exits 0 against a live headless server and prints `pong` plus a tick. The output is recorded on the PR, from the implementor or, if no server was available there, from the reviewer or consultant.
- [ ] Exit codes are 0 for ok, 1 for a policy error, 2 for RCON/connect failure. The RCON password never appears in logs or output.
- [ ] `factorio-api/` is unchanged. The bridge imports it through the single documented path shim.
- [ ] Root `AGENTS.md`, `docs/architecture.md`, `docs/overview.md`, `docs/README.md`, and `docs/roadmap.md` name the product package `player/`. Role names are unchanged.
- [ ] The PR is ≪ 500 lines net, stdlib-only, and uses conventional commits. Auditor **`Plan signoff: SIGNOFF`** comes before coding.

## Issue wording

Issue #11's title (`feat: repl + agent skeleton`) and body (`agent/`) predate the rename. Cloud agents typically get **403** on Issue edits, so this slice does **not** block on fixing them.

- **Implementor:** in the PR body, add a "Board cleanup (local/consultant)" note: retitle #11 to `feat: repl + player skeleton` and replace `agent/` with `player/` in the body. Close #37/#38 once a SIGNOFF for this plan lands.
- **PM/consultant** (local ACL): apply that note. The plan filename `11-player-scaffold.md` is binding regardless of the Issue title.

## Durable why (staged for PM backport)

Target ai-memory page: **`decisions/player-package-name.md`**. Cloud harness, git-only. The PM ingests this when a local session can reach ai-memory ([`docs/memory.md`](../memory.md) staging convention).

- **Decision:** the Factorio-playing program lives in **`player/`** and is called "the player" in docs. The planned `agent/` name is dropped. Delivery-loop roles keep "agent" (PM, planner, implementing/reviewing/auditing agents, Cloud Agents).
- **Why:** this was consultant-directed. "Agent" already names the LLM coding roles that build this repo, so it is ambiguous for the product they build. "Player" keeps the program that plays Factorio distinct from the agents that develop it. (Rationale as relayed by the PM. The consultant may refine it at ingest.)
- **Consequences:** layout docs and `AGENTS.md` say `player/`. Old Issues (#11, and any others that say `agent/`) are read as `player/`. Runtime names inside `factorio-api` (`agent.zip` save) are left alone until a factorio-api slice chooses to rename them.

## Risks / open questions

- **In-process `exec` is not a sandbox, and a policy can hang the loop.** That is acceptable for repo-authored policies. Before any LLM-generated code runs (#12 or later), move execution to a subprocess with a timeout. Flag that in the later plan rather than here.
- **`sys.path` shim to `factorio-api/`.** This is a cross-tool import of a hyphenated directory. It is kept to one module and documented. If more tools need it, a later slice may make `factorio-api` importable (for example, a package dir or `pyproject`). Do not do that here.
- **Empty-body retry duplicated in the bridge.** This mirrors CLI behavior without touching `factorio-api/`. Folding it into `RconClient` belongs to #6.
- **Live smoke depends on the Factorio binary.** The cloud Build needs the consultant-injected download secret ([`docs/cursor-cloud.md`](../cursor-cloud.md)). Without it, live smoke moves to the reviewer or consultant, and offline tests still gate.
- **Package names.** `repl` and `player` do not shadow stdlib modules on Python 3.12. Run from the repo root (`python3 -m player`).
