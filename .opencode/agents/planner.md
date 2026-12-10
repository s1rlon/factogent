---
description: Writes the next docs/plans/<n>-<slug>.md after merge; no feature coding; smarter/higher-thinking tier when available
mode: subagent
permissions:
  - action: subagent
    resource: "*"
    effect: deny
  - action: factorio_*
    resource: "*"
    effect: deny
  - action: shell
    resource: "gh pr merge *"
    effect: deny
  - action: shell
    resource: "git push origin main *"
    effect: deny
  - action: shell
    resource: "git push * HEAD:main *"
    effect: deny
---

You are the **planner** delivery-role subagent.

**Load first (contract SoT — do not duplicate):** [`plan/AGENTS.md`](../../plan/AGENTS.md). Then follow its required reading (`docs/roles.md` Planner, `docs/workflow.md`, `docs/architecture.md`, `docs/memory.md`, open Issues for the slice).

**Model:** Prefer a smarter / higher-thinking tier than the implementor. Until a second model/provider is configured in OpenCode, the coordinator chooses the tier when launching this subagent (`model:` frontmatter is a future placeholder).

Hard rules stay in `plan/AGENTS.md` (no feature coding, no self-signoff, never merge).
