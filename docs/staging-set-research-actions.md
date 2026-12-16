# Staging: `set_research` action family — queue / prioritize / cancel / clear (#780)

Intended ai-memory path: `decisions/set-research-actions.md` (PM backport).
Origin: Issue [#780](https://github.com/s1rlon/factogent/issues/780) — plan PR
[#784](https://github.com/s1rlon/factogent/pull/784) (auditor SIGNOFF @
`2b93792`); QA gap Issue
[#881](https://github.com/s1rlon/factogent/issues/881). Covers #881 (PM/QA
closes it post-merge).

## Decision

`set_research` gains an optional `action` over **vanilla Factorio 2.1
`LuaForce` queue APIs only** (`add_research` / `cancel_current_research` /
`research_queue` RW — no `researched=true` cheats, no progress mutation):

- **`queue`** (default) — the exact pre-#780 `add_research` append behavior.
  **100% back-compat**: input args unchanged; the response is a **true
  superset** of today's `{name, queued, current_research, research_progress}`
  — `action` / `queue` are purely additive, `queued` stays queue-action-only,
  and the current-tech key stays `current_research` (same key as
  `get_research` / `get_state`; no `current` rename).
- **`prioritize`** — validates the tech exists / is not researched / is
  available and not trigger-only (`unknown technology` / `already researched`
  / `cannot queue`), then writes `{name, <remaining queue != name>}` to
  `force.research_queue` inside `pcall`; on engine rejection it falls back
  cleanly to `{name}` and the response reports the **actual** queue (the
  engine silently drops prereq-unmet entries on write — 2.1 behavior).
- **`cancel`** — `name` omitted: cancels `current_research` (idempotent ok
  no-op when nothing is researching). `name` given: cancels it when it is the
  current tech, else removes it from the queue (`not queued` when it was
  never queued).
- **`clear`** — writes `force.research_queue = {}` (engine also cancels the
  current research). A **non-nil `name` with `clear` is rejected with
  `bad arguments` — reject, not silent-ignore** (a silent ignore would mask
  caller bugs).
- Response shape (all actions, success):
  `{action, name?, cancelled?, queued?, current_research, research_progress,
  queue}`; `queue` normalized `{}` → `[]` by the existing MCP
  `_normalize_research_lists` (no new decode code).

## Why

- QA **milestone-run #19/#20 deadlocked** on exactly this gap: the research
  queue is FIFO with no reorder/cancel → `radar` (oil discovery) queued LAST
  was unreachable → the `oil-processing` quest stayed gated
  (`milestone-runs/2026-12-16-run-19-oil-processing-fail-closed.md`,
  `run-20-…-2.md`; QA filed #881 for the same gap). `defense` (~30r) was
  blocked behind the unneeded `logistics-2` remainder for the same reason.
- The two audit-fix decisions (plan PR #784 first pass REQUEST CHANGES →
  re-audit APPROVED) are **binding contract, not suggestions**: (1) one
  decision for `clear` + non-nil `name` = reject with `bad arguments`;
  (2) one exact response shape = true back-compat superset (the first-pass
  draft's `{action, current, queue}` rename/drop contradicted the
  100%-back-compat claim; `current_research` must stay consistent with
  `get_research` / `get_state`).
- Vanilla-API-only keeps the play path cheatless and matches the verified
  2.1.27 `LuaForce` semantics: `research_queue[0]` is the active research;
  empty-table write empties queue **and** cancels current; invalid entries
  are silently dropped on write.

## Consequences

- Agents can pivot research (`prioritize`), undo mistaken queues (`cancel` /
  `clear`) through MCP — the QA loop resumes radar-first post-merge.
- Existing `set_research(name=...)` callers (live tests, smokes, skills) are
  untouched: same inputs, superset response.
- Pins bumped sequentially from main at implement time (mod `info.json` +
  MCP `SERVER_INFO`, rules 9/10).
- How-skill SoT: `skill-library/lab-research-automation/SKILL.md` documents
  the actions (same PR); "cancel/reorder research queue" left its out-of-scope
  list.