# Plan: Tier 5a Vulcanus play milestones (foundry, tungsten, metallurgic science)

**GitHub issue:** [#509](https://github.com/s1rlon/factogent/issues/509)  
**Prerequisite:** Tier 4 ([#464](https://github.com/s1rlon/factogent/issues/464)) merged; multi-surface player topology ([#193](https://github.com/s1rlon/factogent/issues/193)) and interplanetary platform transport MCP for live play. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with three Vulcanus-specific milestones following the per-planet **Crafter → End Resource → Science Pack** structure: **`vulcanus-foundry-online`**, **`vulcanus-tungsten-online`**, and **`metallurgic-science-automated`**. **Agents do not merge.**

## In scope

- Append `vulcanus-foundry-online`, `vulcanus-tungsten-online`, and `metallurgic-science-automated` to `goal-stack/milestones.py` (append-only).
- Add focused `critic/vulcanus.py` (or `critic/planets.py` if shared planet helpers stay compact; wired into `critic/predicates.py`):
  - **`vulcanus-foundry-online`:** player-force non-ghost `foundry` (`status` not in `("no_recipe", "no_power")`, `working`/`full_output` or non-empty `output` / molten fluidbox) + lava `offshore-pump` (nested `fluidboxes` with `name == "lava"` / `working` status).
  - **`vulcanus-tungsten-online`:** player-force non-ghost `big-mining-drill` (`status != "no_power"`) + `tungsten-plate` or `tungsten-carbide` (`count >= 1`) in machine/chest `output` via `get_entity_inventory` (never character hand inventory).
  - **`metallurgic-science-automated`:** `metallurgic-science-pack` (`count >= 1`) in `lab` `input` / machine or chest `output`, **or** metallurgic-pack tech active/researched via `pack_research_active_or_done`.
- Offline positive + anti-cheat negative fixture tests in `goal-stack/`, `critic/`, and `factorio-mcp/test_smoke_goal_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + predicates + tests + docs; expected ≪ 350 lines net.

## Out of scope

- Fulgora (#510), Gleba (#511), Aquilo (#512), Endgame (#463); multi-surface MCP (#193).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `vulcanus-unique-properties` is already shipped; do not add strategy/curriculum lists to how-skills.
- **SI `critic-check` (required):** add the three Vulcanus verification rows to `skill-library/critic-check/SKILL.md` (and refresh `skill-library/goal-stack/SKILL.md` pointer).

## Steps

1. Wait until PM retargets `active-plan` to `#509` and auditor posts **`Plan signoff: SIGNOFF`**.
2. Append the three Vulcanus milestones to `goal-stack/milestones.py` + tests.
3. Implement live-MCP predicates, wire `critic/predicates.py` / `critic/__init__.py`, and add positive + negative tests.
4. Update SI `critic-check` / `goal-stack`, `test_smoke_goal_critic.py`, READMEs, and `docs/milestones.md`.
5. Run all Offline CI suites and open a small `feat(goal-stack):` PR referencing `#509`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#509`.
- [ ] `goal-stack/` appends all 3 Vulcanus IDs without renumbering prior milestones.
- [ ] Critic predicates use live MCP JSON only (never achievements) and reject ghosts, wrong force, unpowered/dry foundries, and hand-only tungsten or science packs.
- [ ] SI `critic-check` updated; how-skills untouched; Offline CI green; PR ≪ 500 lines net.

## Risks / open questions

- **Multi-surface snapshots (`#193`):** callers evaluating Vulcanus milestones must pass `surface="vulcanus"` `observe` snapshots for `foundry`/`big-mining-drill` and Nauvis `lab` / `get_research` snapshots for `metallurgic-science-automated`.
