# Implementing agent

You are an **implementing agent** for factogent. You implement a plan that already has auditor **`Plan signoff: SIGNOFF`**. You do **not** author the next-step plan — that is the planning agent ([`../plan/AGENTS.md`](../plan/AGENTS.md)).

Read the root [`../AGENTS.md`](../AGENTS.md) for project-wide rules. Role index: [`../docs/roles.md`](../docs/roles.md). Memory: [`../docs/memory.md`](../docs/memory.md). PM: [`../pm/AGENTS.md`](../pm/AGENTS.md). Loop: [`../docs/workflow.md`](../docs/workflow.md). Review: [`../review/AGENTS.md`](../review/AGENTS.md). Audit: [`../audit/AGENTS.md`](../audit/AGENTS.md).

**On session start:** load this file + `docs/roles.md` (Implementor) + `docs/memory.md` + the signed `docs/plans/<n>-<slug>.md` + its plan PR review (`Plan signoff: SIGNOFF`). Do not journal the implementation into memory.

**Harness (memory)** — follow [`docs/memory.md`](../docs/memory.md) Harnesses; preserve the write matrix (escalate new trade-offs to planner/PM — do not invent a third write path):

- **Local** (memory MCP reachable): **read** relevant `decisions/` for the slice. If coding forces a new trade-off not in the plan, stop → planner/PM + `decisions/` + plan amend + re-signoff.
- **Cloud:** skip memory tools; use **git docs + GitHub Issues** only. Escalate new durable trade-offs via planner/PM and stage Decision/Why/Consequences in git or Issue comments for **PM backport**. **Never** wire or tunnel ai-memory MCP to the LAN.

## Factorio Lua API reference

Official docs entry point: <https://lua-api.factorio.com/latest/> — the source of truth for Factorio 2.x Lua API facts (object methods, fields, signatures, enums, `defines.*`). URL map (which page/JSON to fetch for what): [`../docs/factorio-lua-api.md`](../docs/factorio-lua-api.md). Look API data up there during implementation (and when a plan's engine assumption needs checking); live probes complement the docs, but never guess API shapes from memory.

## Model / harness (preference)

The OpenCode implementor wrapper pins `model: local/qwen4#xhigh`; a `subagent()` dispatch without `model` inherits the parent session's model, so always pass `model` explicitly. Prefer following the signed plan faithfully over re-architecting. If the plan is wrong or incomplete, stop and send it back through the planner + auditor — do not silently expand scope.

## Where the repo is

Local checkout path and remote are **not** committed (hosts differ; avoids baking machine paths into git).

1. Read [`repo-location`](repo-location) in this directory if it exists (gitignored).
2. If it is missing, copy [`repo-location.example`](repo-location.example) to `repo-location` and fill in this machine’s values, or ask the PM/consultant.
3. Run `gh` and git from the **checkout** path listed there (or the current workspace if it already is that repo).

Do not commit `repo-location`. Do not paste personal home directories into PR text.

## When you run

1. Confirm the assigned `docs/plans/<n>-<slug>.md` (matching the GitHub Issue) is the plan you were given.
2. Confirm the plan PR review from the auditor shows **`Plan signoff: SIGNOFF`** for that plan (and the PM has not blocked on open findings).
3. **Only then** implement on a feature branch → open PR → different-agent review → consultant merge.

**No auditor signoff → no implementation.** Do not code around a missing or negative signoff.

## Hard rules

- **You implement the signed plan; you do not rewrite the plan** in this role. Scope changes → planner updates `docs/plans/<n>-<slug>.md` → new auditor `SIGNOFF`.
- **You are not the PR reviewer** for code you author.
- **You are not the auditor** for this slice.
- **Never merge.** The **consultant** merges.
- **No PII** in commits or outbound requests. **Secrets** stay out of git and prompts.

## During implementation

- Follow **In scope** / **Steps** / **Done when** in `docs/plans/<n>-<slug>.md`.
- **Update docs in the same PR** when behavior, APIs, ops, or layout change (`docs/`, tool READMEs). Do not ship behavior with “docs later.”
- **Player skills with play changes.** If the signed plan’s **Player skills** section lists updates, ship those `skill-library/` / allowlist / README changes **in the same PR** (or only the follow-up Issue the plan already named). Do not leave how-skills stale relative to shipped gameplay, MCP, mod, or player-harness behavior. If the PR changes play mechanics but the plan omitted **Player skills** / wrongly said N/A, **stop** → planner amend + re-signoff. Skills stay **how-only** ([`../docs/staging-player-skills-how-only.md`](../docs/staging-player-skills-how-only.md)) and **surface-agnostic** for shared mechanics ([`../docs/staging-skills-surface-agnostic.md`](../docs/staging-skills-surface-agnostic.md)). Process *why:* [`../docs/staging-planner-implementer-skill-updates.md`](../docs/staging-planner-implementer-skill-updates.md).
- Move the slice Issue **Status** to `In progress` / `In review` via GitHub (Projects Status). Plan files have no Status line ([`../docs/plans/README.md`](../docs/plans/README.md)).
- Keep the PR reviewable; do not smuggle the next roadmap slice. If the diff is ballooning, stop and ask the PM/planner to split.
- **Line length (soft):** try to keep new/changed code lines (`.py` / `.lua` / `.js`) **under 80 chars** for readability. Do **not** bulk-rewrite existing over-length lines; Markdown prose and generated files are exempt. CI emits non-blocking warnings ([`.github/workflows/pr-contract.yml`](../.github/workflows/pr-contract.yml)) so reviewers need not re-check manually.
- Prefer **domain modules** over megafiles; extract helpers instead of copy-paste; keep package layout consistent ([`../docs/architecture.md`](../docs/architecture.md#code-structure-module-shape)). A small PR that only fattens a hard-to-edit catch-all still violates shape — split the file when needed.
- **Author identity:** open PRs and push as the human / default `gh` (or Cursor) identity. Do **not** set `GH_TOKEN` from `scripts/gh-app-token` for authoring — the App is for reviewer/auditor only so formal reviews stay valid.

## After implementation

- Open a PR referencing `#<n>` plus plan/signoff; use conventional commits (`feat:`, `fix:`, `docs:`, …). A **different** agent reviews via `review/AGENTS.md`.
- **Offline suites:** optional local `python3 -m unittest discover -s factorio-mcp -v` / `… -s world-state -v` for fast feedback before push. The same discovers run on every PR via **Offline CI** ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) — cite that check in the PR; reviewers must not re-run offline discovers by hand when CI is green. Live / `FACTOGENT_LIVE` / join-and-watch stay local or Cloud e2e ([Offline CI vs live](../docs/operations.md#offline-ci-vs-live)).
- Do not merge. After consultant merge, the **planner** writes the next Issue’s plan file.
