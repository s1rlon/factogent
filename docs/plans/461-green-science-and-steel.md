# Plan: Tier 2b play milestones (automated green science and steel smelting)

**GitHub issue:** [#461](https://github.com/s1rlon/factogent/issues/461)  
**Prerequisite:** [#459](https://github.com/s1rlon/factogent/issues/459) (`red-science-automated`) merged on `main`. Do not label `active-plan` until `#459` closes. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) after `red-science-automated` with **`logistic-science-automated`** and **`steel-smelting-online`**, proving the AI player can build multi-stage sub-factories (inserters + belts → green science alongside red science) and scale fuel/smelting to steel without starving earlier lines. **Agents do not merge.**

## In scope

- Append `logistic-science-automated` and `steel-smelting-online` to `goal-stack/milestones.py` (preserve all prior IDs).
- Add live-MCP predicates in `critic/automation.py` (wired into `critic/predicates.py`):
  - **`logistic-science-automated`:** player-force non-ghost assembling machines (configured, `status` not `no_recipe`/`no_power`) + belts + inserters + powered `lab` + live `logistic-science-pack` evidence (`logistic-science-pack` in assembler `output` or lab `input` via `get_entity_inventory`, or a green-pack tech progressing/researched via `get_research`). Reject hand-craft-only packs in character inventory and ghosts.
  - **`steel-smelting-online`:** player-force non-ghost `boiler` with automated inserter present (preventing hand-fuel blackout) + player-force furnace (`stone-furnace` / `steel-furnace` / `electric-furnace`) with `steel-plate` in furnace `output` (or `iron-plate` in `input` + active `working` status).
- Offline positive + anti-cheat negative unit tests in `goal-stack/test_goal_stack.py` and `critic/test_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, and `docs/milestones.md` shipped rows.
- **Why one PR:** pure Python curriculum + critic + tests + docs; expected ≪ 300 lines net.

## Out of scope

- Tier 3–5 milestones ([#462](https://github.com/s1rlon/factogent/issues/462), [#464](https://github.com/s1rlon/factogent/issues/464), [#463](https://github.com/s1rlon/factogent/issues/463)).
- New MCP tools (`#136` observe `recipe` / machine status enrichment).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `steel-and-furnaces`, `science-pack-crafting`, `belt-lanes-and-splitters`, `inserter-mechanics`, `machine-to-machine-feed`, and `power-poles-and-steam` are already shipped under `skill-library/`.
- **How-only boundary ([#451](https://github.com/s1rlon/factogent/issues/451)):** do not add strategy/curriculum lists to how-skills. Update `skill-library/critic-check/SKILL.md` predicate rows only if `#451` still keeps that table.

## Steps

1. Wait until `#459` merges, PM retargets `active-plan` to `#461`, and auditor posts **`Plan signoff: SIGNOFF`**.
2. Append `logistic-science-automated` and `steel-smelting-online` to `goal-stack/milestones.py` + tests.
3. Add both predicates to `critic/automation.py`, register in `critic/predicates.py`, and add positive + negative unit tests.
4. Update `goal-stack/README.md`, `critic/README.md`, and `docs/milestones.md`; run offline unittests.
5. Open a small `feat(goal-stack):` PR referencing `#461`; different-agent review; consultant merges.

## Done when

- [ ] `#459` merged and auditor **`Plan signoff: SIGNOFF`** recorded for `#461`.
- [ ] `goal-stack/` appends both IDs without renumbering prior milestones.
- [ ] `critic/` live-MCP predicates pass valid snapshots and reject ghosts, wrong force, unconfigured machines, and character-only hand-crafted packs/steel.
- [ ] Offline CI green; how-only skill boundary (`#451`) preserved; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **Exact recipe assertion:** if `#136` has exposed `recipe` on `observe` rows before `#461` starts, tighten `logistic-science-automated` to assert `recipe == "logistic-science-pack"` directly on the assembler; otherwise keep the `status` + `get_entity_inventory` / `get_research` contract above.
