# Staging: ai-memory `decisions/player-qa-opencode-agent.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/player-qa-opencode-agent.md` in workspace `default` / project `factogent`.  
**Seed:** plan [`plans/185-qa-opencode-player.md`](plans/185-qa-opencode-player.md) + implement PR for [#185](https://github.com/s1rlon/factogent/issues/185) (consultant amends: separate dir; PM subagent, not peer primary).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# QA worker (`player-qa/`) — PM subagent, separate directory

**Decision:** `player-qa` is a **PM-spawned QA worker** in its **own top-level directory** (`player-qa/`) with separate instructions, OpenCode config/allowlist, and `.ai-memory.toml` (`player-qa` / `session1`) — not colocated under completion `player/`, and **not** a peer top-level human play agent. **Superset** allowlist. Runtime preference: Grok (local CLI ~80% or Cloud on [`.cursor/environment.json`](https://github.com/s1rlon/factogent/blob/main/.cursor/environment.json) with in-VM RCON only); OpenCode/Qwen4 when the PM wants that check. **Launch ownership:** `player/` = human-launched completion agent; `player-qa/` = PM spawns the worker. Feedback via `file-player-feedback`.

**Why:** Avoid shared-cwd footguns; keep completion play human-owned; schedule verify work as a PM worker like other delivery subagents; use the existing Cloud env without opening completion-player Cloud play or LAN RCON exposure.

**Consequences:**

- Auditors fail colocation under `player/`, framing QA as a second human play agent / peer primary, shared memory pin with completion play, or LAN RCON-from-Cloud.
- Docs must state human vs PM launch ownership (PM subagent).
- OpenCode `mode: "primary"` in `player-qa/opencode.jsonc` means session entrypoint in that cwd only — not product-peer status with `player`.
- Mod-API/inspect MCP and seed `player-qa` Issues stay follow-ups (#190 / post-feature).
