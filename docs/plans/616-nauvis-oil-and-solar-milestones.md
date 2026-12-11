# Plan: Nauvis oil and solar milestones (`solar-power-placed`, `crude-oil-found`, `petroleum-gas-refined`)

**GitHub issue:** [#616](https://github.com/s1rlon/factogent/issues/616)  
**After merge:** #607 @ `689d99e`  
**Full ladder:** [`docs/milestones.md`](../milestones.md)

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with Red+Green-science Nauvis milestones for **solar power** (`solar-power-placed`), **crude oil discovery** (`crude-oil-found`), and **petroleum gas refining** (`petroleum-gas-refined`), interleaved by Factorio 2.1 tech-unlock order after `steel-smelting-online` and before `chemical-science-automated`, while keeping all existing shipped string IDs unchanged. **Agents do not merge.**

## In scope

- Insert three milestones into `goal-stack/milestones.py` right after `steel-smelting-online` and before `chemical-science-automated` (preserving all 21 existing string IDs; updating the top comment to reflect tech-unlock ordering with stable string IDs per consultant direction on 2026-12-11):
  1. `solar-power-placed`
  2. `crude-oil-found`
  3. `petroleum-gas-refined`
- Add three live-MCP predicates in `critic/midgame.py` (wired into `critic/predicates.py` and `critic/__init__.py`):
  - **`solar-power-placed`:** player-force non-ghost `solar-panel` + player-force non-ghost electric pole (`POLES`) via `observe` / `observe_counts`. Rejects ghosts and enemy/neutral entities.
  - **`crude-oil-found`:** live `crude-oil` resource patch visible via `observe` (`entities` / `resources`) or `observe_counts` (`crude-oil >= 1`). Rejects empty/unrelated snapshots.
  - **`petroleum-gas-refined`:** player-force non-ghost `pumpjack` + player-force non-ghost `oil-refinery` with live `petroleum-gas` (`amount > 0`) in `fluidboxes` **or** refinery `status == "working"` via `observe` / `observe_counts`. Rejects ghosts, wrong force, and dry/unconnected refineries (`no_ingredients` / `no_power` with empty fluidboxes).
- Update offline tests in `goal-stack/test_goal_stack.py` (expected ordered IDs, `next_after`, `get_milestone`, total count 24), `critic/test_critic.py` (positive + negative fixtures for all 3 predicates), and `factorio-mcp/test_smoke_goal_critic.py` if milestone counts/IDs are asserted.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/milestones.md`, and `docs/staging-play-milestone-ladder.md` (note stable string IDs ordered by tech-unlock path).
- **Why one PR:** pure Python curriculum + 3 small predicates + offline unit tests + docs; expected ≪ 300 lines net.

## Out of scope

- Uranium and nuclear milestones ([#617](https://github.com/s1rlon/factogent/issues/617)).
- Adding a `surface` metadata field to `Milestone` (defer to a small follow-up if needed, so this PR stays focused).
- Renaming any existing shipped milestone string IDs.
- New MCP verbs or `factorio-api` mod changes.
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `oil-processing-basics`, `fluid-pipe-networks`, `power-poles-and-steam`, and `coordinates-and-terrain` are already shipped under `skill-library/`. Solar panel placement uses standard `place` + pole coverage already covered by `power-poles-and-steam` (how-only; no strategy/curriculum lists in how-skills).
- **SI `critic-check` / `goal-stack` (required):** add `solar-power-placed`, `crude-oil-found`, and `petroleum-gas-refined` rows to `skill-library/critic-check/SKILL.md` and refresh `skill-library/goal-stack/SKILL.md` if it lists milestone order.

## Steps

1. Wait until PM schedules `#616` (`active-plan`) and auditor posts **`Plan signoff: SIGNOFF`**.
2. Insert `solar-power-placed`, `crude-oil-found`, and `petroleum-gas-refined` into `goal-stack/milestones.py` after `steel-smelting-online` (before `chemical-science-automated`) and update `goal-stack/test_goal_stack.py`.
3. Implement `check_solar_power_placed`, `check_crude_oil_found`, and `check_petroleum_gas_refined` in `critic/midgame.py`, wire them into `critic/predicates.py` and `critic/__init__.py`, and add positive + negative fixture tests in `critic/test_critic.py`.
4. Update `skill-library/critic-check/SKILL.md`, `skill-library/goal-stack/SKILL.md` (if needed), `goal-stack/README.md`, `critic/README.md`, `docs/milestones.md`, and `docs/staging-play-milestone-ladder.md`.
5. Confirm Offline CI green (`.github/workflows/ci.yml`) and open a small `feat(goal-stack):` PR referencing `#616`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#616`.
- [ ] `goal-stack/milestones.py` inserts `solar-power-placed`, `crude-oil-found`, and `petroleum-gas-refined` after `steel-smelting-online` without renaming any shipped string IDs.
- [ ] All 3 critic predicates read live MCP JSON only (never achievements, never memory-as-pass) and reject ghosts, wrong-force entities, and dry/unconnected oil refineries.
- [ ] SI `critic-check` updated; mechanical how-skills stay how-only; docs synced; Offline CI green; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **`solar-power-placed` pole check:** checking `solar-panel` + any player-force electric pole (`POLES`) matches the existing `steam-power-online` convention without requiring a new electric-network topology MCP read.
- **Interleaving before `chemical-science-automated`:** `goal-stack` `current()` and `next_after()` now surface oil/solar before blue science, matching real Factorio tech-unlock order. Any existing test asserting `next_after("steel-smelting-online") == "chemical-science-automated"` is updated in step 2.
