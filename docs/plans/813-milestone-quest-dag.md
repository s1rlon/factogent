# Plan: Add square-1 milestone quest DAG and `get_milestones` MCP tool in `factorio-mcp/`

**GitHub issue:** [#813](https://github.com/s1rlon/factogent/issues/813)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P2, parallel`. Self-contained additive slice inside `factorio-mcp/` + `factorio-api/mod/factogent-api/milestone_snapshot.lua`. Retiring the legacy `goal-stack/` and `critic/` directories and migrating `player/` + `qa/` + skills + CI to `get_milestones` follows in [#814](https://github.com/s1rlon/factogent/issues/814) (PR [#816](https://github.com/s1rlon/factogent/pull/816)).

## Goal

Roll the entire milestone system cleanly into **`factorio-mcp/`** from square 1 — one self-contained Python module (`factorio-mcp/milestones.py`) + one tiny read-only mod helper (`milestone_snapshot.lua`) → one MCP tool **`get_milestones`** mirroring `get_research` (`#781`):

1. **Progression-accurate quest DAG** (`prerequisites`, `optional`, `tier`, `skills`, `unlocks`) from `spawn` through Space Age `victory`, fixing `steam-power` before `red-science`, parallel early mining, parallel midgame branches, and parallel inner planets.
2. **Declarative, non-regressing live checks:**
   - **`production_stats` lifetime counters** (`produced_total >= N` for ores/plates/steel/intermediates; `consumed_total >= N` for every science pack color — never regresses when items are spent or research finishes).
   - **Whole-surface player-force placed entities** (`surface.count_entities_filtered({force = "player", name = ...})` — never misses distant steam islands or oilfields, zero FoW leak).
3. **`get_milestones` MCP tool** (`filter="available"|"done"|"locked"|"all"`, `id`, `path_to`, `include_optional`) evaluated in **1 RCON round-trip** with structured `missing[]` diagnostics, zero world writes, never spawns the character, never uses achievements.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Quest DAG (`factorio-mcp/milestones.py`)

```python
@dataclass(frozen=True)
class MilestoneCheck:
    agent_alive: bool = False
    produced_all: tuple[tuple[str, int], ...] = ()
    produced_any: tuple[tuple[str, int], ...] = ()
    consumed_all: tuple[tuple[str, int], ...] = ()
    placed_all: tuple[tuple[str, ...], ...] = ()   # OR within group, AND across groups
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

| Tier | ID | Prerequisites | Declarative Check | Optional |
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

Graph & evaluator helpers in `factorio-mcp/milestones.py`:
- `validate_dag()` (unique IDs, valid prerequisites, Kahn's topological sort — zero cycles)
- `unlocks_of(id)`, `available_milestones(completed)`, `status_of(id, completed)`, `path_to(target_id, completed)`
- `evaluate_snapshot(snapshot)` → `(completed_ids, missing_by_id)`
- `snapshot_request_args()` → derives `{items, entities, surfaces}` automatically from `MILESTONES` so the mod never hardcodes quest names.

## Contract

### 1. Mod helper: `factorio-api/mod/factogent-api/milestone_snapshot.lua` + `control.lua`
- Read-only, non-spawning remote **`factogent.milestone_snapshot(args)`**:
  - `agent_alive`: `agent.find_agent_character(surface, force) ~= nil` (never spawns)
  - `surfaces`: existing surface names
  - `production`: per-surface + summed `"all"` `{[item] = {produced_total, consumed_total}}` via `force.get_item_production_statistics(surface)` (quality-aware, dot-calls only, matching `production_stats.lua`)
  - `placed`: per-surface `{[entity] = count}` via `surface.count_entities_filtered({force = "player", name = entity})` (non-ghost player-owned entities only — zero FoW leak)
  - `victory`: boolean via `pcall(function() return game.finished end)` (never achievements)
- Wrapped in `util.ok_result(...)` (automatically carries `tick` once `#800` lands).

### 2. MCP tool: `get_milestones` (`factorio-mcp/mcp_constants.py` + `mcp_actions.py` + `server.py`)
- `readOnlyHint: true`, `idempotentHint: true`, `additionalProperties: false`.
- Args:
  - `id` (optional string) — single quest detail (`unknown milestone` if missing).
  - `filter` (optional `"available" | "done" | "locked" | "all"`, default `"available"` when neither `id` nor `path_to` is set).
  - `path_to` (optional string) — ordered remaining quest chain to reach `path_to` (`unknown milestone` if missing).
  - `include_optional` (optional boolean, default `true`) — filters optional side-quests in browse mode only.
  - Mutual exclusion: `id` cannot combine with `filter`/`path_to`; `path_to` cannot combine with `filter` (`bad arguments`).
- Response: `{ok: true, summary: {done, available, locked, total}, milestones: [{id, title, summary, tier, optional, status, prerequisites, unlocks, skills, missing?}]}` (`missing` present on incomplete `available`/explicit `id` rows, omitted on `done` rows).

### 3. Version pins
- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time.

## Scope

### In scope
- `factorio-mcp/milestones.py` — square-1 quest DAG, graph helpers (`validate_dag`, `available_milestones`, `path_to`, `unlocks_of`), and declarative snapshot evaluator.
- `factorio-api/mod/factogent-api/milestone_snapshot.lua` + `control.lua` + `info.json`.
- `factorio-mcp/mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`.
- `docs/factorio-api.md`, `docs/staging-milestone-quest-dag.md`, `docs/memory.md`.
- `factorio-mcp/test_offline.py` — DAG invariants (acyclic, valid prereqs, `steam-power` before `red-science`, parallel branches), declarative evaluator tests, `get_milestones` tool schema/routing/error tests, Lua `no-spawn`/`force="player"` guards.
- `factorio-mcp/test_live.py` — live Factorio 2.1 verification (`get_milestones()` before spawn never spawns character; after spawn shows 4 parallel mining quests `available`; `path_to="red-science"` includes `steam-power`; `id="steam-power"` lists `missing`; unknown `id` errors).

### Out of scope
- Deleting `goal-stack/` and `critic/` directories, updating `player/`/`qa/`/`skill-library/`/`ci.yml` — tracked cleanly in [#814](https://github.com/s1rlon/factogent/issues/814) (PR [#816](https://github.com/s1rlon/factogent/pull/816)) right after this PR lands so both PRs stay small and reviewable.

## Acceptance & Verification

1. Offline CI green (including legacy `goal-stack` and `critic` suites until `#814` retires them, plus all new `milestones.py` + `get_milestones` tests and PR-size gate <1,000 net lines).
2. Live Factorio 2.1 test passes for `get_milestones` (`available`, `id`, `path_to`, `missing`, non-spawning, unknown id).

## Risks & Notes

- **Factorio 2.1 `game.finished`:** verify under `pcall` in `test_live.py`.
- **Expected diff size:** ~480–680 lines net — clean, additive, well under the 1,000-line CI gate.
