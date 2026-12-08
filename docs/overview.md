# Overview

## North star

Give the agent one goal — **complete Factorio** — and it does it: mining, research, building, logistics, defense, and (with official expansion mods) the Space Age victory path, without hand-holding.

## Roles

- **Project manager (orchestrating agent):** plans, spawns workers, drives PRs, logs decisions.
- **Consultant (human):** judgment, veto, environment access. Not the default implementer. Ask **one question at a time**.
- **Subagents:** research, implement, review, audit. Writer ≠ reviewer/auditor; no self-signoff on plans.
- **Implementing agent:** next-step plan in `docs/plans/next.md`, then code only after auditor `SIGNOFF` (`implement/AGENTS.md`).
- **Reviewing agent:** PR-diff findings on GitHub (`review/AGENTS.md`).
- **Auditing agent:** post-merge tree + next-plan check (`audit/AGENTS.md`); findings and plan signoff → GitHub Issues for the PM.
- **Delivery loop:** [`workflow.md`](workflow.md) (canonical; auditors check process against it).

## What’s in the repo today

```
AGENTS.md          # binding project rules
ISSUES.md          # PM backlog (separate from PR review threads)
docs/              # how the system works (includes docs/plans/next.md)
implement/         # implementing agent instructions
review/            # PR-reviewing agent instructions
audit/             # post-merge audit + plan signoff instructions
factorio-api/      # game bridge tool (mod + RCON client)
.ai-memory.toml    # memory scope pin (default / factogent)
.cache/            # local Factorio + secrets (gitignored)
```

`agent/` is planned (orchestration loop) but not in the tree yet. Each **tool** is its own top-level subdirectory. `docs/`, `implement/`, `review/`, and `audit/` are role/docs layout, not tools. Runtime game files never go in git.
