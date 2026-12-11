# Plan: Tier 5 Space Age endgame play milestones (inner planets, Aquilo, victory)

**GitHub issue:** [#463](https://github.com/s1rlon/factogent/issues/463)  
**Prerequisite:** [#464](https://github.com/s1rlon/factogent/issues/464) (`space-science-online`) merged on `main`, plus multi-surface player topology ([#193](https://github.com/s1rlon/factogent/issues/193)), interplanetary space-platform transport MCP verbs, and tile/ice-platform placement MCP (Aquilo). Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) after Nauvis exit through the **Space Age north star**: **`inner-planets-exporting`** (Vulcanus, Fulgora, and Gleba exporting their unique science packs to Nauvis), **`cryogenic-science-online`** (Aquilo thermal outpost exporting cryogenic science), and **`victory`** (endgame space platform reaching the Solar System Edge — verified strictly from live game state, never achievements). **Agents do not merge.**

## In scope

- Append `inner-planets-exporting`, `cryogenic-science-online`, and `victory` to `goal-stack/milestones.py` (append-only; consider splitting per planet if live verification warrants one milestone per inner planet when `#193` lands).
- Add a focused `critic/space_age.py` module (wired into `critic/predicates.py`):
  - **`inner-planets-exporting`:** live surface-scoped `observe` / `get_entity_inventory` / `get_research` evidence that `metallurgic-science-pack` (Vulcanus), `electromagnetic-science-pack` (Fulgora), and `agricultural-science-pack` (Gleba) are produced/delivered and consumed on Nauvis labs.
  - **`cryogenic-science-online`:** live Aquilo surface entities (heating tower / heat pipes + cryogenic production) plus `cryogenic-science-pack` delivery/research progress via `get_research` / `get_entity_inventory`.
  - **`victory`:** live game-state win signal from Factorio MCP (space platform location / Solar System Edge arrival or force victory flag exposed by `get_state` — **never** achievements).
- Offline positive + negative fixture tests in `goal-stack/` and `critic/`.
- Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + `critic/space_age.py` + tests + docs; expected ≪ 400 lines net.

## Out of scope

- Multi-surface agent architecture (`#193`), interplanetary platform navigation MCP, and Aquilo tile-placement MCP (prerequisite slices).
- Using Factorio achievements for win detection (forbidden by `AGENTS.md` / `docs/architecture.md`).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` for this curriculum/critic PR — surface-unique how-skills (`vulcanus-unique-properties`, `fulgora-unique-properties`, `gleba-unique-properties`, `aquilo-unique-properties`, `space-platform-basics`) are already shipped under `skill-library/`. Prerequisite MCP PRs update those skills when tile-place / multi-surface / platform-routing verbs land.
- **How-only boundary ([#451](https://github.com/s1rlon/factogent/issues/451)):** keep `skill-library/` strictly mechanical-only.

## Steps

1. Wait until `#464`, `#193`, and interplanetary/victory MCP state fields land on `main`; revise predicate payload keys here if schemas change, then obtain auditor **`Plan signoff: SIGNOFF`**.
2. Append Tier 5 milestones to `goal-stack/milestones.py` and implement live-MCP predicates in `critic/space_age.py` + wire `critic/predicates.py`.
3. Add offline positive + negative fixture tests (including rejecting missing surfaces, unheated Aquilo failures, and achievement-only signals).
4. Update READMEs, `docs/architecture.md`, and `docs/milestones.md`; verify Offline CI green.
5. Open a small `feat(goal-stack):` PR referencing `#463`; different-agent review; consultant merges.

## Done when

- [ ] `#464`, `#193`, and required Space Age MCP reads are on `main`, and auditor **`Plan signoff: SIGNOFF`** is recorded for `#463`.
- [ ] `goal-stack/` reaches `victory` (Solar System Edge) without renumbering prior milestones.
- [ ] `critic/space_age.py` verifies all Tier 5 milestones from live MCP JSON only — never achievements.
- [ ] Offline CI green; `#451` how-only rule preserved; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **Granularity of inner planets:** when `#193` lands, we may choose to split `inner-planets-exporting` into three milestones (`vulcanus-science-online`, `fulgora-science-online`, `gleba-science-online`) before auditor `SIGNOFF` so live QA can verify each planet independently.
- **Live win-state field:** `get_state` does not yet expose Space Age platform location / Solar System Edge arrival; add that read-only field in a prerequisite MCP slice before implementing `victory`.
