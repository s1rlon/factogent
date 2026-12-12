# Plan: QA milestone-run automation steering

**GitHub issue:** [#690](https://github.com/s1rlon/factogent/issues/690)
**After merge tip at plan author:** tip `main` @ `4adb090`. **Retroactive plan** (consultant instruction — run the full pipeline on an already-implemented slice): the implementation lives on branch `docs/qa-automation-steering` (commits `036d060` + `96a80b4`), carried by open PR [#689](https://github.com/s1rlon/factogent/pull/689); this plan file ships in the same PR.

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Goal

Make the QA `milestone-run` contract in [`qa/instructions.md`](../../qa/instructions.md) steer workers **toward building automation** whenever a step's manual cost estimate looks unreasonable — not hand-grinding, not stopping BLOCKED — and make the run's time model explicit: **not time-gated** (time is budgeted by the coordinator only), with **prior wall times as a benchmark to improve on**. Done means: PR #689's diff contains exactly the four clauses below (milestone-run mode only) plus this plan file, nothing else; auditor signoff posted; consultant merges.

## Problem (evidence)

A strict `logistic-science-automated` QA run (2026-12-12, xhigh) computed the gate as ~85 hand-crafted red science packs (~1.5–2h of manual crafting), judged it out of budget, and stopped **BLOCKED** — while prior runs on the same seed completed the full **automation** route in **42–53 min** (the red-science cell produces the packs automatically; the research just runs). The contract's only prior steering was one vague line — "Prefer automation over grinding once the factory can grow" — with no decision rule connecting a ballooning manual estimate to pivoting to machine production. `player/instructions.md` already carries the strong version of this rule; the QA contract (milestone-run scope) lacked it.

## In scope

`qa/instructions.md`, **milestone-run mode only** — four clauses across two commits on `docs/qa-automation-steering`:

1. **Milestone goal step 4 — automation steering** (`036d060`): a scale-manual cost estimate (hand-craft / hand-mine / hand-carry at dozens-of-items scale, anything past bootstrap) is a signal to estimate and build the **machine chain** (drill → furnace → assembler → inserter/belt → lab) instead: set it running, poll it, do other steps meanwhile. Do not hand-craft N items to prove a point; **"too long by hand" is not a blocker** — `*-science-automated` gates measure a factory; their intended route is the factory loop, not hand-crafting the count.
2. **Milestone goal step 4 — not time-gated** (`96a80b4`): never stop or hand off blocked because a route "looks long" — **time is budgeted by the coordinator only**.
3. **Milestone goal step 4 — beat the clock** (`96a80b4`): prior `milestone-runs/` pages record per-target wall times — treat the best previous time as a **benchmark to improve on**, pick the route with it in mind (automation is often the lever), and **record your timings** so the next run inherits the benchmark.
4. **Session workflow step 7 (Stop)** (`036d060`): an unreasonable **manual** time estimate is **not** a hard-block — apply the step-4 automation steering before considering stopping. Existing stop reasons otherwise unchanged (target critic-passed, hard-blocked after filing, coordinator budget exhausted).

Plus this plan file (`docs/plans/690-qa-automation-steering.md`).

**Why one reviewable PR:** one file, four prose clauses (~4 changed lines across the two commits) + the plan doc; no code, no tool surface, no allowlist change.

## Out of scope

- **`player/`** (completion harness) — untouched (consultant scope decision).
- **`skill-library/`** and **`critic-check`** prose — untouched; the critic-check OR-branch ambiguity is tracked separately in [#687](https://github.com/s1rlon/factogent/issues/687).
- No MCP tool / mod API / world-state changes; no allowlist (`qa/opencode.jsonc`) changes; no timing-log format or critic-gate changes.
- Coordinator-side time-budgeting policy (the contract only states time is the coordinator's call).

## Player skills

**N/A** — QA milestone-run contract prose only; no gameplay behavior, MCP tools, mod APIs, or `player/` harness change; no `skill-library/` update per consultant scope. The one adjacent surface (critic-check prose) is #687.

## Steps

1. ~~Branch + implement~~ (done, retroactive): `036d060` (clauses 1 + 4) and `96a80b4` (clauses 2 + 3) on `docs/qa-automation-steering`; PR #689 opened against `main` `4adb090`.
2. This plan file committed on the same branch so PR #689 carries plan + implementation together (coordinator instruction — deviation from the usual plan-on-`main`-after-merge convention, noted here for the auditor).
3. Different-agent review of PR #689 (Verdict on the PR thread).
4. Auditor: tree + this plan → `Plan signoff: SIGNOFF` | `REQUEST CHANGES` on GitHub Issues.
5. Consultant merges. Agents do not merge.

## Done when

- [ ] PR #689 diff = exactly the four clauses in `qa/instructions.md` + this plan file; **no** `player/`, `skill-library/`, `critic-check`, or allowlist changes.
- [ ] Milestone goal step 4 contains all three: automation steering (machine-chain estimate → build → run → poll; "too long by hand" ≠ blocker), not time-gated (coordinator budgets time), beat the clock (best prior wall time = benchmark; record timings so the next run inherits it).
- [ ] Workflow step 7: unreasonable **manual** estimate ≠ hard-block; step-4 steering applied first; existing stop reasons (critic-passed / hard-blocked after filing / coordinator budget exhausted) intact.
- [ ] Critic gate untouched: `critic-check` must still load with a **Pass** before any milestone claim / timing row.
- [ ] Docs-only slice: no Python/test changes → Offline CI unaffected; no live gate required.
- [ ] Auditor `Plan signoff` posted by a different agent; consultant merges.

## Risks / open questions

- **[#687](https://github.com/s1rlon/factogent/issues/687) interaction:** the critic-check OR-branch prose can still make a run stop (or PASS wrongly) on `*-science-automated` gates for a *different* reason; that slice is separate — this plan must not absorb it.
- **Benchmark vs honesty:** "beat the clock" must not become license to skip the critic gate or fake timings — the mandatory critic gate and "timing only after a Pass" rules are unchanged; auditors should verify they survive.
- **Not time-gated ≠ unlimited:** coordinator budget-exhausted remains a valid stop reason (step 7); the new text only removes *worker-invented* time budgets.
- **Retroactive bundling:** plan + impl in one PR deviates from the plan-first convention by consultant instruction; the auditor should still treat this plan file as the signoff target.
