# Implementation plans

## Naming

Plans are tied to **GitHub Issues** (the delivery board):

```text
docs/plans/<issue-number>-<short-slug>.md
```

Examples: `5-ai-memory-adoption.md`, `6-factorio-mcp-actions.md`, `7-world-state-v0.md`, `62-mcp-mine-craft-actor.md`.

- `<issue-number>` = the GitHub issue for that slice (required).
- `<short-slug>` = kebab-case hint (optional clarity; do not reuse numbers).
- Keep finished plans in git for history (do **not** open PRs just to flip a status line).

There is **no** `next.md`. The active slice is the open GitHub Issue with the **`active-plan`** label. Its plan file is `docs/plans/<that-number>-*.md` when the planner has written one.

## Lifecycle (GitHub Issues are SoT)

Plan progress lives on the **Issue**, not in markdown churn:

| Stage | Issue **Status** | Also |
|---|---|---|
| Planning / awaiting auditor | `Todo` | label `active-plan`; plan file on `main` or in plan PR |
| Implementing | `In progress` | auditor signoff Issue shows `SIGNOFF` |
| Feature PR open | `In review` | |
| Shipped | `Done` (close Issue) | PM removes `active-plan`; nominate next |

Do **not** open a docs PR whose only change is `**Status:** …` in a plan file (e.g. `in-progress` → `done`). Closing the Issue is enough.

Optional `**Status:**` in the plan markdown is a **write-time snapshot** for the auditor (`awaiting-audit` when the plan PR opens). Leave it; do not keep it synchronized after that.

## Loop

Full loop: [`../workflow.md`](../workflow.md).

1. **Feature/product** slice exists as a **GitHub Issue**. **Docs/process PRs skip this** (no Issue, no plan file).
2. **Planner** writes `docs/plans/<n>-<slug>.md`, labels Issue `#n` **`active-plan`**, sets Issue Status to `Todo`.
3. **Auditor** checks `main` + that plan file → GitHub Issues findings + **`Plan signoff`**.
4. **Implementor** starts only after **`SIGNOFF`**; moves Issue Status to `In progress` / `In review` (via `gh` / Projects — not a plan-file edit).
5. After the feature PR merges, **PM** closes the slice Issue (`Done`) and retargets **`active-plan`**.

## Active

```bash
gh issue list --state open --label active-plan
# then: ls docs/plans/<n>-*.md
```
