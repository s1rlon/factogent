# ISSUES

Shortcomings logged from reviews, for the project manager to fix. One entry per issue. Close (move to **Closed** with date + fix note) when resolved.

Severity: **blocking** = violates a ground rule or breaks the workflow; **major** = real defect/risk; **minor** = polish or future-proofing.

## Open

### 1. Uncommitted work — docs/, factorio-api/, .gitignore, AGENTS.md changes

- **Severity:** blocking
- **Found:** 2026-12-07 repo review
- **Detail:** Ground rule "everything is in git" violated: `docs/`, `factorio-api/`, `.gitignore`, and AGENTS.md modifications are untracked/unstaged. Work is not "done" until committed, and features should land via PR reviewed by a different agent.
- **Done when:** all current work is committed on a branch and merged through a PR with a non-author reviewer.

### 2. PII in git history (author name/email)

- **Severity:** blocking
- **Found:** 2026-12-07 repo review
- **Detail:** Both commits are authored with a personal name and email (`git log --format='%an <%ae>'`). AGENTS.md forbids PII in the repo. `docs/process.md` already anticipates a bot/generic commit identity.
- **Done when:** history is rewritten (or consciously accepted with rationale logged in ai-memory) and future commits use a generic identity; no personal names/emails remain in the repo or outbound requests.

### 3. rcon_client.py returns only the first response packet

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/rcon_client.py`, `command()`)
- **Detail:** Large `rcon.print` outputs could span multiple `RESPONSE_VALUE` packets; the client returns the first match and drops the rest. Fine for current tiny payloads, risky as the API surface grows.
- **Done when:** `command()` accumulates packets (or a documented size limit + error is enforced) before world-state payloads get large.

### 4. RCON password visible in process argv

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/scripts/start-server.sh`)
- **Detail:** `--rcon-password "$(cat ...)"` exposes the secret in `ps` output. Documented in `docs/operations.md`; localhost-only binds mitigate. Factorio requires it on argv.
- **Done when:** accepted with rationale in ai-memory, or a workaround (env/file-based password if Factorio supports one, or wrapper that scrubs argv) is implemented.

### 5. Lua console commands disable achievements warning

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`.cache/factorio-server.log`)
- **Detail:** First RCON ping logs `Using Lua console commands will disable achievements`. Cosmetic today, but win-condition detection must not rely on achievements.
- **Done when:** `critic/` design (when built) explicitly avoids achievement-based win checks; note the constraint in `docs/architecture.md`.

### 6. No tests for the RCON bridge

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/`)
- **Detail:** RCON framing, auth handling, and packet filtering are unit-testable with a fake socket; nothing is tested, and there is no committed smoke-test script.
- **Done when:** `factorio-api/` has tests (or a committed smoke script) covering client framing/auth and a repeatable `--ping`/`--state` check.

### 7. mod-list.json formatting

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/mod/mod-list.json`)
- **Detail:** Machine-generated odd whitespace and a leading blank line; Factorio rewrites this file, so churn is expected but the committed copy should be normalized.
- **Done when:** file is cleanly formatted (or regeneration step documented).

## Closed

(none yet)
