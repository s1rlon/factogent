# Roles

Who does what, what file they load, and what “done” means. The delivery loop is in [`workflow.md`](workflow.md). Binding rules: [`../AGENTS.md`](../AGENTS.md).

Every agent session for a named role **must load that role’s `AGENTS.md` first**, then follow the required reading below. Do not improvise a different RACI.

## Quick map

| Role | Contract | Does | Does not |
|---|---|---|---|
| **PM** | [`../pm/AGENTS.md`](../pm/AGENTS.md) | Keep docs current; sequence small PRs; spawn roles (incl. **`qa`** per-feature playtest worker); triage audit Issues; own GitHub Issues board; status reports on request | Merge; default implement/review/audit of a slice; not the human play agent |
| **Consultant** | (human; this doc + root `AGENTS.md`) | Merge PRs; veto; environment/secrets; judgment | Default implementer |
| **Planner** | [`../plan/AGENTS.md`](../plan/AGENTS.md) | Write `docs/plans/<n>-<slug>.md` after merge (stronger model) | Implement the slice; self-signoff |
| **Auditor** | [`../audit/AGENTS.md`](../audit/AGENTS.md) | Post-merge: tree + plan; GitHub Issues + `Plan signoff` | PR review; merge; implement |
| **Implementor** | [`../implement/AGENTS.md`](../implement/AGENTS.md) | Code a **SIGNOFF**’d plan; keep PR small; update docs with behavior | Write the plan; review own PR; merge |
| **Reviewer** | [`../review/AGENTS.md`](../review/AGENTS.md) | Pre-merge PR diff + Verdict (App `--approve` / `--request-changes` when credentials exist) | Merge; implement fixes in-session |

Separation for one slice: **planner ≠ implementor ≠ reviewer ≠ auditor**. PM is not the default stand-in for those roles.

## Required reading by role

### PM

1. [`../pm/AGENTS.md`](../pm/AGENTS.md) (including **Status report** when asked)
2. [`workflow.md`](workflow.md) + [`memory.md`](memory.md) (Harnesses: local retrieval + maximize/backport; cloud git-only)
3. open GitHub Issues (slices + `audit:`) + active `docs/plans/<n>-<slug>.md`
4. [`overview.md`](overview.md); issue board; root [`../AGENTS.md`](../AGENTS.md)

**Done when:** next step in the loop is assigned to the right role; docs match reality; upcoming PR scopes stay reviewable; new durable choices have `decisions/` pages (or cloud staging awaiting PM backport); status-report requests follow [`../pm/AGENTS.md`](../pm/AGENTS.md#status-report) (live gather + fixed template).

### Consultant

1. Root [`../AGENTS.md`](../AGENTS.md) (agents do not merge — you do)
2. [`workflow.md`](workflow.md) (when to merge: after different-agent Verdict)
3. PR thread Verdict line (and formal App review state when present) + any blocking audit Issues the PM flags

**Done when:** you have merged, vetoed, or asked one clarifying question.

### Planner

1. [`../plan/AGENTS.md`](../plan/AGENTS.md)
2. [`workflow.md`](workflow.md) + [`memory.md`](memory.md) + [`architecture.md`](architecture.md) + GitHub Issues for the slice
3. Just-merged PR context + current `main`; **harness branch:** local → **read** ai-memory `decisions/` for the slice; cloud → git docs / Issues / staging only (never LAN memory tunnels)
4. Open `audit:` Issues the PM says are gates

**Done when:** `docs/plans/<n>-<slug>.md` is concrete, one reviewable PR, Issue `#n` has `active-plan` + Status `Todo`, handed to PM/auditor; any *new* architectural choice filed under `decisions/` (local) or staged Decision/Why/Consequences for PM backport (cloud). **No feature coding.**

### Auditor

1. [`../audit/AGENTS.md`](../audit/AGENTS.md)
2. [`workflow.md`](workflow.md) + [`memory.md`](memory.md) (**harness:** local read `decisions/`; cloud verify via git/staging/Issues; never write findings to memory)
3. Current `main` + active `docs/plans/<n>-<slug>.md`
4. Root [`../AGENTS.md`](../AGENTS.md) + relevant `docs/`

**Done when:** finding Issues (if any) + plan signoff Issue posted on GitHub (`SIGNOFF` or `REQUEST CHANGES`).

### Implementor

1. [`../implement/AGENTS.md`](../implement/AGENTS.md)
2. Signed `docs/plans/<n>-<slug>.md` + the signoff Issue (`Plan signoff: SIGNOFF`)
3. Touched tool docs / [`architecture.md`](architecture.md); **harness branch:** local → **read** relevant `decisions/`; cloud → git/Issues only + stage *why* for PM ([`memory.md`](memory.md))

**Done when:** PR opened that matches the plan, docs updated for any behavior change, size still reviewable, handed to reviewer. **No merge.** Do not journal the impl into memory.

### Reviewer

1. [`../review/AGENTS.md`](../review/AGENTS.md)
2. `gh pr view` / `gh pr diff` for the assigned PR; confirm **Offline CI** is green when the PR touches Python suites ([`workflow.md`](workflow.md); [Offline CI vs live](operations.md#offline-ci-vs-live)) — do not re-run offline `unittest discover` by hand
3. Root [`../AGENTS.md`](../AGENTS.md) + docs for touched areas ([`memory.md`](memory.md): findings stay on the PR)

**Done when:** review posted with **Verdict** line (App formal state preferred; same-account `--comment` fallback if App secrets missing; draft-to-PM on harness write-deny); summary back to PM. **No merge.**

## Shared obligations (all roles)

- **Everything in git** — work is not done until committed (and PRd when it is a change).
- **No merge** except the consultant.
- **No PII / no secrets** in git, Issues, PR text, outbound prompts, or ai-memory pages.
- **Channels:** PR review thread ≠ GitHub Issues (board/audit/signoff) ≠ ai-memory — see [`workflow.md`](workflow.md) and [`memory.md`](memory.md).
- **GitHub identity split:** author side = human / default `gh` (or Cursor); reviewer/auditor prefer `donotmakemistake[bot]` via [`../scripts/gh-app-token`](../scripts/gh-app-token). Missing App secrets → same-account Verdict/`gh` fallback. Harness write-deny → draft + hand to PM/local (no raw API bypass).
- **ai-memory:** follow [`memory.md`](memory.md) (local MCP vs cloud git-only; never LAN tunnels). **Commits:** conventional commits ([`process.md`](process.md#conventional-commits)). Durable **why** → `decisions/` (or cloud staging for PM backport); **how it works** → `docs/`; **board** → GitHub Issues.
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
