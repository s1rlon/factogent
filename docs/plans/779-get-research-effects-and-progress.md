# Plan: Expose technology effects/unlocks, `successors`, and `level`/`max_level` on `get_research`

**GitHub issue:** [#779](https://github.com/s1rlon/factogent/issues/779)  
**After merge:** [#768](https://github.com/s1rlon/factogent/pull/768) @ `e97d895` on `main` (mod **0.3.76** / MCP **0.3.75**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

- Labeled **`P2, parallel`** — foundation for [#781](https://github.com/s1rlon/factogent/issues/781) (`path_to` + `search`/`unlocks`/`available_packs` filters on `get_research`, which reuses the effect-extraction helper added here).

## Goal

Make `get_research` self-sufficient for tech selection and progress monitoring by adding sparse technology **unlocks/effects** (`unlocks_recipes` + `other_effects`), forward graph edges (`successors`), and multi-level/infinite **`level`/`max_level`/`infinite`** metadata — without bloating payloads or guessing unlocks from memory. Top-level **`research_progress`** is *already returned* by `research.get` today; this slice verifies it, it does not add it. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`e97d895`)

| Surface | Today |
|---|---|
| [`research.lua`](../../factorio-api/mod/factogent-api/research.lua) | `tech_row` emits `name`, `prerequisites`, `science_cost`, `researched`, `enabled`, `current`, `queued`, `available`, `locked`, `research_trigger` — omits `effects` (unlocks/bonuses), `successors`, and `level`/`max_level`. `research.get` **already returns** top-level `research_progress` (`force.research_progress`, number `[0, 1]`; `0.0` when idle) alongside `current_research`, `research_enabled`, `queue`, `filter`, `matched`. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs; all `LuaObject` reads guarded with `pcall` closures):

- **`LuaTechnologyPrototype.effects :: R array[TechnologyModifier]`** (`classes/LuaTechnologyPrototype.html`, `concepts/TechnologyModifier.html`): each modifier has `type :: string`, plus type-specific fields (`recipe` for `unlock-recipe`; `space_location` for `unlock-space-location`; `quality` for `unlock-quality`; `modifier` numeric delta for bonus modifiers; optional `ammo_category` / `turret_id`).
- **`LuaTechnology.successors :: R dictionary[string → LuaTechnology]`** (`classes/LuaTechnology.html`): forward edges (technologies that list this tech as a prerequisite).
- **`LuaTechnology.level :: R uint32`** & **`LuaTechnologyPrototype.max_level :: R uint32`** (`classes/LuaTechnology.html` / `LuaTechnologyPrototype.html`): infinite techs have `max_level == 4294967295` (`0xffffffff`).
- **`LuaForce.research_progress :: RW double`** (`classes/LuaForce.html`): progress of `force.current_research` in `[0, 1]`.

## Contract (binding)

1. **Top-level `get_research` payload — no change:** `research_progress` **already exists** at top level (`force.research_progress`, always emitted; `0.0` when no research is active). This slice **keeps the existing keep-always semantics** and changes nothing here; the omit-when-nil alternative was considered and rejected (it would be a response-semantics break for zero benefit). Live test only guards the existing field.
2. **Per-technology row (`tech_row`, all new fields sparse — omit when empty/N/A):**
   - **`unlocks_recipes`**: sorted `string[]` of all `effect.recipe` values where `effect.type == "unlock-recipe"`. Omit when empty.
   - **`other_effects`**: compact array of non-recipe modifiers `{type, modifier?, space_location?, quality?, ammo_category?, turret_id?}` (skip `LocalisedString` / `effect_description` / `icons` blobs). Omit when empty. **Deliberate omission:** `give-item` (`item`/`count`) and `change-recipe-productivity` (`change`) payloads are not carried — noted in the README row; a follow-up can extend if a live need appears.
   - **`successors`**: sorted `string[]` of keys in `tech.successors`. Omit when empty.
   - **`level` / `max_level` / `infinite`**: emit `level` (integer) only when `max_level > 1` (multi-level or infinite tech); emit `infinite: true` when `max_level >= 4294967295`, else emit `max_level`. Omit all three on standard single-level techs (`level == 1` and `max_level == 1`). The `0xffffffff` sentinel is plausible but **not doc-stated** — the live test must confirm it on a real multi-level/infinite tech before the flag ships (gate below).
3. **Export effect helper:** keep `research.extract_effects(tech)` reusable inside `research.lua` so `#781` (`search` / `unlocks` filters) reuses it directly.
4. **Version pins:** bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `research.lua`: add `extract_effects(tech)`, `successor_names(tech)`, multi-level `level`/`max_level`/`infinite`; bump `info.json`. (Top-level `research_progress` already exists — untouched.)
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `get_research` description.
  - `README.md`: document new `get_research` fields, including the `other_effects` compact-shape omission note (`give-item` / `change-recipe-productivity` payloads not carried).
- **Docs & skills:** `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-get-research-effects.md`, and `skill-library/lab-research-automation/SKILL.md`.
- **Tests:** `factorio-mcp/test_offline.py` guards (`unlocks_recipes`, `other_effects`, `successors`, `max_level`) + `factorio-mcp/test_live.py` verifying `automation` (`unlocks_recipes` includes `assembling-machine-1`, `successors` includes `automation-2`), a bonus/upgrade tech (`other_effects` + `level`/`max_level`), **live confirmation of the `0xffffffff` infinite sentinel on a real multi-level/infinite tech**, and a regression guard that the pre-existing top-level `research_progress` stays in `[0, 1]` on active research (no behavior change).

Expected size: ~260–420 lines net — clean, focused, single reviewable PR (<1000 lines).

## Out of scope

- Transitive `path_to` DAG planner and `search`/`unlocks`/`available_packs` filters (tracked in [#781](https://github.com/s1rlon/factogent/issues/781)).
- `set_research` `cancel` / `prioritize` / `clear` actions (tracked in [#780](https://github.com/s1rlon/factogent/issues/780)).

## Player skills

**Required** (exposes tech unlocks and live progress on `get_research`). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/lab-research-automation/SKILL.md` | Note reading `unlocks_recipes`, `other_effects`, `successors`, and top-level `research_progress` directly from `get_research` when choosing and monitoring technologies. |

## Steps

1. **Mod (`research.lua`):** add `extract_effects`, `successor_names`, multi-level fields; bump `info.json`.
2. **MCP (`mcp_constants.py`, `README.md`):** update `get_research` description and README; bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-get-research-effects.md`, and update `skill-library/lab-research-automation/SKILL.md`.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live verification in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `get_research` emits sparse `unlocks_recipes`, `other_effects`, `successors`, multi-level `level`/`max_level`/`infinite`; top-level `research_progress` unchanged (pre-existing, keep-always).
- [ ] Live `FACTOGENT_LIVE=1` test verifies `automation` unlocks + successors, bonus tech `other_effects`, the `0xffffffff` infinite sentinel on a real infinite tech, and `research_progress` regression on active research.
- [ ] Docs, staging doc (+ `docs/memory.md`), and `lab-research-automation/SKILL.md` updated.

## Risks / open questions

- **`0xffffffff` infinite sentinel:** `max_level >= 4294967295` is plausible but not doc-stated for `LuaTechnologyPrototype.max_level`; the live test must confirm on a real infinite tech before `infinite: true` ships — if the sentinel differs, fix the threshold in the same PR.
- **Payload size when `filter="locked"`:** Because all new fields are sparse (omitted when empty/single-level), typical overhead is ~30–60 bytes per tech row; `#781` adds `search`/`unlocks`/`available_packs`/`limit` to avoid dumping all ~180 locked Space Age techs.
