# factogent docs

How this project works, end to end. Start here.

| Doc | What it covers |
|---|---|
| [overview.md](overview.md) | North star, roles, repo map |
| [workflow.md](workflow.md) | **Canonical delivery loop** (PM orchestrates: plan → audit → implement → review → merge) |
| [roles.md](roles.md) | **Role index** — what each role loads, does, and when they are done |
| [memory.md](memory.md) | **ai-memory** — what each role writes vs reads (decisions vs hooks vs git) |
| [roadmap.md](roadmap.md) | PR slices toward red science + Windows validation |
| [architecture.md](architecture.md) | Agent loop, control style, planned tools |
| [factorio-api.md](factorio-api.md) | Game bridge (Lua mod + RCON client) |
| [operations.md](operations.md) | Install Factorio, run the dev server, smoke tests |
| [process.md](process.md) | Git hygiene, memory vs docs, privacy (points at workflow) |
| [plans/](plans/) | Active next-step implementation plan (`next.md`) |

**Start here for agents:** [roles.md](roles.md) → your `*/AGENTS.md` → [workflow.md](workflow.md).

**Split of concerns:** durable *decisions and why* live in ai-memory (`decisions/`). **How the system works** (this folder) lives in git so any clone can read it. Rules that bind every agent live in `/AGENTS.md`. Role contracts live in `pm/`, `plan/`, `implement/`, `review/`, `audit/`.
