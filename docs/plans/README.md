# Implementation plans

## Naming

Plans are tied to **GitHub Issues** (the delivery board):

```text
docs/plans/<issue-number>-<short-slug>.md
```

Examples: `5-ai-memory-adoption.md`, `6-factorio-mcp-actions.md`, `7-world-state-v0.md`.

- `<issue-number>` = the GitHub issue for that slice (required).
- `<short-slug>` = kebab-case hint (optional clarity; do not reuse numbers).
- Keep finished plans in git for history.

There is **no** `next.md`. The active slice is the open GitHub Issue with the **`active-plan`** label. Its plan file is `docs/plans/<that-number>-*.md` when the planner has written one.

## Loop

Full loop: [`../workflow.md`](../workflow.md).

1. **Feature/product** slice exists as a **GitHub Issue** (title preferably `feat:` / `fix:` / …). **Docs/process PRs skip this** (no Issue, no plan file).
2. After a merge (or when starting a slice), **planner** writes/updates `docs/plans/<n>-<slug>.md`, sets plan **Status** in that file to `awaiting-audit`, and ensures Issue `#n` has label **`active-plan`** (remove it from any other Issue). Prefer Issue **Status** `Todo` while awaiting plan/signoff, then `In progress` / `In review` during implement.
3. **Auditor** checks `main` + that plan file → GitHub Issues findings + **`Plan signoff`**.
4. **Implementor** starts only after **`SIGNOFF`**, referencing the same issue number in the PR.
5. Commits use [conventional commits](../process.md#conventional-commits).
6. When the slice Issue closes, remove **`active-plan`** (PM) and point it at the next Issue when nominating.

## Active

```bash
gh issue list --state open --label active-plan
# then: ls docs/plans/<n>-*.md
```
