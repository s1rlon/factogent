# Plan: Expose `get_milestones` MCP tool mirroring `get_research` (`available`, `done`, `locked`, `id`, `path_to`)

**GitHub issue:** [#814](https://github.com/s1rlon/factogent/issues/814)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P2, parallel` — **depends on [#813](https://github.com/s1rlon/factogent/issues/813)** (PR [#815](https://github.com/s1rlon/factogent/pull/815), Square-1 Quest DAG + declarative `critic/` evaluator). Implement after `#813` merges to `main`.

## Goal

Expose the quest dependency graph directly as a read-only Factorio MCP tool — **`get_milestones`** — with the exact same mental model as `get_research` (`#781`):

- Agents never have to stitch multi-tool JSON snapshots or shell out to `python3 critic/verify_milestone.py` just to check progress or decide what's next.
- Every MCP client (OpenCode, Codex CLI, QA, future harnesses) gets live-verified quest status (`done` / `available` / `locked`), prerequisite chains (`path_to`), and actionable `missing[]` diagnostics in **one MCP tool call**.
- Live verification stays 100% honest: read-only, never spawns the character, never uses achievements or cheat RCON, and checks **whole-surface** player-force entities (so distant oilfields / steam islands are never missed by a radius-bounded `observe_counts`).

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. Tool interface (`factorio-mcp/mcp_constants.py` + `factorio-mcp/mcp_actions.py`)

Tool name: **`get_milestones`** (`readOnlyHint: true`, `idempotentHint: true`).

Arguments (`additionalProperties: false`):
- **`id`** (optional string): return full detail for one milestone (`id`, `title`, `summary`, `tier`, `optional`, `status`, `prerequisites`, `unlocks`, `skills`, `missing` when incomplete). Unknown `id` → `isError` `"unknown milestone"`.
- **`filter`** (optional string, enum `["available", "done", "locked", "all"]`, default `"available"` when neither `id` nor `path_to` is set):
  - `"available"` — incomplete milestones whose `prerequisites` are all `done` (the parallel quest frontier).
  - `"done"` — all completed milestones.
  - `"locked"` — incomplete milestones with at least one unmet prerequisite.
  - `"all"` — every milestone in topological order.
- **`path_to`** (optional string): return the topologically ordered remaining quest chain (prerequisites + target) needed to reach `path_to` (excluding already-completed quests; empty list if already `done`; `isError` `"unknown milestone"` if unknown).
- **`include_optional`** (optional boolean, default `true`): when `false`, excludes `optional=True` side-quests (like `defense` / `robotics`) from browse results (never hides them from explicit `id` or `path_to`).
- Mutual exclusion: `id` cannot be combined with `path_to` or `filter` (`bad arguments`); `path_to` cannot be combined with `filter` (`bad arguments`).

Response payload (`ok: true`, plus `tick` once `#800` lands):
```json
{
  "ok": true,
  "summary": {"done": 7, "available": 2, "locked": 22, "total": 31},
  "milestones": [
    {
      "id": "steam-power",
      "title": "Steam power online",
      "summary": "...",
      "tier": 1,
      "optional": false,
      "status": "available",
      "prerequisites": ["smelt-iron", "smelt-copper", "mine-coal"],
      "unlocks": ["red-science"],
      "skills": ["power-poles-and-steam", "fluid-pipe-networks"],
      "missing": ["placed:steam-engine"]
    }
  ]
}
```
- `missing` is included on `available` and explicit `id` rows (and omitted on `done` rows) so the agent sees *exactly* what's left to finish the active quest.

### 2. Single-round-trip live snapshot (`factorio-api/mod/factogent-api/milestone_snapshot.lua` + `control.lua`)

Why a tiny mod helper instead of `observe_counts`: `observe_counts` is radius-bounded around `(x, y)` and would miss a steam island or oilfield 200+ tiles away from the character.

Add a tiny (~50 lines), strictly read-only, non-spawning remote **`factogent.milestone_snapshot(args)`**:
- Takes `{items = [...], entities = [...], surfaces = [...]}` (computed in Python from `goal-stack/milestones.py` so the mod never hardcodes quest definitions!).
- Returns:
  - `agent_alive`: boolean (`agent.find_agent_character(surface, force) ~= nil` — never spawns)
  - `surfaces`: list of existing surface names on `game.surfaces`
  - `production`: per-surface (and summed `"all"`) `{[item_name] = {produced_total, consumed_total}}` via `force.get_item_production_statistics(surface)` (same quality-aware helper pattern as `production_stats.lua`, dot-calls only!)
  - `placed`: per-surface `{[entity_name] = count}` via `surface.count_entities_filtered({force = "player", name = entity_name})` (non-ghost player-owned entities only — zero FoW leak because player-force entities are always player-owned!)
  - `victory`: boolean (`game.finished` or live win flag, read under `pcall` — never achievements)
- Wrapped in `util.ok_result(...)` (automatically picks up `tick` once `#800` lands).

### 3. Python evaluation (`factorio-mcp/mcp_actions.py` + `goal-stack/` + `critic/`)

- `factorio-mcp` calls `factogent.milestone_snapshot` once per `get_milestones` invocation, feeds the snapshot into `critic.evaluate_all(...)` + `goal_stack.graph` (`available_milestones`, `path_to`, `status_of`, `unlocks_of`), and formats the response JSON.
- `critic/verify_milestone.py` CLI remains functional for offline tests / scripts, while `player/` and `qa/` switch to `get_milestones` directly.

### 4. Version pins

- Bump `factorio-api/mod/factogent-api/info.json` patch version sequentially from `main` at implement time.
- Bump `factorio-mcp/mcp_constants.py` `SERVER_INFO` patch version sequentially from `main` at implement time; register `get_milestones` in `TOOLS` and note it in `SERVER_INSTRUCTIONS`.

## Scope

### In scope
- `factorio-api/mod/factogent-api/milestone_snapshot.lua` + `control.lua` — read-only, non-spawning `milestone_snapshot` remote (player-force entity counts + item production totals + `agent_alive` + `victory`).
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/mcp_actions.py`, `factorio-mcp/server.py` (tool dispatch) — register and implement `get_milestones`.
- `factorio-mcp/README.md`, `docs/factorio-api.md`, `docs/milestones.md`, `docs/architecture.md` — document `get_milestones` as an MCP tool powered by `goal-stack/` + `critic/`.
- `player/instructions.md`, `qa/instructions.md`, `skill-library/goal-stack/SKILL.md`, `skill-library/critic-check/SKILL.md` — instruct agents to call `get_milestones` directly (`filter="available"`, `id=...`, `path_to=...`) instead of stitching snapshot JSON for shell CLI.
- `docs/staging-get-milestones-mcp-tool.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — schema checks, tool-list update, `get_milestones` unit tests with mocked `milestone_snapshot` (`available`, `done`, `locked`, `all`, `id`, `path_to`, `include_optional`, unknown id error, invalid arg combos, Lua `no-spawn` / `force="player"` guards).
- `factorio-mcp/test_live.py` — live Factorio 2.1 verification: fresh save shows `spawn` available (before spawn, never spawns character), after character spawn `mine-iron`/`mine-copper`/`mine-coal`/`mine-stone` become `available`, and `path_to="red-science"` returns the ordered chain through `steam-power`.

### Out of scope
- Modifying quest definitions or adding new milestones (owned by `#813`).
- Removing `critic/verify_milestone.py` (keep it as an offline/CLI helper).
- Any world-mutating actions or achievement checks.

## Acceptance & Verification

1. **Offline tests:** all CI suites pass (`factorio-mcp`, `goal-stack`, `critic`, `world-state`, `factorio-api`, lint, PR-size gate <1,000 net lines).
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - `get_milestones()` before character spawn returns `spawn` in `available`, does **not** spawn the character (`get_state` still has no `agent`).
   - After character exists, `get_milestones(filter="available")` returns `mine-iron`, `mine-copper`, `mine-coal`, `mine-stone` and `summary.done >= 1`.
   - `get_milestones(path_to="red-science")` returns the topological chain including `steam-power` before `red-science`.
   - `get_milestones(id="steam-power")` returns `missing` listing the unplaced steam entities.
   - `get_milestones(id="does-not-exist")` returns `isError` `"unknown milestone"`.

## Risks & Notes

- **Factorio 2.1 `game.finished` check:** verify `game.finished` under `pcall` in `test_live.py` (returns `false` on an active save, never raises).
- **Import path in `factorio-mcp`:** `goal-stack/` has a hyphen in its directory name (not a valid Python package identifier); load via `importlib` or `sys.path` helper (matching how `critic/verify_milestone.py` and existing tests import sibling dirs) — keep it clean and tested in `test_offline.py`.
- **Expected diff size:** ~380–580 lines net across mod helper, MCP tool, docs/instructions, and tests (well under the 1,000-line CI gate).
