# Plan: Tier 5b Fulgora play milestones (EM plant, superconductor, electromagnetic science)

**GitHub issue:** [#510](https://github.com/s1rlon/factogent/issues/510)  
**Prerequisite:** Tier 4 ([#464](https://github.com/s1rlon/factogent/issues/464)) merged; multi-surface player topology ([#193](https://github.com/s1rlon/factogent/issues/193)) and interplanetary platform transport MCP for live play. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with three Fulgora-specific milestones following the per-planet **Crafter → End Resource → Science Pack** structure: **`fulgora-em-plant-online`**, **`fulgora-superconductor-online`**, and **`electromagnetic-science-automated`**. **Agents do not merge.**

## In scope

- Append `fulgora-em-plant-online`, `fulgora-superconductor-online`, and `electromagnetic-science-automated` to `goal-stack/milestones.py` (append-only).
- Add live-MCP predicates in `critic/fulgora.py` (or shared `critic/planets.py`; wired into `critic/predicates.py`):
  - **`fulgora-em-plant-online`:** player-force non-ghost `electromagnetic-plant` (`status` not in `("no_recipe", "no_power")`, `working`/`full_output` or non-empty `output`) + `recycler` + lightning attractor (`lightning-rod` or `lightning-collector`).
  - **`fulgora-superconductor-online`:** active `electromagnetic-plant` or `recycler` + **`superconductor` or `supercapacitor`** (`count >= 1`) in a machine or chest `output` via `get_entity_inventory` (`holmium-plate` is diagnostic-only and alone does **not** pass; never character hand inventory).
  - **`electromagnetic-science-automated`:** `electromagnetic-science-pack` (`count >= 1`) in `lab` `input` / machine or chest `output`, **or** EM-pack tech active/researched via `pack_research_active_or_done`.
- Offline positive + anti-cheat negative fixture tests in `goal-stack/`, `critic/`, and `factorio-mcp/test_smoke_goal_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + predicates + tests + docs; expected ≪ 350 lines net.

## Out of scope

- Vulcanus (#509), Gleba (#511), Aquilo (#512), Endgame (#463); multi-surface MCP (#193).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `fulgora-unique-properties` is already shipped; do not add strategy/curriculum lists to how-skills.
- **SI `critic-check` (required):** add the three Fulgora verification rows to `skill-library/critic-check/SKILL.md` (and refresh `skill-library/goal-stack/SKILL.md` pointer).

## Steps

1. Wait until PM retargets `active-plan` to `#510` and auditor posts **`Plan signoff: SIGNOFF`**.
2. Append the three Fulgora milestones to `goal-stack/milestones.py` + tests.
3. Implement live-MCP predicates, wire `critic/predicates.py` / `critic/__init__.py`, and add positive + negative tests.
4. Update SI `critic-check` / `goal-stack`, `test_smoke_goal_critic.py`, READMEs, and `docs/milestones.md`.
5. Run all Offline CI suites and open a small `feat(goal-stack):` PR referencing `#510`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#510`.
- [ ] `goal-stack/` appends all 3 Fulgora IDs without renumbering prior milestones.
- [ ] Critic predicates use live MCP JSON only (never achievements) and reject ghosts, wrong force, unpowered EM plants, missing attractors/recyclers, `holmium-plate`-only outputs without `superconductor`/`supercapacitor`, and hand-only superconductors or packs.
- [ ] SI `critic-check` updated; how-skills untouched; Offline CI green; PR ≪ 500 lines net.

## Risks / open questions

- **Multi-surface snapshots (`#193`):** callers evaluating Fulgora milestones pass `surface="fulgora"` `observe` snapshots for EM plants/recyclers/attractors and Nauvis `lab` / `get_research` snapshots for `electromagnetic-science-automated`.
