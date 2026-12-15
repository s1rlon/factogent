# Staging: retire `goal-stack/` + `critic/` onto `get_milestones` (#814) — decision

**Intended ai-memory path:** `decisions/retire-goal-stack-critic.md` (new page;
supersedes the consumer-facing parts of
`decisions/goal-stack-critic-opencode-skills.md` — the v0 "goal-stack + critic
via OpenCode skills" decision is retired here, the SI skill IDs survive).
**Origin:** Issue [#814](https://github.com/s1rlon/factogent/issues/814)
(subsumes [#817](https://github.com/s1rlon/factogent/issues/817)) — plan PR
[#816](https://github.com/s1rlon/factogent/pull/816) (`Plan signoff: SIGNOFF`
2026-12-15T08:39Z, merged `cf1f0f4`). Staged by the implementor session for PM
backport. Depends on #813/PR [#853](https://github.com/s1rlon/factogent/pull/853)
(`factorio-mcp/mcp_milestones.py`, `milestone_snapshot.lua`, `get_milestones`).

## Decision

Milestone curriculum + verification consolidate into **one** owner:
`factorio-mcp/mcp_milestones.py` (square-1 quest DAG, 48 quests `spawn`→`victory`)
behind the read-only **`get_milestones`** MCP tool. The `goal-stack/` and
`critic/` subdirectories are **deleted**; every in-repo consumer migrated:

- **player / qa:** SI skills `goal-stack` + `critic-check` **kept as IDs** but
  slimmed to `get_milestones` calls (`filter="available"` + `recommended`;
  `id="<quest>"` → gate is `status == "done"`, fail closed on unknown id →
  `isError: "unknown milestone"`). QA critic gate = the tool verdict; no
  snapshot JSON stitching, no shell verifier, no achievements, no memory-as-pass.
- **Shell allowlists:** `python3 critic/verify_milestone.py *` entries removed
  from `player/opencode.jsonc`, `qa/opencode.jsonc`, `.opencode/agents/qa.md`.
- **run-monitor:** collector imports `factorio-mcp/mcp_milestones.py` only;
  milestone state = ONE read-only `milestone_snapshot` RCON round-trip per poll
  evaluated by `evaluate_snapshot` (dashboard panel reads unchanged).
- **Compose:** the two dead `:ro` mounts (`goal-stack/`, `critic/`) removed;
  `test_compose_wiring.py` asserts the exact three repo mounts and forbids
  `goal-stack`/`critic` paths.
- **CI:** `goal-stack` + `critic` offline-suite steps removed from
  `.github/workflows/ci.yml`; remaining suites (`factorio-mcp`, `world-state`,
  `run-monitor`, `factorio-api`) cover the DAG + `get_milestones`.
- **Smokes:** `smoke_goal_critic.py` + `test_smoke_goal_critic.py` deleted
  (superseded by `live_tests/test_live_core.py` `get_milestones` coverage +
  offline `call_milestones_tool` tests). `smoke_red_science.py` /
  `smoke_lab_research.py` / `smoke_assembler_place.py` dropped their
  `critic/predicates` imports for local JSON gate helpers (same semantics,
  no critic dependency).
- **Docs:** `docs/milestones.md` rewritten for the DAG + #818 checks +
  `get_milestones`; root README / architecture / operations component + CI
  lists updated; `docs/roadmap.md` L20 kept as-is (historical).

## #818 produced+consumed rule (inherited)

Every science-pack quest requires the pack **produced** (assembler actually
making it) **and consumed** (labs actually burning it) — `produced_all` +
`consumed_all` on the same item. Hand-fed / held-only / consumption-only
proofs never pass. This closes the retired `logistic-science-automated`
consumption-only weakness (#818 consultant ruling).

## #817 subsumption (PM closes post-merge)

`critic/verify_milestone.py` was an **argv-only** CLI: realistic snapshot JSON
exceeded the OS arg limit (`Argument list too long`, #817). `get_milestones`
has **no snapshot/argv CLI surface** — the snapshot round-trip happens inside
MCP over RCON — so the #817 failure mode dies permanently with `critic/`.
**PM: close #817 as subsumed when this lands** (do not re-fix inside `critic/`).

## Rejected alternatives

- **Keep `critic/` as a thin shim over `mcp_milestones`** — rejected: two
  curriculum owners recreate the drift #813 consolidated away; the argv CLI
  (#817) has no value once `get_milestones` exists.
- **Per-milestone critic predicates in run-monitor** — rejected: one
  `evaluate_snapshot` pass over one `milestone_snapshot` payload is cheaper and
  matches the tool's own evaluation semantics (plan Risks note).

## Trade-offs

- Size-gate override: ~3.5k lines churn, mostly pure deletion (3,148 lines from
  the two retired dirs) — consultant admin-merge override authorized
  2026-12-15 (precedent #832); `scripts/check_pr_contract.py` untouched, size
  check honestly red on the PR.
- Skill IDs `goal-stack` / `critic-check` deliberately kept so existing prompts
  and OpenCode allowlists keep resolving; only their bodies changed.
- Per-quest `skills[]` stays empty in this slice (DAG does not encode skill
  mappings yet); SI composes how-skills from quest semantics.