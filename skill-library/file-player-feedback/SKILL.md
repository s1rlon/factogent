---
name: file-player-feedback
description: File a labeled GitHub Issue on s1rlon/factogent when play instructions are wrong or Factorio tools are missing/broken (local gh issue create only).
---

# File player feedback (v0)

Open **one** labeled Issue on `s1rlon/factogent` when play is blocked by clearly wrong instructions or a missing / broken / failing Factorio tool path. Create-only — then resume play. Not every hiccup or retryable `ok=false`.

Game actions stay on **`factorio_*`**. This skill is the **only** allowed shell path: `gh issue create --repo s1rlon/factogent …`. No GitHub MCP. No Cloud / App delivery tokens — local play-host `gh` auth only.

## When to file

| Category | Use when | Extra label |
|---|---|---|
| wrong instructions | Skill/player text clearly contradicts live MCP / game | `enhancement` |
| missing tool | Needed Factorio capability is absent from today’s MCP surface | `enhancement` |
| broken tool | Tool exists but returns wrong / `ok=false` / inconsistent with live state | `bug` |
| MCP/RCON failure | Transport / RCON / server attach failure blocking play | `bug` |

Always also label **`player-feedback`**.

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

- One Issue per distinct problem; resume play after create.
- Never `gh pr`, `issue close`, `issue edit`, `issue comment`, `api`, or `auth`.
- Never paste RCON password, tokens, emails, or absolute home paths.
