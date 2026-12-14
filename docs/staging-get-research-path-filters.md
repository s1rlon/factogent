# Staging: get_research path_to planner + search/unlocks/available_packs/limit — #781 decisions

**Intended ai-memory path:** `decisions/get-research-path-and-filters.md` (new page;
complements `decisions/get-research-effects-and-progress.md`).
**Origin:** plan [#781](https://github.com/s1rlon/factogent/issues/781) — plan PR
[#783](https://github.com/s1rlon/factogent/pull/783) (signoff: Tree PASS / SIGNOFF).
Staged by the implementor session (git-only) for PM backport.

## Decision

`get_research` gains a **`path_to`** one-call topological prerequisite planner
and four additive browse filters; query planning lives in a new sibling
**`research_query.lua`** (research.lua stays the extraction owner):

- **`path_to=<tech>`** (mutually exclusive with `name`): cycle-safe post-order
  DFS over `LuaTechnology.prerequisites`, prereq keys sorted alphabetically
  before recursing (deterministic order; immediately-available leaves first).
  Payload: `already_researched`, `missing_count`, topologically ordered
  `missing_prerequisites` (`{name, available, science_cost}` — `available` =
  `prereqs_met`, the pure dependency notion), summed `total_science_cost`
  (`research_unit_count × amount` per pack across missing techs; trigger techs
  with 0 ingredients contribute nothing), `blocking_triggers` (`{name,
  available, research_trigger}`, same DFS order, `[]` when none), plus
  `current_research`/`queue`. Key naming aligned to the existing browse
  envelope (`current_research`, not the plan example's `current`) per the
  signoff nit.
- **Browse filters (AND-combined):** `search` (case-insensitive substring on
  tech name / unlocked recipe / unlocked space-location name), `unlocks`
  (exact unlocked recipe / space-location name), `available_packs` (keep techs
  whose `science_cost.ingredients` are all in the list; empty ingredients
  pass; empty/non-string arrays → `bad arguments`), `limit` (integer 1–200).
- **Filter defaults:** `search`/`unlocks` without explicit `filter` search
  **all** states (current+queued+available+locked+researched) so a locked
  recipe/planet lookup works in one call. Omitted `limit` with `locked`
  included (no `name`/`path_to`) caps at **50** with `truncated: true` +
  `matched`=total (Space Age ~180-tech locked dumps stay compact); an explicit
  `limit` just caps (matched = returned count).
- **Reuse, no re-walk:** predicates consume `tech_row` output
  (`unlocks_recipes` / `other_effects[].space_location` / `science_cost`), so
  `research.extract_effects` (#779) runs once per tech; `plan_path` reuses
  `research.prereqs_met` / `research.science_cost` /
  `research.research_trigger_row` (newly exposed module functions).
  Factorio forbids `require` outside the mod load phase, so `research.lua`
  binds its module table into `research_query` via `research_query.bind` at
  load time (no lazy require in either direction).
- Pins bumped sequentially from main at implement time (mod 0.3.83 /
  MCP 0.3.82).

## Why

- Agents walked the tech DAG with 15–30 sequential `get_research(name=...)`
  calls to plan mid/late-game goals and dumped ~180 locked Space Age techs to
  search/filter. `path_to` collapses the walk to one RCON round-trip; the
  filters collapse keyword/recipe/tier lookups to one call each.
- Post-order DFS with alphabetical prereq sort is deterministic across Lua
  table iteration orders and guarantees prereq-before-dependent ordering
  without a separate topological sort pass (the tech graph is a DAG; the
  visited-on-entry guard makes a hypothetical cycle terminate safely).
- Row-based predicates (not a second effects walk) honor the #779
  single-extractor rule (`docs/staging-get-research-effects.md`: "#781 must
  call research.extract_effects rather than re-implement effect
  extraction"); space-location names ride along in `other_effects`
  (`unlock-space-location` effects carry `space_location`, verified against
  the 2.1 prototype API — `SpaceLocationID` is a plain string).
- `available` on missing rows uses `prereqs_met` (dependency-researchable
  now) rather than the browse `is_available` flag (which also requires
  `research_enabled`/`enabled`) — the planner's "available leaf" notion is
  about the chain, not force state.
- Default cap only fires for the omitted-limit + locked case per the signed
  plan's binding wording (audit nit: the issue's broader "capped for
  locked/search" phrasing is not the contract).

## Consequences

- `path_to` is read-side planning only — queueing remains intentional via
  `set_research` per available tech (auto-queueing the chain is out of scope).
- `total_science_cost` is a map field: an empty plan yields `{}` (not `[]`);
  MCP decode normalizes only the list fields (`missing_prerequisites`,
  `blocking_triggers`, nested `science_cost.ingredients`).
- `name` mode ignores browse filters (exact lookup wins; the plan defines the
  filters for list mode).
- Future query features (e.g. `path_to` auto-queue, #780 queue actions)
  extend `research_query.lua`, not `research.lua`.