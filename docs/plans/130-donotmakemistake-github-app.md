# Plan: donotmakemistake GitHub App for reviews + audits

**GitHub issue:** #130
**After merge:** #115 @ `c07cd4f` (plan authored from current `main`; feature PR for #116 Compose may land around the same time — this slice does not depend on it)

## Goal

Reviewing and auditing agents stop using same-account `gh pr review --comment` + a **Verdict** line as the authoritative outcome. They act as **`donotmakemistake[bot]`** via a short-lived GitHub App installation token (pattern proven on [s1rlon/grand](https://github.com/s1rlon/grand)), so `--approve` / `--request-changes` are real review states and audit Issues are clearly bot-authored. Same-account Verdict comments remain only as an explicit fallback when the App env is missing.

## In scope

One reviewable docs/process + helper PR (target ≪ 400 lines net; mostly markdown + two small script files):

1. **Port helper from grand (adapt names for factogent clarity):**
   - `scripts/gh-app-token` — JWT (openssl) → installation token (curl), ~50 min cache under `.secrets/`
   - `scripts/donotmakemistake.env.example` — setup checklist + empty env placeholders
   - Root `.gitignore`: ignore `.secrets/` (and any cache file under it)
2. **Env var naming in the factogent port** (document in example; no values in git):
   - Prefer project-neutral names in the factogent copy: `DONOTMAKEMISTAKE_APP_ID`, `DONOTMAKEMISTAKE_APP_KEY_PATH`, `DONOTMAKEMISTAKE_INSTALLATION_ID`, optional `DONOTMAKEMISTAKE_ENV` (env-file override).
   - Note grand’s historical names (`GRAND_APP_ID`, `GRAND_APP_KEY_PATH`, `GRAND_INSTALLATION_ID`, `GRAND_BOT_ENV`) in the example comments so operators copying from a grand machine do not confuse them.
3. **Role + workflow contracts** — App mode default, same-account fallback:
   - `review/AGENTS.md` — Identity section + post commands (`--approve` / `--request-changes` under App token)
   - `audit/AGENTS.md` — Identity: `GH_TOKEN="$(scripts/gh-app-token)" gh issue create …`
   - Root `AGENTS.md`, `docs/workflow.md`, `docs/roles.md`, `pm/AGENTS.md` (identity duty), `implement/AGENTS.md` (author stays human/`gh` user; App is reviewer/auditor only)
4. **Cloud docs** — `docs/cursor-cloud.md` Secrets table:
   - Document App-related secret **names** (no values) once Cloud path is chosen
   - Keep existing optional `GH_TOKEN` PAT as **interim fallback** for Issue write ACL / same-account reviews until App minting works in Cloud
5. **Consultant checklist** (in plan Done-when / Issue notes — not agent work):
   - Install [`donotmakemistake`](https://github.com/apps/donotmakemistake) on **`s1rlon/factogent`** (or confirm already installed)
   - Permissions: Pull requests Read & write; Issues Read & write; Contents Read-only (Metadata forced)
   - Fill local `.secrets/donotmakemistake.env` from App settings + `gh api repos/s1rlon/factogent/installation` (or installations list) — agents must never invent or commit these

### Why one PR / reviewable

Port is a known-good copy from grand + contract wording flips. No Factorio/runtime code. No GitHub Actions workflow required for v1 (agents already post via `gh`).

## Out of scope

- Creating a second GitHub App (reuse `donotmakemistake` unless consultant vetoes)
- Committing PEM / App ID / installation ID / tokens
- Changing merge policy (agents still never merge)
- Replacing Cloud `GH_TOKEN` PAT on day one if PEM injection is not ready (fallback stays)
- Adding Actions CI that auto-reviews PRs
- OpenCode wrappers (factogent does not use grand’s `.opencode/agents/*` layout)

## Steps

1. Confirm App install target is `s1rlon/factogent` (consultant). Record installation ID locally only.
2. Add `scripts/gh-app-token` + `scripts/donotmakemistake.env.example` (ported from grand; rename env keys as above; keep openssl+curl-only).
3. Gitignore `.secrets/`.
4. Update role/docs contracts listed in scope so App mode is default and Verdict-line `--comment` is fallback-only.
5. Update `docs/cursor-cloud.md` with secret **names** + fallback note.
6. Smoke locally (operator/consultant or local agent with secrets present):
   - `GH_TOKEN="$(scripts/gh-app-token)" gh api user` → bot identity
   - Formal `gh pr review --approve` or `--request-changes` on a throwaway/docs PR as `donotmakemistake[bot]`
   - `GH_TOKEN="$(scripts/gh-app-token)" gh issue create` (or comment) as the bot
7. If smoke fails only on Cloud, document Cloud as fallback-PAT until PEM/App secrets are injected; do not block local App mode.

## Done when

- [ ] Helper + empty env example committed; `.secrets/` ignored; **no** credential values in git or PR text
- [ ] Reviewer contract: App mode uses formal review flags; fallback keeps Verdict line
- [ ] Auditor contract: Issue writes prefer App token
- [ ] Workflow / roles / root AGENTS / cursor-cloud docs agree
- [ ] Consultant has installed the App on factogent and filled local env (outside git)
- [ ] Smoke evidence linked in the feature PR or Issue comment: formal bot review state + bot Issue write
- [ ] Different-agent review of this feature PR itself should prefer App mode once secrets exist; otherwise temporary Verdict fallback is OK for that one PR

## Risks / open questions

- **Installation on factogent:** grand proved the App; factogent may not be in the App’s selected-repos list yet — consultant must add it.
- **Env var rename vs grand copy-paste:** renaming avoids `GRAND_*` confusion in factogent; operators with a shared PEM must map names carefully.
- **Cloud PEM injection:** Cloud Agents need a safe way to mint installation tokens (PEM as dashboard secret + script, or a pre-minted short-lived token — short-lived is awkward). Until that works, Cloud keeps `GH_TOKEN` PAT / Verdict fallback.
- **Author ≠ bot:** PRs must continue to open as the human/`gh` user (or Cursor), not as the App, or formal self-review rules break again.
- **Existing preference:** Project preference documents PAT `GH_TOKEN` for Issue comment/close — update after App Cloud path works; do not delete the fallback prematurely.
- **No Actions today:** do not invent a CI workflow in this slice; if consultant later wants Actions-based token minting, that is a follow-up Issue.
EOF