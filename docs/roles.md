# Roles

Who does what, what file they load, and what “done” means. The delivery loop is in [`workflow.md`](workflow.md). Binding rules: [`../AGENTS.md`](../AGENTS.md).

Every agent session for a named role **must load that role’s `AGENTS.md` first**, then follow the required reading below. Do not improvise a different RACI.

## Quick map

| Role | Contract | Does | Does not |
|---|---|---|---|
| **PM** | [`../pm/AGENTS.md`](../pm/AGENTS.md) | Keep docs current; sequence small PRs; spawn roles; triage audit Issues; own `ISSUES.md` | Merge; default implement/review/audit of a slice |
| **Consultant** | (human; this doc + root `AGENTS.md`) | Merge PRs; veto; environment/secrets; judgment | Default implementer |
| **Planner** | [`../plan/AGENTS.md`](../plan/AGENTS.md) | Write `docs/plans/next.md` after merge (stronger model) | Implement the slice; self-signoff |
| **Auditor** | [`../audit/AGENTS.md`](../audit/AGENTS.md) | Post-merge: tree + plan; GitHub Issues + `Plan signoff` | PR review; merge; implement |
| **Implementor** | [`../implement/AGENTS.md`](../implement/AGENTS.md) | Code a **SIGNOFF**’d plan; keep PR small; update docs with behavior | Write the plan; review own PR; merge |
| **Reviewer** | [`../review/AGENTS.md`](../review/AGENTS.md) | Pre-merge PR diff + Verdict comment | Merge; implement fixes in-session |

Separation for one slice: **planner ≠ implementor ≠ reviewer ≠ auditor**. PM is not the default stand-in for those roles.

## Required reading by role

### PM

1. [`../pm/AGENTS.md`](../pm/AGENTS.md)
2. [`workflow.md`](workflow.md)
3. [`plans/next.md`](plans/next.md) + open GitHub Issues matching `audit:`
4. [`roadmap.md`](roadmap.md) when present; [`overview.md`](overview.md); root [`../AGENTS.md`](../AGENTS.md)

**Done when:** next step in the loop is assigned to the right role; docs match reality; upcoming PR scopes stay reviewable.

### Consultant

1. Root [`../AGENTS.md`](../AGENTS.md) (agents do not merge — you do)
2. [`workflow.md`](workflow.md) (when to merge: after different-agent Verdict)
3. PR thread Verdict line + any blocking audit Issues the PM flags

**Done when:** you have merged, vetoed, or asked one clarifying question.

### Planner

1. [`../plan/AGENTS.md`](../plan/AGENTS.md)
2. [`workflow.md`](workflow.md) + [`architecture.md`](architecture.md) + [`roadmap.md`](roadmap.md) when present
3. Just-merged PR context + current `main`
4. Open `audit:` Issues the PM says are gates

**Done when:** `docs/plans/next.md` is concrete, one reviewable PR, status `awaiting-audit`, handed to PM/auditor. **No feature coding.**

### Auditor

1. [`../audit/AGENTS.md`](../audit/AGENTS.md)
2. [`workflow.md`](workflow.md) (workflow compliance checklist)
3. Current `main` + [`plans/next.md`](plans/next.md)
4. Root [`../AGENTS.md`](../AGENTS.md) + relevant `docs/`

**Done when:** finding Issues (if any) + plan signoff Issue posted on GitHub (`SIGNOFF` or `REQUEST CHANGES`).

### Implementor

1. [`../implement/AGENTS.md`](../implement/AGENTS.md)
2. Signed [`plans/next.md`](plans/next.md) + the signoff Issue (`Plan signoff: SIGNOFF`)
3. Touched tool docs / [`architecture.md`](architecture.md) as needed for the slice

**Done when:** PR opened that matches the plan, docs updated for any behavior change, size still reviewable, handed to reviewer. **No merge.**

### Reviewer

1. [`../review/AGENTS.md`](../review/AGENTS.md)
2. `gh pr view` / `gh pr diff` for the assigned PR
3. Root [`../AGENTS.md`](../AGENTS.md) + docs for touched areas

**Done when:** `gh pr review --comment` with **Verdict** line posted; summary back to PM. **No merge.**

## Shared obligations (all roles)

- **Everything in git** — work is not done until committed (and PRd when it is a change).
- **No merge** except the consultant.
- **No PII / no secrets** in git, Issues, PR text, or outbound prompts.
- **Channels:** PR review thread ≠ GitHub audit Issues ≠ in-repo `ISSUES.md` — see [`workflow.md`](workflow.md).
- **Per-machine paths:** each role dir may have gitignored `repo-location` (see that dir’s `repo-location.example`).

## Where contracts live

```
pm/AGENTS.md          # project manager
plan/AGENTS.md        # planner
implement/AGENTS.md   # implementor
review/AGENTS.md      # reviewer
audit/AGENTS.md       # auditor
docs/workflow.md      # loop + invariants (auditable)
docs/roles.md         # this index
```

If a role file and `workflow.md` disagree, **fix `workflow.md` and fix the role file** in a docs PR (PM owns that consistency).
