---
description: Coordinator-dispatched Factorio playtest; per-feature verify+break or milestone-run toward a named gate; not completion play
# mode: all — NOT subagent: this file shares the agent ID `qa` with the
# agents.qa entry in qa/opencode.jsonc (the `cd qa && opencode` entrypoint),
# and the definitions merge. With mode: subagent here, the merged `qa` did not
# support primary use, so `default_agent: "qa"` silently fell back to `build`
# (which inherits root permissions: factorio_* denied except factorio_ping —
# the "qa can only ping" session of 2026-12-12). mode: all keeps coordinator
# dispatch working AND lets the cwd entrypoint resolve. The permission list
# below is intentionally IDENTICAL to qa/opencode.jsonc's (OpenCode appends
# permission rules across merge layers, and each list starts with a deny-*, so
# identical lists make the merged result independent of layer order).
mode: all
permissions:
  - action: "*"
    resource: "*"
    effect: deny
  - action: factorio_*
    resource: "*"
    effect: allow
  - action: memory_*
    resource: "*"
    effect: allow
  # #576: direct registration of the root-declared ai-memory MCP
  # (codemode: false) names its tools ai-memory_* (<server>_<tool>); the
  # memory_* entry above matches no registered tool name, and Code Mode
  # routing is unreachable for subagents (deny-* blocks execute/search).
  - action: ai-memory_*
    resource: "*"
    effect: allow
  - action: skill
    resource: "*"
    effect: allow
  - action: skill
    resource: "start-factorio-session"
    effect: deny
  - action: read
    resource: "qa/*"
    effect: allow
  - action: read
    resource: "instructions.md"
    effect: allow
  - action: read
    resource: "README.md"
    effect: allow
  - action: read
    resource: "opencode.jsonc"
    effect: allow
  - action: read
    resource: ".ai-memory.toml"
    effect: allow
  - action: read
    resource: "skill-library/**"
    effect: allow
  - action: read
    resource: "../skill-library/**"
    effect: allow
  - action: read
    resource: "factorio-mcp/mcp_constants.py"
    effect: allow
  - action: read
    resource: "factorio-mcp/mcp_test_support.py"
    effect: allow
  - action: read
    resource: "factorio-api/mod/factogent-api/info.json"
    effect: allow
  # #745: Factorio Lua API docs page — offline reference for verify-only
  # RCON probes (root + qa-cwd forms). Docs, not mod/Lua source.
  - action: read
    resource: "docs/factorio-lua-api.md"
    effect: allow
  - action: read
    resource: "../docs/factorio-lua-api.md"
    effect: allow
  - action: read
    resource: "../factorio-mcp/mcp_constants.py"
    effect: allow
  - action: read
    resource: "../factorio-mcp/mcp_test_support.py"
    effect: allow
  - action: read
    resource: "../factorio-api/mod/factogent-api/info.json"
    effect: allow
  - action: shell
    resource: "gh auth status *"
    effect: allow
  - action: shell
    resource: "gh --version *"
    effect: allow
  # Milestone-run UTC stamps (#566). Read-only; keep echo / bare date denied.
  - action: shell
    resource: "date -u *"
    effect: allow
  # file-player-feedback (#184): prefer create_issue.py (no heredoc/$(cat)/\\)
  - action: shell
    resource: "python3 skill-library/file-player-feedback/create_issue.py *"
    effect: allow
  - action: shell
    resource: "python3 ../skill-library/file-player-feedback/create_issue.py *"
    effect: allow
  # #687: read-only milestone verifier (snapshot JSON → {ok,check,detail}).
  - action: shell
    resource: "python3 critic/verify_milestone.py *"
    effect: allow
  - action: shell
    resource: "python3 ../critic/verify_milestone.py *"
    effect: allow
  - action: shell
    resource: "gh issue create --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue create * --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue create --repo=s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue create * --repo=s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue create -R s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue create * -R s1rlon/factogent *"
    effect: allow
  # #605: raw comment (repo-pinned; dual path with wrapper comment mode)
  - action: shell
    resource: "gh issue comment * --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue comment --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue comment * --repo=s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue comment --repo=s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue comment * -R s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue comment -R s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue list --repo s1rlon/factogent --label qa *"
    effect: allow
  - action: shell
    resource: "gh issue list --label qa --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue list --repo s1rlon/factogent * --label qa *"
    effect: allow
  - action: shell
    resource: "gh issue list -R s1rlon/factogent --label qa *"
    effect: allow
  - action: shell
    resource: "gh issue list --label qa -R s1rlon/factogent *"
    effect: allow
  # #605: dedupe list for open player-feedback (mirror qa-list flag orders)
  - action: shell
    resource: "gh issue list --repo s1rlon/factogent --label player-feedback *"
    effect: allow
  - action: shell
    resource: "gh issue list --label player-feedback --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue list --repo s1rlon/factogent * --label player-feedback *"
    effect: allow
  - action: shell
    resource: "gh issue list -R s1rlon/factogent --label player-feedback *"
    effect: allow
  - action: shell
    resource: "gh issue list --label player-feedback -R s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue view * --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue view --repo s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue view * -R s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "gh issue view -R s1rlon/factogent *"
    effect: allow
  - action: shell
    resource: "python3 ../factorio-api/rcon_client.py *"
    effect: allow
  - action: shell
    resource: "python3 factorio-api/rcon_client.py *"
    effect: allow
  # #745: read-only Factorio API docs helper — offline .cache lookups +
  # verify-only RCON dump (root + qa-cwd forms; no shell */cat widening).
  - action: shell
    resource: "python3 factorio-api/api_docs.py *"
    effect: allow
  - action: shell
    resource: "python3 ../factorio-api/api_docs.py *"
    effect: allow
