# Plan: GitHub Actions offline CI for PRs

**GitHub issue:** [#127](https://github.com/s1rlon/factogent/issues/127)
**After merge:** [#146](https://github.com/s1rlon/factogent/pull/146) @ `360c1a9` (plan authored from current `main`; Compose LAN stack [#116](https://github.com/s1rlon/factogent/issues/116) / [#129](https://github.com/s1rlon/factogent/pull/129) already shipped). **Parallel** infra slice — does **not** take the `active-plan` slot ([`docs/workflow.md`](../workflow.md) Parallel plans); label Issue **`parallel`**.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Goal

Land a small GitHub Actions workflow so every PR (and optionally every push to `main`) runs the **offline** Python unit suites reviewers already expect locally — `factorio-mcp` and `world-state` — without anyone re-running them by hand. "Done" means Actions shows a green offline check on PRs, docs state clearly what CI covers vs what stays local/live/LAN, and live Factorio / RCON / Compose never appear in CI. Consultant may then mark the check required under branch protection. **This plan PR is docs-only; agents do not merge.**

## Context on `main` (`360c1a9`)

| Piece | Today | This slice uses it |
|---|---|---|
| `factorio-mcp/test_*.py` | Offline cases always run; live classes gated `@unittest.skipUnless(FACTOGENT_LIVE=1)` | Default discover (no `FACTOGENT_LIVE`) → offline pass, live skip |
| `world-state/test_world_state.py` | Pure offline unittest (no I/O, no Factorio) | Same discover command |
| `.github/` | **Absent** — no Actions workflows | Feature PR creates the first workflow |
| Docs | [`cursor-cloud.md`](../cursor-cloud.md#live-mcp-tests-e2e) + package READMEs describe offline vs `FACTOGENT_LIVE`; [`operations.md`](../operations.md) lists join-and-watch / LXC / Cloud e2e / player paths | Feature PR adds an **Actions offline CI** row + short “CI vs live” note |
| Ordering | Consultant wants offline CI before further mod bumps | Prefer merging this feature PR before additional mod-version churn; open [#147](https://github.com/s1rlon/factogent/pull/147) (`get_inventory` / mod 0.3.5) is already in flight — PM/consultant sequence merges; this plan does **not** block #105 |

Verified locally on this plan branch’s base: `python3 -m unittest discover -s factorio-mcp -v` → OK (live skipped); `python3 -m unittest discover -s world-state -v` → OK. Stdlib only — no pip deps.

## In scope (feature PR, after SIGNOFF)

- **New workflow** `.github/workflows/ci.yml` (name: **Offline CI** or equivalent):
  - **Triggers:** `pull_request` (all branches) **and** `push` to `main` (optional-but-recommended so `main` stays green after merge).
  - **Runner:** `ubuntu-latest`.
  - **Python:** `actions/setup-python` with **`3.12`** (matches current Cloud/dev `python3`); no `requirements.txt` / pip install — packages are stdlib-only.
  - **Jobs/steps (repo root checkout):**
    1. `python3 -m unittest discover -s factorio-mcp -v`
    2. `python3 -m unittest discover -s world-state -v`
  - **Hard rules in the YAML/comments + docs:** never set `FACTOGENT_LIVE`; never start Factorio, RCON, Docker Compose, or network game services; no secrets required for this workflow.
  - Pin official actions to a recent major (`actions/checkout@v4`, `actions/setup-python@v5`) — implementor may bump patch tags if GitHub recommends newer majors at impl time; keep the surface minimal (one job is enough).
- **Docs — CI vs live (one reviewable touch-list):**
  - [`docs/operations.md`](../operations.md) **Distinct from** table: add a row for **GitHub Actions offline CI** (PR/`main` unittest discover; no Factorio/RCON/Compose). Keep join-and-watch, LXC smoke, Cloud `FACTOGENT_LIVE` e2e, and `player/` as separate paths.
  - Short subsection or bullets under that area (or a new **Offline CI** heading) stating: Actions = offline only; live MCP e2e stays Cloud/LXC with `FACTOGENT_LIVE=1` ([`cursor-cloud.md`](../cursor-cloud.md#live-mcp-tests-e2e)); join-and-watch stays LAN Compose ([`operations.md`](../operations.md#join-and-watch-demos-capability-gates)).
  - One-line cross-links from [`factorio-mcp/README.md`](../../factorio-mcp/README.md) Tests and [`world-state/README.md`](../../world-state/README.md) Tests pointing at the Actions workflow / ops note (avoid duplicating the full matrix).
  - Optional one-liner in [`docs/workflow.md`](../workflow.md) or [`docs/process.md`](../process.md) that PR review still requires a different-agent Verdict — CI does **not** replace review or merge policy.
- **Required status checks (consultant note, not agent-owned):** after the workflow has run green on at least one PR, consultant **may** add the job name under branch protection as a required check. Document that as an optional Done-when / Issue comment for the consultant — agents must not invent branch-protection API changes or credentials.
- **Why one reviewable PR:** one small YAML workflow + a few doc paragraphs/cross-links. No application/mod code. Expected **≪ 150 lines net**.

## Out of scope

- Live Factorio, RCON, `FACTOGENT_LIVE=1`, Docker Compose demo host, or any MCP session against a real game in Actions.
- Installing Factorio binaries, mods, or Compose in CI; caching game assets.
- Replacing different-agent PR review or consultant merge with CI.
- Compose stack implementation ([#116](https://github.com/s1rlon/factogent/issues/116) — already shipped); do not block or re-open Compose work.
- Lint/typecheck matrices, multi-OS/Python matrices, coverage uploads, release publishing, or Dependabot — follow-ups if wanted.
- Auto-approve / auto-merge bots; Actions that mint review tokens ([#130](https://github.com/s1rlon/factogent/issues/130) already covered App identity for agents).
- Changing unittest layout, splitting live tests into a separate discover path, or rewriting package tests.
- Taking the `active-plan` label (reserved for the sequenced play-loop slice; currently [#105](https://github.com/s1rlon/factogent/issues/105)).

## Steps

1. Branch from `main` **only** after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `.github/workflows/ci.yml` with `pull_request` + `push` to `main`, Python 3.12, and the two offline `unittest discover` commands; leave `FACTOGENT_LIVE` unset.
3. Update `docs/operations.md` (Distinct-from + short CI vs live note); add README one-liners for `factorio-mcp` and `world-state`; optional workflow/process one-liner that CI ≠ review.
4. Open a small `ci:` (or `feat:`) PR referencing #127. Confirm the new workflow runs on that PR and both suites are green (live cases skipped).
5. Comment on #127 (prefer App token) that consultant may enable the job as a **required status check** once green. Different-agent review; consultant merges. Do not merge; do not self-signoff.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before any workflow/code work.
- [ ] `.github/workflows/ci.yml` exists; runs on `pull_request` and on `push` to `main`.
- [ ] Offline suites run in CI: `python3 -m unittest discover -s factorio-mcp -v` and `… -s world-state -v`; no Factorio/RCON/Compose; `FACTOGENT_LIVE` unset.
- [ ] Docs state CI (offline Actions) vs live paths (Cloud/LXC `FACTOGENT_LIVE`, LAN join-and-watch, player harness).
- [ ] Feature PR itself shows the new check green; different-agent review; consultant merges (agents do not merge).
- [ ] Optional: consultant notes required-status-check enablement (out of agent control).

## Risks / open questions

- **Parallel vs active-plan:** this is standing infra — keep Issue **`parallel`**, Status `Todo` while awaiting audit; do **not** steal `active-plan` from #105.
- **Mod-bump ordering:** consultant preference is offline CI before further mod bumps. [#147](https://github.com/s1rlon/factogent/pull/147) already implements signed #105 (mod 0.3.5). Recommend merging this CI feature PR as soon as signed/reviewed; whether #147 merges before or after is a consultant call — CI still helps every later bump.
- **Action pin drift:** majors (`@v4`/`@v5`) are enough for v1; do not over-pin SHAs unless the consultant asks.
- **False confidence:** green offline CI does not prove mod/RCON behavior — docs must keep live and join-and-watch gates visible so reviewers do not treat Actions as full verification.
- **No new durable architecture choice** beyond “PR gate = offline unittest only” (already implied by Issue #127 and Cloud/LAN separation). Stage Decision/Why/Consequences in the feature PR or Issue comment only if the auditor asks for an explicit `decisions/` backport; otherwise git docs are enough for cloud.
