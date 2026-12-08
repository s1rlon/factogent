# Plan: PM cloud→ai-memory backport + harness memory ownership

**GitHub issue:** #22
**After merge:** #21 @ `f1e347b`
**Status:** awaiting-audit

## Goal

Codify that the **PM/coordinator owns maximizing ai-memory** across harnesses: local sessions use memory; **cloud is git-only** and must **never** wire MCP to the LAN memory server; decisions made in cloud are **detected and backported** into ai-memory when a local/PM session can reach it. Land a **small docs PR** (rules + `docs/memory.md` + `pm/AGENTS.md` + staging body for a `decisions/` page) so #18/#19 can treat memory posture as settled process, not ad-hoc chat.

## In scope

- Root [`AGENTS.md`](../../AGENTS.md): binding rules — cloud never tunnels/wires ai-memory MCP to LAN; cloud durable *why* goes to git/Issues; PM backports when memory is reachable; PM owns memory page/prompt/rule inventory.
- [`docs/memory.md`](../memory.md): expand **Harnesses: local vs cloud** (interim mirror may already exist from this plan PR) into a full detect/backport checklist + staging convention for local ingest.
- [`pm/AGENTS.md`](../../pm/AGENTS.md): primary duty — maximize useful ai-memory use; detect cloud-originated decisions (Issues, merged docs, plan notes); file/patch `decisions/`; own consolidation prompts / page setup when needed.
- Staging markdown (in git under `docs/` or as an Issue-linked appendix) for local PM to write ai-memory `decisions/cloud-harness-git-only.md` (Decision / Why / Consequences).
- Pointer hygiene: [`docs/plans/next.md`](next.md) → this plan; mark [`5-ai-memory-adoption.md`](5-ai-memory-adoption.md) **done** (Issue #5 closed; PR #17); optional [`docs/roadmap.md`](../roadmap.md) snapshot row for #22; refresh [`docs/workflow.md`](../workflow.md) bootstrap example off stale #5 if still pointing there.
- Cross-links from #18 / #19 memory-posture bullets to this slice (Issue comments OK; do not implement #18/#19 env setup here).

**Why one reviewable PR:** docs/process only. Expect **≪ 200 lines** net. No Factorio/runtime code. Commits: `docs:` prefix.

## Out of scope

- Cursor Cloud Dockerfile / Factorio binary / secrets wiring (#18).
- Antigravity Remote Agents setup (#19).
- Exposing or tunneling ai-memory to cloud (rejected).
- Actually writing ai-memory pages from a cloud session (impossible by policy; local PM after merge).
- Factorio feature slices (#6+).

## Steps

1. Confirm interim **Harnesses: local vs cloud** section in `docs/memory.md` (from plan PR) matches Issue #22; expand with PM detect sources + backport checklist + staging path.
2. Add binding bullets to root `AGENTS.md` (rules only; keep *why* in memory staging / `decisions/`).
3. Expand `pm/AGENTS.md` duties + day-to-day checklist for memory maximization and cloud backport.
4. Add staging body for `decisions/cloud-harness-git-only.md` (git appendix or Issue #22 — prefer a short `docs/` staging note linked from `memory.md` so cloud and local both see it).
5. Hygiene: `next.md`, plan #5 status `done`, workflow bootstrap example, optional roadmap row.
6. Open implement PR referencing `#22`; different-agent review; consultant merges.
7. **Local/PM follow-up (out of band, not blocking merge):** when ai-memory MCP is reachable, ingest staging into `decisions/cloud-harness-git-only.md`.

## Done when

- [ ] Root `AGENTS.md` has cloud-no-LAN-memory + PM-backport binding rules.
- [ ] `docs/memory.md` documents harness split, detect/backport path, staging convention.
- [ ] `pm/AGENTS.md` states PM owns maximizing memory use and cloud backport.
- [ ] Staging body for `decisions/cloud-harness-git-only.md` exists in git (and/or #22) for local ingest.
- [ ] `docs/plans/next.md` points at this plan until the slice is done; #5 plan marked done.
- [ ] Feature PR stays small; auditor **`Plan signoff: SIGNOFF`** before implement.

## Risks / open questions

- Do not invent platform bans (“Cursor cannot use MCP”); policy is ours (see #18 research note).
- Avoid duplicating the whole memory matrix into `AGENTS.md` — rules short; procedures in `docs/memory.md` / `pm/AGENTS.md`.
- Local ingest of `decisions/` may lag cloud merges; git staging must remain sufficient for cloud agents.
- Prefer this slice’s memory-posture docs before treating #18’s “no ai-memory” Done-when as complete.
