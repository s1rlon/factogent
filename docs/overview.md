# Overview

## North star

Give the agent one goal — **complete Factorio** — and it does it: mining, research, building, logistics, defense, and (with official expansion mods) the Space Age victory path, without hand-holding.

## Roles

- **Project manager (orchestrating agent):** plans, spawns workers, drives PRs, logs decisions.
- **Consultant (human):** judgment, veto, environment access. Not the default implementer. Ask **one question at a time**.
- **Subagents:** research, implement, review. Writer ≠ reviewer.

## What’s in the repo today

```
AGENTS.md          # binding project rules
ISSUES.md          # PM backlog (separate from PR review threads)
docs/              # how the system works (this tree)
review/            # PR-reviewing agent instructions (review/AGENTS.md)
factorio-api/      # game bridge tool (mod + RCON client)
.ai-memory.toml    # memory scope pin (default / factogent)
.cache/            # local Factorio + secrets (gitignored)
```

`agent/` is planned (orchestration loop) but not in the tree yet. Each **tool** is its own top-level subdirectory. `docs/` is documentation, not a tool. Runtime game files never go in git.
