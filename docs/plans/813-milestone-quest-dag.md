# Plan: Add square-1 milestone quest DAG and `get_milestones` MCP tool in `factorio-mcp/`

**GitHub issue:** [#813](https://github.com/s1rlon/factogent/issues/813) (also folds in [#818](https://github.com/s1rlon/factogent/issues/818))
**After merge:** [#776](https://github.com/s1rlon/factogent/pull/776) @ `ed40080` on `main` (mod **0.3.84** / MCP **0.3.84**)

> **Queue note:** `P2, parallel`. Self-contained additive slice inside `factorio-mcp/` + `factorio-api/mod/factogent-api/milestone_snapshot.lua`. Retiring the legacy `goal-stack/` and `critic/` directories and migrating `player/` + `qa/` + `run-monitor/` + skills + CI to `get_milestones` follows in [#814](https://github.com/s1rlon/factogent/issues/814) (PR [#816](https://github.com/s1rlon/factogent/pull/816)).
> **PR-size override (consultant, 2026-12-15):** The 2,000-line churn gate (`scripts/check_pr_contract.py`, `additions + deletions < 2000`, [#852](https://github.com/s1rlon/factogent/issues/852)) is explicitly waived via consultant admin-merge override for `#813` and `#814` given the square-1 rework scope (expected `#813` churn is ~560–760 lines and still passes naturally).

## Goal

Roll the entire milestone system cleanly into **`factorio-mcp/`** from square 1 — one self-contained Python module (`factorio-mcp/milestones.py`) + one tiny read-only mod helper (`milestone_snapshot.lua`) → one MCP tool **`get_milestones`** mirroring `get_research` (`#781`):

1. **Bite-sized, single-goal quest DAG** (`prerequisites`, `optional`, `tier`, `skills`, `unlocks`) from `spawn` through Space Age `victory` — every quest is **one concrete, 2–5 minute objective** (1–2 checks max, never a 4-part compound wall) so agents stay focused and finish what they start:
   - Starter bootstrap (`mine-*`, `smelt-iron` / `smelt-copper` ≥ 10, `steam-power`, `red-science-start`)
   - Early automation (`electric-mining`, `iron-smelt-line`, `copper-smelt-line`, `first-assemblers`, `red-science-scaled`, `green-circuits`) — stops hand-mining and hand-crafting
   - Mid-game scale-up (`scale-mining`, `scale-iron`, `scale-copper`, `power-expansion`, `oil-processing`, `red-circuits`, `blue-science-scaled`) — prevents limping through midgame on 4 furnaces
   - Late-Nauvis scale-up (`scale-iron-2`, `scale-copper-2`, `scale-steel`, `blue-circuits`, `robotics`, `purple-science-scaled`, `yellow-science-scaled`, `rocket-silo`, `space-science`)
   - Space Age parallel inner planets (Vulcanus, Fulgora, Gleba) → Aquilo → `fusion-power` → `victory`
2. **#818 fold-in (anti-hand-feed science gate, [`docs/milestones.md:57`](../milestones.md)):** every scaled/automated science quest requires **both `produced` AND `consumed` flow** (`produced_per_sec >= R` or `produced_total >= T` **AND** `consumed_per_sec >= R` or `consumed_total >= T`). Hand-fed / gifted packs that were consumed without sustained pack production **cannot** pass (`#818` stays open until `#813` lands and is verified).
3. **Sticky `recommended` focus pin:** alongside `milestones`, `get_milestones` returns a single **`recommended`** quest ID (and `progress` fraction `0.0..1.0` per available quest), choosing the **lowest-tier non-optional available quest with the highest partial progress** — so if an agent is 3/4 drills into `electric-mining`, `get_milestones` keeps nudging it to finish that quest instead of wandering onto 3 other parallel quests.
4. **Declarative, non-regressing live checks (1 RCON round-trip, zero brittle tile-layout assertions):**
   - **Whole-surface player-force placed entities with minimum counts** (`placed_all` / `placed_any` over `surface.count_entities_filtered({force = "player", name = ...})`, non-ghost only) — zero FoW leak.
   - **`production_stats` `rate_or_total` checks** (`1m` rate `>= R` **OR** lifetime total `>= T`) — forces real sustained automation while **never regressing** if research or a line briefly pauses later.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Quest DAG (`factorio-mcp/milestones.py`)

```python
@dataclass(frozen=True)
class RateOrTotal:
    item: str
    min_per_sec: float = 0.0   # 1m window rate; 0 = total-only check
    min_total: int = 0         # lifetime total fallback/threshold

@dataclass(frozen=True)
class PlacedReq:
    entities: tuple[str, ...]  # OR across tiers (e.g. stone/steel/electric furnace)
    min_count: int = 1

@dataclass(frozen=True)
class MilestoneCheck:
    agent_alive: bool = False
    produced_all: tuple[RateOrTotal, ...] = ()
    produced_any: tuple[RateOrTotal, ...] = ()
    consumed_all: tuple[RateOrTotal, ...] = ()
    placed_all: tuple[PlacedReq, ...] = ()
    placed_any: tuple[tuple[PlacedReq, ...], ...] = ()  # OR across alternative setups (steam/solar/nuclear)
    victory: bool = False

@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    summary: str
    tier: int
    prerequisites: tuple[str, ...]
    skills: tuple[str, ...]
    check: MilestoneCheck
    optional: bool = False
    surface: str = "nauvis"
```

Common entity-tier groups:
- `POLE_NAMES = ("small-electric-pole", "medium-electric-pole", "big-electric-pole", "substation")`
- `FURNACE_NAMES = ("stone-furnace", "steel-furnace", "electric-furnace", "foundry")`
- `ELECTRIC_DRILL_NAMES = ("electric-mining-drill", "big-mining-drill")`
- `ASSEMBLER_NAMES = ("assembling-machine-1", "assembling-machine-2", "assembling-machine-3")`
- `LAB_NAMES = ("lab", "biolab")`
- `TURRET_NAMES = ("gun-turret", "laser-turret", "flamethrower-turret")`

### Full Quest Table (Bite-Sized Single Objectives; `#818` Produced + Consumed on Scaled Science)

| Tier | ID | Prerequisites | Declarative Check (1–2 checks max) | Optional |
|---|---|---|---|---|
| 0 | `spawn` | `()` | `agent_alive=True` | no |
| 0 | `mine-iron` | `("spawn",)` | `produced: iron-ore >= 10` | no |
| 0 | `mine-copper` | `("spawn",)` | `produced: copper-ore >= 10` | no |
| 0 | `mine-coal` | `("spawn",)` | `produced: coal >= 10` | no |
| 0 | `mine-stone` | `("spawn",)` | `produced: stone >= 10` | no |
| 0 | `smelt-iron` | `("mine-iron",)` | `produced: iron-plate >= 10` | no |
| 0 | `smelt-copper` | `("mine-copper",)` | `produced: copper-plate >= 10` | no |
| 1 | `steam-power` | `("smelt-iron", "smelt-copper", "mine-coal")` | `placed: 1 offshore-pump, 1 boiler, 1 steam-engine, 1 pole` | no |
| 1 | `red-science-start` | `("steam-power", "smelt-iron", "smelt-copper")` | `produced & consumed: automation-science-pack >= 10` | no |
| 1 | `electric-mining` | `("red-science-start",)` | `placed: >=4 electric/big drills` | no |
| 1 | `iron-smelt-line` | `("red-science-start",)` | `placed: >=4 furnaces` + `produced: iron-plate >=0.5/s or 100` | no |
| 1 | `copper-smelt-line` | `("red-science-start",)` | `placed: >=4 furnaces` + `produced: copper-plate >=0.5/s or 100` | no |
| 1 | `first-assemblers` | `("red-science-start",)` | `placed: >=2 assemblers` | no |
| 2 | `red-science-scaled` | `("electric-mining", "iron-smelt-line", "copper-smelt-line", "first-assemblers")` | `placed: >=2 labs` + `produced & consumed: automation-science-pack >=0.25/s or 100` (#818) | no |
| 2 | `green-circuits` | `("iron-smelt-line", "copper-smelt-line", "first-assemblers")` | `produced: electronic-circuit >=0.5/s or 150` | no |
| 2 | `steel-smelting` | `("iron-smelt-line",)` | `produced: steel-plate >=20` | no |
| 2 | `defense` | `("red-science-scaled",)` | `placed: >=10 wall/gate, >=4 turrets` | **yes** |
| 2 | `green-science-scaled` | `("red-science-scaled", "green-circuits")` | `produced & consumed: logistic-science-pack >=0.25/s or 120` (#818) | no |
| 3 | `scale-mining` | `("green-science-scaled",)` | `placed: >=10 electric/big drills` | no |
| 3 | `scale-iron` | `("green-science-scaled",)` | `produced: iron-plate >=2.0/s or 800` | no |
| 3 | `scale-copper` | `("green-science-scaled",)` | `produced: copper-plate >=1.5/s or 600` | no |
| 3 | `power-expansion` | `("green-science-scaled",)` | `placed_any: (>=4 boilers & >=8 steam-engines) OR (>=20 solar-panel) OR (>=1 nuclear-reactor)` | no |
| 3 | `oil-processing` | `("green-science-scaled", "steel-smelting")` | `placed: >=1 pumpjack, >=1 oil-refinery, >=2 chemical-plant` | no |
| 3 | `red-circuits` | `("oil-processing", "scale-copper")` | `produced: advanced-circuit >=0.25/s or 100` | no |
| 3 | `blue-science-scaled` | `("red-circuits", "power-expansion", "scale-mining", "scale-iron")` | `produced & consumed: chemical-science-pack >=0.2/s or 120` (#818) | no |
| 4 | `robotics` | `("blue-science-scaled",)` | `placed: >=1 roboport` + `produced: construction-robot >=10` | **yes** |
| 4 | `scale-iron-2` | `("blue-science-scaled",)` | `produced: iron-plate >=6.0/s or 4000` | no |
| 4 | `scale-copper-2` | `("blue-science-scaled",)` | `produced: copper-plate >=4.0/s or 2500` | no |
| 4 | `scale-steel` | `("blue-science-scaled",)` | `produced: steel-plate >=0.5/s or 300` | no |
| 4 | `blue-circuits` | `("scale-iron-2", "scale-copper-2")` | `produced: processing-unit >=0.1/s or 50` | no |
| 4 | `purple-science-scaled` | `("scale-steel", "scale-iron-2")` | `produced & consumed: production-science-pack >=0.2/s or 120` (#818) | no |
| 4 | `yellow-science-scaled` | `("blue-circuits",)` | `produced & consumed: utility-science-pack >=0.2/s or 120` (#818) | no |
| 4 | `rocket-silo` | `("blue-circuits",)` | `placed: >=1 rocket-silo` + `produced: rocket-part >=10` | no |
| 4 | `space-science` | `("rocket-silo",)` | `produced & consumed: space-science-pack >=0.1/s or 100` (#818) | no |
| 5 | `vulcanus-foundry` | `("space-science",)` | `placed: >=1 foundry` (`surface="vulcanus"`) | no |
| 5 | `vulcanus-tungsten` | `("vulcanus-foundry",)` | `produced_any: tungsten-plate >=10 OR tungsten-carbide >=10` (`surface="vulcanus"`) | no |
| 5 | `metallurgic-science` | `("vulcanus-tungsten",)` | `produced & consumed: metallurgic-science-pack >=0.1/s or 100` (#818) | no |
| 5 | `fulgora-em-plant` | `("space-science",)` | `placed: >=1 electromagnetic-plant, >=1 recycler` (`surface="fulgora"`) | no |
| 5 | `fulgora-superconductor` | `("fulgora-em-plant",)` | `produced_any: superconductor >=10 OR supercapacitor >=10` (`surface="fulgora"`) | no |
| 5 | `electromagnetic-science` | `("fulgora-superconductor",)` | `produced & consumed: electromagnetic-science-pack >=0.1/s or 100` (#818) | no |
| 5 | `gleba-biochamber` | `("space-science",)` | `placed: >=1 biochamber, >=1 agricultural-tower` (`surface="gleba"`) | no |
| 5 | `gleba-carbon-fiber` | `("gleba-biochamber",)` | `produced: carbon-fiber >=10` (`surface="gleba"`) | no |
| 5 | `agricultural-science` | `("gleba-carbon-fiber",)` | `produced & consumed: agricultural-science-pack >=0.1/s or 100` (#818) | no |
| 5 | `aquilo-cryo-plant` | `("metallurgic-science", "electromagnetic-science", "agricultural-science", "purple-science-scaled", "yellow-science-scaled")` | `placed: >=1 cryogenic-plant, >=10 heat-pipe` (`surface="aquilo"`) | no |
| 5 | `aquilo-quantum` | `("aquilo-cryo-plant",)` | `produced: quantum-processor >=10` (`surface="aquilo"`) | no |
| 5 | `cryogenic-science` | `("aquilo-quantum",)` | `produced & consumed: cryogenic-science-pack >=0.1/s or 100` (#818) | no |
| 5 | `fusion-power` | `("cryogenic-science",)` | `placed: >=1 fusion-reactor, >=1 fusion-generator` | no |
| 5 | `victory` | `("fusion-power",)` | `victory=True` | no |

Graph & evaluator helpers in `factorio-mcp/milestones.py`:
- `validate_dag()` (unique IDs, valid prerequisites, Kahn's topological sort — zero cycles)
- `unlocks_of(id)`, `available_milestones(completed)`, `status_of(id, completed)`, `path_to(target_id, completed)`
- `evaluate_snapshot(snapshot)` → `(completed_ids, missing_by_id, progress_by_id)` where:
  - `progress` is a `0.0..1.0` completion fraction (average of each sub-check's `min(1.0, actual / target)`).
  - `missing[]` prints exact progress gaps (e.g. `"placed:electric-drills 3/4"`, `"produced:logistic-science-pack 0.0/0.25 per_sec (total 0/120)"`).
- `recommended_milestone(available, progress_by_id)`:
  - Picks the single best next quest among non-optional `available` quests (falling back to optional only if no non-optional remain), sorted by `(tier asc, -progress desc, dag_index asc)` — so **partially started quests stay sticky** until finished!
- `snapshot_request_args()` → derives `{items, entities, surfaces}` automatically from `MILESTONES` so the mod never hardcodes quest names.

## Contract

### 1. Mod helper: `factorio-api/mod/factogent-api/milestone_snapshot.lua` + `control.lua`
- Read-only, non-spawning remote **`factogent.milestone_snapshot(args)`**:
  - `agent_alive`: `agent.find_agent_character(surface, force) ~= nil` (never spawns)
  - `surfaces`: existing surface names
  - `production`: per-surface + summed `"all"` `{[item] = {produced_total, consumed_total, produced_per_sec, consumed_per_sec}}` via `force.get_item_production_statistics(surface)` using `get_input_count`, `get_output_count`, and `get_flow_count` on `defines.flow_precision_index.one_minute` `/ 60` (quality-aware, dot-calls only, matching `production_stats.lua`)
  - `placed`: per-surface `{[entity] = count}` via `surface.count_entities_filtered({force = "player", name = entity})` (non-ghost player-owned entities only — in Factorio, ghosts have `name == "entity-ghost"`, so filtering by concrete entity `name` excludes ghosts; verified live!)
  - `victory`: boolean via `pcall(function() return game.finished end)` (never achievements)
- Wrapped in `util.ok_result(...)` (automatically carries `tick`).

### 2. MCP tool: `get_milestones` (`factorio-mcp/mcp_constants.py` + `mcp_actions.py` + `server.py`)
- `readOnlyHint: true`, `idempotentHint: true`, `additionalProperties: false`.
- Args:
  - `id` (optional string) — single quest detail (`unknown milestone` if missing).
  - `filter` (optional `"available" | "done" | "locked" | "all"`, default `"available"` when neither `id` nor `path_to` is set).
  - `path_to` (optional string) — ordered remaining quest chain to reach `path_to` (`unknown milestone` if missing).
  - `include_optional` (optional boolean, default `true`) — filters optional side-quests in browse mode only.
  - Mutual exclusion: `id` cannot combine with `filter`/`path_to`; `path_to` cannot combine with `filter` (`bad arguments`).
- Response: `{ok: true, tick, recommended, summary: {done, available, locked, total}, milestones: [{id, title, summary, tier, optional, status, progress?, prerequisites, unlocks, skills, missing?}]}` (`progress` and `missing` included on incomplete `available`/explicit `id` rows, omitted on `done` rows).

### 3. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time (currently `0.3.84` / `0.3.84` → `0.3.85` / `0.3.85`).

## Scope

### In scope
- `factorio-mcp/milestones.py` — bite-sized square-1 quest DAG with `#818` produced+consumed science checks, graph helpers (`validate_dag`, `available_milestones`, `path_to`, `unlocks_of`, `recommended_milestone`), and declarative snapshot evaluator with `progress` + `missing[]`.
- `factorio-api/mod/factogent-api/milestone_snapshot.lua` + `control.lua` + `info.json`.
- `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`.
- `docs/factorio-api.md`, `docs/staging-milestone-quest-dag.md`, `docs/memory.md`.
- `factorio-mcp/test_offline.py`:
  - DAG invariants (acyclic, valid prereqs, `steam-power` before `red-science-start`, scale-up gates before `blue-science-scaled`/`purple-science-scaled`, parallel branches).
  - **#818 anti-hand-feed regression test:** offline fixture where packs are consumed (`consumed_per_sec = 0.5, consumed_total = 200`) with `produced_total = 0, produced_per_sec = 0` MUST NOT complete `red-science-start`, `red-science-scaled`, `green-science-scaled`, or any other science quest (and vice versa: produced with 0 consumed MUST NOT complete).
  - Declarative evaluator tests (`placed_all`, `placed_any`, `rate_or_total` pass on rate OR total, `recommended_milestone` sticky partial-progress selection).
  - `get_milestones` tool schema/routing/error tests + Lua `no-spawn`/`force="player"` guards.
- `factorio-mcp/live_tests/test_live_core.py` (post-#832):
  - `get_milestones()` before spawn never spawns character (`spawn` available, `get_state` has no `agent`).
  - After spawn shows 4 parallel mining quests `available` + non-null `recommended`; `path_to="blue-science-scaled"` includes `iron-smelt-line` and `scale-iron`; `id="steam-power"` lists `missing`; unknown `id` errors.
  - **Live API verifications:** (a) placing an `entity-ghost` (e.g. `stone-furnace` ghost via test-only RCON `create_entity{name="entity-ghost", inner_name="stone-furnace", force="player"}`) does **NOT** increment `placed["stone-furnace"]` from `surface.count_entities_filtered`; (b) `game.finished` under `pcall` returns `false` on an active save without raising; (c) #818 live check: feeding gifted packs into a lab without producing them does not satisfy `red-science-start` / `red-science-scaled` (clean up fixture afterward).

### Out of scope
- Deleting `goal-stack/` and `critic/` directories, migrating `run-monitor/`, `factorio-api/compose/`, `player/`, `qa/`, `skill-library/`, `.opencode/agents/qa.md`, and `ci.yml` — tracked cleanly in [#814](https://github.com/s1rlon/factogent/issues/814) (PR [#816](https://github.com/s1rlon/factogent/pull/816)) right after this PR lands.

## Acceptance & Verification

1. Offline CI green (including legacy `goal-stack` and `critic` suites until `#814` retires them, plus all new `milestones.py` + `#818` anti-hand-feed + `get_milestones` tests; churn gate <2,000 lines per `#852`, expected ~560–760 churn, with consultant admin-merge override authorized if needed).
2. Live Factorio 2.1 test passes for `get_milestones` (`available`, `recommended`, `id`, `path_to`, `progress`, `missing`, non-spawning, ghost exclusion on `count_entities_filtered`, `game.finished` under `pcall`, `#818` consumption-without-production rejection, unknown id).

## Risks & Notes

- **#818 stays open until `#813` merges and passes live verification.**
- **Factorio 2.1 `game.finished`, `count_entities_filtered` ghost exclusion, and `get_flow_count`:** all verified live in `test_live_core.py` (reusing `production_stats.lua`'s exact quality-aware `get_flow_count` + `defines.flow_precision_index.one_minute` pattern).
- **Expected churn:** ~560–760 lines (additions + deletions).
