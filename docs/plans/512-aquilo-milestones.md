# Plan: Tier 5d Aquilo play milestones (cryogenic plant, quantum processor, cryogenic science)

**GitHub issue:** [#512](https://github.com/s1rlon/factogent/issues/512)  
**Prerequisite:** Late-Nauvis purple/yellow science ([#514](https://github.com/s1rlon/factogent/issues/514)) and inner-planet Slices 5a–5c ([#509](https://github.com/s1rlon/factogent/issues/509), [#510](https://github.com/s1rlon/factogent/issues/510), [#511](https://github.com/s1rlon/factogent/issues/511)), multi-surface player topology ([#193](https://github.com/s1rlon/factogent/issues/193)), interplanetary platform transport MCP, and tile/ice-platform placement MCP (Aquilo insulation). Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with three Aquilo-specific milestones following the per-planet **Crafter → End Resource → Science Pack** structure: **`aquilo-cryogenic-plant-online`**, **`aquilo-quantum-processor-online`**, and **`cryogenic-science-automated`**. **Agents do not merge.**

## In scope

- Append `aquilo-cryogenic-plant-online`, `aquilo-quantum-processor-online`, and `cryogenic-science-automated` to `goal-stack/milestones.py` (append-only).
- Add live-MCP predicates in `critic/aquilo.py` (or shared `critic/space_age.py`; wired into `critic/predicates.py`):
  - **`aquilo-cryogenic-plant-online`:** player-force non-ghost `cryogenic-plant` thawed and active (`status` not in `("frozen", "no_recipe", "no_power")`, `working`/`full_output` or non-empty `output`/fluidbox) + heat source (`heating-tower` or `nuclear-reactor`) + `heat-pipe`.
  - **`aquilo-quantum-processor-online`:** thawed active `cryogenic-plant` (or electromagnetic/assembling crafter) + **`quantum-processor`** (`count >= 1`) in machine/chest `output` via `get_entity_inventory` (`lithium-plate` is diagnostic-only and alone does **not** pass; never character hand inventory — proves 4-planet logistics).
  - **`cryogenic-science-automated`:** `cryogenic-science-pack` (`count >= 1`) in `lab` `input` / machine or chest `output`, **or** cryogenic-pack tech active/researched via `pack_research_active_or_done`.
- Offline positive + anti-cheat negative fixture tests in `goal-stack/`, `critic/`, and `factorio-mcp/test_smoke_goal_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + predicates + tests + docs; expected ≪ 350 lines net.

## Out of scope

- Inner planets (#509–#511), Endgame (#463), tile-place / multi-surface MCP (#193).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `aquilo-unique-properties` is already shipped; prerequisite tile-place MCP PRs update its tile-place gap note.
- **SI `critic-check` (required):** add the three Aquilo verification rows to `skill-library/critic-check/SKILL.md` (and refresh `skill-library/goal-stack/SKILL.md` pointer).

## Steps

1. Wait until PM retargets `active-plan` to `#512` and auditor posts **`Plan signoff: SIGNOFF`**.
2. Append the three Aquilo milestones to `goal-stack/milestones.py` + tests.
3. Implement live-MCP predicates, wire `critic/predicates.py` / `critic/__init__.py`, and add positive + negative tests (including rejecting `status == "frozen"`).
4. Update SI `critic-check` / `goal-stack`, `test_smoke_goal_critic.py`, READMEs, and `docs/milestones.md`.
5. Run all Offline CI suites and open a small `feat(goal-stack):` PR referencing `#512`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#512`.
- [ ] `goal-stack/` appends all 3 Aquilo IDs without renumbering prior milestones.
- [ ] Critic predicates use live MCP JSON only (never achievements) and reject `frozen` plants, missing heat sources/heat pipes, ghosts, wrong force, `lithium-plate`-only outputs without `quantum-processor`, and hand-only quantum processors or packs.
- [ ] SI `critic-check` updated; how-skills untouched; Offline CI green; PR ≪ 500 lines net.

## Risks / open questions

- **Heat temperature gap:** MCP does not expose °C heat readings (`aquilo-unique-properties`); `status != "frozen"` plus `heating-tower`/`nuclear-reactor` and `heat-pipe` presence is the honest live-MCP verify path.
