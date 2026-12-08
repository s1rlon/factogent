# Plan: player + repl scaffold (thin loop over factorio-api)

**GitHub issue:** #11 (title/body still say `agent/` — see [Issue wording](#issue-wording))
**After merge:** #39 @ `daf1b71` (plan first landed in #39 after #36 @ `99e0c32`)
**Status:** awaiting-audit
**Gates:** revision for auditor **REQUEST CHANGES** in #42. Addresses #40 (major: exit-code contract) and #41 (minor: `architecture.md` "sandbox" wording, plus the optional nits). No other `audit:` Issue blocks this slice.

## Revision (after #42)

- **#40:** failures are now classified by one rule. All transport and connection failures, including a missing password, surface as `repl.bridge.BridgeError`. The runner re-raises `BridgeError` instead of capturing it, and `__main__` maps it to exit 2. Everything else raised by policy code is captured as `ok=False`, which exits 1. `main()` takes an injectable bridge factory, and new offline tests assert exits 0, 1, and 2. See [Failure classification](#failure-classification).
- **#41:** the docs rename list now rewords both "sandbox" lines in `docs/architecture.md` and the "agent code" line in `docs/factorio-api.md`. It also names `repl/__init__.py` and `player/__init__.py` (regular packages, not namespace packages).

## Goal

Land the first runnable code path from a policy to the game: a **`repl/`** tool that executes a Python policy snippet with a bound `api` object backed by `factorio-api`, and a **`player/`** package (the Factorio-playing program, formerly planned as `agent/`) that runs a thin step loop over that REPL. Done means `python3 -m player --policy player/policies/smoke.py` connects over RCON, calls `factogent.ping` and `factogent.get_state` from inside a policy, prints per-step results, and exits 0. Offline unit tests cover the REPL, the bridge's error mapping, the loop, and the CLI exit codes, all without a server. Project docs and layout name the product package **`player/`** everywhere. Delivery-loop role names (PM, planner, implementing agent, reviewer, auditor, Cloud Agent) stay as they are.

## Failure classification

This is the binding contract for the exit codes. Steps, tests, and Done when all refer to it.

