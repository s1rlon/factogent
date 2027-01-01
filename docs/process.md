# Process

Standing process notes. The **canonical delivery loop** is **[`workflow.md`](workflow.md)**; the **role index** is **[`roles.md`](roles.md)**. Keep this file and the role `AGENTS.md` files consistent with those; auditors check workflow compliance against `workflow.md`.

## Delivery board (GitHub Issues)

- **GitHub Issues** are the backlog for **delivery slices**, standing work, and tree audit findings. Plan signoff lives on the **plan PR** (`Plan signoff: SIGNOFF` / `REQUEST CHANGES`), never a separate signoff Issue.
- Issue titles preferably use a conventional-commit-style prefix (`feat:`, `fix:`, `docs:`, `chore:`, `ci:`, …).
- Implementation plans in git: `docs/plans/<issue-number>-<slug>.md` ([`plans/README.md`](plans/README.md)).
- [`roadmap.md`](roadmap.md) is a stable phase map — **not** the live backlog (milestones / Status / labels on Issues are).
- In-repo `ISSUES.md` is **deprecated** (historical); do not add new entries for delivery work — open a GitHub Issue instead.
- **Docs / process / role-contract PRs do not need a GitHub Issue** (or plan signoff). They still need a focused PR, different-agent review, and consultant merge. Feature slices keep Issue → plan → `SIGNOFF`.
- **Duplicate / close rules:** see [`../pm/AGENTS.md`](../pm/AGENTS.md) (**Duplicate / board hygiene Issues**).

## Git and review

- All work lands in git; unfinished work is not “done” until committed.
- Features go through a **PR reviewed by a different agent** than the author (`review/AGENTS.md`). See [`workflow.md`](workflow.md) for the full loop and Verdict rules.
- **Agents never merge** PRs (or push straight to `main`). After review, the **consultant** merges.
- Prefer a bot/generic commit identity if scrubbing author PII from history matters for this clone.
- **PR size** (under 2000 lines net, CI-enforced) and **module shape** are separate constraints — keep PRs small **and** avoid megafiles / prefer domain modules ([`architecture.md`](architecture.md#code-structure-module-shape)).
- **Source line length** (soft contract): try to keep new/changed code lines (`.py` / `.lua` / `.js`) **under 80 chars**; Markdown prose and generated files exempt. Reviewer flags are non-blocking; CI emits warnings only ([`.github/workflows/pr-contract.yml`](../.github/workflows/pr-contract.yml)).

## Conventional commits

Use [Conventional Commits](https://www.conventionalcommits.org/)-style messages:

```text
<type>(optional-scope): <short description>

[optional body]
```

Common **types** for this repo:

| Type | Use for |
|---|---|
| `feat` | New user-facing capability (API, tool, agent behavior) |
| `fix` | Bug fix |
| `docs` | Documentation / role contracts / plans only |
| `refactor` | Code change with no intended behavior change |
| `test` | Tests or committed smoke scripts |
| `chore` | Housekeeping (ignore noise, normalize files) |
| `ci` | CI / automation wiring |
| `build` | Build system or dependencies |
| `perf` | Performance |

Examples: `docs: explain ai-memory handoffs`, `feat(factorio-api): add mine action`, `chore: normalize mod-list.json`.

PR titles may match the same prefix. Prefer **one logical commit type per PR** when practical (keeps reviews small).

## Memory vs docs vs rules

| Store | Holds |
|---|---|
| `AGENTS.md` | Binding rules every agent must follow |
| `docs/workflow.md` | Overarching delivery workflow (auditable) |
| `docs/` (rest) | How the system works |
| GitHub Issues | Delivery board + tree audit findings (plan signoff lives on the plan PR) |
| ai-memory `decisions/` | Why a choice was made (durable, cross-session) |

Full write/read matrix by role: **[`memory.md`](memory.md)**. Scope: workspace `default`, project `factogent` (see `.ai-memory.toml`).

## Privacy

- No PII in the repo or in outbound requests (names, emails, identifying paths, account IDs).
- Use role labels (`consultant`, `operator`) in docs and prompts.
- Secrets and Factorio binaries stay under `.cache/` (gitignored).

## Communication with the consultant

One question at a time; wait for the answer before asking the next.
