# Plan: Retire `goal-stack/` and `critic/` and migrate `player/`, `qa/`, skills, and CI to `get_milestones` MCP tool

**GitHub issue:** [#814](https://github.com/s1rlon/factogent/issues/814)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P2, parallel` — **depends on [#813](https://github.com/s1rlon/factogent/issues/813)** (PR [#815](https://github.com/s1rlon/factogent/pull/815), which ships `factorio-mcp/milestones.py`, `milestone_snapshot.lua`, and the `get_milestones` MCP tool). Implement right after `#813` merges to `main`.

## Goal

Finish consolidating milestones into `factorio-mcp/` by switching all harnesses, skills, docs, and CI to **`get_milestones`** and cleanly deleting the retired `goal-stack/` and `critic/` subdirectories (net-negative deletion PR!):

1. **`player/` and `qa/` use `get_milestones` directly** — no manual multi-tool JSON snapshot stitching and no shelling out to `python3 critic/verify_milestone.py`.
2. **Drop `critic/verify_milestone.py` shell allowlists** from `player/opencode.jsonc` and `qa/opencode.jsonc` (smaller shell attack surface).
3. **Delete `goal-stack/` and `critic/` directories** and remove their legacy unittest steps from `.github/workflows/ci.yml` (`factorio-mcp/test_offline.py` now tests `factorio-mcp/milestones.py` and `get_milestones`).
4. **Update `docs/milestones.md`, `docs/architecture.md`, and skills** so the repo has one clean source of truth.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. Player & QA harnesses
- **`player/instructions.md`:** point progression & self-check at MCP tool **`get_milestones`** (`filter="available"` for what's next, `id="<quest>"` for `missing[]` / verification, `path_to="<quest>"` for planning).
- **`qa/instructions.md` & `qa/README.md`:**
  - `milestone-run` critic gate now requires calling **`get_milestones(id=target_milestone)`** (or `get_milestones(path_to=target_milestone)`) and observing **`status == "done"`** (unknown ID returns `isError: "unknown milestone"` — fail closed preserved!).
  - Update example milestone IDs in timing log format to the square-1 IDs (`spawn`, `mine-iron`, `steam-power`, `red-science`, …).
- **`player/opencode.jsonc` & `qa/opencode.jsonc`:** remove the `python3 critic/verify_milestone.py *` and `python3 ../critic/verify_milestone.py *` shell allowlist rules.

### 2. SI Skills (`skill-library/`)
- **`skill-library/goal-stack/SKILL.md`:** slim down to call `get_milestones(filter="available")` / `get_milestones(path_to=...)` and compose the returned `skills[]` (how-skills).
- **`skill-library/critic-check/SKILL.md`:** slim down to call `get_milestones(id="<quest>")` and require `status == "done"` (zero shell CLI / JSON snapshot instructions).
- *(Keep both skill names intact so existing allowlists / prompts that mention `goal-stack` or `critic-check` keep working seamlessly, just delegating cleanly to `get_milestones`.)*

### 3. Directory retirement & CI
- **Delete `goal-stack/`** (`milestones.py`, `README.md`, tests, etc.).
- **Delete `critic/`** (`predicates.py`, `automation.py`, `midgame.py`, `nauvis_exit.py`, `verify_milestone.py`, `README.md`, tests, etc.).
- **`.github/workflows/ci.yml`:** remove the `goal-stack offline suites` (lines 30–31) and `critic offline suites` (lines 33–34) steps; `factorio-mcp` offline suites cover `factorio-mcp/milestones.py` and `get_milestones`.
- **`factorio-mcp/smoke_goal_critic.py`:** repoint to `get_milestones` (or remove if superseded by `test_live.py`, checking all references in `player/README.md` / `factorio-mcp/README.md`).

### 4. Docs
- **`docs/milestones.md`:** document the square-1 quest DAG (`factorio-mcp/milestones.py`), declarative `production_stats` + placed-entity checks, and `get_milestones` MCP tool (replacing legacy `goal-stack/` + `critic/` references).
- **`docs/architecture.md`:** update the repo component table (remove `goal-stack/` and `critic/` rows; note `factorio-mcp/` owns `get_milestones`).
- **`docs/staging-retire-goal-stack-critic.md` + `docs/memory.md`:** stage the consolidation decision for PM backport.

## Scope

### In scope
- Delete `goal-stack/` and `critic/` directories.
- `.github/workflows/ci.yml` — remove `goal-stack` and `critic` test steps.
- `player/instructions.md`, `player/opencode.jsonc`, `player/README.md`.
- `qa/instructions.md`, `qa/opencode.jsonc`, `qa/README.md`.
- `skill-library/goal-stack/SKILL.md`, `skill-library/critic-check/SKILL.md`.
- `factorio-mcp/smoke_goal_critic.py` (repoint or remove) + `factorio-mcp/README.md`.
- `docs/milestones.md`, `docs/architecture.md`, `docs/staging-retire-goal-stack-critic.md`, `docs/memory.md`.
- Any offline tests in `factorio-mcp/test_offline.py` asserting `verify_milestone.py` allowlists or `goal-stack/`/`critic/` files — update cleanly.

### Out of scope
- Any changes to `factorio-mcp/milestones.py`, `milestone_snapshot.lua`, or `get_milestones` behavior (shipped in `#813`).
- Editing historical `docs/plans/*.md` files.
- Mod or MCP version bumps (no mod/MCP runtime behavior changes in this cleanup PR).

## Acceptance & Verification

1. **Offline CI green** ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — all remaining suites pass with `goal-stack/` and `critic/` deleted.
2. **Stale-reference grep:** `rg 'verify_milestone\.py|goal-stack/milestones|critic/predicates' player/ qa/ skill-library/ .github/ factorio-mcp/` returns zero matches.
3. **PR-size gate:** net lines strictly negative (large deletion of retired `goal-stack/` + `critic/` files; small clean edits to docs/instructions/CI).

## Risks & Notes

- **PR-size gate check:** verify how CI's PR-size gate counts deletions vs net additions (`git diff --stat` / lines added vs removed). If the gate counts total changed lines (`added + removed`), verify total lines stay under the threshold or check `.github/workflows/ci.yml` before deleting.
- **Keep `goal-stack` and `critic-check` skill IDs:** keeping the two slimmed-down skills in `skill-library/` avoids breaking any existing prompt or OpenCode config referencing them while still routing 100% of milestone queries to `get_milestones`.
