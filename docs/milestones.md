# Play Milestone Quest DAG

Capability-gated progression for the **AI player** (`player/`) — the **square-1 quest DAG**: quests from `spawn` to `victory` (Solar System Edge), shipped in [`factorio-mcp/mcp_milestones.py`](../factorio-mcp/mcp_milestones.py) (#813) and verified through the read-only **`get_milestones`** MCP tool. The quest count is whatever `mcp_milestones.py` exports — **no hardcoded count in this doc** (#886: counts drift; `mcp_milestones.py` is the SoT). The legacy `goal-stack/` + `critic/` directories (21-milestone ladder + shell predicate verifier) were retired in #814; this document is the stable map. **Live delivery order, active plans, and issue status stay on GitHub Issues** ([`roadmap.md`](roadmap.md)).

## Design principles

1. **One DAG, one source of truth.** Quest definitions, prerequisite edges, and check predicates live in `factorio-mcp/mcp_milestones.py` (ordered `MILESTONES` tuple + `MILESTONE_BY_ID`). No second curriculum, no per-milestone shell verifier.
2. **Capability-gated, not item grinding.** Each quest proves a genuine capability (mining → smelting → power → science automation → scaling → interplanetary → victory). Bootstrap quests (`mine-*`, `smelt-*`) use small produced totals; every later quest measures a **running factory** (rates, placed machines, lab consumption), never character inventory counts.
3. **#818 produced+consumed science rule.** Every science-pack quest requires the pack to be **produced** (an assembler actually making it) *and* **consumed** (labs actually burning it) — `produced_all` + `consumed_all` on the same item. Hand-fed packs, held-only packs, and consumption-only proofs **never pass**. This closes the retired `logistic-science-automated` gate weakness (#818; consultant ruling).
4. **Live Factorio MCP truth only.** Evaluation runs over one read-only `milestone_snapshot` RCON round-trip (Lua `milestone_snapshot.lua`: per-surface `production` totals/rates, `placed` entity counts, `fluid_production` totals/rates, `placed_connected` / `placed_armed` counts, `placed_to_belt` / `placed_from_belt_inserter` counts, `agent_alive`, `victory`) decoded by `mcp_milestones.evaluate_snapshot` — **never** achievements, **never** memory-as-pass ([`architecture.md`](architecture.md#control-style)).
5. **How-only skills stay separate.** Mechanical tutorials live under [`skill-library/`](../skill-library/README.md) and answer **how** only. SI skills **`goal-stack`** (what's next) and **`critic-check`** (did that work) route 100% of milestone queries to `get_milestones`; goal choice belongs to SI / learning.
6. **Throughput benchmarks.** [`player/instructions.md`](../player/instructions.md) sets capacity benchmarks (~0.5–1 science/s early, scaling per color); the DAG's `min_per_sec` values encode the scaled gates.
7. **Rate-only above hand-craft + 1 factory (#873).** The 21 throughput/scaled-science milestones after Tier 0 are **rate-only** — no `OR total` fallback (`steel-smelting`'s old total-20 became 0.2/s) — with every threshold strictly above what hand-crafting + 1 factory could produce (#235 credits agent hand-crafts to the same force production stats, so the budget accounts for it). Total-only checks survive only on genuine one-off bootstrap/unlock quests (`spawn`, Tier 0 `mine-*`/`smelt-*`, `red-science-start`, `belt-mall`, `circuit-mall` (#875 bootstrap island — total-only by design), `robotics`, `rocket-silo`, and the 4 Space Age planet starter unlocks).
8. **`peak_1m` rate latching (#873).** `get_milestones` reads the live 1-minute rolling flow window, so a backed-up belt (e.g. research finishing between techs) would drop the rate to `0/s` and un-complete finished milestones. The mod latches quest-agnostic per-`(surface, item)` high-water marks (`storage.milestone_peak_1m`, incl. a summed `"all"`), sampled both on every `milestone_snapshot` read and every 10s (`on_nth_tick(600)` over the last watched `{items, surfaces}`); the evaluator reads `effective = max(live, peak)` **per direction**, so the #818 produced-AND-consumed rule survives. `missing[]` shows a display-only `(peak …/s)` suffix when the latch exceeds the live rate.
9. **Working setups, not bare placement (#882).** Placement milestones verify a *working* setup: `placed_connected` (entity wired into an electric network), `placed_armed` (live turret — ammo loaded / powered / fluid-loaded), and total-only `fluid_produced` conjuncts (a machine actually ran). Fluid rows carry no `peak_1m` latch (bootstrap/working proofs are total-only). Belt-fed drill and boiler proofs landed in closed [#866](https://github.com/s1rlon/factogent/issues/866) / [#870](https://github.com/s1rlon/factogent/issues/870): `electric-mining` and `scale-mining` count powered electric/big drills dropping onto a belt, and the steam branch of `power-expansion` counts belt→inserter-fed boilers. [#889](https://github.com/s1rlon/factogent/issues/889) is closed; `scale-mining` is no longer a placement-only follow-up.

## Verification model

- **Check kinds** (`MilestoneCheck`): `agent_alive`, `produced_all`/`produced_any` (`RateOrTotal`: `min_per_sec` and/or `min_total`; rate legs read `max(live 1m rate, latched peak_*_per_sec)` — #873), `consumed_all`/`consumed_any`, `fluid_produced_all`/`fluid_produced_any` (total-only fluid conjuncts over the `fluid_production` snapshot section — #882), `placed_all`/`placed_any` (`PlacedReq`: entity alternatives + `min_count`; optional `connected` / `armed` flags route the count through `placed_connected` / `placed_armed` — #882; optional `belt_fed` / `belt_inserter_fed` flags route through `placed_to_belt` / `placed_from_belt_inserter` — #866/#870), `victory`.
- **Completion is check-only:** prerequisites gate *availability*, not completion — `evaluate_snapshot(snapshot)` returns `(completed, missing_by_id, progress_by_id)` over the whole DAG in one pass.
- **Progress** is 0..1 per quest (fraction of satisfied checks); incomplete rows carry `missing[]` lines naming the exact unmet checks.

## The `get_milestones` MCP tool (#813)

Read-only composite over the DAG — no manual multi-tool snapshot stitching:

| Call | Returns |
|---|---|
| `get_milestones(filter="available")` | quest rows + `recommended` (the tool's own next-quest pick); `include_optional=false` for required-only |
| `get_milestones(id="<quest>")` | that row: `status` (`done`/`available`/`locked`), `progress`, `missing[]`. **Unknown id → `isError: "unknown milestone"`** (fail closed) |
| `get_milestones(path_to="<quest>")` | ordered prerequisite chain with per-quest status |
| `filter="done"` / `"locked"` / `"all"` | status slices |

`id` vs `filter` vs `path_to` are mutually exclusive. The gate for any claim (QA timing rows, `outcome: reached`, SI "did that work") is **`status == "done"`** for the quest id — see [`qa/instructions.md`](../qa/instructions.md#critic-gate-required-before-claim) and [`skill-library/critic-check/SKILL.md`](../skill-library/critic-check/SKILL.md).

## The quest DAG

Tiers: 0 bootstrap · 1 first automation · 2 scaled science · 3 mid-game · 4 late-Nauvis/space · 5 Space Age planets & endgame. `opt` = optional side quest (excluded with `include_optional=false`). Checks read from the table below are exact (`factorio-mcp/mcp_milestones.py` — the SoT for ids, counts, and thresholds); `produced`/`consumed` are per-surface production totals/rates, `placed` are player-force entity counts. Rate-only gates (#873) carry no total fallback; `(peak)` latching keeps them stable across belt back-ups.

### Tier 0 — bootstrap

| Quest | Prereqs | Checks |
|---|---|---|
| `spawn` | — | agent_alive |
| `mine-iron` | `spawn` | produced iron-ore ≥10 |
| `mine-copper` | `spawn` | produced copper-ore ≥10 |
| `mine-coal` | `spawn` | produced coal ≥10 |
| `mine-stone` | `spawn` | produced stone ≥10 |
| `smelt-iron` | `mine-iron` | placed ≥4 mining drills (burner/electric/big) + ≥4 furnaces; produced iron-plate ≥50 |
| `smelt-copper` | `mine-copper` | produced copper-plate ≥10 |

### Tier 1 — first automation

| Quest | Prereqs | Checks |
|---|---|---|
| `steam-power` | `smelt-iron`, `smelt-copper`, `mine-coal` | placed offshore-pump + boiler + any electric pole; **wired** steam-engine; produced steam ≥10 |
| `red-science-start` | `steam-power`, `smelt-iron`, `smelt-copper` | produced + consumed automation-science-pack ≥10 each (#818) |
| `electric-mining` | `red-science-start` | placed ≥4 **powered** electric/big mining drills dropping onto a belt (#866) |
| `belt-mall` | `red-science-start` | placed ≥2 **wired** assemblers + ≥2 chests + ≥3 inserters; produced transport-belt ≥50 |
| `circuit-mall` | `belt-mall` | placed ≥4 **wired** assemblers + ≥4 chests + ≥6 inserters; produced electronic-circuit ≥50 |
| `iron-smelt-line` | `electric-mining`, `circuit-mall`, `mine-stone` | produced iron-plate ≥1.0/s (rate-only); placed ≥4 furnaces |
| `copper-smelt-line` | `electric-mining`, `circuit-mall`, `mine-stone` | produced copper-plate ≥1.0/s (rate-only); placed ≥4 furnaces |

### Tier 2 — scaled science

| Quest | Prereqs | Checks |
|---|---|---|
| `red-science-scaled` | `electric-mining`, `iron-smelt-line`, `copper-smelt-line` | produced + consumed red packs ≥0.4/s each (rate-only); placed ≥2 labs |
| `green-circuits` | `iron-smelt-line`, `copper-smelt-line` | produced electronic-circuit ≥2.0/s (rate-only) |
| `steel-smelting` | `iron-smelt-line` | produced steel-plate ≥0.2/s (rate-only) |
| `defense` *(opt)* | `red-science-scaled` | placed ≥10 walls/gates + ≥4 **armed/powered** turrets (ammo / electric / fluid) |
| `green-science-scaled` | `red-science-scaled`, `green-circuits` | produced + consumed logistic packs ≥0.35/s each (rate-only) |

### Tier 3 — mid-game

| Quest | Prereqs | Checks |
|---|---|---|
| `scale-mining` | `green-science-scaled` | placed ≥10 **powered** electric/big mining drills dropping onto a belt (#866) |
| `scale-iron` | `green-science-scaled` | produced iron-plate ≥2.5/s (rate-only) |
| `scale-copper` | `green-science-scaled` | produced copper-plate ≥2.0/s (rate-only) |
| `power-expansion` | `green-science-scaled` | placed any of: (≥4 **belt-fed** boilers AND ≥8 **wired** steam engines) / ≥20 **wired** solar panels / ≥1 nuclear reactor + ≥1 **wired** steam turbine (#870) |
| `oil-processing` | `green-science-scaled`, `steel-smelting` | placed pumpjack + oil-refinery + ≥2 chemical plants; refined petroleum-gas ≥100 |
| `red-circuits` | `oil-processing`, `scale-copper` | produced advanced-circuit ≥0.35/s (rate-only) |
| `blue-science-scaled` | `red-circuits`, `power-expansion`, `scale-mining`, `scale-iron` | produced + consumed chemical packs ≥0.3/s each (rate-only) |

### Tier 4 — late Nauvis & space science

| Quest | Prereqs | Checks |
|---|---|---|
| `robotics` *(opt)* | `blue-science-scaled` | produced ≥10 construction robots; placed roboport |
| `scale-iron-2` | `blue-science-scaled` | produced iron-plate ≥6.0/s (rate-only) |
| `scale-copper-2` | `blue-science-scaled` | produced copper-plate ≥4.0/s (rate-only) |
| `scale-steel` | `blue-science-scaled` | produced steel-plate ≥0.5/s (rate-only) |
| `blue-circuits` | `scale-iron-2`, `scale-copper-2` | produced processing-unit ≥0.15/s (rate-only) |
| `purple-science-scaled` | `scale-steel`, `scale-iron-2` | produced + consumed production packs ≥0.3/s each (rate-only) |
| `yellow-science-scaled` | `blue-circuits` | produced + consumed utility packs ≥0.3/s each (rate-only) |
| `rocket-silo` | `blue-circuits` | produced ≥10 rocket parts; placed rocket silo |
| `space-science` | `rocket-silo` | produced + consumed space-science packs ≥0.15/s each (rate-only) |
| `nuclear-power` *(opt)* | `blue-science-scaled` | placed nuclear reactor + heat exchanger + **wired** steam turbine; produced uranium-fuel-cell ≥1; produced steam ≥100 |

### Tier 5 — Space Age planets & endgame

| Quest | Prereqs | Checks |
|---|---|---|
| `vulcanus-foundry` | `space-science` | placed **wired** foundry; produced molten-iron or molten-copper ≥10 |
| `vulcanus-tungsten` | `vulcanus-foundry` | produced any of tungsten-plate / tungsten-carbide ≥10 |
| `metallurgic-science` | `vulcanus-tungsten` | produced + consumed metallurgic packs ≥0.15/s each (rate-only) |
| `fulgora-em-plant` | `space-science` | placed electromagnetic plant + recycler; produced holmium-ore ≥10 |
| `fulgora-superconductor` | `fulgora-em-plant` | produced any of superconductor / supercapacitor ≥10 |
| `electromagnetic-science` | `fulgora-superconductor` | produced + consumed EM packs ≥0.15/s each (rate-only) |
| `gleba-biochamber` | `space-science` | placed biochamber + agricultural tower; produced nutrients ≥10 |
| `gleba-carbon-fiber` | `gleba-biochamber` | produced carbon fiber ≥10 |
| `agricultural-science` | `gleba-carbon-fiber` | produced + consumed agricultural packs ≥0.15/s each (rate-only) |
| `aquilo-cryo-plant` | `metallurgic-science`, `electromagnetic-science`, `agricultural-science`, `purple-science-scaled`, `yellow-science-scaled` | placed **wired** cryogenic plant + ≥10 heat pipes; produced fluoroketone-hot ≥10 |
| `aquilo-quantum` | `aquilo-cryo-plant` | produced quantum processor ≥10 |
| `cryogenic-science` | `aquilo-quantum` | produced + consumed cryogenic packs ≥0.15/s each (rate-only) |
| `fusion-power` | `cryogenic-science` | placed fusion reactor + **wired** fusion generator; produced fusion-plasma ≥10 |
| `victory` | `fusion-power` | victory (live game-state win, never achievements) |

## Consumers

- **`get_milestones` MCP tool** — player / QA / SI gate (above).
- **`run-monitor/`** — one read-only `milestone_snapshot` RCON round-trip per poll, evaluated in-process by `evaluate_snapshot` (#814).
- **Live tests** — `factorio-mcp/live_tests/test_live_core.py` covers the DAG read-only contract incl. #818, the #873 `peak_1m` latch, and the #882 working-setup primitives (fluid guard / armed / connected).
- **Skills** — `goal-stack` / `critic-check` (SI, slimmed to `get_milestones` in #814). The per-quest `skills[]` field exists on rows but is empty in this slice; SI composes how-skills from quest semantics.

## Related docs

- Stable delivery phases: [`roadmap.md`](roadmap.md)
- Player harness & Space Age north star: [`architecture.md`](architecture.md)
- Durable *why*: [`staging-retire-goal-stack-critic.md`](staging-retire-goal-stack-critic.md) (**ingested 2026-12-15** as `decisions/retire-goal-stack-critic.md`); [`staging-play-milestone-ladder.md`](staging-play-milestone-ladder.md) (staged for PM backport); [`staging-873-rate-only-milestones.md`](staging-873-rate-only-milestones.md) (rate-only + `peak_1m` latch, staged for PM backport)
- Historical ladder slices: `docs/plans/459-*`, `461-*`, `462-*`, `464-*`, `509-*`…`512-*` (retired IDs; kept unedited as history)