# Plan: Tier 5e Space Age endgame play milestones (fusion power and victory)

**GitHub issue:** [#463](https://github.com/s1rlon/factogent/issues/463)  
**Prerequisite:** Per-planet Slices 5a–5d ([#509](https://github.com/s1rlon/factogent/issues/509) Vulcanus, [#510](https://github.com/s1rlon/factogent/issues/510) Fulgora, [#511](https://github.com/s1rlon/factogent/issues/511) Gleba, [#512](https://github.com/s1rlon/factogent/issues/512) Aquilo), multi-surface player topology ([#193](https://github.com/s1rlon/factogent/issues/193)), interplanetary space-platform transport MCP, and a live victory/location field on `get_state`. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) after Aquilo (`cryogenic-science-automated`) through final **Space Age completion**: **`fusion-power-online`** (`fusion-reactor` + `fusion-generator` operating for endgame platform power) and **`victory`** (endgame space platform reaching the Solar System Edge — verified strictly from live game state, never achievements). **Agents do not merge.**

## In scope

- Append `fusion-power-online` and `victory` to `goal-stack/milestones.py` (append-only).
- Add a focused `critic/endgame.py` module (wired into `critic/predicates.py`):
  - **`fusion-power-online`:** player-force non-ghost `fusion-reactor` (`status != "no_fuel"`, `working` or non-empty `fluidboxes` / `fusion-power-cell` fuel) + player-force non-ghost `fusion-generator` (`working` or non-empty `fluidboxes`).
  - **`victory`:** live game-state win signal from Factorio MCP (space platform location / Solar System Edge arrival or force victory flag exposed by `get_state` — **never** achievements).
- Offline positive + anti-cheat negative fixture tests in `goal-stack/`, `critic/`, and `factorio-mcp/test_smoke_goal_critic.py`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + `critic/endgame.py` + tests + docs; expected ≪ 300 lines net.

## Out of scope

- Per-planet milestones (split into #509 Vulcanus, #510 Fulgora, #511 Gleba, #512 Aquilo).
- Multi-surface agent architecture (`#193`), interplanetary platform navigation MCP, and adding the live win-state field to `get_state` (prerequisite MCP slices).
- Using Factorio achievements for win detection (forbidden by `AGENTS.md` / `docs/architecture.md`).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` for this curriculum/critic PR — `space-platform-basics` and planet-unique skills are already shipped; prerequisite MCP PRs update how-skills when platform-routing verbs land.
- **SI `critic-check` (required):** add `fusion-power-online` and `victory` verification rows to `skill-library/critic-check/SKILL.md` (and refresh `skill-library/goal-stack/SKILL.md` pointer).

## Steps

1. Wait until `#509`–`#512`, `#193`, and the live win-state field on `get_state` land on `main`; freeze the exact `victory` key here if needed, then obtain auditor **`Plan signoff: SIGNOFF`**.
2. Append `fusion-power-online` and `victory` to `goal-stack/milestones.py` + tests.
3. Implement live-MCP predicates in `critic/endgame.py`, wire `critic/predicates.py` / `critic/__init__.py`, and add positive + negative tests (including rejecting dry/unfueled reactors and achievement-only signals).
4. Update SI `critic-check` / `goal-stack`, `test_smoke_goal_critic.py`, READMEs, `docs/architecture.md`, and `docs/milestones.md`.
5. Run all Offline CI suites and open a small `feat(goal-stack):` PR referencing `#463`; different-agent review; consultant merges.

## Done when

- [ ] `#509`–`#512`, `#193`, and required live win-state MCP read are on `main`, and auditor **`Plan signoff: SIGNOFF`** is recorded for `#463`.
- [ ] `goal-stack/` reaches `victory` (Solar System Edge) without renumbering prior milestones.
- [ ] `critic/endgame.py` verifies both milestones from live MCP JSON only — never achievements.
- [ ] SI `critic-check` updated; how-skills untouched; Offline CI green; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **Live win-state field:** `get_state` does not yet expose Space Age platform location / Solar System Edge arrival; add that read-only field in a prerequisite MCP slice before implementing `victory`.
- **Optional post-victory bonus:** `promethium-science-pack` (post-edge infinite research) is intentionally excluded from `victory` and can be added later as an optional bonus milestone if desired.
