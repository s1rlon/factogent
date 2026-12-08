# Plan: Role contracts — cloud/git-only memory harness branch

**GitHub issue:** #25
**After merge:** #29 @ `f84d8d6`
**Status:** awaiting-audit
**Related:** #26 (fold residual only); #22 Done-when satisfied by #29 (PM may close); #27/#28 wait

## Goal

Give `plan` / `implement` / `audit` (and `docs/roles.md`) an explicit **harness branch** so cloud sessions never stall on missing ai-memory MCP or invent tunnels: **local** mostly **reads** `decisions/` per [`docs/memory.md`](../memory.md) (planner may file a new durable choice; implement/audit escalate writes to PM — do not invent a third write path); **cloud** stays **git + Issues only**, stages Decision/Why/Consequences for PM backport, and never wires LAN memory. Fold the **remaining** #26 gap (PM local session-start retrieval habit) into the same small docs PR.

## In scope

- [`plan/AGENTS.md`](../../plan/AGENTS.md), [`implement/AGENTS.md`](../../implement/AGENTS.md), [`audit/AGENTS.md`](../../audit/AGENTS.md): session-start / memory bullets — harness branch (local vs cloud).
- [`docs/roles.md`](../roles.md): Planner / Implementor / Auditor required-reading lines that today say “read `decisions/`” without a cloud fallback.
- [`pm/AGENTS.md`](../../pm/AGENTS.md): **only** the leftover #26 item — when memory MCP is reachable, session start includes a short deterministic retrieval (`memory_briefing` and/or `memory_recent` with `path_prefix: "decisions/"`) before spawning work; cloud PM stays git-only (already largely covered by #29).
- Optional one-liner cross-link in [`docs/memory.md`](../memory.md) By-role rows if a role file would otherwise contradict Harnesses (keep tiny; do not rewrite the matrix).
- Plan hygiene already in this plan PR: mark [`22-pm-cloud-memory-backport.md`](22-pm-cloud-memory-backport.md) **done**; [`next.md`](next.md) → #25; workflow bootstrap + roadmap row.

**Why one reviewable PR:** docs/role-contract edits only. Expect **≪ 150 lines** net across ~5–7 files. Same memory-max slice as #25; #26 residual is a few bullets, not a second megapr. Commits: `docs:` prefix.

## Out of scope

- Implementing Factorio / env slices (#6+, #18, #19).
- Wiring or tunneling ai-memory MCP to cloud (rejected; binding in root `AGENTS.md`).
- Local ingest of [`staging-cloud-harness-git-only.md`](../staging-cloud-harness-git-only.md) into ai-memory (out-of-band PM when MCP reachable).
- Architecture `decisions/` inventory (#27).
- Reviewer optional memory skim (#28) — leave for a later tiny PR when touching `review/AGENTS.md`.
- Re-doing #22 / #29 ownership, detect/backport checklist, or staging body (already on `main`).
- Closing GitHub Issues from the implement session (PM owns the board).

## Steps

1. Edit `plan/AGENTS.md` **On session start**: local → read `decisions/` for the slice; cloud → skip memory tools; use git docs / Issues / staging; if a new durable choice appears, stage Decision/Why/Consequences in git or Issue comments for PM backport; never wire LAN memory.
2. Same pattern in `implement/AGENTS.md` (read relevant `decisions/` locally; escalate new trade-offs via planner/PM + staging when cloud).
3. Same pattern in `audit/AGENTS.md` (read `decisions/` as evidence when reachable; cloud audits verify against git docs / staging / Issues only; findings still go to GitHub Issues, never memory).
4. Mirror the harness branch in `docs/roles.md` required reading / done-when for Planner, Implementor, Auditor (and PM retrieval note if needed for #26).
5. `pm/AGENTS.md`: add local session-start retrieval habit (`memory_briefing` / `memory_recent` on `decisions/`); keep cloud path git-only; tick day-to-day checklist if a bullet is missing.
6. Open implement PR referencing `#25` (and `#26` if folded); different-agent review; consultant merges.
7. After merge: PM may close #25/#26 when Done-when checked; local ingest of staging remains out of band.

## Done when

- [ ] `plan/`, `implement/`, `audit/` session-start (or equivalent memory bullets) each state local vs cloud harness behavior; cloud never assumes MCP / never tunnels LAN memory.
- [ ] `docs/roles.md` required reading matches those contracts.
- [ ] `pm/AGENTS.md` local session-start includes short deterministic `decisions/` retrieval; cloud PM stays git-only (#26 residual).
- [ ] No LAN MCP tunnel language; constraint matches root `AGENTS.md` + `docs/memory.md` Harnesses.
- [ ] Implement PR ≪ 200 lines net; auditor **`Plan signoff: SIGNOFF`** before coding.

## Risks / open questions

- Keep wording parallel across role files so agents do not invent divergent “cloud memory” policies.
- Preserve the `docs/memory.md` write matrix on implement: cloud staging is git/Issue text for PM backport, not a parallel memory-write channel.
- Do not turn cloud “stage *why*” into a requirement to invent new `docs/staging-*.md` for every trivial choice — only durable decisions; prefer Issue comment or existing staging convention when thin.
- #26’s broader Done-when was mostly landed by #29; if audit disagrees that residual belongs here, drop the PM retrieval bullets and leave a one-line Issue comment on #26 instead of bloating scope.
- Planners do not close #22; PM should verify Done-when vs #29 and close when satisfied.
