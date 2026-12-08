# Workflow

**Canonical delivery loop** for factogent. Role files (`pm/`, `plan/`, `implement/`, `review/`, `audit/`) and `docs/process.md` must stay consistent with this document. Auditors treat **this file** as the process checklist for “are we following the workflow?”

**Who does what (index):** [`roles.md`](roles.md) — every role’s contract path, required reading, and done-when.

Binding rules still live in root [`../AGENTS.md`](../AGENTS.md). Slice order lives in [`roadmap.md`](roadmap.md) when present. Active next plan: [`plans/next.md`](plans/next.md).

## Roles (who does what)

| Role | Contract | Job in this loop | Model preference |
|---|---|---|---|
| **PM** | [`../pm/AGENTS.md`](../pm/AGENTS.md) | Keeps docs current; sequences small reviewable PRs; orchestrates loop; triages audit Issues; owns `ISSUES.md`; does not merge | Strong enough to coordinate; not a substitute for planner tier |
| **Consultant** | root `AGENTS.md` | Merges PRs; veto; environment access | — |
| **Planner** | [`../plan/AGENTS.md`](../plan/AGENTS.md) | After merge, writes `docs/plans/next.md` only (no feature coding) | **Smarter model + higher thinking** than implementor |
| **Implementor** | [`../implement/AGENTS.md`](../implement/AGENTS.md) | Implements a plan only after auditor `SIGNOFF` | May use lighter / faster model |
| **Reviewer** | [`../review/AGENTS.md`](../review/AGENTS.md) | Pre-merge PR-diff review on GitHub | — |
| **Auditor** | [`../audit/AGENTS.md`](../audit/AGENTS.md) | Post-merge: tree + next plan; GitHub Issues + plan signoff | Prefer capable model (tree + plan judgment) |

Separation: **PM ≠ default implementor** for a slice; **planner ≠ implementor**; **writer ≠ reviewer**; **planner ≠ auditor** (no self-signoff).

## End-to-end loop

```text
┌─────────────────────────────────────────────────────────────────┐
│  1. Implement feature (only with prior Plan signoff: SIGNOFF)   │
│  2. Open PR                                                     │
│  3. Different agent reviews (review/AGENTS.md) → Verdict on PR  │
│  4. Consultant merges to main                                   │
│  5. Planner writes/updates docs/plans/next.md (stronger model)  │
│  6. Auditor checks main + next plan → GitHub Issues             │
│  7. Auditor posts Plan signoff: SIGNOFF | REQUEST CHANGES       │
│  8. If REQUEST CHANGES → planner revises → re-audit             │
│  9. If SIGNOFF → goto 1 (implementor)                           │
└─────────────────────────────────────────────────────────────────┘
```

### Step detail

1. **Implement** the signed plan on a feature branch (`implement/AGENTS.md`). Scope changes require the **planner** to update `docs/plans/next.md` and a **new** auditor `SIGNOFF` before continuing.
2. **Open a PR.** Everything in git; unfinished work is not done until committed.
3. **Review (pre-merge).** A different agent loads `review/AGENTS.md`, inspects the diff, posts `gh pr review --comment` with an explicit **Verdict** line (`APPROVE` / `COMMENT` / `REQUEST CHANGES`). Same GitHub account as the opener cannot use `--approve` / `--request-changes`; the Verdict line is authoritative for the consultant.
4. **Consultant merges.** Agents never merge (`gh pr merge`, push to `main`, etc.).
5. **Next plan.** After merge, the **planner** replaces [`plans/next.md`](plans/next.md) with the concrete **next** roadmap slice (`plan/AGENTS.md`). Spawn the planner on a **smarter model / higher thinking** tier than the implementor. **No feature coding** in the planning session. The PM ensures the plan is a **reviewably small PR** (aim ≪ 500 lines net; **5000+ line dumps are unacceptable** — split).
6. **Audit (post-merge).** A different harness/agent loads `audit/AGENTS.md` and checks:
   - **Current step:** whole tree on `main` (requirements, architecture, layout, technical risk, drift, workflow compliance).
   - **Next plan:** `docs/plans/next.md` (concrete, one slice, feasible, aligned with roadmap/architecture).
7. **Findings + signoff on GitHub Issues.** Auditor creates finding issues (`audit: …`) and a **plan signoff** issue with:
   - **Tree verdict:** `PASS` | `PASS WITH NITS` | `FAIL`
   - **Plan signoff:** `SIGNOFF` | `REQUEST CHANGES`
   - PM, planner, and implementor **read audit output from GitHub Issues** — not chat-only, not PR review, not in-repo `ISSUES.md`.
8. **Gate.** **`Plan signoff: SIGNOFF` is required before implementation of that plan.** `REQUEST CHANGES` → planner revises and/or clear blocking findings → re-run audit.
9. Repeat.

## Channels (do not mix)

| Channel | Used for |
|---|---|
| **PR review thread** (`gh pr review`) | Pre-merge diff findings + Verdict |
| **GitHub Issues** (`gh issue create`) | Post-merge audit findings + plan signoff (PM reads here) |
| **`ISSUES.md`** | Separate PM-owned in-repo backlog — not the auditor’s output channel |
| **`docs/plans/next.md`** | Active next-step implementation plan (in git; authored by planner) |
| **ai-memory `decisions/`** | Why choices were made (durable); write/read rules in [`memory.md`](memory.md) — not a substitute for this workflow or git docs |

## Invariants (audit these)

- [ ] Planner and implementor are separate roles; plan file authored under `plan/AGENTS.md`, code under `implement/AGENTS.md`.
- [ ] Planner sessions use a stronger / higher-thinking model preference than implementor sessions (harness/PM responsibility; note if violated).
- [ ] Docs match claimed behavior; PM has not left stale architecture/workflow/roadmap text after a merge.
- [ ] Planned/landed PRs stay **reviewably small** (no ~5000+ line dumps; mixed concerns split).
- [ ] No feature implementation without a prior **`Plan signoff: SIGNOFF`** for the active `docs/plans/next.md`.
- [ ] Every feature PR has a **different-agent** review with an explicit Verdict before consultant merge.
- [ ] Agents did not merge to `main`.
- [ ] Post-merge audit covered **both** current `main` and the next plan (when a next plan exists).
- [ ] Auditor findings/signoff exist as **GitHub Issues**.
- [ ] Role contracts still match this document (`pm/`, `plan/`, `implement/`, `review/`, `audit/`, root `AGENTS.md`).
- [ ] PM triages auditor GitHub Issues; does not merge; does not self-review/self-audit work from the same session.
- [ ] No PII/secrets in plans, issues, PR text, or the tree.

## Bootstrap / first slice

Until the first cycle has run on `main`, `docs/plans/next.md` may be a placeholder. The first real plan must be written by the **planner** after a merge (or for the first slice, before implementation with an explicit audit pass as if a merge had occurred). **No `SIGNOFF` → no implementation** still applies.

## Related docs

| Doc | Role |
|---|---|
| [`roles.md`](roles.md) | Role index, required reading, done-when |
| [`process.md`](process.md) | Git hygiene, memory vs docs, privacy, consultant communication |
| [`plans/README.md`](plans/README.md) | Plan file convention |
| [`roadmap.md`](roadmap.md) | Ordered delivery slices (when present) |
| [`overview.md`](overview.md) | North star and repo map |
| [`architecture.md`](architecture.md) | Technical shape the plans must respect |
