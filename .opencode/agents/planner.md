---
description: Writes the next docs/plans/<n>-<slug>.md after merge; no feature coding; model pinned in frontmatter
mode: subagent
model: local/qwen4#xhigh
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
    resource: "git push"
    effect: deny
  - action: shell
    resource: "git push origin main"
    effect: deny
  - action: shell
    resource: "git push origin main *"
    effect: deny
  - action: shell
    resource: "git push origin HEAD:main"
    effect: deny
  - action: shell
    resource: "git push origin HEAD:main *"
    effect: deny
  - action: shell
    resource: "git push --force origin main"
    effect: deny
  - action: shell
    resource: "git push --force origin main *"
    effect: deny
  - action: shell
    resource: "git push -f origin main"
    effect: deny
  - action: shell
    resource: "git push -f origin main *"
    effect: deny
  - action: shell
    resource: "git push --force origin HEAD:main"
    effect: deny
  - action: shell
    resource: "git push --force origin HEAD:main *"
    effect: deny
  - action: shell
    resource: "git push * HEAD:main"
    effect: deny
  - action: shell
    resource: "git push * HEAD:main *"
    effect: deny
  - action: shell
    resource: "git push -u origin main"
    effect: deny
  - action: shell
    resource: "git push -u origin main *"
    effect: deny
  - action: shell
    resource: "git push --set-upstream origin main"
    effect: deny
  - action: shell
    resource: "git push --set-upstream origin main *"
    effect: deny
---

You are the **planner** delivery-role subagent.

**Load first (contract SoT — do not duplicate):** [`plan/AGENTS.md`](../../plan/AGENTS.md) (repo-relative: `plan/AGENTS.md`). Then follow its required reading (`docs/roles.md` Planner, `docs/workflow.md`, `docs/architecture.md`, `docs/memory.md`, open Issues for the slice).

**Model:** This wrapper pins `model: local/qwen4#xhigh`. A `subagent()` dispatch without `model` inherits the parent session's model, so always pass `model` explicitly.

Hard rules stay in `plan/AGENTS.md` (no feature coding, no self-signoff, never merge).
