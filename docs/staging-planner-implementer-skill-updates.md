# Staging: ai-memory `decisions/planner-implementer-skill-updates.md`

**Status:** staging for local/PM ingest (cloud-originated; ai-memory MCP unavailable in this session).  
**Target path:** `decisions/planner-implementer-skill-updates.md` in workspace `default` / project `factogent`.  
**Related:** role contracts [`../plan/AGENTS.md`](../plan/AGENTS.md), [`../implement/AGENTS.md`](../implement/AGENTS.md); how-only [`staging-player-skills-how-only.md`](staging-player-skills-how-only.md); surface-agnostic [`staging-skills-surface-agnostic.md`](staging-skills-surface-agnostic.md).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Plans and implementations keep player how-skills current

**Decision:** When a delivery plan or implementation changes Factorio **gameplay behavior**, **MCP tools**, **mod APIs**, the **player harness**, or **mechanics the player uses**, the **planner** must include a **Player skills** section that lists concrete `skill-library/` updates **or** explicitly justifies **N/A**. The **implementor** must ship those skill updates in the **same PR** (or only a follow-up Issue the plan already named). Skills remain **how-only** (never goals/strategy) and prefer **surface-agnostic** shared mechanics (surface-unique IDs only for planet/platform-specific properties).

**Why:** The player harness learns procedures from OpenCode skills. Shipping MCP/mod/play changes without updating how-skills leaves the completion agent with stale tutorials. Making “consider skills” a planner/implementor contract (with N/A allowed when truly unrelated) keeps the skill library aligned without forcing skill churn on pure docs/process PRs.

**Consequences:**

- Plan template includes optional/required **Player skills** (required for play-touching slices).
- Implementors treat missing/wrong N/A as a stop → planner amend + re-signoff, not silent skill drift.
- Auditors refuse `SIGNOFF` when a play-touching plan omits **Player skills** without N/A.
- Docs/process/role-contract PRs stay outside the gate unless they change play mechanics.
- Complements (does not replace) how-only and surface-agnostic skill content rules.
