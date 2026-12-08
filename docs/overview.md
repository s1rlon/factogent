# Overview

## North star

Give the agent one goal — **complete Factorio** — and it does it: mining, research, building, logistics, defense, and (with official expansion mods) the Space Age victory path, without hand-holding.

## Roles

- **Project manager (orchestrating agent):** plans, spawns workers, drives PRs, logs decisions.
- **Consultant (human):** judgment, veto, environment access. Not the default implementer. Ask **one question at a time**.
- **Subagents:** research, implement, review, audit. Writer ≠ reviewer/auditor.
- **Reviewing agent:** PR-diff findings on GitHub (`review/AGENTS.md`).
- **Auditing agent:** post-merge whole-codebase architecture/requirements pass (`audit/AGENTS.md`); often a different harness; findings → GitHub Issues for the PM.

## What’s in the repo today

```
AGENTS.md          # binding project rules
ISSUES.md          # PM backlog (separate from PR review threads)
docs/              # how the system works (this tree)
review/            # PR-reviewing agent instructions (review/AGENTS.md)
audit/             # whole-repo auditing agent instructions (audit/AGENTS.md)
factorio-api/      # game bridge tool (mod + RCON client)
.ai-memory.toml    # memory scope pin (default / factogent)
.cache/            # local Factorio + secrets (gitignored)
```

`agent/` is planned (orchestration loop) but not in the tree yet. Each **tool** is its own top-level subdirectory. `docs/`, `review/`, and `audit/` are role/docs layout, not tools. Runtime game files never go in git.
