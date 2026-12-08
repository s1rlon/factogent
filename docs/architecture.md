# Architecture

Stack is still mostly TBD. The working defaults:

## Control plane

External process talks to a **headless Factorio** server over **RCON**. A small Lua mod (`factogent-api`) exposes a `remote` interface. Keep RCON payloads tiny; multi-tick logic stays in the mod.

See [factorio-api.md](factorio-api.md).

## Agent loop (planned)

**Voyager-shaped goals on an FLE-style code REPL** (“B-on-A”):

1. Hierarchical milestones (`goal-stack/`)
2. LLM synthesizes or calls skills → execute in a sandbox (`repl/`)
3. Critic checks live game state (`critic/`)
4. Successful skills land in a library (`skill-library/`)

Classical production/tech planners come later, after the bridge and early skills work.

## Control style

- **Programmatic factory tools** for place / query / recipe / logistics (not full embodied walk-everywhere for every action).
- **Aliens:** automated defenses first (walls, turrets, ammo). Character combat only as fallback.
- **Mods:** all four official expansion mods enabled (elevated-rails, quality, space-age, recycler).
- **Win:** Space Age path (platform to Solar System Edge). Early gate: automate red science on Nauvis.
- **Achievements:** Lua/console (`/c`, `/silent-command`) disables achievements on that save (Factorio logs a warning on first use). Use a disposable agent save; **`critic/` and win detection must use live game state, never achievements.**

## Planned top-level tools

| Directory | Role |
|---|---|
| `factorio-api/` | RCON + Lua bridge (exists) |
| `world-state/` | Observations / typed world model |
| `repl/` | Policy execution sandbox |
| `goal-stack/` | Milestones / curriculum |
| `skill-library/` | Reusable skills |
| `critic/` | Success checks from live state |
| `context/` | History clip + summarization |
| `agent/` | Orchestration loop |
