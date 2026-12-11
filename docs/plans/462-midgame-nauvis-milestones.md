# Plan: Tier 3 mid-game Nauvis play milestones (oil/blue science, defense, robotics)

**GitHub issue:** [#462](https://github.com/s1rlon/factogent/issues/462)  
**Prerequisite:** [#461](https://github.com/s1rlon/factogent/issues/461) (`steel-smelting-online`) merged on `main`. External gates for sub-milestones: non-peaceful combat ([#97](https://github.com/s1rlon/factogent/issues/97)) for `defense-automated`; blueprint MCP ([#96](https://github.com/s1rlon/factogent/issues/96)) for `robotics-online`. Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) after Tier 2b with mid-game Nauvis capability gates: **`chemical-science-automated`** (fluid/oil processing + blue science), **`defense-automated`** (walls + fed/powered turrets), and **`robotics-online`** (roboport + construction robots + mall). If `#97` or `#96` are still unshipped when `#462` becomes active, split `chemical-science-automated` first so oil/blue science is never blocked by combat or blueprints. **Agents do not merge.**

## In scope

- Append `chemical-science-automated`, `defense-automated`, and `robotics-online` to `goal-stack/milestones.py` (append-only).
- Add a focused `critic/midgame.py` module (wired into `critic/predicates.py`) to keep module shape clean:
  - **`chemical-science-automated`:** player-force non-ghost `pumpjack` + `oil-refinery` + `chemical-plant` (with non-empty fluidboxes or `working` status) + powered assembling machine + `lab` + live `chemical-science-pack` proof (`chemical-science-pack` in assembler `output` / lab `input`, or blue-pack tech progress via `get_research`).
  - **`defense-automated`:** player-force non-ghost `stone-wall` + turret (`gun-turret` / `laser-turret` / `flamethrower-turret`) + automation proof (inserter feeding ammo chest/turret, powered laser turret `status != "no_power"`, or fluidbox fuel on flamethrower).
  - **`robotics-online`:** player-force non-ghost `roboport` (powered, `status != "no_power"`) + `construction-robot` in roboport or character inventory (or active construction bots in `observe`) + basic mall assemblers (`transport-belt` / `inserter` / `assembling-machine-*` / poles).
- Offline positive + anti-cheat negative tests in `goal-stack/` and `critic/`.
- Update `goal-stack/README.md`, `critic/README.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + `critic/midgame.py` + tests + docs; expected ≪ 400 lines net (or smaller if split ahead of `#96`/`#97`).

## Out of scope

- Implementing `#96` (blueprints), `#97` (combat), `#136` (machine status/recipe), or `#381` (fluid temperature) in this PR.
- Tier 4–5 milestones ([#464](https://github.com/s1rlon/factogent/issues/464), [#463](https://github.com/s1rlon/factogent/issues/463)).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — `oil-processing-basics`, `fluid-pipe-networks`, `concrete-and-engines`, `advanced-crafting-intermediates`, `science-pack-crafting`, `turrets-and-walls`, and `logistic-chest-roles` are already shipped under `skill-library/`. Any new personal-roboport / blueprint mechanics belong to `#96`'s own Player skills section.
- **How-only boundary ([#451](https://github.com/s1rlon/factogent/issues/451)):** keep `skill-library/` strictly mechanical-only.

## Steps

1. Wait until `#461` merges, PM retargets `active-plan` to `#462`, and auditor posts **`Plan signoff: SIGNOFF`**.
2. Confirm whether `#96`/`#97` are ready; if not, split out `defense-automated`/`robotics-online` into child issues and ship `chemical-science-automated` first.
3. Append milestones to `goal-stack/milestones.py` and implement predicates in `critic/midgame.py` + wire `critic/predicates.py`.
4. Add offline positive + negative fixture tests; update READMEs and `docs/milestones.md`.
5. Open a small `feat(goal-stack):` PR referencing `#462`; different-agent review; consultant merges.

## Done when

- [ ] `#461` merged and auditor **`Plan signoff: SIGNOFF`** recorded for `#462`.
- [ ] `goal-stack/` appends Tier 3 IDs without renumbering prior milestones.
- [ ] `critic/midgame.py` evaluates solely from live MCP JSON and rejects ghosts, wrong force, unpowered/dry oil lines, and hand-craft-only blue packs.
- [ ] Offline CI green; `#451` how-only rule preserved; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **External gates (`#96`, `#97`):** peaceful biters remain default until `#97`, and personal-roboport/blueprint play waits on `#96`. Splitting `chemical-science-automated` as `#462a` if needed keeps the critical path unblocked.
- **Fluid temperature (`#381`):** `chemical-science-automated` checks fluid presence (`fluidboxes[].name`/`amount`) and machine `status`, not fluid temperature.
