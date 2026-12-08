# Architecture

Stack is still mostly TBD. The working defaults:

## Control plane

External process talks to a **headless Factorio** server over **RCON**. A small Lua mod (`factogent-api`) exposes a `remote` interface. Keep RCON payloads tiny; multi-tick logic stays in the mod.

See [factorio-api.md](factorio-api.md).

## Player harness

`player/` is the product: what a human starts locally to tell an AI "complete Factorio". It is an [Agent SDK](https://cursor.com/docs/agent-sdk) project (plan: [`plans/11-player-scaffold.md`](plans/11-player-scaffold.md)):

- `player/bot/instructions.md`: the always-on prompt (goal, rules, how to use the tools).
- `player/bot/tools/*.ts`: the scaffold's thin tools. They call `factorio-api` and hold no game logic of their own. The Factorio MCP server (below) replaces them.
- Later: `player/bot/mcp-connections/factorio.ts` attaches the Factorio MCP server, and `player/bot/skills/` holds on-demand procedures such as burner or red-science milestones.

**Game interface (target): Factorio MCP.**

- All of the local player's game interaction goes through a first-class **Factorio MCP server** over `factorio-api`/RCON. It is its own tool dir (suggested `factorio-mcp/`), not part of `player/`.
- Ping and state come first, then the #6 action surface and #7 world-state reads.
- One server serves every local client: the Agent SDK harness, a thin local Qwen runner, or another local MCP client.
- The RCON password stays server-side (`.cache/rcon.password`). It is never a tool argument, a prompt, or tool output.
- Transport is local only: prefer stdio; any listener binds localhost/LAN.
- **Cloud delivery agents do not get this MCP.** RCON is private.
- Follow-up Issue: `feat: factorio MCP server (local RCON)`, opened after the #11 plan's `SIGNOFF`.

**Where it runs:** locally only. RCON is bound to localhost or the private LAN and is never exposed to Cursor Cloud. Cloud Agents develop the repo; they do not run play sessions.

**Model (preference):** a locally hosted **Qwen4-35B-A3B** on the LAN machine **basalt-ada**. Cursor Cloud catalog models are for delivery-loop roles only, not the player. Wiring the model is a separate Issue, because `@grok/agent-sdk` 0.7.8's `model` field takes a Cursor model selection only. Meanwhile the first scaffold verifies with `validate` and `tool call` and runs no model turns. While the SDK has no local-model endpoint, the **preferred bridge** is a local MCP client that drives Qwen. It uses `player/bot/instructions.md` as its prompt and the Factorio MCP server as its tools.

**Expected runtime characteristics** (design inputs, not gates): about **128k-token context** and about **90 tok/s** generation.

- Keep tool outputs and observations compact and bounded.
- Plan history clipping or summarization (`context/`) well before 128k.
- Prefer short, tool-heavy turns; a 2k-token reply takes about 20 s.

**Direction after the scaffold (Voyager-shaped):**

1. Hierarchical milestones (`goal-stack/`).
2. The player calls Factorio MCP tools and skills, not an in-process `exec` REPL.
3. A critic checks live game state (`critic/`).
4. Procedures that work are kept as skills (`skill-library/` or `player/bot/skills/`; decided per Issue).

Classical production/tech planners come later, after the bridge and early skills work.

## Control style

- **Programmatic factory tools** for place / query / recipe / logistics (not full embodied walk-everywhere for every action).
- **Aliens:** automated defenses first (walls, turrets, ammo). Character combat only as fallback.
- **Mods:** all four official expansion mods enabled (elevated-rails, quality, space-age, recycler).
- **Win:** Space Age path (platform to Solar System Edge). Early gate: automate red science on Nauvis.
- **Achievements:** Lua/console (`/c`, `/silent-command`) disables achievements on that save (Factorio logs a warning on first use). Use a disposable dev save (`.cache/saves/agent.zip`; runtime filename only); **`critic/` and win detection must use live game state, never achievements.**

## Top-level dirs (tools + player)

| Directory | Role |
|---|---|
| `player/` | Player harness: Agent SDK instructions + tools (planned, #11) |
| `factorio-api/` | RCON + Lua bridge (exists) |
| `factorio-mcp/` *(name TBD)* | Local-only Factorio MCP server over `factorio-api` (planned; follow-up to #11) |
| `world-state/` | Observations / typed world model |
| `goal-stack/` | Milestones / curriculum |
| `skill-library/` | Reusable skills |
| `critic/` | Success checks from live state |
| `context/` | History clip + summarization (sized for a ~128k window) |

There is no `repl/` or `agent/`. The earlier in-process code-exec REPL design was dropped (consultant, 2026-12-08).
