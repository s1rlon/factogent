# Plan: ai-memory adoption for factogent

**GitHub issue:** [#5](https://github.com/s1rlon/factogent/issues/5)
**After merge:** #2 + #3 @ `c5ed0e9` (main tip when planned)
**Status:** awaiting-audit

## Goal

Make ai-memory **operationally clear and correct for this repo**: how the shared server works (scopes, hooks, handoffs, consolidation, query modes), what factogent keeps in `default` / `factogent`, and how each role uses it — without splitting roles into separate memory projects. Land a **small docs (+ memory decisions) PR** an auditor can sign and a reviewer can finish quickly.

## In scope

- Research against live MCP + existing practice (this project’s `docs/memory.md`, sibling `default` / `code` practices, tool schemas: query/`scopes`/`global`, handoffs, messages, consolidate, install routing).
- Expand **git** docs so a clone knows the rules:
  - `docs/memory.md` — retrieval cheat sheet, consolidation expectations, single-project choice, session/cwd gotchas, trust/PII.
  - Minimal cross-links only if needed.
- Record **why** in ai-memory:
  - `decisions/ai-memory-adoption.md` — single project `default`/`factogent`; roles share wiki; cross-role channels stay GitHub Issues + plans.
  - Optional `_prompts/consolidation.md` for factogent.
- Verify `.ai-memory.toml` remains `workspace = "default"`, `project = "factogent"`.

**Why one reviewable PR:** docs-only (+ out-of-band memory pages). Expect **≪ 200 lines** git churn. No Factorio/runtime code. Commits: `docs:` prefix.

## Out of scope

- New ai-memory workspace or one memory project per role.
- Changing NAS/stack deploy or tokens in git.
- Factorio bridge/features (#6+).
- Re-plumbing every harness skill beyond documenting PM checks.

## Steps

1. Inventory tool capabilities vs `docs/memory.md`; gap list.
2. Pull useful patterns from sibling projects (no secrets in git).
3. Draft git doc updates.
4. Write ai-memory `decisions/ai-memory-adoption.md` (+ optional consolidation prompt).
5. Open PR referencing `#5`; different-agent review; consultant merges.

## Done when

- [ ] `docs/memory.md` documents retrieval/handoff/consolidate, single-project choice, cwd requirement.
- [ ] ai-memory has `decisions/ai-memory-adoption.md`.
- [ ] No role-split memory projects; no secrets/PII in git or memory pages.
- [ ] Feature PR stays small; auditor **`Plan signoff: SIGNOFF`** before implement.

## Risks / open questions

- MCP URLs/tokens stay out of factogent git.
- Generic skill text vs project “log decisions” rule — reinforce in the adoption decision.
