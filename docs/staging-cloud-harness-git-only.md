# Staging: ai-memory `decisions/cloud-harness-git-only.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated slice).  
**Target path:** `decisions/cloud-harness-git-only.md` in workspace `default` / project `factogent`.  
**Seed:** GitHub Issue [#22](https://github.com/s1rlon/factogent/issues/22).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Cloud harness is git-only (ai-memory stays on LAN)

**Decision:** Keep ai-memory on the local/LAN side only. Never expose or tunnel it to Cursor Cloud / Antigravity cloud (or similar). Cloud agents write durable *why* into **git docs and/or GitHub Issue comments**; the **PM**, in a session that can reach ai-memory, detects those artifacts and backports them into `decisions/` (and other pages as needed). The PM also owns memory page inventory, consolidation prompts, and rules that maximize useful cross-harness memory without making cloud depend on MCP.

**Why:** Cloud↔LAN memory would expand the attack/ops surface and couples cloud envs to private infrastructure. Git remains the source of truth for “how it works” and for cloud operation. Rejected: wiring HTTP/stdio MCP from cloud to LAN memory (even if a platform can allowlist private connectivity). This is **project policy**, not a claim that cloud platforms cannot run MCP in general.

**Consequences:**

- Cloud: no memory tools; no inventing “the platform cannot do MCP.”
- Cloud: put durable *why* in `docs/` and Issue comments so a later local PM can ingest.
- Local/PM: maximize ai-memory use; detect cloud-originated decisions (Issues, merged docs, plan notes, `docs/staging-*.md`) and file/patch `decisions/`.
- Cloud env setup slices (#18 / #19) stay separate; memory **process** ownership is #22.
