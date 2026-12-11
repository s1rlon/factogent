# Plan: Tier 4b late-Nauvis science milestones (production and utility science)

**GitHub issue:** [#514](https://github.com/s1rlon/factogent/issues/514)  
**Prerequisite:** Tier 4 ([#464](https://github.com/s1rlon/factogent/issues/464)) merged on `main`. Not required to launch the first rocket off Nauvis, but required before Aquilo ([#512](https://github.com/s1rlon/factogent/issues/512)) and for late-game logistics/power techs. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with automated **Purple (`production-science-automated`)** and **Yellow (`utility-science-automated`)** science milestones using existing live-MCP read tools (`observe`, `observe_counts`, `get_entity_inventory`, `get_research`). **Agents do not merge.**

## In scope

- Append `production-science-automated` and `utility-science-automated` to `goal-stack/milestones.py` (append-only).
- Add live-MCP predicates in `critic/nauvis_exit.py` (or a small shared helper wired into `critic/predicates.py` and `critic/__init__.py`):
  - **`production-science-automated`:** player-force non-ghost configured assembling machine (`status` not in `("no_recipe", "no_power")`) + transport belt + inserter + powered `lab` (`status != "no_power"`) + live `production-science-pack` proof (`production-science-pack` in `lab` `input` or assembler `output` via `get_entity_inventory`, **or** purple-pack tech active/researched via `pack_research_active_or_done`). Rejects hand-craft-only character packs, non-purple tech progress, ghosts, and unpowered/unconfigured machines.
  - **`utility-science-automated`:** same live-MCP factory structure + live `utility-science-pack` proof (`utility-science-pack` in `lab` `input` or assembler `output`, **or** yellow-pack tech active/researched via `pack_research_active_or_done`). Rejects hand-craft-only character packs, non-yellow tech progress, ghosts, and unpowered/unconfigured machines.
- Offline positive + anti-cheat negative fixture tests in `goal-stack/test_goal_stack.py`, `critic/test_critic.py`, and `factorio-mcp/test_smoke_goal_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + 2 predicates + tests + docs; expected ≪ 250 lines net.

## Out of scope

- Post-Nauvis planet Slices 5a–5e ([#509](https://github.com/s1rlon/factogent/issues/509)–[#512](https://github.com/s1rlon/factogent/issues/512), [#463](https://github.com/s1rlon/factogent/issues/463)).
- Military science (`military-science-pack` — optional/combat-scoped under `#97`).
- New MCP tools (`#505` observe recipe exposure).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `science-pack-crafting`, `advanced-crafting-intermediates`, `concrete-and-engines`, `steel-and-furnaces`, `belt-lanes-and-splitters`, `inserter-mechanics`, `machine-to-machine-feed`, and `lab-research-automation` are already shipped; do not add strategy/curriculum lists to how-skills.
- **SI `critic-check` (required):** add `production-science-automated` and `utility-science-automated` verification rows to `skill-library/critic-check/SKILL.md` (and refresh `skill-library/goal-stack/SKILL.md` pointer).

## Steps

1. Wait until PM retargets `active-plan` to `#514` and auditor posts **`Plan signoff: SIGNOFF`**.
2. Append `production-science-automated` and `utility-science-automated` to `goal-stack/milestones.py` + tests.
3. Implement both live-MCP predicates, wire `critic/predicates.py` / `critic/__init__.py`, and add positive + negative tests.
4. Update SI `critic-check` / `goal-stack`, `test_smoke_goal_critic.py`, READMEs, `docs/architecture.md`, and `docs/milestones.md`.
5. Run all Offline CI suites and open a small `feat(goal-stack):` PR referencing `#514`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#514`.
- [ ] `goal-stack/` appends both IDs without renumbering prior milestones.
- [ ] Critic predicates use live MCP JSON only (never achievements) and reject ghosts, wrong force, unconfigured/unpowered machines, wrong-color tech progress, and hand-only packs.
- [ ] SI `critic-check` updated; how-skills untouched; Offline CI green; PR ≪ 500 lines net.

## Risks / open questions

- **Exact recipe assertion (`#505`):** if `#505` exposes assembling-machine `recipe` on `observe` before `#514` starts, tighten both predicates to assert `recipe == "production-science-pack"` / `"utility-science-pack"` directly on the assembler; otherwise keep the `status` + `get_entity_inventory` / `pack_research_active_or_done` contract above.
