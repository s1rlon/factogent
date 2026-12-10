# Staging: ai-memory `decisions/player-qa-opencode-agent.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/player-qa-opencode-agent.md` in workspace `default` / project `factogent`.  
**Seed:** plan [`plans/185-qa-opencode-player.md`](plans/185-qa-opencode-player.md) + implement PR for [#185](https://github.com/s1rlon/factogent/issues/185).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# QA agent (`player-qa`) — separate surface, triple harness

**Decision:** `player-qa` is a **separate** QA agent with a **superset** allowlist. **Primary:** local Grok CLI (~80%). **Secondary:** OpenCode/Qwen4. **Third:** Cloud Grok on the **ready** env [`.cursor/environment.json`](https://github.com/s1rlon/factogent/blob/main/.cursor/environment.json) (Dockerfile/`install.sh` already carry Factorio/QA deps) — **unlike** completion `player`, which stays local-only for play. Cloud QA uses **in-VM Factorio/RCON only** (no private LAN RCON tunnel). OpenCode holds reviewable allowlist SoT. Feedback via `file-player-feedback`.

**Why:** Stronger local Grok for day-to-day verify; Qwen4 probe via OpenCode; Cloud QA can use the **existing** committed Cloud env without a new env project and without opening completion-player Cloud play or LAN RCON exposure.

**Consequences:**

- Docs must cite `.cursor/environment.json` as the ready Cloud QA path (not “build later”).
- Auditors fail “QA = local-only like player,” “OpenCode-default QA,” “same eight skills,” or treating Cloud QA as blocked pending a new env.
- LAN RCON-from-Cloud remains a hard fail.
- Mod-API/inspect MCP and seed `player-qa` Issues stay follow-ups (#190 / post-feature), not this harness PR.
