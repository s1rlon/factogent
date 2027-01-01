# Overview

## North star

An AI completes Factorio. A human starts the **player harness** (`player/`) and gives the AI one goal — **complete Factorio** — and it does it: mining, research, building, logistics, defense, and (with official expansion mods) the Space Age victory path, without hand-holding.

The player runs **locally** against a **private** (LAN/localhost) RCON server, on a locally hosted model (preference: Qwen4-35B-A3B on the local model host, driven from OpenCode or another local MCP client). The roles below are the **delivery loop** that builds this repo (often as Cursor Cloud Agents on catalog models); they never play the game. Details: [architecture.md](architecture.md#player-harness).

## Roles

- **Project manager (orchestrating agent):** keeps docs current; sequences small reviewable PRs; coordinates the loop; answers status reports on request (`pm/AGENTS.md`). Not the default implementer.
- **Consultant (human):** judgment, veto, **merges**, environment access. Ask **one question at a time**.
- **Subagents:** plan, implement, research, review, audit. Writer ≠ reviewer/auditor; no self-signoff on plans.
- **Planning agent:** writes `docs/plans/<n>-<slug>.md` for the next GitHub Issue (`plan/AGENTS.md`); the OpenCode wrapper pins `local/qwen4#xhigh`, and model-less `subagent()` dispatches inherit the parent session's model, so always pass `model` explicitly.
- **Implementing agent:** codes a signed-off plan only (`implement/AGENTS.md`); the OpenCode wrapper pins `local/qwen4#xhigh`, so always pass `model` explicitly on dispatch.
- **Reviewing agent:** PR-diff findings on GitHub (`review/AGENTS.md`).
- **Auditing agent:** post-merge tree + next-plan check (`audit/AGENTS.md`); tree findings → GitHub Issues; plan signoff → the **plan PR**.
- **Delivery loop:** [`workflow.md`](workflow.md) (canonical; auditors check process against it).
- **Role index:** [`roles.md`](roles.md) (contracts, required reading, done-when for every role).
- **ai-memory:** [`memory.md`](memory.md) (what each role writes vs reads).

## What’s in the repo today

```
AGENTS.md          # binding project rules
ISSUES.md          # deprecated (use GitHub Issues)
docs/              # how the system works (workflow, roles, plans, roadmap, …)
pm/                # project-manager agent instructions
plan/              # planning agent instructions (pinned OpenCode wrapper model)
implement/         # implementing agent instructions
review/            # PR-reviewing agent instructions
audit/             # post-merge audit + plan signoff instructions
factorio-api/      # game bridge tool (mod + RCON client)
player/            # human-launched completion agent; LAN-only victory-run subagent
qa/                # coordinator-dispatched playtest: per-feature or LAN-only milestone-run (#185/#216)
.opencode/agents/  # OpenCode subagent wrappers (pm/planner/auditor/implementor/reviewer/qa/player)
factorio-mcp/      # local Factorio MCP server over factorio-api (exists, v0)
.cursor/           # Cursor Cloud Agent env (Dockerfile + install)
.grok/             # Grok workflows (e.g. /next-steps)
.ai-memory.toml    # memory scope pin (default / factogent)
scripts/           # delivery-loop helpers (gh-app-token; not a Factorio tool)
.cache/            # local Factorio runtime (gitignored)
.secrets/          # App credentials / token cache (gitignored; never commit)
```

`player/` holds the **human-launched** completion agent's instructions and MCP-client config (sole human primary play harness) and is also a registered **LAN-host-only** `player` subagent (`mode: all`) for coordinator-dispatched `victory-run` sessions — never Cloud. `qa/` is a **coordinator-dispatched playtest** workspace (registered OpenCode subagent alongside delivery roles; not a peer primary of `player`; not full-game e2e) with two modes: **`per-feature`** (verify + try to break one tool/skill/feature; fixture RCON OK; local or Cloud in-VM RCON) and **`milestone-run`** (**LAN host only — never Cloud**; coordinator-led loop dispatching a fresh QA worker to complete one next available milestone). Game bridges and models of the world are **tools**, each its own top-level subdirectory, exposed through the Factorio MCP server (`factorio-mcp/`). `docs/`, `pm/`, `plan/`, `implement/`, `review/`, `audit/`, `.opencode/agents/`, and `scripts/` are role/docs/helper layout, not tools. Runtime game files never go in git.

## Delivery path

Delivery board: GitHub Issues (phase map: [roadmap.md](roadmap.md); live order via milestones / Status / labels). Day-to-day coding/smoke uses **local Factorio in this container**. **Join-and-watch demos** (and later final validation) run on a dedicated **LAN Linux** host via **Docker Compose only** — no packages on the host OS; hostname stays out of git ([`operations.md`](operations.md#join-and-watch-demos-capability-gates)). Desktop clients install `factogent-api` from [Releases](https://github.com/s1rlon/factogent/releases) ([root README](../README.md#install-factogent-api-desktop)). Docs/process PRs do **not** need a GitHub Issue.
