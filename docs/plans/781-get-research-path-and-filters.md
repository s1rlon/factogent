# Plan: Add `path_to` transitive prerequisite planner and `search`/`unlocks`/`available_packs` filters to `get_research`

**GitHub issue:** [#781](https://github.com/s1rlon/factogent/issues/781)  
**After merge:** [#768](https://github.com/s1rlon/factogent/pull/768) @ `e97d895` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`P2, parallel`** — builds cleanly on [#779](https://github.com/s1rlon/factogent/issues/779) (PR [#782](https://github.com/s1rlon/factogent/pull/782), which adds `extract_effects(tech)` in `research.lua`; if `#781` lands alongside or after `#779`, reuse `extract_effects` directly).

## Goal

Eliminate 15–30-call manual tech-tree walks and 180-tech locked dumps in Space Age by extending `get_research` with (1) **`path_to`** (single-call topological prerequisite planner with summed science-pack totals and blocking `research_trigger` milestones) and (2) compact query filters (**`search`**, **`unlocks`**, **`available_packs`**, **`limit`**). **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`e97d895`)

| Surface | Today |
|---|---|
| [`research.lua`](../../factorio-api/mod/factogent-api/research.lua) | `research.get` accepts only `filter` (`current`/`queued`/`locked`/`researched`/`available`) and exact `name`. No transitive DAG walk, no substring/unlocks search, no science-pack tier filter, and no `limit`. |
| [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | `get_research` `inputSchema` has `additionalProperties: False` with only `filter` and `name`. |

## Factorio 2.x Lua API verification

- **`LuaForce.technologies :: R LuaCustomTable[string → LuaTechnology]`** (`classes/LuaForce.html`)
- **`LuaTechnology.prerequisites :: R dictionary[string → LuaTechnology]`**, **`researched :: RW boolean`**, **`research_unit_count :: R uint32`**, **`research_unit_ingredients :: R array[ResearchIngredient]`** (`classes/LuaTechnology.html`)
- **`LuaTechnologyPrototype.effects`** & **`research_trigger`** (`classes/LuaTechnologyPrototype.html`) — already used in `research.lua` / `#779`.

## Contract (binding)

### 1. `path_to` mode (`get_research(path_to="<tech-name>")`)

- Mutually exclusive with `name` (passing both → `bad arguments`). Unknown `path_to` tech id → `"unknown technology"`.
- Performs a cycle-safe post-order DFS over `tech.prerequisites` in Lua, collecting all unresearched ancestors (plus `target` itself if unresearched) in deterministic **topological order** (ties broken alphabetically by tech name — so immediately `available` leaves appear first!).
- Returns:
  ```json
  {
    "path_to": "rocket-silo",
    "already_researched": false,
    "missing_count": 18,
    "missing_prerequisites": [
      {"name": "automation", "available": true, "science_cost": {...}}
    ],
    "total_science_cost": {
      "automation-science-pack": 1240,
      "logistic-science-pack": 980
    },
    "blocking_triggers": [
      {"name": "oil-gathering", "research_trigger": {"type": "mine-entity", "entity": "crude-oil"}}
    ],
    "current": "...",
    "queue": ["..."]
  }
  ```
  - `total_science_cost`: sum of `tech.research_unit_count * ing.amount` per ingredient name across all unresearched techs in `missing_prerequisites` (omitting trigger techs that have 0 ingredients).
  - `blocking_triggers`: ordered list of `{name, available, research_trigger}` for every unresearched tech in `missing_prerequisites` that has a `research_trigger` (omit or `[]` when none).

### 2. Query filters on browse mode (`search`, `unlocks`, `available_packs`, `limit`)

All optional, combinable with `filter` (when `search` or `unlocks` is provided without explicit `filter`, default to searching **all** states `current`+`queued`+`available`+`locked`+`researched` so looking up a locked recipe/planet works in 1 call!):

- **`search: string`** — non-empty case-insensitive substring match against tech `name`, unlocked recipe names (`unlock-recipe`), or unlocked space-location names (`unlock-space-location`).
- **`unlocks: string`** — non-empty exact match against unlocked recipe or space-location name (e.g. `unlocks="assembling-machine-2"` or `unlocks="vulcanus"`).
- **`available_packs: string[]`** — keep only techs whose `science_cost.ingredients` are all in `available_packs` (trigger techs with empty `ingredients` are included). Reject empty/non-string arrays with `bad arguments`.
- **`limit: integer`** — optional cap (`1..200`); when omitted and `locked` is included (without `name`/`path_to`), default cap **`50`** with `truncated: true` and `matched: <total>` so Space Age locked dumps stay compact.

### 3. Module shape & version pins

- Keep `research.lua` clean and under ~450 lines (if adding `path_to` + filters pushes `research.lua` past ~450 lines, split DAG/filter helpers into a sibling `research_query.lua` module per `docs/architecture.md#code-structure-module-shape`).
- Bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `research.lua` (and optional sibling `research_query.lua`): implement `path_to` topological planner (`missing_prerequisites`, `total_science_cost`, `blocking_triggers`), `search`, `unlocks`, `available_packs`, and `limit`/`truncated`/`matched`; bump `info.json`.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `path_to`, `search`, `unlocks`, `available_packs`, `limit` to `get_research` `inputSchema`; update description; bump `SERVER_INFO`.
  - `README.md`: document `path_to` and query filters.
- **Docs & skills:** `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-get-research-path-filters.md`, and `skill-library/lab-research-automation/SKILL.md`.
- **Tests:** `factorio-mcp/test_offline.py` schema/Lua guards + `factorio-mcp/test_live.py` verifying (a) `path_to="logistic-science-pack"` or `"rocket-silo"` returns topologically valid `missing_prerequisites` (every prereq appears before its dependent), positive `total_science_cost`, and `blocking_triggers` where applicable, (b) `unlocks="assembling-machine-1"` returns `automation`, (c) `search="science"` matches science techs case-insensitively, (d) `available_packs=["automation-science-pack"]` excludes green/blue-pack techs, and (e) `limit` + `truncated` work cleanly.

Expected size: ~420–650 lines net — fits comfortably in **one** reviewable PR (<1000 lines).

## Out of scope

- Auto-queueing an entire `path_to` chain in `set_research` (agents still queue concrete available techs intentionally via `set_research`).
- `set_research` `cancel` / `prioritize` / `clear` (tracked in [#780](https://github.com/s1rlon/factogent/issues/780)).

## Player skills

**Required** (adds tech-tree planning & search queries on `get_research`). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/lab-research-automation/SKILL.md` | Teach using `get_research(path_to="<target>")` to plan multi-step tech chains (ordered prereqs + total pack cost + blocking triggers), `unlocks="<recipe>"` to find which tech unlocks an item/recipe, and `available_packs=[...]` to filter to techs researchable with current science production. |

## Steps

1. **Mod (`research.lua` / `research_query.lua`):** implement `path_to` topological DFS + `total_science_cost` + `blocking_triggers`, plus `search`, `unlocks`, `available_packs`, and `limit`/`truncated`; bump `info.json`.
2. **MCP (`mcp_constants.py`, `README.md`):** extend `get_research` schema and description; bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-get-research-path-filters.md`, and update `skill-library/lab-research-automation/SKILL.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live verification in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `get_research(path_to=...)` returns cycle-safe topologically sorted `missing_prerequisites`, summed `total_science_cost`, and `blocking_triggers` in one call.
- [ ] `search`, `unlocks`, `available_packs`, and `limit`/`truncated` filter accurately and reject invalid inputs with `bad arguments`.
- [ ] Live `FACTOGENT_LIVE=1` test verifies `path_to`, `unlocks`, `search`, `available_packs`, and `limit`.
- [ ] Docs, staging doc (+ `docs/memory.md`), and `lab-research-automation/SKILL.md` updated.

## Risks / open questions

- **Empty Lua `{}` on `total_science_cost` / `blocking_triggers` / `missing_prerequisites` (#592):** Normalize empty `missing_prerequisites` and `blocking_triggers` to `[]` in `mcp_actions.py` (or omit empty `blocking_triggers`) so callers never get `{}` instead of `[]`.
- **Topological tie-breaking:** Sort prerequisite keys alphabetically before recursing in DFS so `missing_prerequisites` ordering is 100% deterministic across Lua table iteration orders.
