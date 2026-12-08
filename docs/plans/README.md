# Implementation plans

## Naming

Plans are tied to **GitHub Issues** (the delivery board):

```text
docs/plans/<issue-number>-<short-slug>.md
```

Examples: `5-ai-memory-adoption.md`, `6-factorio-api-actions.md`.

- `<issue-number>` = the GitHub issue for that slice (required).
- `<short-slug>` = kebab-case hint (optional clarity; do not rename casually once signed off).
- Keep finished plans in git for history; do not reuse numbers.

There is **no** long-lived `next.md` as the source of truth. If a stub `next.md` exists, it only points at the active issue plan.

## Loop

Full loop: [`../workflow.md`](../workflow.md).

1. **Feature/product** slice exists as a **GitHub Issue** (title preferably `feat:` / `fix:` / …). **Docs/process PRs skip this** (no Issue, no plan file).
2. After a merge (or when starting a slice), **planner** writes/updates `docs/plans/<n>-<slug>.md`.
3. **Auditor** checks `main` + that plan file → GitHub Issues findings + **`Plan signoff`**.
4. **Implementor** starts only after **`SIGNOFF`**, referencing the same issue number in the PR.
5. Commits use [conventional commits](../process.md#conventional-commits).

## Active

See open issues via `gh issue list` (or the repo Issues tab) — and the matching file under this directory when a plan exists.
