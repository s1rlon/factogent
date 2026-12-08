# Plan: ai-memory adoption for factogent

**After merge:** #3 @ `29445be`
**Roadmap slice:** process / memory (docs + durable decisions) — not a Factorio control-plane feature
**Status:** awaiting-audit

## Goal

Make ai-memory **operationally clear and correct for this repo**: how the shared server works (scopes, hooks, handoffs, consolidation, query modes), what factogent keeps in `default` / `factogent`, and how each role uses it — without splitting roles into separate memory projects. Land a **small docs (+ memory decisions) PR** an auditor can sign and a reviewer can finish quickly.

## In scope

- Research against live MCP + existing practice (this project’s `docs/memory.md`, sibling `default` / `code` `decisions/ai-memory.md` + consolidation prefs, tool schemas: query/`scopes`/`global`, handoffs, messages, consolidate, install routing).
- Expand **git** docs so a clone knows the rules:
  - `docs/memory.md` — add: retrieval cheat sheet (when to `memory_query` / `scopes` / handoff), consolidation expectations, “one project not one-per-role”, session/cwd gotchas (run from repo root), trust/PII.
  - Cross-links only if needed: `docs/process.md`, `docs/roles.md` (already point at memory.md).
- Record **why** in ai-memory (not duplicated as a second how-to in git):
  - `decisions/ai-memory-adoption.md` — single project `default`/`factogent`; roles share wiki; cross-role channels stay GitHub Issues + plans; optional `scopes` to sibling projects only when needed.
  - Optional `_prompts/consolidation.md` for factogent (prefer update existing `decisions/` over duplicate titles; why not dump compose/session noise).
- Verify `.ai-memory.toml` remains `workspace = "default"`, `project = "factogent"`; note any install/skills gap for the PM (do not re-plumb infra in this PR).

**Why one reviewable PR:** docs-only (+ out-of-band memory pages). Expect **≪ 200 lines** git churn, mostly `docs/memory.md`. No Factorio/runtime code.

## Out of scope

- New ai-memory **workspace** or **one memory project per role** (rejected unless research proves a hard requirement — default answer is no).
- Changing NAS/stack deploy (`infra/ai-memory`), tokens, or MCP URLs in git.
- Implementing Factorio bridge/features, roadmap engineering slices.
- Auto-wiring every harness skill beyond documenting what PM should ensure is installed.
- Megarefactor of role `AGENTS.md` files (touch only if a one-line pointer is missing).
- PR #2 housekeeping (separate); do not bundle.

## Steps

1. Inventory: tool capabilities (query/scopes/global, handoff, message, consolidate, briefing) vs what `docs/memory.md` already says; gap list.
2. Pull useful patterns from `default`/`code` (ops URLs stay out of factogent git if they are environment-specific; link via memory decision “where the server lives” only if needed without pasting secrets).
3. Draft git doc updates in `docs/memory.md` (and minimal cross-links).
4. Write/patch ai-memory `decisions/ai-memory-adoption.md` (+ optional consolidation prompt).
5. Open a small PR; different-agent review; consultant merges.
6. After merge, PM triggers normal post-merge audit + next plan (likely return to roadmap engineering unless audit finds memory gaps).

## Done when

- [ ] `docs/memory.md` documents: scope pin, write/read matrix (already), **retrieval/handoff/consolidate**, **single-project choice**, session root cwd requirement.
- [ ] ai-memory has `decisions/ai-memory-adoption.md` with Decision / Why / Consequences.
- [ ] No role-split memory projects; no secrets/PII in git or memory pages.
- [ ] Feature PR diff stays small (docs-focused); reviewer can approve without a megadump.
- [ ] Plan had auditor **`Plan signoff: SIGNOFF`** before this implementation started.

## Risks / open questions

- Environment-specific MCP URLs/tokens belong in operator memory/env, not factogent git — keep git clone-safe.
- Generic ai-memory skill text (“write only when user asks”) vs project rule (log decisions) — already called out in `docs/memory.md`; reinforce in the adoption decision so consolidators/skills don’t fight us.
- If research finds hooks missing for a harness roles use, file an `ISSUES.md` / GitHub Issue rather than blocking this docs PR.
- Open PR #2 is unrelated; do not wait on it unless consultant says otherwise.