| Failure | Where it is raised | Surfaces as | Exit |
|---|---|---|---|
| Missing password file (`load_password` raises `SystemExit`) | `FactorioBridge.__init__` | `BridgeError` | 2 |
| Connect refused or timed out (`OSError`, including `TimeoutError`) | `FactorioBridge.__init__` (`RconClient` connects eagerly) | `BridgeError` | 2 |
| Auth failed (`RconError`) | `FactorioBridge.__init__` | `BridgeError` | 2 |
| `RconError` or `OSError` during a command (connection closed, rejected, socket timeout) | `api.rcon` / `api.remote` / `api.state`, called inside a policy step | `BridgeError`, re-raised through the runner | 2 |
| Empty body after the one retry | `api.remote` | `BridgeError` | 2 |
| `get_state` reply is not JSON | `api.state` | `BridgeError` (mod/bridge contract broken; matches the CLI's exit 2 for the same case) | 2 |
| Any other exception from policy code (`NameError`, `KeyError`, a `JSONDecodeError` from the policy's own `json.loads`, `SystemExit` from policy code, …) | inside `exec` | `ExecResult(ok=False, error=traceback)` | 1 |
| `KeyboardInterrupt` | anywhere | propagates (not caught) | Python default |

Rules that make the table hold:

- `BridgeError` is the **only** exception type the runner passes through. The bridge raises it `from` the original exception, so `-vv` logs keep the cause.
- A policy that catches `BridgeError` itself (for example, with a bare `except Exception`) takes responsibility for it. The README says policies should not swallow it.
- `BridgeError` messages come from `RconError`/`OSError` text, the password-file **path**, or fixed strings. They never contain the password. The connection-error test asserts this.

## In scope

- **`repl/`** (new top-level tool, stdlib Python 3.12, a regular package):
  - `repl/__init__.py`: empty.
  - `repl/bridge.py`:
    - `class BridgeError(RuntimeError)`.
    - `FactorioBridge(host=None, port=None, password_path=None, timeout=10.0)` wraps `factorio-api/rcon_client.py`. Because `factorio-api/` has a hyphen, this one module adds that directory to `sys.path` and imports `RconClient`, `RconError`, and `load_password`. Host and port default to `FACTOGENT_RCON_HOST` / `FACTOGENT_RCON_PORT`, with the same defaults as the CLI (`127.0.0.1:27015`).
    - The constructor loads the password and connects. It converts `SystemExit` (from `load_password`), `OSError`, and `RconError` into `BridgeError`.
    - `rcon(cmd) -> str`: raw command. `OSError` and `RconError` become `BridgeError`.
    - `remote(fn) -> str`: zero-arg `remote.call("factogent", fn)` via `/silent-command rcon.print(...)`. Retries once on an empty body, as the CLI does for the first-Lua-command swallow. Raises `BridgeError` if the body is still empty.
    - `state() -> dict`: `json.loads(remote("get_state"))`. A decode failure becomes `BridgeError`.
    - Context manager that closes the client.
  - `repl/runner.py`: `run(source, api, *, filename="<policy>", passthrough=()) -> ExecResult(ok, stdout, error)`.
    - Compiles and `exec`s the source in a fresh namespace `{"api": api}`, capturing stdout with `contextlib.redirect_stdout`.
    - Exceptions that are instances of `passthrough` are re-raised unchanged. Any other `Exception`, plus `SystemExit`, becomes `ok=False` with a formatted traceback. `KeyboardInterrupt` propagates.
    - The runner does not import the bridge; the caller supplies `passthrough`.
  - `repl/README.md`:
    - What the namespace exposes.
    - The failure contract: `BridgeError` passes through, everything else becomes `ok=False`.
    - That this is **not a security sandbox**: it runs trusted, repo-authored policies in-process only.
  - `repl/test_runner.py`: unittest cases with a fake `api`, no network:
    - stdout capture;
    - an exception becoming `ok=False` with a traceback;
    - `SystemExit` raised in policy code becoming `ok=False`;
    - a `passthrough` exception type being re-raised, not captured;
    - the `api` binding being visible;
    - namespace isolation between runs.
  - `repl/test_bridge.py`: unittest cases for constructor error mapping, using loopback only (no game server):
    - With `FACTOGENT_RCON_PASSWORD` unset and `password_path` pointing at a missing file, the constructor raises `BridgeError`, not `SystemExit`.
    - With `FACTOGENT_RCON_PASSWORD` set to a sentinel and the port of a just-closed `127.0.0.1` socket, the constructor raises `BridgeError`, and the sentinel does not appear in `str(exc)`.
- **`player/`** (new top-level package, the orchestration loop; replaces planned `agent/`):
  - `player/__init__.py`: empty.
  - `player/loop.py`:
    - `Policy` protocol: `next_code(history) -> str | None`.
    - `FilePolicy(path, steps)`: returns the file contents up to `steps` times, then `None`.
    - `run_loop(policy, api, max_steps, on_step=None) -> list[StepRecord]`:
      - Each step calls `repl.runner.run(code, api, passthrough=(BridgeError,))`, then calls `on_step(record)` if given.
      - It stops on `None`, on the first `ok=False`, or at `max_steps`.
      - A `BridgeError` propagates out of `run_loop`. Steps already reported through `on_step` stay printed.
    - The `Policy` seam is where #12 (goal-stack) and a later LLM policy plug in. No LLM in this slice.
  - `player/__main__.py`: `main(argv=None, *, bridge_factory=FactorioBridge) -> int`, with `if __name__ == "__main__": sys.exit(main())`.
    - CLI: `python3 -m player --policy FILE [--steps N] [-v|-vv]`.
    - Prints one JSON line per step (`step`, `ok`, `stdout`, `error`) from `on_step`.
    - Logging uses factorio-api's `configure_logging`, so `-v` / `-vv` / `FACTOGENT_LOG_LEVEL` behave the same.
    - Opens `with bridge_factory() as api:` and runs the loop inside it.
    - Exit codes follow [Failure classification](#failure-classification):
      - `0`: every step ok.
      - `1`: a policy step returned `ok=False`.
      - `2`: a `BridgeError`, either from `bridge_factory()` or propagated from a step. `main` logs `bridge failed: <msg>` to stderr. It never prints the password.
    - An unreadable `--policy` file is argparse's usual usage error.
  - `player/policies/smoke.py`: `print(api.remote("ping"))`, then `print(api.state()["tick"])`.
  - `player/README.md`: run instructions, smoke, the exit-code table (linked to `repl/README.md` for the failure contract), and the `Policy` seam.
  - `player/test_loop.py`: unittest cases with a fake api and a scripted policy:
    - step count;
    - stop on error;
    - stop on `None`;
    - `max_steps`;
    - `on_step` called once per completed step;
    - a `BridgeError` from the api propagating out of `run_loop`.
  - `player/test_main.py`: offline exit-code tests that call `main([...], bridge_factory=...)` with temporary policy files and fake bridges:
    - **0:** a fake bridge that answers `remote("ping")` with `pong` and `state()` with `{"tick": 1}`, running `player/policies/smoke.py`.
    - **1:** a policy that raises `NameError`. Also a policy whose own `json.loads("x")` raises `JSONDecodeError`.
    - **2, mid-step:** a fake whose `remote` raises `BridgeError` while the policy runs.
    - **2, at construction:** a `bridge_factory` that raises `BridgeError`.
- **Docs: rename the product from `agent` to `player`** (layout and product naming only):
  - Root `AGENTS.md`:
    - The project layout bullet becomes `player/` — the Factorio-playing program; all player code lives here.
    - The north-star sentence becomes "we give the **player** a goal".
    - The one-line project description ("An AI agent that plays Factorio") may stay as generic English.
  - `docs/architecture.md`:
    - The "Agent loop (planned)" heading becomes "Player loop".
    - Loop step 2, "execute in a sandbox (`repl/`)", becomes "execute in-process via the trusted REPL runner (`repl/`). It is not a sandbox; isolation (subprocess plus timeout) comes before any LLM-generated code runs."
    - The tools-table `repl/` role, "Policy execution sandbox", becomes "Policy execution (trusted, in-process; exists)".
    - The tools-table row becomes `player/` | Orchestration loop (exists).
  - `docs/overview.md`:
    - North star: "Give the **player** one goal".
    - Add `repl/` and `player/` to the repo map.
    - Replace the "`agent/` is planned" sentence.
    - Also add the tracked `.grok/` dir to the map (#38 nit; one line).
  - `docs/README.md`: the architecture row reads "Player loop, …".
  - `docs/roadmap.md`: the #11 row reads `feat: repl + player skeleton` with an Issue-title-pending note.
  - `docs/factorio-api.md`:
    - Line 3 becomes "Bridge between player code and Factorio."
    - Add one line saying `repl/bridge.py` is the in-repo consumer.
- **Why one reviewable PR:** two small stdlib packages, their tests and READMEs, plus about 15 doc lines. Expected size is **about 400–480 lines net**:
  - code: about 180;
  - tests: about 150;
  - READMEs and docs: about 120.

  No changes to `factorio-api/` code or the mod.

## Out of scope

- Real skills or a skill library, goal-stack, critic (#12), world-state model (#7), burner-path skills (#10), action surface or multi-arg remote calls (#6), Antigravity (#19).
- Any LLM call, API keys, or prompt plumbing. The policy is a repo file.
- Sandboxing, resource limits, or per-step timeouts for `exec`. The REPL is trusted-code only (see Risks).
- Exit codes beyond 0/1/2. Usage errors are argparse's own; `KeyboardInterrupt` uses the Python default.
- Changing `factorio-api/` (client, mod, `start-server.sh`), including:
  - `load_password` raising `SystemExit`; the bridge adapts to it.
  - The runtime save name `.cache/saves/agent.zip` and the "disposable agent save" wording. That is a runtime artifact, not the package name. Rename it in a later `factorio-api` slice if the consultant wants.
- Renaming delivery-loop roles or role dirs (`implement/` stays the "implementing agent", etc.) or "Cloud Agent" product terms.
- Editing GitHub Issues from cloud (403). Board edits go to the cleanup log (below).
- ai-memory writes from cloud, and any MCP tunnel to the LAN memory server.

## Steps

1. Branch from `main`. Add `repl/__init__.py`, `repl/runner.py` (including `passthrough`), and `repl/test_runner.py`. `python3 -m unittest repl.test_runner` passes from the repo root.
2. Add `repl/bridge.py`:
   - `BridgeError`;
   - the `sys.path` shim to `factorio-api/`;
   - constructor error mapping;
   - `remote` with retry-once on an empty body;
   - `state`.

   Add `repl/test_bridge.py` and `repl/README.md`. `python3 -m unittest repl.test_runner repl.test_bridge` passes.
3. Add `player/__init__.py`, `player/loop.py`, `player/__main__.py`, `player/policies/smoke.py`, `player/test_loop.py`, `player/test_main.py`, and `player/README.md`. Then the full offline suite passes:

   ```bash
   python3 -m unittest repl.test_runner repl.test_bridge player.test_loop player.test_main
   ```
4. Live smoke, where a headless server is available (Cloud Build with Factorio at `.cache/factorio`, or local):
   - Run `factorio-api/scripts/start-server.sh`, then `python3 -m player --policy player/policies/smoke.py`.
   - Expect exit 0, a `pong` line, and an integer tick.
   - Stop the server and rerun. Expect exit 2 and a `bridge failed:` line on stderr, with no password.
   - Paste the redacted output and the exit codes into the PR body. If no binary is available in the implementing harness, say so in the PR, and a reviewer or consultant with a server runs the same commands before merge.
5. Docs rename pass (list above). Then run `rg -n '\bagent/' -g '!docs/plans/**'`. Expect only delivery-loop or role-contract hits (for example, `audit/AGENTS.md` "agent/harness" prose), with no product-package references. Also check that `rg -n 'sandbox' docs/architecture.md` matches only the "not a sandbox" wording.
6. Open a PR with a `feat:` commit referencing #11. Include the [cleanup log](#issue-wording) and the [staged decision](#durable-why-staged-for-pm-backport) pointer in the PR body. A different agent reviews, and the consultant merges.

## Done when

- [ ] `repl/` and `player/` exist as top-level regular packages (each has `__init__.py`) with READMEs. No `agent/` dir exists.
- [ ] `python3 -m unittest repl.test_runner repl.test_bridge player.test_loop player.test_main` passes offline, with no game server and no network beyond loopback.
- [ ] Exit codes match [Failure classification](#failure-classification), and offline tests assert them:
  - 0 for the smoke policy against a fake bridge;
  - 1 for policy errors (`NameError` and the policy's own `JSONDecodeError`);
  - 2 for a `BridgeError` mid-step and at construction.
- [ ] Bridge construction maps the missing password file (`SystemExit`) and connection refused (`OSError`) to `BridgeError`, and the tests assert that. The RCON password never appears in logs, output, or `BridgeError` messages.
- [ ] `python3 -m player --policy player/policies/smoke.py` exits 0 against a live headless server and prints `pong` plus a tick. It exits 2 with the server stopped. The output is recorded on the PR, from the implementor or, if no server was available there, from the reviewer or consultant.
- [ ] `factorio-api/` is unchanged. The bridge imports it through the single documented path shim.
- [ ] Root `AGENTS.md`, `docs/architecture.md`, `docs/overview.md`, `docs/README.md`, `docs/roadmap.md`, and `docs/factorio-api.md` name the product package `player/` or say "player code". `docs/architecture.md` no longer calls `repl/` a sandbox. Role names are unchanged.
- [ ] The PR is under 500 lines net (target about 400–480; tests are the growth area), stdlib-only, and uses conventional commits. Auditor **`Plan signoff: SIGNOFF`** on this revision comes before coding.

## Issue wording

Issue #11's title (`feat: repl + agent skeleton`) and body (`agent/`) predate the rename. Cloud agents typically get **403** on Issue edits, so this slice does **not** block on fixing them.

- **Implementor:** in the PR body, add a "Board cleanup (local/consultant)" note:
  - Retitle #11 to `feat: repl + player skeleton` and replace `agent/` with `player/` in the body.
  - Close #40 and #41 once a SIGNOFF for this revision lands. Close #42 as superseded by the next signoff Issue.
- **PM/consultant** (local ACL): apply that note. A local session may also comment the staged-decision pointer on #11 when retitling (the #42 memory nit). The plan filename `11-player-scaffold.md` is binding regardless of the Issue title.

## Durable why (staged for PM backport)

Target ai-memory page: **`decisions/player-package-name.md`**. Cloud harness, git-only. The PM ingests this when a local session can reach ai-memory ([`docs/memory.md`](../memory.md) staging convention).

- **Decision:** the Factorio-playing program lives in **`player/`** and is called "the player" in docs. The planned `agent/` name is dropped. Delivery-loop roles keep "agent" (PM, planner, implementing/reviewing/auditing agents, Cloud Agents).
- **Why:** this was consultant-directed. "Agent" already names the LLM coding roles that build this repo, so it is ambiguous for the product they build. "Player" keeps the program that plays Factorio distinct from the agents that develop it. (Rationale as relayed by the PM. The consultant may refine it at ingest.)
- **Consequences:** layout docs and `AGENTS.md` say `player/`. Old Issues (#11, and any others that say `agent/`) are read as `player/`. Runtime names inside `factorio-api` (`agent.zip` save) are left alone until a factorio-api slice chooses to rename them.

The exit-code contract (`BridgeError` → 2, policy errors → 1) is a slice-local interface. It is documented in `repl/README.md` and `player/README.md`, not as an ai-memory decision.

## Risks / open questions

- **In-process `exec` is not a sandbox, and a policy can hang the loop.** That is acceptable for repo-authored policies. Before any LLM-generated code runs (#12 or later), move execution to a subprocess with a timeout. Flag that in the later plan rather than here. `docs/architecture.md` says the same after this slice.
- **A policy can swallow `BridgeError`.** A broad `except` in policy code would turn a transport failure into "continue" or `ok=False`. That is acceptable for trusted policies, and the README warns against it. An LLM policy runner (later) should not rely on policy cooperation; the subprocess boundary handles it there.
- **`sys.path` shim to `factorio-api/`.** This is a cross-tool import of a hyphenated directory. It is kept to one module and documented. If more tools need it, a later slice may make `factorio-api` importable (for example, a package dir or `pyproject`). Do not do that here.
- **Empty-body retry and error wrapping duplicated in the bridge.** This mirrors CLI behavior without touching `factorio-api/`. Folding it into `RconClient` (and replacing `load_password`'s `SystemExit` with an exception) belongs to #6.
- **Loopback in `repl/test_bridge.py`.** The connection-refused test binds and closes a `127.0.0.1` socket to get a free port. This is not network access. A port race is theoretically possible but harmless: any connect failure still maps to `BridgeError`.
- **Live smoke depends on the Factorio binary.** The Cloud env has it at `.cache/factorio` (per #42). Without it, live smoke moves to the reviewer or consultant, and the offline tests, including all three exit codes, still gate.
- **Package names.** `repl` and `player` do not shadow stdlib modules on Python 3.12. Run from the repo root (`python3 -m player`).
