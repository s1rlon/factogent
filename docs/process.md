# Process

Standing process notes. The **canonical delivery loop** (plan → audit signoff → implement → PR review → merge → …) is documented in **[`workflow.md`](workflow.md)**. Keep this file and the role `AGENTS.md` files consistent with that document; auditors check workflow compliance against `workflow.md`.

## Git and review

- All work lands in git; unfinished work is not “done” until committed.
- Features go through a **PR reviewed by a different agent** than the author (`review/AGENTS.md`). See [`workflow.md`](workflow.md) for the full loop and Verdict rules.
- **Agents never merge** PRs (or push straight to `main`). After review, the **consultant** merges.
- Prefer a bot/generic commit identity if scrubbing author PII from history matters for this clone.

## Memory vs docs vs rules

| Store | Holds |
|---|---|
| `AGENTS.md` | Binding rules every agent must follow |
| `docs/workflow.md` | Overarching delivery workflow (auditable) |
| `docs/` (rest) | How the system works |
| ai-memory `decisions/` | Why a choice was made (durable, cross-session) |

ai-memory scope for this repo: workspace `default`, project `factogent` (see `.ai-memory.toml`).

## Privacy

- No PII in the repo or in outbound requests (names, emails, identifying paths, account IDs).
- Use role labels (`consultant`, `operator`) in docs and prompts.
- Secrets and Factorio binaries stay under `.cache/` (gitignored).

## Communication with the consultant

One question at a time; wait for the answer before asking the next.
