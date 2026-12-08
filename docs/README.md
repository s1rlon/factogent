# factogent docs

How this project works, end to end. Start here.

| Doc | What it covers |
|---|---|
| [overview.md](overview.md) | North star, roles, repo map |
| [architecture.md](architecture.md) | Agent loop, control style, planned tools |
| [factorio-api.md](factorio-api.md) | Game bridge (Lua mod + RCON client) |
| [operations.md](operations.md) | Install Factorio, run the dev server, smoke tests |
| [process.md](process.md) | Git, PRs, plan→audit signoff→implement, memory, privacy |
| [plans/](plans/) | Active next-step implementation plan (`next.md`) |

**Split of concerns:** durable *decisions and why* live in ai-memory (`decisions/`). **How the system works** (this folder) lives in git so any clone can read it. Rules that bind every agent live in `/AGENTS.md`.
