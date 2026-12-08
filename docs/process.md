# Process

## Git and review

- All work lands in git; unfinished work is not “done” until committed.
- Features go through a **PR reviewed by a different agent** than the author (`review/AGENTS.md`).
- **Agents never merge** PRs (or push straight to `main`). After review, the **consultant** merges.
- Prefer a bot/generic commit identity if scrubbing author PII from history matters for this clone.

## Audit (separate from PR review)

- After a PR merges, a whole-codebase architecture/requirements pass uses `audit/AGENTS.md` (often a different harness than the authoring session).
- Audits do not replace PR review. The auditor **creates GitHub Issues** for findings; the **PM reads them there**, triages, and opens fix work. In-repo `ISSUES.md` remains a separate PM-owned backlog.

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
