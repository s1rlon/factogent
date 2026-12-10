# Staging: ai-memory `decisions/qa-opencode-agent.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/qa-opencode-agent.md` in workspace `default` / project `factogent`.  
**Seed:** plan [`plans/185-qa-opencode-player.md`](plans/185-qa-opencode-player.md) + implement PR for [#185](https://github.com/s1rlon/factogent/issues/185) (consultant amends: dir/agent/label `qa`; e2e playtest; PM subagent; separate from `player/`).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# QA worker (`qa/`) — PM-spawned e2e playtest

**Decision:** `qa` is a **PM-spawned per-feature adversarial playtest worker** in its **own top-level directory** (`qa/`) with separate instructions, OpenCode config/allowlist, and `.ai-memory.toml` (`qa` / `session1`) — not colocated under completion `player/`, and **not** a peer top-level human play agent. Name is **`qa`** (dir/agent/label), not `player-qa`. **Superset** allowlist. Primary job: **verify + try to break** one **feature / tool / skill** at a time (scoped e2e) — **not** happy-path only and **not** full-game completion e2e. Runtime preference: Grok (local CLI ~80% or Cloud on [`.cursor/environment.json`](https://github.com/s1rlon/factogent/blob/main/.cursor/environment.json) with in-VM RCON only); OpenCode/Qwen4 when the PM wants that check. **Launch ownership:** `player/` = human-launched completion agent; `qa/` = PM spawns the worker. Feedback via `file-player-feedback`.

**Why:** Avoid shared-cwd footguns; keep completion play human-owned; schedule scoped adversarial playtest as a PM worker; short name `qa` matches the role; use the existing Cloud env without opening completion-player Cloud play or LAN RCON exposure.

**Consequences:**

- Auditors fail colocation under `player/`, naming as `player-qa`, framing QA as full-game e2e or happy-path-only, framing it as a second human play agent / peer primary, shared memory pin with completion play, or LAN RCON-from-Cloud.
- Docs/`qa/instructions.md` must stress per-feature verify + try to break; human vs PM launch ownership.
- OpenCode `mode: "primary"` in `qa/opencode.jsonc` means session entrypoint in that cwd only — not product-peer status with `player`.
- Mod-API/inspect MCP and seed `qa` Issues stay follow-ups (#190 / post-feature).
- **Fixture setup:** QA may spawn/give items via RCON (`rcon_client.py` `/silent-command`) to skip mine/craft/gather that are not under test; the happy path for the slice still uses real MCP put/take/place/…. Completion `player/` must not cheat this way.
