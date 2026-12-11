# Plan: Nauvis uranium and nuclear milestones (`uranium-ore-found`, `uranium-ore-mined`, `uranium-235-enriched`, `nuclear-power-online`)

**GitHub issue:** [#617](https://github.com/s1rlon/factogent/issues/617)  
**After merge:** #607 @ `689d99e`  
**Related:** [#616](https://github.com/s1rlon/factogent/issues/616) (oil & solar milestones)  
**Full ladder:** [`docs/milestones.md`](../milestones.md)

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) with Blue-science Nauvis milestones for **uranium discovery** (`uranium-ore-found`), **uranium mining** (`uranium-ore-mined`), **uranium-235 enrichment** (`uranium-235-enriched`), and **nuclear power** (`nuclear-power-online`), interleaved by Factorio 2.1 tech-unlock order in the Blue-science tier (after `chemical-science-automated`, before `rocket-silo-active`), while keeping all existing shipped string IDs unchanged. **Agents do not merge.**

## In scope

- Insert four milestones into `goal-stack/milestones.py` in the Blue-science tier (after `defense-automated` and `robotics-online`, before `rocket-silo-active`; keeping all existing string IDs stable):
  1. `uranium-ore-found`
  2. `uranium-ore-mined`
  3. `uranium-235-enriched`
  4. `nuclear-power-online`
- Add four live-MCP predicates in `critic/midgame.py` (or a small `critic/nuclear.py` helper wired into `critic/predicates.py` and `critic/__init__.py` to keep module size clean):
  - **`uranium-ore-found`:** live `uranium-ore` resource patch visible via `observe` (`entities` / `resources`) or `observe_counts` (`uranium-ore >= 1`). Rejects empty/unrelated snapshots.
  - **`uranium-ore-mined`:** live uranium mining proof via `observe` / `observe_counts` / `get_entity_inventory` / `get_inventory` — player-force non-ghost `electric-mining-drill` with `sulfuric-acid` (`amount > 0`) in `fluidboxes` **or** `uranium-ore >= 1` in drill/container/character inventory (paired with a player-force `electric-mining-drill` or `uranium-ore` resource presence, rejecting ghosts and wrong force).
  - **`uranium-235-enriched`:** player-force non-ghost `centrifuge` (`status` not in `("no_recipe", "no_power")`) **and** `uranium-235 >= 1` in centrifuge `output` / container / inventory via `get_entity_inventory` or `get_inventory`. Rejects ghosts, wrong force, unpowered/unconfigured centrifuges, and missing `uranium-235`.
  - **`nuclear-power-online`:** player-force non-ghost `nuclear-reactor` + `heat-exchanger` + `steam-turbine` + electric pole (`POLES`) via `observe` / `observe_counts`, plus live energy proof: reactor/exchanger/turbine `status == "working"`, `steam` (`amount > 0`) in exchanger/turbine `fluidboxes`, or `uranium-fuel-cell >= 1` in reactor `fuel` inventory via `get_entity_inventory`. Rejects ghosts, wrong force, and dry/unfueled cold reactors.
- Update offline tests in `goal-stack/test_goal_stack.py` (ordered IDs, `next_after`, `get_milestone`, total count), `critic/test_critic.py` (positive + negative fixtures for all 4 predicates), and `factorio-mcp/test_smoke_goal_critic.py` if milestone counts/IDs are asserted.
- Update `goal-stack/README.md`, `critic/README.md`, and `docs/milestones.md`.
- **Why one PR:** pure Python curriculum + 4 predicates + offline unit tests + docs; expected ≪ 350 lines net.

## Out of scope

- Oil and solar milestones ([#616](https://github.com/s1rlon/factogent/issues/616)).
- Adding a `surface` metadata field to `Milestone` or renaming any shipped milestone string IDs.
- Kovarex enrichment as a separate milestone (`uranium-235-enriched` accepts `uranium-235` from either `uranium-processing` or `kovarex-enrichment-process`).
- New MCP verbs or `factorio-api` mod changes.
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` for this slice — `setup-mining-drill`, `fluid-pipe-networks`, and `power-poles-and-steam` already cover drill/pipe/power basics; a dedicated how-only skill for uranium sulfuric-acid piping + centrifuge + nuclear heat-pipe/exchanger/turbine mechanics is deferred to a separate docs/skill follow-up Issue (so this PR stays pure `goal-stack/` + `critic/`).
- **SI `critic-check` / `goal-stack` (required):** add `uranium-ore-found`, `uranium-ore-mined`, `uranium-235-enriched`, and `nuclear-power-online` rows to `skill-library/critic-check/SKILL.md` and refresh `skill-library/goal-stack/SKILL.md` if it lists milestone order.

## Steps

1. Wait until PM schedules `#617` (`active-plan`) and auditor posts **`Plan signoff: SIGNOFF`**.
2. Insert `uranium-ore-found`, `uranium-ore-mined`, `uranium-235-enriched`, and `nuclear-power-online` into `goal-stack/milestones.py` before `rocket-silo-active` and update `goal-stack/test_goal_stack.py`.
3. Implement the four live-MCP predicates, wire `critic/predicates.py` and `critic/__init__.py`, and add positive + negative fixture tests in `critic/test_critic.py`.
4. Update `skill-library/critic-check/SKILL.md`, `skill-library/goal-stack/SKILL.md` (if needed), `goal-stack/README.md`, `critic/README.md`, and `docs/milestones.md`.
5. Confirm Offline CI green (`.github/workflows/ci.yml`) and open a small `feat(goal-stack):` PR referencing `#617`; different-agent review; consultant merges.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded for `#617`.
- [ ] `goal-stack/milestones.py` inserts all 4 uranium/nuclear IDs in Blue-science tech-unlock order without renaming any shipped string IDs.
- [ ] All 4 critic predicates read live MCP JSON only (never achievements, never memory-as-pass) and reject ghosts, wrong-force entities, unpowered/unconfigured centrifuges, and dry/unfueled nuclear setups.
- [ ] SI `critic-check` updated; mechanical how-skills stay how-only; docs synced; Offline CI green; PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **Merge ordering with `#616`:** `#616` and `#617` both edit `goal-stack/milestones.py` and `goal-stack/test_goal_stack.py` (total milestone count and `next_after` assertions). Whichever implements second rebases cleanly onto `main` after the first merges.
- **`uranium-235` RNG latency:** `uranium-processing` has a 0.7% chance per cycle for `uranium-235`; `uranium-235-enriched` intentionally checks live `uranium-235 >= 1` paired with a placed, configured `centrifuge` rather than just placing an idle centrifuge.
- **Heat-pipe topology:** `nuclear-power-online` checks `nuclear-reactor` + `heat-exchanger` + `steam-turbine` + pole + live `working`/`steam`/`uranium-fuel-cell` evidence without requiring a new heat-network MCP read.
