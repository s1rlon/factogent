# Codex CLI harness

The Codex harness shares the role contracts in `AGENTS.md`, `pm/AGENTS.md`, `plan/AGENTS.md`, `implement/AGENTS.md`, `review/AGENTS.md`, `audit/AGENTS.md`, and `qa/instructions.md`. Role wrappers under `agents/` only route to those contracts. Codex project configuration loads after the user trusts this repository.

## Delivery coordinator

Run `codex` from the repository root. Ask it to use the registered `pm`, `planner`, `auditor`, `implementor`, or `reviewer` agent for role-specific work. The session can spawn one subagent at a time. Select a stronger model when launching `planner` if needed; its config requests high reasoning effort.

The root Factorio MCP entry is disabled by default. This keeps ordinary delivery sessions, including Cloud sessions, detached from gameplay tools. For a local QA run that should be dispatched as a subagent, start the coordinator with `codex -c mcp_servers.factorio.enabled=true`, then ask it to launch the registered `qa` agent. Codex custom agents inherit the parent MCP configuration. Do not enable this override for generic delivery sessions or Cloud completion play.

## Player and QA

Launch `codex` from `player/` as the **human-launched primary** completion-play harness and as a **LAN-host-only** coordinator-dispatched **`victory-run`** entrypoint (**never Cloud**). For a standalone QA session, launch it from `qa/`; that directory also has its own Codex config for the local Factorio MCP. Cloud QA is **`per-feature` only** and must point only at in-VM localhost RCON; Cloud completion play is forbidden.

Codex discovers skills through the root `.agents/skills` symlink, which points to `skill-library/`. OpenCode continues to use `skill-library/` directly. Skill files remain canonical in one place.

Codex does not inherit the OpenCode global ai-memory plugin configuration. For local Codex sessions that need ai-memory, configure its MCP connection in the machine-local Codex config using local environment variables. Do not commit memory endpoints or tokens, and never connect a Cloud harness to the LAN memory server.
