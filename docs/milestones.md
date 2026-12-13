# Play Milestone Ladder

Capability-gated progression targets for the **AI player** (`player/`), from bootstrap through Nauvis exit to the Space Age victory path (Solar System Edge).

**What this document is:** a stable map of **play capability gates** — what each milestone proves and how live-MCP critics verify it. **Live delivery order, active plans, and issue status stay on GitHub Issues** ([`roadmap.md`](roadmap.md)).

## Design principles

1. **Capability-gated, not item grinding.** After early bootstrap, a milestone should prove a genuinely new agent capability (water/fluid placement, recipe configuration, multi-machine belt/inserter logistics, non-mixing pipe networks, bots/blueprints, interplanetary logistics) rather than "hand-craft 1 more item."
2. **Anti-hand-craft shift.** Holding `≥1` item in inventory works for bootstrap (`iron-plates-held`, `automation-science-held`), but breaks down afterward — an agent can satisfy static inventory checks by hand-crafting while never automating. Post-assembler milestones verify **running factory structure and flow** (placed machines, recipes, belts/inserters, power/fluid hookups, lab research progress) instead of character inventory counts.
3. **Live Factorio MCP truth only.** Every critic predicate reads live MCP state (`get_state`, `get_inventory`, `observe`, `observe_counts`, `get_entity_inventory`, `get_research`) — **never** achievements and **never** memory-as-pass ([`architecture.md`](architecture.md#control-style)).
4. **How-only skills stay separate.** Mechanical tutorials live under [`skill-library/`](../skill-library/README.md) and answer **how** only ([`staging-player-skills-how-only.md`](staging-player-skills-how-only.md), [#451](https://github.com/s1rlon/factogent/issues/451)). Milestone definitions and live predicates live in [`goal-stack/`](../goal-stack/README.md) and [`critic/`](../critic/README.md); goal choice belongs to SI / learning.
5. **Throughput benchmarks.** Once automated science starts, [`player/instructions.md`](../player/instructions.md) sets an early capacity benchmark of **~0.5–1 science/s** per unlocked pack color, scaling upstream mining, smelting, intermediates, and labs to keep prior colors from falling behind.

## Shipped today (`goal-stack` + `critic`)

Shipped in [`goal-stack/milestones.py`](../goal-stack/milestones.py), [`critic/predicates.py`](../critic/predicates.py), [`critic/automation.py`](../critic/automation.py), [`critic/midgame.py`](../critic/midgame.py), and [`critic/nauvis_exit.py`](../critic/nauvis_exit.py) (#12, #13, #252, #290, #459, #461, #462, #464):

| # | Milestone ID | What it proves |
|---|---|---|
| 1 | `agent-alive` | Orphan character actor present (`get_state`) |
| 2 | `iron-ore-in-hand-or-sight` | Real iron ore discovered or mined |
| 3 | `burner-machines-placed` | Player-force `burner-mining-drill` + `stone-furnace` placed |
| 4 | `iron-plates-held` | First smelted `iron-plate` obtained |
| 5 | `copper-ore-in-hand-or-sight` | Real copper ore discovered or mined |
| 6 | `copper-plates-held` | First smelted `copper-plate` obtained |
| 7 | `automation-science-held` | Factorio 2.1 `electronics` → `lab` craft unlock + `automation-science-pack` |
| 8 | `lab-placed` | Player-force `lab` placed |
| 9 | `automation-researched` | First tech (`automation`) completed via `set_research` + lab feed |
| 10 | `assembling-machine-held` | `assembling-machine-1` crafted after unlock |
| 11 | `assembling-machine-placed` | Player-force `assembling-machine-1` placed on clear footprint |
| 12 | `steam-power-online` | Coast pump + boiler + steam engine + pole with live `working` status or `steam` fluidbox (#459) |
| 13 | `assembler-producing` | Powered, configured assembling machine (`status` not `no_recipe`/`no_power`) + inserter + live output/working status (#459) |
| 14 | `red-science-automated` | Configured assembling machine + belt + inserter + powered `lab` + live red-science delivery or research progress (#459) |
| 15 | `logistic-science-automated` | Configured assembler + belt + inserter + **same** bound lab-family entity (`lab`/`biolab`) powered across a 2-sample ≥60 s window + target pack in that lab's `input` inventory + `get_production_stats{name=pack, window="1m"}` `consumed_per_sec > 0` + active tech requiring the pack (#687) — ⚠ known gate weakness: consumption-based, hand-fed packs pass (#818); the square-1 quest DAG must require `produced_total` pack flow for automated-science quests (#813/#814) |
| 16 | `steel-smelting-online` | Active `boiler` + inserter + active furnace producing `steel-plate` output (#461) |
| 17 | `chemical-science-automated` | `pumpjack` + `oil-refinery` + `chemical-plant` (live fluid/working) + configured assembler + powered `lab` + blue-science flow/tech (#462) |
| 18 | `defense-automated` | Walls/gates + automated turret (inserter-fed gun, powered laser, or fueled flamethrower) (#462) |
| 19 | `robotics-online` | Powered `roboport` + `construction-robot` in world/machine/chest + configured mall assembler with inserter/logistic chest (#462) |
| 20 | `rocket-silo-active` | Powered `rocket-silo` working or fed rocket-part ingredients (`processing-unit` / `low-density-structure` / `rocket-fuel`) (#464) |
| 21 | `space-science-online` | Live `space-platform-hub` or `surface_count >= 2` + `space-science-pack` in `lab`/container or white-science tech active/researched (#464) |

## Milestone ladder (Tiers 1–5)

### Tier 1 — Close the bootstrap loop *(shipped in #459)*

| Milestone ID | Target | What it proves | Live-MCP verification signal |
|---|---|---|---|
| `steam-power-online` | `offshore-pump` + `boiler` + `steam-engine` + power pole | Coast/water navigation (`inspect_terrain` → `place_preview` → `place`) + fluid & power hookup | Player-force non-ghost pump, boiler, steam engine, and electric pole via `observe` / `observe_counts`, plus live `status == "working"` or `steam` in `fluidboxes` |
| `assembler-producing` | Powered assembling machine with recipe + inserter | Transition from hand-crafting to machine-configured production (`set_recipe`) | Player-force assembling machine (`status` not `no_recipe`/`no_power`) with active `status` (`working` / `full_output`) or non-empty `output` via `get_entity_inventory` + player-force inserter |

### Tier 2 — Real automation (end of hand-carry) *(shipped in #459 / #461)*

| Milestone ID | Target | What it proves | Live-MCP verification signal |
|---|---|---|---|
| `red-science-automated` | Continuous belt/inserter → assembler → `lab` red science (**Phase-0 graduation gate**) | Spatial layout, belt/inserter orientation, power distribution, closed-loop feed without hand-carry | Player-force powered assembler (configured, not `no_recipe`/`no_power`) + belt + inserter + `lab` + live pack/research proof (`lab` `status == "working"`, `automation-science-pack` in assembler `output` / lab `input`, or `research_progress > 0`) |
| `logistic-science-automated` | Automated green science (`inserter` + `transport-belt` sub-lines → `logistic-science-pack`) | Multi-stage sub-factories and two-pack lab logistics (generalization beyond red science) | Configured assembler + belt (presence-only) + inserter + **same** bound lab-family entity (`lab`/`biolab`, position/unit_number joined) powered across a 2-sample ≥60 s window AND target pack in that lab's `input` inventory AND `get_production_stats{name=pack, window="1m"}` `consumed_per_sec > 0` AND current research requires the pack — verifier `critic/verify_milestone.py` executes the gate (#687; exact recipe assert once #136 exposes `recipe` on `observe`). ⚠ **Gate weakness (#818):** belt is presence-only and the flow check is consumption-based — a lab hand-fed packs passes identically. Any milestone-run claiming this gate before the supply-source hardening should be read with that caveat; the square-1 quest DAG (#813/#814) is the planned replacement and must require `produced_total` pack flow (assembler actually making the pack), not just consumption |
| `steel-smelting-online` | Auto-fueled boilers + dedicated iron-plate → `steel-plate` furnace chain | Scaling power and smelting without starving earlier production lines | Active player-force `boiler` + inserter + active furnace + `steel-plate` in furnace `output` (`observe` / `get_entity_inventory`) |

### Tier 3 — Mid-game Nauvis (fluids, defense, bots) *(shipped in #462)*

| Milestone ID | Target | What it proves | Dependencies / MCP notes |
|---|---|---|---|
| `chemical-science-automated` | `pumpjack` → `oil-refinery` → `chemical-plant` (`plastic-bar`, `sulfur`) + `advanced-circuit` + `engine-unit` → `chemical-science-pack` | Non-mixing fluid pipe topology, long-range scouting (`find_nearest`), multi-ingredient factories | Uses existing `observe` fluidboxes; fluid temperature (#381) and machine status (#136) improve diagnostics |
| `defense-automated` | Perimeter walls + turrets with automated ammo feed or power coverage | Surviving active biters with automated defenses first ([`architecture.md`](architecture.md#control-style)) | Live combat tuning stays in ([#97](https://github.com/s1rlon/factogent/issues/97)) |
| `robotics-online` | Powered `roboport` + `construction-robot` (world/machine/chest, not hand) + basic mall | Late-game construction model (bots + blueprints from armor) | Blueprint placement mechanics stay in ([#96](https://github.com/s1rlon/factogent/issues/96)) |

### Tier 4 — Nauvis exit (current phase horizon) *(predicates shipped in #464)*

| Milestone ID | Target | What it proves | Dependencies / MCP notes |
|---|---|---|---|
| `rocket-silo-active` | Powered `rocket-silo` fed with `processing-unit`, `low-density-structure`, and `rocket-fuel` | Deep late-Nauvis supply chain integration | Uses existing `place` / `insert` / `observe` / `get_entity_inventory` (see `skill-library/rocket-silo-and-launch`) |
| `space-science-online` | First rocket launch + working space platform producing `space-science-pack` | Orbital logistics and platform construction | Predicate reads existing live MCP (`get_state.surface_count`, `observe`, `get_entity_inventory`, `get_research`); write MCP verbs for rocket/starter-pack launch, cargo-landing-pad requests, and remote platform build stay future MCP slices |

### Tier 4b — Late-Nauvis science (required before Aquilo)

| Milestone ID | Target | What it proves | Dependencies / MCP notes |
|---|---|---|---|
| `production-science-automated` | Automated purple science (`electric-furnace` + `productivity-module` + `rail` → `production-science-pack`) | High-throughput late-Nauvis manufacturing & module/rail sub-lines | Verifiable with existing live MCP (`observe`, `get_entity_inventory`, `get_research`); exact recipe assert once [#505](https://github.com/s1rlon/factogent/issues/505) exposes `recipe` |
| `utility-science-automated` | Automated yellow science (`processing-unit` + `flying-robot-frame` + `low-density-structure` → `utility-science-pack`) | High-tech Nauvis supply chains needed for logistic network & `planet-discovery-aquilo` | Verifiable with existing live MCP (`observe`, `get_entity_inventory`, `get_research`); exact recipe assert once [#505](https://github.com/s1rlon/factogent/issues/505) exposes `recipe` |

### Tier 5 — Post-Nauvis planets & Space Age endgame (north star)

Each post-Nauvis planet follows a three-gate progression: **Planet Crafter → Planet End Resource → Planet Science Pack** (all gated on multi-surface topology [#193](https://github.com/s1rlon/factogent/issues/193) and interplanetary platform transport MCP; Aquilo also needs tile/ice-platform placement MCP).

| Planet / Stage | 1. Planet Crafter | 2. Planet End Resource | 3. Planet Science Pack / Endgame |
|---|---|---|---|
| **5a — Vulcanus** | `vulcanus-foundry-online` (`foundry` + lava `offshore-pump`) | `vulcanus-tungsten-online` (`big-mining-drill` → `tungsten-plate` or `tungsten-carbide`) | `metallurgic-science-automated` (`metallurgic-science-pack`) |
| **5b — Fulgora** | `fulgora-em-plant-online` (`electromagnetic-plant` + `recycler` + lightning attractor) | `fulgora-superconductor-online` (`superconductor` or `supercapacitor` in machine/chest output; `holmium-plate` diagnostic-only) | `electromagnetic-science-automated` (`electromagnetic-science-pack`) |
| **5c — Gleba** | `gleba-biochamber-online` (nutrient-fueled `biochamber` + `agricultural-tower`) | `gleba-carbon-fiber-online` (`carbon-fiber` in machine/chest output; `bioflux` diagnostic-only) | `agricultural-science-automated` (`agricultural-science-pack`) |
| **5d — Aquilo** | `aquilo-cryogenic-plant-online` (thawed `cryogenic-plant` + heat source + `heat-pipe`) | `aquilo-quantum-processor-online` (`quantum-processor` in machine/chest output; `lithium-plate` diagnostic-only — proves 4-planet logistics) | `cryogenic-science-automated` (`cryogenic-science-pack`) |
| **5e — Endgame** | `fusion-power-online` (`fusion-reactor` + `fusion-generator`) | *(optional post-edge: promethium)* | `victory` (Solar System Edge — live game-state win, never achievements) |

## Delivery slice breakdown

To keep every feature PR small and reviewable (under 2000 lines net, CI-enforced; [`workflow.md`](workflow.md)), extend `goal-stack/` + `critic/` in small slices rather than one megapr. **Live `active-plan` / delivery order stay on GitHub Issues** (e.g. `gh issue list --label active-plan`) — do not hard-code which slice is active here.

| Slice | Milestones | Tracking |
|---|---|---|
| **Slice 1** | `steam-power-online`, `assembler-producing`, `red-science-automated` | [#459](https://github.com/s1rlon/factogent/issues/459) · [`plans/459-post-assembler-milestones.md`](plans/459-post-assembler-milestones.md) |
| **Slice 2** | `logistic-science-automated`, `steel-smelting-online` | [#461](https://github.com/s1rlon/factogent/issues/461) · [`plans/461-green-science-and-steel.md`](plans/461-green-science-and-steel.md) |
| **Slice 3** | `chemical-science-automated`, `defense-automated` (#97), `robotics-online` (#96) | [#462](https://github.com/s1rlon/factogent/issues/462) · [`plans/462-midgame-nauvis-milestones.md`](plans/462-midgame-nauvis-milestones.md) |
| **Slice 4** | `rocket-silo-active`, `space-science-online` | [#464](https://github.com/s1rlon/factogent/issues/464) · [`plans/464-nauvis-exit-milestones.md`](plans/464-nauvis-exit-milestones.md) |
| **Slice 4b (Late-Nauvis)** | `production-science-automated`, `utility-science-automated` | [#514](https://github.com/s1rlon/factogent/issues/514) · [`plans/514-production-and-utility-science.md`](plans/514-production-and-utility-science.md) |
| **Slice 5a (Vulcanus)** | `vulcanus-foundry-online`, `vulcanus-tungsten-online`, `metallurgic-science-automated` | [#509](https://github.com/s1rlon/factogent/issues/509) · [`plans/509-vulcanus-milestones.md`](plans/509-vulcanus-milestones.md) |
| **Slice 5b (Fulgora)** | `fulgora-em-plant-online`, `fulgora-superconductor-online`, `electromagnetic-science-automated` | [#510](https://github.com/s1rlon/factogent/issues/510) · [`plans/510-fulgora-milestones.md`](plans/510-fulgora-milestones.md) |
| **Slice 5c (Gleba)** | `gleba-biochamber-online`, `gleba-carbon-fiber-online`, `agricultural-science-automated` | [#511](https://github.com/s1rlon/factogent/issues/511) · [`plans/511-gleba-milestones.md`](plans/511-gleba-milestones.md) |
| **Slice 5d (Aquilo)** | `aquilo-cryogenic-plant-online`, `aquilo-quantum-processor-online`, `cryogenic-science-automated` | [#512](https://github.com/s1rlon/factogent/issues/512) · [`plans/512-aquilo-milestones.md`](plans/512-aquilo-milestones.md) |
| **Slice 5e (Endgame)** | `fusion-power-online`, `victory` | [#463](https://github.com/s1rlon/factogent/issues/463) · [`plans/463-space-age-endgame-milestones.md`](plans/463-space-age-endgame-milestones.md) |

## Related docs

- Stable delivery phases: [`roadmap.md`](roadmap.md)
- Player harness & Space Age north star: [`architecture.md`](architecture.md)
- Current shipped curriculum & predicates: [`goal-stack/README.md`](../goal-stack/README.md), [`critic/README.md`](../critic/README.md)
- Durable *why* (staged for PM backport): [`staging-play-milestone-ladder.md`](staging-play-milestone-ladder.md)
