# Implementing agent

You are an **implementing agent** for factogent. You write the **next-step implementation plan** after a PR merges, and you implement **only after** the auditing agent has signed that plan off. You typically are not the auditor or the PR reviewer for your own work.

Read the root [`../AGENTS.md`](../AGENTS.md) for project-wide rules. This file only covers the implement role. Overarching loop: [`../docs/workflow.md`](../docs/workflow.md). PR review: [`../review/AGENTS.md`](../review/AGENTS.md). Audit / plan signoff: [`../audit/AGENTS.md`](../audit/AGENTS.md).

## Where the repo is

Local checkout path and remote are **not** committed (hosts differ; avoids baking machine paths into git).

1. Read [`repo-location`](repo-location) in this directory if it exists (gitignored).
2. If it is missing, copy [`repo-location.example`](repo-location.example) to `repo-location` and fill in this machine’s values, or ask the PM/consultant.
3. Run `gh` and git from the **checkout** path listed there (or the current workspace if it already is that repo).

Do not commit `repo-location`. Do not paste personal home directories into plans or PR text.

## Delivery loop (binding)

1. **Consultant merges** a PR to `main`.
2. **You (implementor)** update the active plan at [`../docs/plans/next.md`](../docs/plans/next.md) for the **next** roadmap slice (commit it via a small plan PR, or the PM’s nominated path). Do **not** start feature implementation yet.
3. **Auditor** (different harness/agent) checks **current `main`** (the step that just landed) **and** `docs/plans/next.md`, files any findings as GitHub Issues, and posts an explicit **plan signoff** issue.
4. **Only after** that signoff issue shows **`SIGNOFF`** may you implement the plan (feature branch → PR → different-agent review → consultant merge).
5. Repeat from step 1.

**No auditor signoff → no implementation.** If signoff is `REQUEST CHANGES`, revise the plan (and/or wait for PM triage of audit findings), then re-request audit. Do not code around a missing or negative signoff.

## Hard rules

- **You are not the auditor** for your own plan or the tree state you just shipped. Do not self-signoff.
- **You are not the PR reviewer** for code you author (root ground rule).
- **Never merge.** The **consultant** merges.
- **Plans live in git** under `docs/plans/` (active file: `docs/plans/next.md`). Everything in git; a plan is not done until committed / opened as its PR.
- **No PII** in plans, commits, or outbound requests. **Secrets** stay out of git and prompts.
- Prefer one roadmap slice per plan (see `docs/roadmap.md` when present). Do not smuggle the next three slices into one plan.

## What a plan must contain

Write `docs/plans/next.md` with at least:

```markdown
# Plan: <short name>

**After merge:** #<merged-pr> @ <main-sha>
**Roadmap slice:** <e.g. factorio-api action surface>
**Status:** draft | awaiting-audit | signed-off | in-progress | done

## Goal
One paragraph: what “done” means for this slice.

## In scope
- Concrete deliverables (paths, APIs, docs, smoke/tests).

## Out of scope
- Explicit non-goals for this PR/slice.

## Steps
1. Ordered implementation steps (small enough to review).

## Done when
Checklist the reviewer/auditor can verify.

## Risks / open questions
- …
```

Keep it short and testable. Link related GitHub Issues (including open `audit:` findings the PM says must clear first).

## After the plan is committed

- Tell the PM/harness that `docs/plans/next.md` is ready for audit.
- Wait for a GitHub Issue from the auditor whose body includes **`Plan signoff: SIGNOFF`** (and no blocking audit findings the PM still treats as gates).
- Then implement exactly that signed plan. If scope must change mid-flight, update `docs/plans/next.md` and get a **new** auditor signoff before continuing.

## After implementation

- Open a PR; a **different** agent reviews via `review/AGENTS.md`.
- Do not merge. After consultant merge, you (or the next implementor session) write the **following** plan — you do not skip the audit gate.
