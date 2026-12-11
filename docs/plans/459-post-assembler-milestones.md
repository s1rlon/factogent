# Plan: Post-assembler play milestones (steam power through automated red science)

**GitHub issue:** [#459](https://github.com/s1rlon/factogent/issues/459)  
**After merge:** [#399](https://github.com/s1rlon/factogent/pull/399) @ `63297fc` (`fix: tighten move sync goal accept (#387/#389)`); skills coherence [#465](https://github.com/s1rlon/factogent/pull/465) closed [#451](https://github.com/s1rlon/factogent/issues/451) (`goal-stack` / `critic-check` are **SI only**). Prior curriculum end: [#290](https://github.com/s1rlon/factogent/issues/290) (`assembling-machine-placed`). Full 5-tier ladder: [`docs/milestones.md`](../milestones.md).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#459](https://github.com/s1rlon/factogent/issues/459) the sole `active-plan`.** No other open Issue carries `active-plan` at plan write. Keep Slice 2 (`logistic-science-automated`, `steel-smelting-online`), Tier 3–5 milestones, and new MCP tools ([#136](https://github.com/s1rlon/factogent/issues/136), [#381](https://github.com/s1rlon/factogent/issues/381)) out of this implementation PR.

## Goal

Extend [`goal-stack/`](../../goal-stack/) and [`critic/`](../../critic/) past `assembling-machine-placed` to close the **Phase-0 automation graduation gate**: **`steam-power-online` → `assembler-producing` → `red-science-automated`**. Unlike bootstrap checks (`*-held`), these predicates verify **live placed machines, recipe configuration, logistics, and research activity** over existing Factorio MCP JSON snapshots — never hand-held item counts, never achievements, and never memory-as-pass. **Agents do not merge.**

## Today on `main` (post-[#465](https://github.com/s1rlon/factogent/pull/465))

| Piece | Behavior |
|---|---|
| `goal-stack/milestones.py` | 11 bootstrap milestones ending at `assembling-machine-placed` (#290) |
| `critic/predicates.py` | 11 milestone predicates + diagnostic `check_lab_research_running`; no steam, assembler-recipe, or automated red-science predicates |
| MCP surface | `inspect_terrain` (#358), `can_place` (#369), `find_nearest` (#367), `observe` with orientation/ports/fluidboxes (#363/#354), `set_recipe` (#253), `get_entity_inventory` / `insert` / `take` (#135), `get_research` / `set_research` (#229) are all shipped |
| `skill-library/` | How-only catalog covers `power-poles-and-steam`, `inserter-mechanics`, `belt-lanes-and-splitters`, `machine-to-machine-feed`, `science-pack-crafting`, `craft-place-crafting-machine`, `lab-research-automation`. After [#465](https://github.com/s1rlon/factogent/pull/465) / [#451](https://github.com/s1rlon/factogent/issues/451), `goal-stack` and `critic-check` are **SI only** (not how-skills); the `critic-check` milestone verification table **still exists** and is the SI surface to extend for new IDs |
| Missing MCP for *this* slice | **None required.** Predicates compose existing `observe`, `observe_counts`, `get_entity_inventory`, and `get_research` payloads |

## Contract (binding for implementor)

### 1. Curriculum (`goal-stack/milestones.py` — append only)

Append three milestones **after** `assembling-machine-placed` (do **not** renumber or rename shipped IDs):

| ID | Summary | Primary MCP reads | Related how-skills (reference metadata only) |
|---|---|---|---|
| `steam-power-online` | Player-force `offshore-pump`, `boiler`, `steam-engine`, and electric pole placed (non-ghost), with live steam fluidbox or `working` status | `observe`, `observe_counts`, `get_entity_inventory` | `power-poles-and-steam`, `fluid-pipe-networks` |
| `assembler-producing` | Player-force assembling machine (`assembling-machine-1`+) powered and configured (`status` not `no_recipe`/`no_power`) + inserter + producing (`working`/`full_output` or non-empty `output`) | `observe`, `observe_counts`, `get_entity_inventory` | `craft-place-crafting-machine`, `inserter-mechanics`, `machine-to-machine-feed` |
| `red-science-automated` | Player-force powered assembling machine (configured) + belt + inserter + `lab` + live red-science delivery or research progress | `observe`, `observe_counts`, `get_entity_inventory`, `get_research` | `science-pack-crafting`, `belt-lanes-and-splitters`, `machine-to-machine-feed`, `lab-research-automation` |

### 2. Critic predicates (`critic/`) — live MCP only, anti-hand-craft

Keep module shape clean ([`docs/architecture.md`](../architecture.md#code-structure-module-shape)): extract the new automation predicates into a focused domain module (e.g., `critic/automation.py`) imported by `critic/predicates.py` so `predicates.py` does not grow into a catch-all megafile.

Binding predicate rules (grounded in actual `observe_common.lua` / `observe_entity_detail.lua` fields on `main`: `status` from `defines.entity_status`, `fluidboxes[].name`/`amount`, plus `get_entity_inventory` and `get_research`):

1. **`steam-power-online`:**
   - Pass only when **all four** player-force non-ghost entities are visible in `observe` / `observe_counts`: `offshore-pump`, `boiler`, `steam-engine`, and at least one electric pole (`small-electric-pole`, `medium-electric-pole`, `big-electric-pole`, or `substation`), **and** live steam/power evidence holds: a player-force `boiler` or `steam-engine` has `status == "working"` **or** a `fluidboxes` entry with `name == "steam"` and `amount > 0`.
   - Ghosts, non-player force entities, and dry/unconnected steam entities must **not** pass.
   - Surface optional `fuel_hint` (from `entity_inventories` boiler fuel) in `detail` for diagnostics; do not block on fluid temperature ([#381](https://github.com/s1rlon/factogent/issues/381)).
2. **`assembler-producing`:**
   - Pass only when `observe` shows a player-force non-ghost assembling machine (`assembling-machine-1`, `assembling-machine-2`, or `assembling-machine-3`) whose `status` is **not** `"no_recipe"` and **not** `"no_power"`, **and** at least one player-force non-ghost inserter (`burner-inserter`, `inserter`, `long-handed-inserter`, `fast-inserter`, `bulk-inserter`, `stack-inserter`) is visible, **and** production evidence holds: assembler `status in ("working", "full_output")` **or** non-empty assembler `output` in `entity_inventories`.
   - Must **fail** for an unconfigured assembler (`status == "no_recipe"`), unpowered assembler (`status == "no_power"`), ghost assembler, missing inserter, or character inventory holding hand-crafted items.
3. **`red-science-automated`:**
   - Pass only when **all** of the following hold from live MCP snapshots:
     - Player-force non-ghost assembling machine (`assembling-machine-1`+) with `status` not in `("no_recipe", "no_power")` (from `observe`).
     - Player-force non-ghost transport belt (`transport-belt` / `fast-transport-belt` / `express-transport-belt` / `turbo-transport-belt`) **and** inserter present (`observe` / `observe_counts`).
     - Player-force non-ghost `lab` present with `status != "no_power"` (`observe` / `observe_counts`).
     - Live red-science flow / consumption proof: `lab` `status == "working"` **or** `lab_input_pack_count >= 1` (`automation-science-pack` in `entity_inventories`) **or** assembler `output` contains `automation-science-pack` **or** `research_progress > 0` (`get_research` / `get_state`).
   - Must **fail** when packs exist only in character `get_inventory` (hand-craft cheat), when the assembler has `status == "no_recipe"` / `"no_power"`, or when belt/inserter/lab are missing.

### 3. Tests & docs

- **Offline unit tests:** expand `goal-stack/test_goal_stack.py` (ordering, `next_after`, append-only preservation of all 11 prior IDs) and `critic/test_critic.py` (pass + negative fixture tests for ghosts, wrong force, dry steam machines, `no_recipe`/`no_power` assembler, hand-craft-only cheat, missing pole/belt/inserter).
- **Docs:** update `goal-stack/README.md`, `critic/README.md`, and `docs/architecture.md` one-liner (v0 → post-assembler automated red science / #459); update `docs/milestones.md` shipped table when #459 merges.
- **No mod or MCP version bump** (no new remotes or tools).

## In scope

- 3 appended milestones in `goal-stack/milestones.py` + unit tests.
- 3 live-MCP predicates in `critic/automation.py` wired into `critic/predicates.py` / `evaluate_milestone` + unit tests (pass + anti-cheat negatives).
- README / `docs/architecture.md` / `docs/milestones.md` accuracy updates.
- **Why one PR:** pure Python curriculum + critic + tests + short docs; no Lua mod / MCP server changes; expected **≪ 400 lines net**.

## Out of scope

- Slice 2 milestones (`logistic-science-automated`, `steel-smelting-online`) and Tiers 3–5 (follow-up Issues; see [`docs/milestones.md`](../milestones.md)).
- New Factorio MCP tools or mod changes (`#136` machine status/recipe enrichment, `#381` fluid temperature, `#96` blueprints, `#97` combat).
- Reworking SI vs how-skill ownership (already settled by [#465](https://github.com/s1rlon/factogent/pull/465) / [#451](https://github.com/s1rlon/factogent/issues/451)).
- Adding a heavyweight live full-factory smoke script in the same PR (optional follow-up if needed after live QA runs).
- Merging (agents do not merge).

## Player skills

- **Mechanical how-skills:** `N/A` — all required how-only skills (`power-poles-and-steam`, `fluid-pipe-networks`, `craft-place-crafting-machine`, `inserter-mechanics`, `belt-lanes-and-splitters`, `machine-to-machine-feed`, `science-pack-crafting`, `lab-research-automation`) are already shipped under `skill-library/` and allowlisted. Do **not** dump curriculum / strategy into how-skill bodies.
- **SI `critic-check` (required):** update [`skill-library/critic-check/SKILL.md`](../../skill-library/critic-check/SKILL.md) live-MCP verification table with the three new IDs (`steam-power-online`, `assembler-producing`, `red-science-automated`) and matching Reads/Pass rows grounded in this plan’s predicates. Keep it verification-only (no strategy). After [#465](https://github.com/s1rlon/factogent/pull/465), this table **still exists** and remains the SI verification surface — do **not** skip it.
- **SI `goal-stack` (pointer only):** if the SI skill needs a horizon/pointer refresh for the new gates, update [`skill-library/goal-stack/SKILL.md`](../../skill-library/goal-stack/SKILL.md) without turning how-skills into curriculum. Do not treat `goal-stack` as a how-skill.
- No changes to `player/opencode.jsonc` allowlist (both SI skills already listed).

## Steps

1. Wait for auditor **`Plan signoff: SIGNOFF`** on this plan before branching for implementation.
2. Append `steam-power-online`, `assembler-producing`, and `red-science-automated` to `goal-stack/milestones.py` and extend `goal-stack/test_goal_stack.py`.
3. Add `critic/automation.py` with the three live-MCP predicates, wire them into `critic/predicates.py` (`PREDICATES` + `evaluate_milestone`), and add positive + anti-cheat negative fixture tests in `critic/test_critic.py`.
4. Update `goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, `docs/milestones.md` (shipped vs planned rows), and **require** `skill-library/critic-check/SKILL.md` table rows for the three new IDs (plus any needed SI `goal-stack` pointer — not how-skill edits).
5. Verify Offline CI green (`python3 -m unittest discover -s goal-stack -v` and `python3 -m unittest discover -s critic -v`).
6. Open a small `feat(goal-stack):` PR referencing `#459`; get different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** recorded on GitHub Issues before implementation begins.
- [ ] `goal-stack/milestones.py` preserves all 11 prior IDs in order and appends `steam-power-online`, `assembler-producing`, `red-science-automated`.
- [ ] `critic/` predicates evaluate solely from live MCP JSON (never achievements / never memory), with dedicated module `critic/automation.py` and unit tests proving ghost, enemy-force, dry-steam, `no_recipe`/`no_power` assembler, and hand-craft-only snapshots fail.
- [ ] Offline CI green for `goal-stack` and `critic` test suites.
- [ ] SI `critic-check` table includes the three new milestone IDs; how-skills stay mechanical-only (no strategy/curriculum leak).
- [ ] Docs (`goal-stack/README.md`, `critic/README.md`, `docs/architecture.md`, `docs/milestones.md`) match shipped code.
- [ ] PR stays ≪ 500 lines net; different-agent Verdict posted; agents do not merge.

## Follow-ups (next milestone slices, not this PR)

Full 5-tier progression lives in [`docs/milestones.md`](../milestones.md):

1. **Slice 2 ([#461](https://github.com/s1rlon/factogent/issues/461)):** `logistic-science-automated` + `steel-smelting-online` ([`461-green-science-and-steel.md`](461-green-science-and-steel.md)).
2. **Slice 3 ([#462](https://github.com/s1rlon/factogent/issues/462)):** `chemical-science-automated`, `defense-automated` (after `#97`), `robotics-online` (after `#96`) ([`462-midgame-nauvis-milestones.md`](462-midgame-nauvis-milestones.md)).
3. **Slice 4 ([#464](https://github.com/s1rlon/factogent/issues/464)):** `rocket-silo-active` + `space-science-online` ([`464-nauvis-exit-milestones.md`](464-nauvis-exit-milestones.md)).
4. **Slice 4b & Slices 5a–5e:** originally sketched under `#463` as `inner-planets-exporting` → `cryogenic-science-online` → `victory`; expanded into Late-Nauvis purple/yellow science ([#514](https://github.com/s1rlon/factogent/issues/514)) and per-planet Slices 5a–5e ([#509](https://github.com/s1rlon/factogent/issues/509)–[#512](https://github.com/s1rlon/factogent/issues/512), [#463](https://github.com/s1rlon/factogent/issues/463)) in [`docs/milestones.md`](../milestones.md).
5. **Diagnostics & hygiene:** `#136` (machine status/recipe fields in `observe`), `#381` (fluid temperature in `observe`).

## Risks / open questions

- **`observe` does not emit `recipe` today:** verified against `factorio-api/mod/factogent-api/observe_common.lua` and `observe_entity_detail.lua` — entity rows emit `status` (`defines.entity_status` string) and `fluidboxes`, not `recipe`. Therefore `#459` predicates rely on `status != "no_recipe"` + assembler/lab `entity_inventories` + `get_research` rather than a nonexistent `recipe` key. Once `#136` (or a small observe enrichment) exposes `recipe` on assembling machines, `red-science-automated` and Slice 2 (`logistic-science-automated`) can assert exact recipe names directly.
- **Anti-hand-craft vs strictness:** checking configured powered assembler + belt + inserter + lab + live pack/research flow proves factory topology without brittle exact-tile adjacency checks (which would break valid compact layouts). Tighter throughput-rate predicates (e.g. `0.5–1/s` production stats delta) can land later once production-stats reads exist.

## Durable why (staged for PM backport)

See [`docs/staging-play-milestone-ladder.md`](../staging-play-milestone-ladder.md).
