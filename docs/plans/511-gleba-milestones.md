# Plan: Tier 5c Gleba play milestones (biochamber, carbon fiber, agricultural science)

**GitHub issue:** [#511](https://github.com/s1rlon/factogent/issues/511)  
**Prerequisite:** Tier 4 ([#464](https://github.com/s1rlon/factogent/issues/464)) merged; multi-surface player topology ([#193](https://github.com/s1rlon/factogent/issues/193)) and interplanetary platform transport MCP for live play. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with three Gleba-specific milestones following the per-planet **Crafter → End Resource → Science Pack** structure: **`gleba-biochamber-online`**, **`gleba-carbon-fiber-online`**, and **`agricultural-science-automated`**. **Agents do not merge.**

## In scope

- Append `gleba-biochamber-online`, `gleba-carbon-fiber-online`, and `agricultural-science-automated` to `goal-stack/milestones.py` (append-only).
- Add live-MCP predicates in `critic/gleba.py` (or shared `critic/planets.py`; wired into `critic/predicates.py`):
  - **`gleba-biochamber-online`:** player-force non-ghost `biochamber` (`status` not in `("no_recipe", "no_fuel")`, `working`/`full_output` or non-empty `output` with `nutrients` fuel hint) + player-force `agricultural-tower`.
  - **`gleba-carbon-fiber-online`:** active `biochamber` (or configured assembling machine) + **`carbon-fiber`** (`count >= 1`) in machine/chest `output` via `get_entity_inventory` (`bioflux` is diagnostic-only and alone does **not** pass; never character hand inventory).
  - **`agricultural-science-automated`:** `agricultural-science-pack` (`count >= 1`) in `lab` `input` / machine or chest `output`, **or** agricultural-pack tech active/researched via `pack_research_active_or_done`.
- Offline positive + anti-cheat negative fixture tests in `goal-stack/`, `critic/`, and `factorio-mcp/test_smoke_goal_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + predicates + tests + docs; expected ≪ 350 lines net.

## Out of scope

- Vulcanus (#509), Fulgora (#510), Aquilo (#512), Endgame (#463); multi-surface MCP (#193); freshness-% MCP reads (not exposed).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `gleba-unique-properties` is already shipped; do not add strategy/curriculum lists to how-skills.
- **SI `critic-check` (required):** add the three Gleba verification rows to `skill-library/critic-check/SKILL.md` (and refresh `skill-library/goal-stack/SKILL.md` pointer).

## Steps

1. Wait until PM retargets `active-plan` to `#511` and auditor posts **`Plan signoff: SIGNOFF`**.
2. Append the three Gleba milestones to `goal-stack/milestones.py` + tests.
3. Implement live-MCP predicates, wire `critic/predicates.py` / `critic/__init__.py`, and add positive + negative tests.
4. Update SI `critic-check` / `goal-stack`, `test_smoke_goal_critic.py`, READMEs, and `docs/milestones.md`.
5. Run all Offline CI suites and open a small `feat(goal-stack):` PR referencing `#511`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#511`.
- [ ] `goal-stack/` appends all 3 Gleba IDs without renumbering prior milestones.
- [ ] Critic predicates use live MCP JSON only (never achievements) and reject ghosts, wrong force, unfueled/unconfigured biochambers, missing agricultural towers, `bioflux`-only outputs without `carbon-fiber`, and hand-only carbon fiber or packs.
- [ ] SI `critic-check` updated; how-skills untouched; Offline CI green; PR ≪ 500 lines net.

## Risks / open questions

- **Spoilage & freshness:** MCP does not expose freshness-% (`gleba-unique-properties`); `agricultural-science-automated` verifies non-spoiled `agricultural-science-pack` items or live research progress (spoiled stacks become `spoilage` and fail closed).
