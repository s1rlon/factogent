# Staging: ai-memory `decisions/reviewer-auditor-skill-gates.md`

**Status:** staging for local/PM ingest (cloud-originated; ai-memory MCP unavailable in this session).  
**Target path:** `decisions/reviewer-auditor-skill-gates.md` in workspace `default` / project `factogent`.  
**Related:** role contracts [`../review/AGENTS.md`](../review/AGENTS.md), [`../audit/AGENTS.md`](../audit/AGENTS.md); planner/implementer gate [`staging-planner-implementer-skill-updates.md`](staging-planner-implementer-skill-updates.md); how-only [`staging-player-skills-how-only.md`](staging-player-skills-how-only.md); surface-agnostic [`staging-skills-surface-agnostic.md`](staging-skills-surface-agnostic.md).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Reviewers and auditors enforce player skill currency and coherence

**Decision:** Reviewers of **play-touching** PRs (gameplay / MCP / mod APIs / player harness / player-facing mechanics) must check that planned `skill-library/` updates landed — or a justified **N/A** / plan-named follow-up Issue. Auditors apply the same skill-update gate on plans and landed impls, and when assigned a **full project audit** also run a **full-stack player skills coherence** pass (structure consistency, how-only, surface-agnostic shared vs surface-unique, allowlist/README/harness discovery alignment), filing findings as GitHub Issues.

**Why:** Planner/implementer contracts (#448) require skills to stay current, but without review/audit enforcement the gate is soft. Coherence audits (#423-shaped) catch library-wide drift that per-PR reviews miss. Encoding both in role contracts makes the delivery loop refuse stale or inconsistent how-skills without inventing a separate process track.

**Consequences:**

- `review/AGENTS.md` checklist item for play-touching PRs.
- `audit/AGENTS.md` tree + plan skill gates; § C full-project skills coherence when assigned.
- `docs/workflow.md` / `docs/roles.md` invariants and done-when stay aligned.
- Complements (does not replace) planner/implementer skill-update, how-only, and surface-agnostic rules.
