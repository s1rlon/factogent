# Plan: Redesign milestones as a progression DAG with declarative `production_stats` and placed-entity checks

**GitHub issue:** [#813](https://github.com/s1rlon/factogent/issues/813)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P2, parallel`. Foundation for [#814](https://github.com/s1rlon/factogent/issues/814) (`get_milestones` MCP tool). Pure Python under `goal-stack/` + `critic/` + docs — zero mod Lua changes, zero conflict with open mod/MCP slices.

## Goal

Reset the milestone system from square 1 (per consultant direction) as a clean, progression-accurate **quest dependency graph (DAG)** — just like Factorio's tech tree — backed by two simple, non-regressing, declarative live-state checks:

1. **`get_production_stats` lifetime counters** (`produced_total >= N` for ores/plates/intermediates; `consumed_total >= N` for science packs — never regresses when items are spent or research completes).
2. **Placed-entity counts** (`observe_counts` player-force non-ghost entities for infrastructure milestones like `steam-power`, `defense`, `oil-processing`, `robotics`, `rocket-silo`, planet crafters, and `fusion-power`; plus `get_state.agent` for `spawn` and live win signal for `victory`).

This replaces the brittle flat list (where `lab-placed` and `automation-researched` previously appeared *before* `steam-power-online`) and drops artificial intermediate gates (`assembling-machine-held`, `assembler-producing`, `*-automated` structural checklists) in favor of outcome-driven quests (`red-science`, `green-science`, `blue-science`, …).

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Quest DAG (Square-1 Progression)

Every node is a frozen dataclass `Milestone`:
```python
@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    summary: str
    tier: int                         # 0..5
    prerequisites: tuple[str, ...]    # parent quest IDs (DAG edges)
    skills: tuple[str, ...]           # relevant how-skills from skill-library/
    check: MilestoneCheck             # declarative live check (below)
    optional: bool = False            # true for side-quests like defense
    surface: str = "nauvis"           # target surface for stats/entity checks
```

Declarative `MilestoneCheck`:
- `agent_alive: bool = False` — requires `state["agent"]` present (`spawn`)
- `produced_any: tuple[tuple[str, int], ...] = ()` — passes if **any** `(item, min_total)` has `produced_total >= min_total` (e.g. `tungsten-plate` or `tungsten-carbide`)
- `produced_all: tuple[tuple[str, int], ...] = ()` — passes if **all** `(item, min_total)` have `produced_total >= min_total`
- `consumed_all: tuple[tuple[str, int], ...] = ()` — passes if **all** `(item, min_total)` have `consumed_total >= min_total`
- `placed_all: tuple[tuple[str, ...], ...] = ()` — list of requirement groups; each group is a tuple of acceptable entity names (OR within group, AND across groups), e.g. `(("offshore-pump",), ("boiler",), ("steam-engine",), ("small-electric-pole", "medium-electric-pole", "big-electric-pole", "substation"))`
- `victory: bool = False` — live game-state win check (never achievements)

### Full Quest Table

| Tier | ID | Prerequisites | Check (Declarative) | Optional |
|---|---|---|---|---|
| 0 | `spawn` | `()` | `agent_alive=True` | no |
| 0 | `mine-iron` | `("spawn",)` | `produced_all=(("iron-ore", 1),)` | no |
| 0 | `mine-copper` | `("spawn",)` | `produced_all=(("copper-ore", 1),)` | no |
| 0 | `mine-coal` | `("spawn",)` | `produced_all=(("coal", 1),)` | no |
| 0 | `mine-stone` | `("spawn",)` | `produced_all=(("stone", 1),)` | no |
| 0 | `smelt-iron` | `("mine-iron",)` | `produced_all=(("iron-plate", 1),)` | no |
| 0 | `smelt-copper` | `("mine-copper",)` | `produced_all=(("copper-plate", 1),)` | no |
| 1 | `steam-power` | `("smelt-iron", "smelt-copper", "mine-coal")` | `placed_all=(("offshore-pump",), ("boiler",), ("steam-engine",), POLE_NAMES)` | no |
| 1 | `red-science` | `("steam-power", "smelt-iron", "smelt-copper")` | `consumed_all=(("automation-science-pack", 1),)` | no |
| 2 | `green-science` | `("red-science",)` | `consumed_all=(("logistic-science-pack", 1),)` | no |
| 2 | `steel-smelting` | `("red-science",)` | `produced_all=(("steel-plate", 1),)` | no |
| 2 | `defense` | `("red-science",)` | `placed_all=(("stone-wall", "gate"), ("gun-turret", "laser-turret", "flamethrower-turret"))` | **yes** |
| 3 | `oil-processing` | `("green-science", "steel-smelting")` | `placed_all=(("pumpjack",), ("oil-refinery",), ("chemical-plant",))` | no |
| 3 | `blue-science` | `("oil-processing",)` | `consumed_all=(("chemical-science-pack", 1),)` | no |
| 3 | `robotics` | `("blue-science",)` | `placed_all=(("roboport",),)` + `produced_all=(("construction-robot", 1),)` | **yes** |
| 4 | `purple-science` | `("blue-science",)` | `consumed_all=(("production-science-pack", 1),)` | no |
| 4 | `yellow-science` | `("blue-science",)` | `consumed_all=(("utility-science-pack", 1),)` | no |
| 4 | `rocket-silo` | `("blue-science",)` | `placed_all=(("rocket-silo",),)` | no |
| 4 | `space-science` | `("rocket-silo",)` | `consumed_all=(("space-science-pack", 1),)` | no |
| 5 | `vulcanus-foundry` | `("space-science",)` | `placed_all=(("foundry",),)` (`surface="vulcanus"`) | no |
| 5 | `vulcanus-tungsten` | `("vulcanus-foundry",)` | `produced_any=(("tungsten-plate", 1), ("tungsten-carbide", 1))` (`surface="vulcanus"`) | no |
| 5 | `metallurgic-science` | `("vulcanus-tungsten",)` | `consumed_all=(("metallurgic-science-pack", 1),)` | no |
| 5 | `fulgora-em-plant` | `("space-science",)` | `placed_all=(("electromagnetic-plant",), ("recycler",))` (`surface="fulgora"`) | no |
| 5 | `fulgora-superconductor` | `("fulgora-em-plant",)` | `produced_any=(("superconductor", 1), ("supercapacitor", 1))` (`surface="fulgora"`) | no |
| 5 | `electromagnetic-science` | `("fulgora-superconductor",)` | `consumed_all=(("electromagnetic-science-pack", 1),)` | no |
| 5 | `gleba-biochamber` | `("space-science",)` | `placed_all=(("biochamber",), ("agricultural-tower",))` (`surface="gleba"`) | no |
| 5 | `gleba-carbon-fiber` | `("gleba-biochamber",)` | `produced_all=(("carbon-fiber", 1),)` (`surface="gleba"`) | no |
| 5 | `agricultural-science` | `("gleba-carbon-fiber",)` | `consumed_all=(("agricultural-science-pack", 1),)` | no |
| 5 | `aquilo-cryo-plant` | `("metallurgic-science", "electromagnetic-science", "agricultural-science", "purple-science", "yellow-science")` | `placed_all=(("cryogenic-plant",), ("heat-pipe",))` (`surface="aquilo"`) | no |
| 5 | `aquilo-quantum` | `("aquilo-cryo-plant",)` | `produced_all=(("quantum-processor", 1),)` (`surface="aquilo"`) | no |
| 5 | `cryogenic-science` | `("aquilo-quantum",)` | `consumed_all=(("cryogenic-science-pack", 1),)` | no |
| 5 | `fusion-power` | `("cryogenic-science",)` | `placed_all=(("fusion-reactor",), ("fusion-generator",))` | no |
| 5 | `victory` | `("fusion-power",)` | `victory=True` | no |

*(Note: science packs are usually consumed on Nauvis labs even when crafted on other planets; `consumed_all` checks across available/summed surfaces or Nauvis default, documented cleanly in the evaluator!)*

## Graph & Evaluator API

### 1. `goal-stack/` (`goal-stack/milestones.py` + `goal-stack/graph.py`)
- `MILESTONES` + `MILESTONES_BY_ID`
- `unlocks_of(milestone_id) -> tuple[str, ...]` — reverse edges (quests that list `milestone_id` in `prerequisites`)
- `validate_dag(milestones)` — verifies unique IDs, all `prerequisites` exist, and Kahn's topological sort succeeds (zero cycles)
- `available_milestones(completed: set[str]) -> list[Milestone]` — all incomplete milestones whose `prerequisites` are all in `completed`
- `status_of(milestone_id, completed: set[str]) -> Literal["done", "available", "locked"]`
- `path_to(target_id: str, completed: set[str]) -> list[Milestone]` — topologically ordered remaining prerequisite chain + `target_id` (excluding already-completed quests; raises `KeyError` on unknown `target_id`)

### 2. `critic/` (`critic/predicates.py` + `critic/verify_milestone.py`)
- Replace the fragmented per-tier predicate modules (`automation.py`, `midgame.py`, `nauvis_exit.py` — keep or slim/delete dead code cleanly) with one unified declarative evaluator `evaluate_milestone(milestone_id, *, state=None, production_stats=None, observe_counts=None, ...)` returning `CheckResult(ok, check, detail)` where `detail` includes a structured `missing: list[str]` (e.g. `["placed:steam-engine", "consumed:automation-science-pack>=1"]`) so both agents and `get_milestones` (`#814`) immediately see *what is left*.
- Also provide `evaluate_all(*, state=None, production_stats=None, observe_counts=None)` returning `(completed_ids, results_by_id)` for fast single-pass evaluation by `get_milestones` (`#814`).
- `critic/verify_milestone.py` CLI stays working with the new IDs and declarative evaluator (fail-closed on unknown IDs).

## Scope

### In scope
- `goal-stack/milestones.py` — square-1 quest DAG definitions, `MilestoneCheck`, `MILESTONES_BY_ID`.
- `goal-stack/graph.py` — `validate_dag`, `unlocks_of`, `available_milestones`, `status_of`, `path_to`.
- `goal-stack/README.md` + `goal-stack/test_goal_stack.py` (or existing test module) — DAG invariants (acyclic, valid prereqs, `available`, `path_to`, `unlocks`).
- `critic/predicates.py`, `critic/verify_milestone.py`, `critic/README.md`, and `critic/` unit tests — unified declarative evaluator (`production_stats` + `observe_counts` + `state`), `missing[]` diagnostics, `evaluate_all`, and removal/cleanup of obsolete legacy structural predicates.
- `docs/milestones.md` — update to document the square-1 quest DAG and declarative checks.
- `docs/staging-milestone-quest-dag.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- Update any in-repo smoke scripts / tests referencing old milestone IDs (grep `factorio-mcp/smoke_goal_critic.py`, `critic/`, `goal-stack/`).

### Out of scope
- Exposing `get_milestones` over MCP — tracked in [#814](https://github.com/s1rlon/factogent/issues/814) right after this slice.
- Any Factorio mod Lua changes (`factorio-api/` untouched).
- Updating `player/instructions.md` / `qa/instructions.md` / `goal-stack/SKILL.md` / `critic-check/SKILL.md` to call `get_milestones` (done in `#814` once the MCP tool exists).

## Acceptance & Verification

1. **Offline CI green:**
   - `goal-stack` tests: DAG is strictly acyclic, every prerequisite exists, `available_milestones(set()) == ["spawn"]`, `available_milestones({"spawn"}) == ["mine-iron", "mine-copper", "mine-coal", "mine-stone"]`, `steam-power` precedes `red-science`, `path_to("blue-science", {"spawn", "mine-iron", "smelt-iron"})` returns the exact remaining topological chain, and inner planets (`vulcanus-foundry`, `fulgora-em-plant`, `gleba-biochamber`) all unlock in parallel after `space-science`.
   - `critic` tests: declarative evaluator passes/fails accurately for `agent_alive`, `produced_all`, `produced_any`, `consumed_all`, `placed_all` (including pole/turret OR-groups), reports accurate `missing[]`, fails closed on unknown IDs, and `evaluate_all` computes the full DAG status in one pass.
   - All existing CI test suites (`factorio-mcp`, `world-state`, `factorio-api`, `goal-stack`, `critic`, lint, PR-size gate <1,000 net lines) pass.

## Risks & Notes

- **Breaking rename of milestone IDs:** intentional per consultant ("going back to square 1 with the milestones"). Grep the whole repo for old milestone IDs (`burner-machines-placed`, `iron-plates-held`, `red-science-automated`, `logistic-science-automated`, `assembling-machine-placed`, etc.) during implementation so no test or smoke script is left pointing at removed IDs (update `smoke_goal_critic.py` and `critic/`/`goal-stack/` tests; leave historical `docs/plans/*.md` untouched).
- **Expected diff size:** ~450–750 lines net (with substantial deletions of old structural predicate code) — well under the 1,000-line CI gate.
