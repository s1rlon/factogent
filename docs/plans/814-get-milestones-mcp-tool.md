# Plan: Retire `goal-stack/` and `critic/` and migrate `player/`, `qa/`, `run-monitor/`, Compose, skills, and CI to `get_milestones`

**GitHub issue:** [#814](https://github.com/s1rlon/factogent/issues/814) (subsumes [#817](https://github.com/s1rlon/factogent/issues/817))
**After merge:** [#815](https://github.com/s1rlon/factogent/pull/815) / [#853](https://github.com/s1rlon/factogent/pull/853) @ `9600911` on `main` (mod **0.3.85** / MCP **0.3.85**)

> **Queue note:** `P2, parallel` — **unblocked** now that [#813](https://github.com/s1rlon/factogent/issues/813) (PR [#853](https://github.com/s1rlon/factogent/pull/853) + plan PR [#815](https://github.com/s1rlon/factogent/pull/815)) has landed on `main` with `factorio-mcp/mcp_milestones.py`, `milestone_snapshot.lua`, `#818` produced+consumed science checks, and the `get_milestones` MCP tool.
> **PR-size override (consultant, 2026-12-15):** Deleting `goal-stack/` (395 lines) + `critic/` (2,753 lines) = **3,148 lines of pure deletion** plus consumer migrations (~3,500–3,900 total churn, net deeply negative). The 2,000-line churn gate (`scripts/check_pr_contract.py`, `SIZE_TARGET = 2000`, [#852](https://github.com/s1rlon/factogent/issues/852)) is explicitly waived via **consultant admin-merge override** for `#813` and `#814` (same precedent as `#832`), so this retirement lands cleanly as one atomic PR without leaving half-broken intermediate states.

## Goal

Finish consolidating milestones into `factorio-mcp/` by migrating **every** in-repo consumer (harnesses, monitoring stack, Compose wiring, subagent allowlists, skills, docs, and CI) to **`get_milestones` / `factorio-mcp/mcp_milestones.py`** and deleting the retired `goal-stack/` and `critic/` subdirectories:

1. **`player/` and `qa/` use `get_milestones` directly** — no manual multi-tool JSON snapshot stitching and no shelling out to `python3 critic/verify_milestone.py` (inherits `#813`'s `#818` produced+consumed science checks and fail-closed unknown-ID semantics).
2. **Subsumes [#817](https://github.com/s1rlon/factogent/issues/817) explicitly:** retiring `critic/` deletes the argv-only `critic/verify_milestone.py` CLI that hit `Argument list too long` on realistic snapshots; `get_milestones` has no snapshot/argv CLI surface (single RCON round-trip inside MCP), so `#817` dies permanently with `critic/` (PM closes `#817` as subsumed when `#814` lands — do not re-fix `#817` inside `critic/`).
3. **Drop `critic/verify_milestone.py` shell allowlists** everywhere (`player/opencode.jsonc`, `qa/opencode.jsonc`, AND `.opencode/agents/qa.md` L103/L106).
4. **Migrate `run-monitor/` + `factorio-api/compose/`** cleanly onto `factorio-mcp/mcp_milestones.py` so the Compose monitoring stack and `run-monitor` / `test_compose_wiring.py` CI suites stay 100% green.
5. **Delete `goal-stack/` and `critic/`** and update CI + all docs/skills.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. Player, QA & Subagent Harnesses
- **`player/instructions.md`:** point progression & self-check at MCP tool **`get_milestones`** (`filter="available"` + `recommended` for what's next, `id="<quest>"` for `missing[]` / verification, `path_to="<quest>"` for planning).
- **`qa/instructions.md` & `qa/README.md`:**
  - `milestone-run` critic gate now requires calling **`get_milestones(id=target_milestone)`** (or `get_milestones(path_to=target_milestone)`) and observing **`status == "done"`** (unknown ID returns `isError: "unknown milestone"` — fail-closed preserved, inheriting `#813`'s `#818` produced+consumed science checks).
  - Update timing-log examples to real square-1 DAG IDs (`spawn`, `mine-iron`, `steam-power`, `red-science-start`, `red-science-scaled`, `green-science-scaled` — never `red-science` or retired `*-automated` IDs).
- **Shell allowlists removed in ALL 3 files:**
  - `player/opencode.jsonc`
  - `qa/opencode.jsonc`
  - `.opencode/agents/qa.md` (lines 103 & 106: `python3 critic/verify_milestone.py *`, `python3 ../critic/verify_milestone.py *`)

### 2. Monitoring Stack & Compose Wiring (`run-monitor/` + `factorio-api/compose/`)
- **`run-monitor/collector.py`, `run-monitor/serve.py`, `run-monitor/README.md`:**
  - Replace `sys.path` / imports from `goal-stack/` (`api.list_milestones`, `milestones.MILESTONE_IDS`, `Milestone`) and `critic/` (`predicates.evaluate_milestone`) with imports from **`factorio-mcp/mcp_milestones.py`** (`MILESTONES`, `MILESTONE_BY_ID`, `evaluate_snapshot`, `available_milestones`, `recommended_milestone`).
  - Update `run-monitor/test_run_monitor.py` and `run-monitor/test_history.py` to match the square-1 DAG IDs and `factorio-mcp/mcp_milestones.py` evaluator.
- **`factorio-api/compose/docker-compose.yml`, `factorio-api/compose/README.md`, `factorio-api/test_compose_wiring.py`:**
  - Replace the `../../goal-stack:ro` and `../../critic:ro` read-only mounts on the `run-monitor` service with `../../factorio-mcp:ro` (pointing at the exact mount path `run-monitor/collector.py` expects).
  - Update `factorio-api/test_compose_wiring.py` mount assertions and `compose/README.md` accordingly so Compose and CI stay 100% green.

### 3. Skills & PM Skill
- **`skill-library/goal-stack/SKILL.md`:** slim down to call `get_milestones(filter="available")` / `get_milestones(path_to=...)`, follow `recommended`, and compose the returned `skills[]`.
- **`skill-library/critic-check/SKILL.md`:** slim down to call `get_milestones(id="<quest>")` and require `status == "done"` (zero shell CLI / JSON snapshot instructions).
- **`skill-library/README.md` (L81–85):** update `critic-check` row (delegates to `get_milestones`, no `critic/verify_milestone.py`), player shell-allow description, and packages/smokes list.
- **`pm/skills/start-factorio-session/SKILL.md` (L33):** update target IDs source from `goal-stack/milestones.py` → `factorio-mcp/mcp_milestones.py` / `get_milestones`, and replace legacy examples (`red-science-automated`, `logistic-science-automated`) with real square-1 IDs (`red-science-scaled`, `green-science-scaled`).

### 4. Directory Retirement, Smoke & CI
- **Delete `goal-stack/`** (`milestones.py`, `api.py`, `README.md`, tests, etc.).
- **Delete `critic/`** (`predicates.py`, `automation.py`, `midgame.py`, `nauvis_exit.py`, `verify_milestone.py`, `README.md`, tests, etc.).
- **`.github/workflows/ci.yml`:** remove the `goal-stack offline suites` (L30–31) and `critic offline suites` (L33–34) steps (`factorio-mcp` + `run-monitor` offline suites cover `factorio-mcp/mcp_milestones.py` and `get_milestones`).
- **`factorio-mcp/smoke_goal_critic.py` + `factorio-mcp/test_smoke_goal_critic.py`:** update **both together** — repoint `smoke_goal_critic.py` + `test_smoke_goal_critic.py` to `get_milestones` (or remove both cleanly if superseded by `live_tests/test_live_core.py`, updating `player/README.md` / `factorio-mcp/README.md` references) so `python3 -m unittest discover -s factorio-mcp` passes cleanly.

### 5. Docs
- **`README.md` (root, L19):** update component table (remove `goal-stack/` + `critic/` row; note `factorio-mcp/` owns `get_milestones`).
- **`docs/operations.md` (L75, L85):** remove `goal-stack` and `critic` from the Offline CI suite list.
- **`docs/milestones.md`:** document the square-1 quest DAG (`factorio-mcp/mcp_milestones.py`), `#818` produced+consumed science checks, and `get_milestones` MCP tool (replacing legacy `goal-stack/` + `critic/` references).
- **`docs/architecture.md`:** update the repo component table (remove `goal-stack/` and `critic/` rows; note `factorio-mcp/` owns `get_milestones`).
- **`docs/roadmap.md` (L20):** **keep as-is** (historical phase-map prose).
- **`docs/staging-retire-goal-stack-critic.md` + `docs/memory.md`:** stage consolidation + `#817` subsumption for PM backport.

## Scope

### In scope
- Delete `goal-stack/` and `critic/` directories.
- `.github/workflows/ci.yml` — remove `goal-stack` and `critic` test steps.
- `run-monitor/{collector.py,serve.py,README.md,test_run_monitor.py,test_history.py}`.
- `factorio-api/compose/{docker-compose.yml,README.md}` + `factorio-api/test_compose_wiring.py`.
- `player/{instructions.md,opencode.jsonc,README.md}`, `qa/{instructions.md,opencode.jsonc,README.md}`, `.opencode/agents/qa.md`.
- `skill-library/{goal-stack/SKILL.md,critic-check/SKILL.md,README.md}`, `pm/skills/start-factorio-session/SKILL.md`.
- `factorio-mcp/{smoke_goal_critic.py,test_smoke_goal_critic.py,README.md,test_offline.py}` (update any offline guards referencing `verify_milestone.py` / `goal-stack/` / `critic/`).
- `README.md`, `docs/{milestones.md,architecture.md,operations.md,staging-retire-goal-stack-critic.md,memory.md}`.

### Out of scope
- Any changes to `factorio-mcp/mcp_milestones.py`, `milestone_snapshot.lua`, or `get_milestones` runtime behavior (shipped in `#813` / `#853`).
- Editing historical `docs/plans/*.md` or `docs/roadmap.md` L20 historical prose.
- Mod or MCP version bumps (no mod/MCP runtime behavior changes in this cleanup PR).

## Acceptance & Verification

1. **Offline CI green** ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — **all** remaining suites pass (`factorio-mcp`, `world-state`, `run-monitor`, `factorio-api` incl. `test_compose_wiring.py`, lint) with `goal-stack/` and `critic/` deleted.
2. **Stale-reference grep:** `rg 'verify_milestone\.py|goal-stack/milestones|critic/predicates|../../goal-stack|../../critic' player/ qa/ .opencode/ .github/ run-monitor/ factorio-api/ factorio-mcp/ skill-library/ pm/` returns zero matches.
3. **PR-size gate:** expected churn ~3,500–3,900 lines (mostly deletions: 3,148 lines from `goal-stack/` + `critic/`); **consultant admin-merge override** authorized (2026-12-15, precedent `#832`).
4. **Post-merge PM cleanup:** close [#817](https://github.com/s1rlon/factogent/issues/817) as subsumed.

## Risks & Notes

- **`run-monitor/` snapshot shape:** confirm `run-monitor/collector.py` can call `factogent.milestone_snapshot` (from `#813`) over its existing read-only RCON connection and pass directly into `mcp_milestones.evaluate_snapshot` — cleaner and faster than its legacy multi-call collector.
- **Keep `goal-stack` and `critic-check` skill IDs:** keeping the two slimmed-down skills in `skill-library/` avoids breaking any existing prompt or OpenCode config referencing them while routing 100% of milestone queries to `get_milestones`.
