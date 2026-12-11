---
name: file-player-feedback
description: How to file a labeled GitHub Issue on s1rlon/factogent when play/QA instructions are wrong or Factorio tools are missing/broken (allowlisted gh issue create).
---

# File player feedback (v0)

Open **one** labeled Issue on `s1rlon/factogent` when play (or QA verify) is blocked by clearly wrong instructions or a missing / broken / failing Factorio tool path. Create-only — then resume. Not every hiccup or retryable `ok=false`.

Game actions stay on **`factorio_*`**. This skill is the **only** allowed shell path for filing: `gh issue create --repo s1rlon/factogent …`. No GitHub MCP.

## Auth (by harness)

| Harness | Credential |
|---|---|
| Completion **`player/`** (local) | Play-host `gh` only (`gh auth login` / local credential). **Never** Cloud Agent `GH_TOKEN`, **never** `donotmakemistake` App token. |
| **`qa/`** Cloud path | Ambient Cloud-injected Issues credential OK for **create** (env `GH_TOKEN` PAT and/or built-in `cursor`/`ghs_*`). Do **not** wrap with `GH_TOKEN="$(scripts/gh-app-token)"` — QA shell allowlist denies env assignment / compound commands; App mint is for reviewer/auditor, not this skill. Never paste tokens. |
| **`qa/`** local | Play-host `gh`, same create shape. |

**Auth precheck:** `gh auth status` logged-in (exit 0) is enough. Do **not** use `gh api user` as a gate — Cursor/`donotmakemistake` installation tokens return **403** `Resource not accessible by integration` while **`gh issue create` still works**. Ignore a `Missing required token scopes: 'read:org'` warning when create succeeds. Cloud secrets inject **at boot only** — after attach/rotate, start a **new** run.

## When to file

| Category | Use when | Extra label |
|---|---|---|
| wrong instructions | Skill/player text clearly contradicts live MCP / game | `enhancement` |
| missing tool | Needed Factorio capability is absent from today’s MCP surface | `enhancement` |
| broken tool | Tool exists but returns wrong / `ok=false` / inconsistent with live state | `bug` |
| opaque failure | Error/result gives no actionable next step (QA milestone-run: file mid-run) | `bug` |
| too-slow | Same step thrash / far too long wall time (QA milestone-run: note duration, file mid-run) | `enhancement` |
| MCP/RCON failure | Transport / RCON / server attach failure blocking play | `bug` |

Always also label **`player-feedback`**. During **`qa` milestone-run**, file friction as it happens (do not wait for STOP); link Issue URLs on the ai-memory `milestone-runs/` page. When `memory_*` is available on **`qa` / `session1`**, also write a durable page under `friction/<issue-number>-<slug>.md` (see `qa/instructions.md`) so later runs can re-check **resolved** vs **still-repro**.

## Required `gh` shape

No pipes, no `&&`, no other binaries. Prefer a single `--body` string (avoids nested shell). Heredoc is fine if the OpenCode shell scanner accepts it.

```bash
gh issue create --repo s1rlon/factogent \
  --label player-feedback \
  --label <bug|enhancement> \
  --title "[player] <category>: <short>" \
  --body "## Category
<wrong instructions | missing tool | broken tool | MCP/RCON failure>

## What I was doing
…

## What went wrong
…

## Evidence (redacted)
tool names, ok/error strings, skill IDs — no secrets, no PII, no RCON password, no home paths, no tokens"
```

Optional fallback if `--body` quoting fails: `--body-file /tmp/factogent-player-feedback-XXXX.md` (fixed `/tmp/factogent-player-feedback-*` pattern) still only as flags on the same `gh issue create --repo s1rlon/factogent …` command — do not allow broad `cat`/`rm`/`bash`.

## Hard rules

- One Issue per distinct problem; resume play/QA after create.
- Never `gh pr`, `issue close`, `issue edit`, `issue comment`, or `gh api`.
- Never `gh auth login` / `gh auth refresh` / `gh auth status --show-token`. QA Start may run bare `gh auth status` (allowlisted there); completion `player/` checks auth on the host outside the locked session.
- Never paste RCON password, tokens, emails, or absolute home paths.
