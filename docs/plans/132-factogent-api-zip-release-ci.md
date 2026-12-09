# Plan: factogent-api zip Release CI + client install docs

**GitHub issue:** [#132](https://github.com/s1rlon/factogent/issues/132)
**After merge:** [#148](https://github.com/s1rlon/factogent/pull/148) @ `0e82496` (plan authored from current `main`; offline CI plan [#127](https://github.com/s1rlon/factogent/issues/127) is on `main`, feature not yet implemented). **Parallel** infra slice — does **not** take the `active-plan` slot ([`docs/workflow.md`](../workflow.md) Parallel plans); keep Issue label **`parallel`**.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Goal

Make desktop join-and-watch clients installable without SSH/scp into the LXC/dev tree: when `factorio-api/mod/factogent-api/info.json` **version** bumps on `main`, GitHub Actions builds a Factorio-convention zip, publishes a GitHub Release with that zip + auto-generated notes (plus a fixed install header), and docs point Windows/desktop operators at the Releases download path instead of “copy from checkout.” Bootstrap Release [`factogent-api-v0.3.4`](https://github.com/s1rlon/factogent/releases/tag/factogent-api-v0.3.4) already exists; automation owns later bumps. **This plan PR is docs-only; agents do not merge.**

## Context on `main` (`0e82496`)

| Piece | Today | This slice uses it |
|---|---|---|
| Mod source | `factorio-api/mod/factogent-api/` (`info.json` **0.3.4**, Lua domain modules) | Zip contents = that tree, renamed to Factorio folder convention |
| Bootstrap Release | Tag `factogent-api-v0.3.4`, asset `factogent-api_0.3.4.zip` (folder `factogent-api_0.3.4/` + install header notes) | Pattern to match; do **not** recreate 0.3.4 as a failure |
| Client prep docs | [`operations.md`](../operations.md) + [`factorio-api/compose/README.md`](../../factorio-api/compose/README.md) still say **manually copy** from checkout (stale “0.3.3” in ops) | Primary path → Releases download |
| Root README | **Absent** (landing is `AGENTS.md` / [`docs/overview.md`](../overview.md)) | Feature PR adds a short root `README.md` with install-from-Release |
| `.github/workflows/` | Still absent on `main` (offline CI [#127](https://github.com/s1rlon/factogent/issues/127) planned, not shipped) | **Separate** workflow from offline unittest CI — do not fold into #127’s `ci.yml` |
| Next mod bump | [#105](https://github.com/s1rlon/factogent/issues/105) / open PR [#147](https://github.com/s1rlon/factogent/pull/147) targets `info.json` **0.3.5** | Prefer Release CI merged **before** that bump so 0.3.5 auto-publishes |

Verified: `mods.factorio.com` cannot supply this mod (not on portal); join-and-watch still needs exact desktop Factorio == `FACTORIO_VERSION` (default **2.1.25**) + Space Age expansion mods.

## In scope (feature PR, after SIGNOFF)

### 1. Release workflow (chosen trigger)

Add **`.github/workflows/release-factogent-api.yml`** (name: **Release factogent-api** or equivalent):

- **Trigger:** `push` to `main` with path filter `factorio-api/mod/factogent-api/**` (covers version bump + Lua that ships in the same commit). Do **not** release on PR events.
- **Runner:** `ubuntu-latest`. Permissions: `contents: write` (create tag/Release/asset via `GITHUB_TOKEN`). No Factorio binary, no RCON, no secrets beyond the default token.
- **Version gate (required — path filter alone is not enough):**
  1. Read `version` from `factorio-api/mod/factogent-api/info.json` on the pushed commit (stdlib `python3` / `jq`).
  2. Compare to `info.json` at `github.event.before` (or previous commit on `main`). If the version string is **unchanged**, exit **0** (lua-only push → no Release).
  3. If tag `factogent-api-v<version>` **already exists**, exit **0** (idempotent re-run / bootstrap 0.3.4 already published).
- **Zip build (Factorio convention — match bootstrap):**
  - Artifact name: `factogent-api_<version>.zip`
  - Zip root entry: folder `factogent-api_<version>/` containing `info.json` + all Lua sources from the mod dir (no `factorio-api/mod/` prefix, no extra junk).
  - Staging approach: copy/symlink the mod tree into that versioned folder name, then `zip -r` (or equivalent). Keep the working-tree folder name `factogent-api/` unchanged in git.
- **GitHub Release:**
  - Tag / release: `factogent-api-v<version>` (e.g. `factogent-api-v0.3.5`); release title like `factogent-api <version>`.
  - Attach the zip.
  - **Notes:** fixed install header (not on mod portal; download zip → Factorio `mods/`; desktop Factorio must match demo host `FACTORIO_VERSION` / Space Age expansions; link #132 or ops) **plus** GitHub-generated notes since the previous `factogent-api-v*` tag (`gh release create --generate-notes` **or** `softprops/action-gh-release` with `generate_release_notes: true`). No hand-written changelog as the default path.
  - Prefer `fail_on_unmatched_files` / equivalent so a missing zip fails loudly; prefer overwrite only if re-attaching the same tag is chosen — default for idempotency is **skip when tag exists**, not delete/recreate.
- Pin official/community actions to recent majors (`actions/checkout@v4`, and if used `softprops/action-gh-release@v2`); shallow clone is fine if tags needed for notes are fetched (`fetch-depth: 0` or fetch tags). One job is enough.
- Optional `workflow_dispatch` with an explicit “force version from current info.json” input is allowed for recovery, but must still respect “tag exists → skip” unless the consultant asks for overwrite later.

### 2. Client install docs

- **Root [`README.md`](../../README.md) (new):** short project blurb + **Install `factogent-api` (desktop)** section: not on mod portal; download latest `factogent-api_*.zip` from [Releases](https://github.com/s1rlon/factogent/releases); unzip / drop into Factorio `mods/`; match `FACTORIO_VERSION` + Space Age mods; link [`docs/operations.md`](../operations.md#join-and-watch-demos-capability-gates). Do not invent a second architecture essay — point at `docs/`.
- **[`docs/operations.md`](../operations.md) Join recipe client prep:** primary path = Release zip (not “copy from checkout”). Keep checkout/bind-mount as the **server/Compose** source of truth; mention manual copy only as a fallback for operators with a full checkout. Fix the stale **0.3.3** mention (state “match Release / `info.json` on the server,” not a hard-coded patch forever).
- **[`factorio-api/compose/README.md`](../../factorio-api/compose/README.md) Client prep:** same primary → Releases; link root README or ops.
- Optional one-liner in [`factorio-api/README.md`](../../factorio-api/README.md) and/or [`docs/overview.md`](../overview.md) pointing at Releases for desktop install.

### Why one reviewable PR

One new Actions workflow + zip/release steps + a thin root README + a few client-prep doc edits. No mod gameplay / MCP behavior changes. Expected **≪ 250 lines net**.

## Out of scope

- Publishing to the Factorio mod portal.
- Live Factorio / RCON / join-and-watch / Compose in CI.
- Implementing offline unittest CI ([#127](https://github.com/s1rlon/factogent/issues/127)) — related Actions work, **separate** workflow/PR; do not block on #127 feature merge if Release CI can land first.
- Changing mod Lua behavior or bumping `info.json` in this feature PR (bumps stay with the feature that needs them, e.g. #105 / #147).
- Manual one-off releases as the long-term process (bootstrap 0.3.4 already done).
- Fancy marketing changelogs beyond generate-notes + fixed install header.
- Taking the `active-plan` label (sequenced play-loop slot; currently [#105](https://github.com/s1rlon/factogent/issues/105)).
- Branch-protection / required-check API changes; Dependabot; multi-mod release matrix.

## Steps

1. Branch from `main` **only** after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add `.github/workflows/release-factogent-api.yml` with the trigger, version gate, zip layout matching bootstrap, Release + generate-notes + fixed header, idempotent skip-on-existing-tag.
3. Add root `README.md` install-from-Release section; retarget `docs/operations.md` and `factorio-api/compose/README.md` client prep (optional `factorio-api/README.md` / overview one-liners).
4. Open a small `ci:` / `feat:` PR referencing #132. On that PR, prove the zip layout locally in CI comments or a dry-run script if useful (optional); the real Release fires only after merge when `info.json` version changes on `main`.
5. After merge, either wait for the next real version bump (#147 / later) **or** document that the first automated Release is the next bump after 0.3.4 — do **not** force-republish 0.3.4. Prefer App-token Issue comment with the Release URL when it appears. Different-agent review; consultant merges. Do not merge; do not self-signoff.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before any workflow/code work.
- [ ] `.github/workflows/release-factogent-api.yml` exists; on `main`, an `info.json` version bump produces tag `factogent-api-v<version>`, asset `factogent-api_<version>.zip` with inner folder `factogent-api_<version>/`, and Release notes = fixed install header + GitHub-generated notes since previous `factogent-api-v*` tag.
- [ ] Re-running for the same version exits successfully without noisy failure (skip when tag exists; lua-only pushes do not create Releases).
- [ ] Root `README.md` documents desktop install from Releases.
- [ ] Ops + compose client-prep primary path is Releases (checkout copy is fallback only); stale hard-coded 0.3.3 client-prep text is gone.
- [ ] Feature PR reviewed by a different agent; consultant merges (agents do not merge).
- [ ] Optional sequencing: Release CI on `main` before the next mod version bump so that bump’s Release is automatic.

## Risks / open questions

- **Parallel vs `active-plan`:** keep **`parallel`**; Status `Todo` while awaiting audit; do **not** steal `active-plan` from #105.
- **Ordering vs #127 / #147:** consultant priority is Release CI ahead of get_inventory for live demo distribution. Offline CI (#127) is separate; both can add `.github/workflows/*` without conflict. If #147 merges first without this workflow, operators keep using the manual 0.3.4 Release or a one-off zip until CI lands — plan prefers CI first.
- **`GITHUB_TOKEN` Release ACL:** default Actions token can create Releases on this repo; if org/repo settings later block it, consultant must allow Actions to create Releases (document in Issue comment — agents do not invent credentials or flip settings).
- **Notes range:** generate-notes between `factogent-api-v*` tags may include non-mod commits if the tag is repo-global — acceptable for v1; optional path filter in notes is not required.
- **Zip layout drift:** must match Factorio’s `name_version/` expectation and the bootstrap asset; a wrong top-level folder breaks desktop install even if the Release looks fine — Done-when should unzip-list the asset once.
- **No new durable architecture choice** beyond “distribute private mod via GitHub Releases on `info.json` bump” (already stated in #132). Stage Decision/Why/Consequences for PM backport only if the auditor asks; git docs + Issue are enough for cloud.
