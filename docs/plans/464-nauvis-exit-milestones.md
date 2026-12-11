# Plan: Tier 4 Nauvis-exit play milestones (rocket silo and space science)

**GitHub issue:** [#464](https://github.com/s1rlon/factogent/issues/464)  
**Prerequisite:** [#462](https://github.com/s1rlon/factogent/issues/462) (Tier 3) merged on `main`. `space-science-online` also requires follow-up MCP verbs for rocket/starter-pack launch, cargo-landing-pad requests, and remote space-platform building (currently documented GUI gaps in `skill-library/rocket-silo-and-launch`, `cargo-landing-pad`, `space-platform-basics`). Full ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) after Tier 3 to close the **Nauvis-exit phase horizon** (`player/instructions.md`): **`rocket-silo-active`** (powered silo producing rocket parts from `processing-unit`, `low-density-structure`, and `rocket-fuel`) and **`space-science-online`** (first launch + working space platform generating `space-science-pack` in orbit). **Agents do not merge.**

## In scope

- Append `rocket-silo-active` and `space-science-online` to `goal-stack/milestones.py` (append-only).
- Add a focused `critic/nauvis_exit.py` module (wired into `critic/predicates.py`):
  - **`rocket-silo-active`:** player-force non-ghost `rocket-silo` (`status != "no_power"`) + rocket-part feed/progress evidence (`processing-unit` / `low-density-structure` / `rocket-fuel` in silo `input` via `get_entity_inventory`, or `status == "working"`, or `rocket_parts > 0` once exposed). Uses existing MCP tools today.
  - **`space-science-online`:** live space-platform surface / `space-platform-hub` entity observed (via surface-targeted `observe` / `get_state` once platform MCP verbs land) + `space-science-pack` in platform/landing-pad/lab inventory or white-science tech progress via `get_research` (never achievements).
- Offline positive + negative fixture tests in `goal-stack/` and `critic/`.
- Update `goal-stack/README.md`, `critic/README.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + `critic/nauvis_exit.py` + tests + docs; expected ≪ 350 lines net.

## Out of scope

- Building the missing rocket-launch / cargo-landing-pad / remote-platform-view MCP verbs (separate MCP feature Issues prior to `space-science-online` live verification).
- Tier 5 Space Age planets & Solar System Edge ([#463](https://github.com/s1rlon/factogent/issues/463)).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` for this curriculum/critic PR — `rocket-silo-and-launch`, `cargo-landing-pad`, `space-platform-basics`, and `advanced-crafting-intermediates` are already shipped under `skill-library/`. When launch/platform MCP verbs ship, those MCP PRs must remove the GUI-gap notes from those skills per `plan/AGENTS.md`.
- **How-only boundary ([#451](https://github.com/s1rlon/factogent/issues/451)):** keep `skill-library/` strictly mechanical-only.

## Steps

1. Wait until `#462` merges, PM retargets `active-plan` to `#464`, and auditor posts **`Plan signoff: SIGNOFF`**.
2. Verify whether space-platform launch/observation MCP verbs have landed; if not, split `rocket-silo-active` first and hold `space-science-online` until the MCP payload schema is frozen.
3. Append milestones to `goal-stack/milestones.py` and implement live-MCP predicates in `critic/nauvis_exit.py` + wire `critic/predicates.py`.
4. Add offline positive + negative tests; update READMEs and `docs/milestones.md`.
5. Open a small `feat(goal-stack):` PR referencing `#464`; different-agent review; consultant merges.

## Done when

- [ ] `#462` merged and auditor **`Plan signoff: SIGNOFF`** recorded for `#464`.
- [ ] `goal-stack/` appends Tier 4 IDs without renumbering prior milestones.
- [ ] `critic/nauvis_exit.py` verifies live MCP payloads only (never achievements) and rejects ghosts, unpowered silos, and unlaunched/missing platforms.
- [ ] Offline CI green; `#451` how-only rule preserved; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **MCP launch & platform gaps:** `rocket-silo-active` is verifiable with today's MCP tools, whereas `space-science-online` depends on rocket launch + space-platform surface observation MCP verbs. Re-check exact JSON keys once those MCP slices ship and revise this plan before requesting `SIGNOFF`.
