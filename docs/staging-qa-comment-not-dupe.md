# Staging: QA comment-not-dupe (#605)

Cloud/git staging for PM backport to ai-memory `decisions/qa-comment-not-dupe.md` (or amend `decisions/player-feedback-gh-issue.md` if PM prefers one page).

## Decision

QA may append redacted evidence to an existing open `player-feedback` Issue via allowlisted wrapper `create_issue.py comment` (and narrow list/view / optional repo-pinned raw `gh issue comment`) after search/dedupe; create remains the path for novel problems. Completion `player/` stays create-only.

## Why

Create-only friction filing produced duplicate Issues for one defect (#599 / #602 / #604). Comment-after-dedupe keeps the board honest without giving QA close/edit/PR powers or widening the completion player shell.

## Consequences

Implementors extend `create_issue.py` + skill + QA allowlist/instructions only. Auditors fail the PR if `player/` gains comment, if shell allows lack a repo pin, or if close/edit/`gh api` appear. Match quality is agent judgment (known `friction/` Issue # first; if unsure, create).
