# Plan: donotmakemistake GitHub App for reviews + audits

**GitHub issue:** #130
**After merge:** #115 @ `c07cd4f` (plan authored from current `main`; feature PR for #116 Compose may land around the same time — this slice does not depend on it)

## Goal

Reviewing and auditing agents stop using same-account `gh pr review --comment` + a **Verdict** line as the authoritative outcome. They act as **`donotmakemistake[bot]`** via a short-lived GitHub App installation token (pattern proven on [s1rlon/grand](https://github.com/s1rlon/grand)), so `--approve` / `--request-changes` are real review states and audit Issues are clearly bot-authored. Same-account Verdict comments remain only as an explicit fallback when App credentials are missing.

## In scope

One reviewable docs/process + helper PR (target ≪ 400 lines net; mostly markdown + two small script files):

1. **Layout choice (explicit):** put helpers at **repo-root `scripts/`** (same shape as grand; used by both review and audit, so not under a single tool tree). In the same feature PR, **extend the root exception list** in `AGENTS.md` Project layout to include `scripts/` (delivery-loop helpers only — not a shared code dump), and note `scripts/` in `docs/overview.md` repo map. Do **not** invent a fake tool directory for this.
2. **Port helper from grand (adapt names for factogent clarity):**
   - `scripts/gh-app-token` — JWT (openssl) → installation token (curl), ~50 min cache under `.secrets/` locally; support Cloud by reading PEM from an env secret when no key path file exists (write a mode-`600` temp file or equivalent — no PEM logged)
   - `scripts/donotmakemistake.env.example` — setup checklist + empty env placeholders (local file mode)
   - Root `.gitignore`: ignore `.secrets/` (and any cache file under it)
3. **Env / secret naming** (document **names only**; no values in git):
   - Factogent names: `DONOTMAKEMISTAKE_APP_ID`, `DONOTMAKEMISTAKE_INSTALLATION_ID`, `DONOTMAKEMISTAKE_APP_KEY_PATH` (local path to `.pem`), optional `DONOTMAKEMISTAKE_ENV` (env-file override), and for Cloud PEM material: `DONOTMAKEMISTAKE_APP_PRIVATE_KEY` (PEM body as dashboard secret; preferred when no key path)
   - Note grand’s historical names (`GRAND_APP_ID`, `GRAND_APP_KEY_PATH`, `GRAND_INSTALLATION_ID`, `GRAND_BOT_ENV`) in example comments for operators copying from a grand machine
4. **Role + workflow contracts** — App mode default, same-account fallback:
   - `review/AGENTS.md` — Identity section + post commands (`--approve` / `--request-changes` under App token)
   - `audit/AGENTS.md` — Identity: `GH_TOKEN="$(scripts/gh-app-token)" gh issue create …`
   - Root `AGENTS.md`, `docs/workflow.md`, `docs/roles.md`, `pm/AGENTS.md` (identity duty), `implement/AGENTS.md` (author stays human/`gh` user; App is reviewer/auditor only)
5. **Cloud docs (first-class App path)** — `docs/cursor-cloud.md` Secrets table:
   - Consultant attaches Cloud Agent environment secrets: `DONOTMAKEMISTAKE_APP_ID`, `DONOTMAKEMISTAKE_INSTALLATION_ID`, `DONOTMAKEMISTAKE_APP_PRIVATE_KEY` (PEM body)
   - **Prefer App token** whenever those secrets (or local `.secrets/donotmakemistake.env`) are present
   - Optional `GH_TOKEN` PAT remains **fallback only** (Issue write ACL / same-account reviews when App secrets absent)
6. **Consultant checklist** (Done-when / Issue notes — not agent inventing credentials):
   - App **already installed** on **`s1rlon/factogent`** (confirmed by consultant 2026-12-09)
   - Permissions: Pull requests Read & write; Issues Read & write; Contents Read-only (Metadata forced)
   - Fill local `.secrets/donotmakemistake.env` **and** Cloud Agent environment secrets (names above) — agents never invent or commit values

### Why one PR / reviewable

Port is a known-good copy from grand + contract wording flips + one layout-exception line. No Factorio/runtime code. No GitHub Actions workflow required for v1 (agents already post via `gh`).

## Out of scope

- Creating a second GitHub App (reuse `donotmakemistake`)
- Committing PEM / App ID / installation ID / tokens
- Changing merge policy (agents still never merge)
- Removing the PAT `GH_TOKEN` fallback entirely (keep as backup when App secrets missing)
- Adding Actions CI that auto-reviews PRs
- OpenCode wrappers (factogent does not use grand’s `.opencode/agents/*` layout)

## Steps

1. Extend root `AGENTS.md` exception list + `docs/overview.md` repo map for `scripts/` (delivery helpers).
2. Add `scripts/gh-app-token` + `scripts/donotmakemistake.env.example` (ported from grand; rename env keys; openssl+curl-only; Cloud PEM-from-env support).
3. Gitignore `.secrets/`.
4. Update role/docs contracts so App mode is default and Verdict-line `--comment` is fallback-only.
5. Update `docs/cursor-cloud.md`: App secrets first-class; prefer App token; PAT fallback.
6. Smoke (local and/or Cloud once secrets present):
   - `GH_TOKEN="$(scripts/gh-app-token)" gh api user` → bot identity
   - Formal `gh pr review --approve` or `--request-changes` as `donotmakemistake[bot]`
   - `GH_TOKEN="$(scripts/gh-app-token)" gh issue create` (or comment) as the bot
7. If App secrets are missing in a given harness, fall back to PAT / Verdict `--comment` and say so; do not invent credentials.

## Done when

- [ ] Root `scripts/` allowed in `AGENTS.md` + noted in overview; helpers + empty env example committed; `.secrets/` ignored; **no** credential values in git or PR text
- [ ] `gh-app-token` works with local key path **and** Cloud PEM env secret (names only in docs)
- [ ] Reviewer contract: App mode uses formal review flags; fallback keeps Verdict line
- [ ] Auditor contract: Issue writes prefer App token
- [ ] Workflow / roles / root AGENTS / cursor-cloud docs agree (Cloud App secrets first-class; PAT fallback)
- [ ] Consultant has filled local env and Cloud Agent secrets (outside git)
- [ ] Smoke evidence linked in the feature PR or Issue comment: formal bot review state + bot Issue write
- [ ] Different-agent review of the feature PR itself should prefer App mode once secrets exist; otherwise temporary Verdict fallback is OK for that one PR

## Risks / open questions

- **Env var rename vs grand copy-paste:** renaming avoids `GRAND_*` confusion in factogent; operators with a shared PEM must map names carefully.
- **Cloud PEM handling:** PEM-in-env must never be echoed into logs, Issues, or PR text; temp files need `0600` and cleanup. Prefer App token whenever secrets are present.
- **Author ≠ bot:** PRs must continue to open as the human/`gh` user (or Cursor), not as the App, or formal self-review rules break again.
- **Existing preference:** Project preference documents PAT `GH_TOKEN` for Issue comment/close — update after App Cloud path is verified; do not delete the fallback prematurely.
- **No Actions today:** do not invent a CI workflow in this slice; if consultant later wants Actions-based token minting, that is a follow-up Issue.
