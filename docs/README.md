# factogent docs

How this project works, end to end. Start here.

| Doc | What it covers |
|---|---|
| [overview.md](overview.md) | North star, roles, repo map |
| [workflow.md](workflow.md) | **Canonical delivery loop** (PM orchestrates: plan → audit → implement → review → merge) |
| [roles.md](roles.md) | **Role index** — what each role loads, does, and when they are done |
| [memory.md](memory.md) | **ai-memory** — what each role writes vs reads (decisions vs hooks vs git); local vs cloud harnesses |
| [staging-cloud-harness-git-only.md](staging-cloud-harness-git-only.md) | Staging body for local ingest → `decisions/cloud-harness-git-only.md` |
| [roadmap.md](roadmap.md) | Stable phase map; live order = Issues milestones / Status / labels |
| [milestones.md](milestones.md) | Play-capability milestone ladder (bootstrap → Nauvis exit → Space Age victory) |
| [architecture.md](architecture.md) | Player harness (local Factorio MCP + `player/`), control style, planned tools |
| [factorio-api.md](factorio-api.md) | Game bridge (Lua mod + RCON client) |
| [factorio-lua-api.md](factorio-lua-api.md) | **Factorio 2.x Lua API URL map** (`lua-api.factorio.com/latest/` classes, concepts, defines, JSON schemas, 2.1 gotchas) |
| [operations.md](operations.md) | Install Factorio, run the dev server, smoke tests |
| [cursor-cloud.md](cursor-cloud.md) | Cursor Cloud env (`.cursor/`), secrets, **no ai-memory** |
| [process.md](process.md) | Conventional commits, Issues board, privacy |
| [plans/](plans/) | Plans named `docs/plans/<issue>-<slug>.md` |

**Start here for agents:** [roles.md](roles.md) → your `*/AGENTS.md` → [workflow.md](workflow.md).

**Split of concerns:** durable *decisions and why* live in ai-memory (`decisions/`). **How the system works** (this folder) lives in git so any clone can read it. Rules that bind every agent live in `/AGENTS.md`. Role contracts live in `pm/`, `plan/`, `implement/`, `review/`, `audit/`.
