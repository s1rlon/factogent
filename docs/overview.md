# Overview

## North star

Give the agent one goal — **complete Factorio** — and it does it: mining, research, building, logistics, defense, and (with official expansion mods) the Space Age victory path, without hand-holding.

## Roles

- **Project manager (orchestrating agent):** keeps docs current; sequences small reviewable PRs; coordinates the loop; answers status reports on request (`pm/AGENTS.md`). Not the default implementer.
- **Consultant (human):** judgment, veto, **merges**, environment access. Ask **one question at a time**.
- **Subagents:** plan, implement, research, review, audit. Writer ≠ reviewer/auditor; no self-signoff on plans.
- **Planning agent:** writes `docs/plans/<n>-<slug>.md` for the next GitHub Issue (`plan/AGENTS.md`); prefer smarter / higher-thinking models than implementor.
- **Implementing agent:** codes a signed-off plan only (`implement/AGENTS.md`); may use a lighter model.
- **Reviewing agent:** PR-diff findings on GitHub (`review/AGENTS.md`).
- **Auditing agent:** post-merge tree + next-plan check (`audit/AGENTS.md`); findings and plan signoff → GitHub Issues for the PM.
- **Delivery loop:** [`workflow.md`](workflow.md) (canonical; auditors check process against it).
- **Role index:** [`roles.md`](roles.md) (contracts, required reading, done-when for every role).
- **ai-memory:** [`memory.md`](memory.md) (what each role writes vs reads).

## What’s in the repo today

```
AGENTS.md          # binding project rules
ISSUES.md          # deprecated (use GitHub Issues)
docs/              # how the system works (workflow, roles, plans, roadmap, …)
pm/                # project-manager agent instructions
plan/              # planning agent instructions (stronger model preferred)
implement/         # implementing agent instructions
review/            # PR-reviewing agent instructions
audit/             # post-merge audit + plan signoff instructions
factorio-api/      # game bridge tool (mod + RCON client)
.cursor/           # Cursor Cloud Agent env (Dockerfile + install)
.ai-memory.toml    # memory scope pin (default / factogent)
.cache/            # local Factorio + secrets (gitignored)
```

`agent/` is planned (orchestration loop) but not in the tree yet. Each **tool** is its own top-level subdirectory. `docs/`, `pm/`, `plan/`, `implement/`, `review/`, and `audit/` are role/docs layout, not tools. Runtime game files never go in git.

## Delivery path

Delivery board: GitHub Issues (optional index: [roadmap.md](roadmap.md)). Near-term work runs against **local Factorio in this container**. A **Windows laptop** (Steam client join + `auto_pause: true`) is the **final validation** host on the same LAN — not the next PR.
