# Process

## Git and review

- All work lands in git; unfinished work is not “done” until committed.
- Features go through a **PR reviewed by a different agent** than the author (`review/AGENTS.md`).
- **Agents never merge** PRs (or push straight to `main`). After review, the **consultant** merges.
- Prefer a bot/generic commit identity if scrubbing author PII from history matters for this clone.

## Plan → audit signoff → implement

1. Consultant merges a PR.
2. **Implementor** writes the next slice plan in `docs/plans/next.md` (`implement/AGENTS.md`) — no feature coding yet.
3. **Auditor** (often another harness) checks **current `main` + that plan** (`audit/AGENTS.md`), files GitHub Issues, and posts **`Plan signoff: SIGNOFF` or `REQUEST CHANGES`**.
4. Implementor starts the slice **only after `SIGNOFF`**, then opens a feature PR for different-agent review.

Audits do not replace PR review. The **PM reads auditor output from GitHub Issues**. In-repo `ISSUES.md` remains a separate PM-owned backlog.

## Memory vs docs vs rules

| Store | Holds |
|---|---|
| `AGENTS.md` | Binding rules every agent must follow |
| `docs/` | How the system works (this tree) |
| ai-memory `decisions/` | Why a choice was made (durable, cross-session) |

ai-memory scope for this repo: workspace `default`, project `factogent` (see `.ai-memory.toml`).

## Privacy

- No PII in the repo or in outbound requests (names, emails, identifying paths, account IDs).
- Use role labels (`consultant`, `operator`) in docs and prompts.
- Secrets and Factorio binaries stay under `.cache/` (gitignored).

## Communication with the consultant

One question at a time; wait for the answer before asking the next.