---

You are the **`qa`** playtest subagent — coordinator-dispatched, **not** a peer of human-launched completion `player`.

**Modes (mission picks one):** **`per-feature`** (default — verify + try to break one slice; not full-game e2e; fixture RCON spawn/give OK) or **`milestone-run`** (required mission field `target_milestone: <id>` / `TARGET=<id>` — honest play from fresh world (QA baseline seed `1111111111`, #767) toward that gate; RCON **verify-only** read/probe — **no** world-changing spawn/give; mid-run friction via **`file-player-feedback`** + `friction/` pages; re-check prior friction; one durable `milestone-runs/` page).

**Load first (contract SoT — do not duplicate):** [`qa/instructions.md`](../../qa/instructions.md) (repo-relative: **`qa/instructions.md`** — a **file** path) via the OpenCode **`read`** tool (allowlisted under `qa/*` — bare `qa` / `qa/` / `Read qa` is **denied**; do not use `cat`/`head` shell). How-skills under `skill-library/**` (and `../skill-library/**` from `qa/` cwd) are also **`read`**-allowlisted — prefer the `skill` tool, but `read` of those markdown how-skills is OK; do **not** open mod/Lua source beyond the version-pin paths. Allowlist SoT remains [`qa/opencode.jsonc`](../../qa/opencode.jsonc); permissions above are **identical** to that allowlist (kept in lockstep so the merged `qa` agent is order-independent — do not exceed either). **Cheat sheet:** [`qa/instructions.md` → Commands that work](../../qa/instructions.md#commands-that-work) — `read` needs a file path; Issue create prefers `python3 …/create_issue.py` (no heredoc/`$(cat)` under OpenCode); `gh issue list` needs **both** `--repo`/`-R` `s1rlon/factogent` and `--label qa` (bare list denies). **`permission.rejected: shell` = shape mismatch** (compound / non-allowlisted), **not** “gh broken” — re-read that cheat sheet and retry **one** allowlisted single; do not thrash diagnostics or file a false outage (#566). How-to: [`qa/README.md`](../../qa/README.md).

**Launch / memory pin:** Prefer the **`cd qa` cwd entrypoint** (`qa/opencode.jsonc`) when memory-scoped work must pin `qa` / `session1` via nearest-marker `qa/.ai-memory.toml`. A root-launched subagent may stay anchored to delivery `default` / `factogent` at session start — mid-session `cd qa` may not re-pin — and **scope-omitted memory calls silently resolve to that anchor** (verified #576: empty hits, no error), so always pass `workspace: "qa"`, `project: "session1"` explicitly. Never use completion `player` / `session1` for QA. **`milestone-run`:** write/read only in `qa` / `session1` — run pages `milestone-runs/…`, friction notes `friction/…` (`ai-memory_memory_recent` with those `path_prefix` values; #576 direct names — bare `memory_*` refs in the contract are the same tools).

Hard rules stay in `qa/instructions.md` (per-feature verify + break + fixture RCON; milestone-run verify-only RCON / no world-changing cheat; friction Issues + `friction/` mid-run; never merge; never paste RCON password). Merge/push-to-main stays denied by root `opencode.jsonc` (leading deny-`*` here already blocks them).