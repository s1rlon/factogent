# Plan: Cursor Cloud env for factogent

**GitHub issue:** #18
**After merge:** #33 @ `4a7830b`
**Status:** done (implemented in #36 @ `99e0c32`)
**Prerequisites:** #22/#29 (PM cloud→memory backport); #25/#33 (role cloud/git memory harness). Memory posture is settled process — this slice is **env + docs**.

## Goal

Make it practical to develop and smoke-test this repo from **Cursor Cloud** (cursor.com): committed Cloud Agent environment config, documented clone/branch/`gh` workflow, optional **headless Factorio** under the existing `.cache/factorio` layout, and an explicit **git-only / no ai-memory** operating section. Done means a fresh Cloud Agent can follow git docs, run role loops without inventing LAN memory tunnels, and (when the consultant has injected download credentials) start the headless server and pass `factorio-api` `--ping` / `--state`.

## In scope

- Commit Cloud Agent config under `.cursor/` (typical shape: `environment.json` pointing at a Dockerfile and/or idempotent `install` / `start` hooks). Paths relative to `.cursor`; **do not `COPY` app code** into the image (agent clones the repo).
- Place or document the **Linux x64 headless** Factorio binary so agents find `.cache/factorio/bin/x64/factorio` (same contract as [`docs/operations.md`](../operations.md); verified build **2.1.25** unless ops doc updates). Prefer image/`install` disk prep over auto-starting the game server on every agent boot.
- Docs: a Cursor Cloud section (prefer extending [`docs/operations.md`](../operations.md) and/or a short linked `docs/cursor-cloud.md` if it stays clearer) covering:
  - Clone / branch / PR via existing role contracts + `gh` / ManagePullRequest
  - Factorio binary location, `factorio-api/scripts/start-server.sh`, smoke via `python3 factorio-api/rcon_client.py --ping` / `--state`
  - **Explicit no ai-memory:** skip memory tools; no LAN tunnels; operate from `AGENTS.md` + `docs/` + plans + GitHub Issues; durable *why* → git / Issue comments + staging for PM backport ([`docs/memory.md`](../memory.md), [`docs/staging-cloud-harness-git-only.md`](../staging-cloud-harness-git-only.md))
  - Secrets: dashboard injection only (never commit). Name expected vars (e.g. Factorio download credential as **Build** secret if used at image build; optional `GH_TOKEN` for Issues write — see Project preferences). RCON password stays generated under gitignored `.cache/rcon.password` as today
  - `repo-location`: cloud sessions use the workspace clone cwd; do **not** commit machine paths or owner URLs; keep `*/repo-location` gitignored (examples stay generic)
- Cross-links from [`docs/README.md`](../README.md) / overview as needed (tiny).
- If implement introduces a **new durable hosting choice** beyond existing staging, add a short Decision/Why/Consequences staging note (or Issue comment) for local PM ingest — do not invent parallel memory.
- Plan hygiene in this PR: mark [`25-role-cloud-git-memory.md`](25-role-cloud-git-memory.md) **done**; [`next.md`](next.md) → #18; workflow bootstrap + optional roadmap row.

**Why one reviewable PR:** env scaffolding + docs only. Expect **≪ 300 lines** net (Dockerfile + `environment.json` + one ops/cloud doc + pointer hygiene). No Factorio feature surface (#6+). Commits: `docs:` / `chore:` as appropriate (env config without runtime product code is fine as `chore:` or `docs:` — pick one and stay consistent).

## Out of scope

- Wiring, tunneling, or allowlisting ai-memory MCP to LAN (rejected; binding in root `AGENTS.md`).
- Antigravity Remote Agents (#19) — separate Issue.
- Closing GitHub Issues from cloud (403 / ACL; local cleanup log owns board closes for #22/#25/#26/#32/…).
- Local ingest of staging into ai-memory (out-of-band PM when MCP reachable).
- Factorio action surface / world-state / agent loop (#6–#13).
- Auto-starting headless Factorio on every Cloud Agent boot (document on-demand `start-server.sh` unless a tiny optional `start` hook is clearly safer — default is on-demand).
- Expanding egress allowlists for unrelated services; do not invent fake platform bans (“Cloud cannot run MCP”).

## Steps

1. Add `.cursor/environment.json` (+ Dockerfile and/or install script) that prepares a Cloud Agent disk with tools already assumed by ops (`python3`, openssl/urandom) and a path for Factorio headless under `.cache/factorio/…`. Keep install **idempotent**. Document how the proprietary tarball arrives (consultant **Build/Runtime secret** or equivalent — never in git).
2. Extend ops docs with a **Cursor Cloud** subsection (or short linked doc): clone/branch/`gh`, binary location, start/smoke, secrets injection, `repo-location` / cwd note, and a dedicated **No ai-memory** section mirroring harness policy (git + Issues + staging/backport only; cite `memory.md`).
3. Link the new section from `docs/README.md` (and overview only if needed). Confirm no personal home paths, account URLs, or secrets land in the tree.
4. Open implement PR referencing `#18`; different-agent review; consultant merges. After merge, consultant/PM may point the saved Cloud environment at the committed `environment.json` / trigger a Build as needed (dashboard ops — not a second code PR).
5. Optional follow-up (not merge-blocking): local PM ingest any new staging *why*; local Issues ACL closes per Project cleanup log.

## Done when

- [ ] Committed `.cursor/` Cloud env config exists; Dockerfile (if any) does not `COPY` app source; Factorio path matches ops contract when credentials are present.
- [ ] Git docs describe Cursor Cloud setup: clone/branch/`gh`, Factorio location, start + `factorio-api` smoke.
- [ ] Explicit **no ai-memory** section: skip memory tools; no LAN tunnels; git docs + Issues; staging/backport for durable *why*.
- [ ] Secrets documented as dashboard injection only; nothing secret/PII in git or prompts.
- [ ] `repo-location` guidance works for cloud without committing machine paths or owner URLs.
- [ ] Implement PR stays reviewably small; auditor **`Plan signoff: SIGNOFF`** before coding.

## Risks / open questions

- **Factorio tarball licensing / credentials:** download needs consultant-supplied secret; plan assumes that, not a committed binary. If Build secrets cannot fetch factorio.com reliably, fall back to documenting manual snapshot bake — still no binary in git.
- **Disk / Build size:** headless + expansions is large; keep install idempotent and avoid re-downloading on every agent start.
- **Saved vs repo `environment.json`:** this environment may currently be dashboard-managed (`environmentJson: {}`). Implement docs should say: after merge, point the env at the committed file or re-create so Builds use it.
- **Issues write ACL:** Cloud App token cannot close/comment Issues; document optional `GH_TOKEN` secret without requiring it for smoke. Do not treat Issue close as Done-when for this slice.
- Do not invent “Cursor cannot use MCP”; policy is ours (Issue #18 research note). Memory process remains #22; this slice is env practicality.
