# ISSUES

Shortcomings logged from reviews, for the project manager to fix. One entry per issue. Close (move to **Closed** with date + fix note) when resolved.

Severity: **blocking** = violates a ground rule or breaks the workflow; **major** = real defect/risk; **minor** = polish or future-proofing.

## Open

### 2. PII in git history (author name/email)

- **Severity:** blocking
- **Found:** 2026-12-07 repo review
- **Detail:** Commits are authored with a personal name and email (`git log --format='%an <%ae>'`). AGENTS.md forbids PII in the repo. `docs/process.md` already anticipates a bot/generic commit identity.
- **Done when:** history is rewritten (or consciously accepted with rationale logged in ai-memory) and future commits use a generic identity; no personal names/emails remain in the repo or outbound requests.

### 3. rcon_client.py returns only the first response packet

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/rcon_client.py`, `command()`)
- **Detail:** Large `rcon.print` outputs could span multiple `RESPONSE_VALUE` packets; the client returns the first match and drops the rest. Fine for current tiny payloads, risky as the API surface grows.
- **Done when:** `command()` accumulates packets (or a documented size limit + error is enforced) before world-state payloads get large.

### 6. No tests for the RCON bridge

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/`)
- **Detail:** RCON framing, auth handling, and packet filtering are unit-testable with a fake socket; nothing is tested, and there is no committed smoke-test script.
- **Done when:** `factorio-api/` has tests (or a committed smoke script) covering client framing/auth and a repeatable `--ping`/`--state` check.

## Closed

### 1. Uncommitted work — docs/, factorio-api/, .gitignore, AGENTS.md changes

- **Severity:** blocking
- **Found:** 2026-12-07 repo review
- **Closed:** 2026-12-08 — landed via PR #1 (`docs/` + `factorio-api` bridge); `main` clean afterward.

### 4. RCON password visible in process argv

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/scripts/start-server.sh`)
- **Closed:** 2026-12-08 — accepted with mitigations (loopback/LAN binds, gitignored password file, no logging). Rationale in ai-memory `decisions/rcon-password-on-argv.md`. Factorio requires the flag on argv.

### 5. Lua console commands disable achievements warning

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`.cache/factorio-server.log`)
- **Closed:** 2026-12-08 — constraint documented in `docs/architecture.md` (critic/win checks use game state, never achievements). Remains binding when `critic/` is built.

### 7. mod-list.json formatting

- **Severity:** minor
- **Found:** 2026-12-07 repo review (`factorio-api/mod/mod-list.json`)
- **Closed:** 2026-12-08 — committed copy normalized; Factorio may still rewrite whitespace on server start (content matters). Noted in `docs/factorio-api.md`.
