# Plan: MCP `set_recipe` for assembling machines

**GitHub issue:** [#253](https://github.com/s1rlon/factogent/issues/253)  
**After merge:** [#355](https://github.com/s1rlon/factogent/pull/355) @ `ecd4900` (project baseline AI starters / #338). Addresses post-merge audit [#360](https://github.com/s1rlon/factogent/issues/360) / signoff [#361](https://github.com/s1rlon/factogent/issues/361) (`REQUEST CHANGES` — next plan was missing after #355). Prior gates shipped: assembler craft+place [#290](https://github.com/s1rlon/factogent/issues/290); lab feed + get/set research [#229](https://github.com/s1rlon/factogent/issues/229) / [#252](https://github.com/s1rlon/factogent/issues/252).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#253](https://github.com/s1rlon/factogent/issues/253) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed [#338](https://github.com/s1rlon/factogent/issues/338)). Do **not** fold [#254](https://github.com/s1rlon/factogent/issues/254) rotate, belt/inserter factory lines, or module slots (#163) into this feature PR.

| Queue | Why separate |
|---|---|
| **#253 (this plan)** | Critical path: configure/clear recipe on a *placed* assembling machine so automated science can start |
| #254 | Rotate — parallel-friendly placement recovery; not required for happy-path recipe set |
| Curriculum / skills for “assembler producing packs” | Compose after the write exists (follow-up Issue); this PR is the MCP/mod primitive |

## Goal

Add MCP/mod **`set_recipe`** so the agent can **set or clear** the recipe on a reachable player-force **assembling-machine** after Automation unlocks assemblers (#290 craft+place already on `main`). Done means: thin domain Lua + remote + MCP write tool; stable errors; offline CI + live gate on seed `284042001`; docs teach assemble → set recipe → `insert` ingredients. **Furnaces stay auto-recipe via `insert`** (Factorio 2.1 has no furnace `set_recipe`). **Agents do not merge.**

## Today on `main` (`ecd4900`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.26** — craft/place/insert/take/research; **no** `set_recipe` remote |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.22**; `ACTION_TOOLS` / announce list omit `set_recipe` |
| Assembler gate | Curriculum through `assembling-machine-placed` (#290); smoke places assembler **without** recipe |
| Furnaces | Smelt via `insert` fuel/ore (`smelt-in-stone-furnace`); engine auto-selects recipe from input |
| Observe | Entity `status` includes `no_recipe`; **no** current-recipe field on detail rows |
| Factorio 2.1 API | `LuaEntity.set_recipe(recipe?)` / `get_recipe()` — **`set_recipe` only on AssemblingMachine**; furnaces auto-select ([furnace recipe selection](https://lua-api.factorio.com/latest/auxiliary/furnace-recipe-selection.html)) |

### Root cause (binding)

After #290 the agent can stamp an assembler that sits in `no_recipe`. Vanilla configures recipes via the assembling-machine UI (`set_recipe`); that write is not remoted or MCP-wrapped, so automated red-science lines cannot start. Furnace wording on [#253](https://github.com/s1rlon/factogent/issues/253) predates the 2.1 API split — furnaces are **not** configured with `set_recipe`.

## Contract (binding for implementor)

### 1. Entity targeting (reuse machine reach rules)

Reuse the same reach / force / nearest-entity spirit as [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) (`x`/`y` required; optional `name` filter; optional `surface`; ensure character on write; `can_reach_entity`; force **`player`** only):

| Failure | Stable string |
|---|---|
| Missing/non-number coords, bad types | `bad arguments` |
| No machine near aim | `no entity` |
| Other force | `wrong force` |
| Out of build/reach | `out of range` |
| Character missing when ensure fails | `no agent character` |

Prefer nearest entity with a machine inventory (same finder as insert/take), then **type-gate**:

- Success path: `entity.type == "assembling-machine"` only (covers `assembling-machine-1` / `-2` / `-3`).
- Furnace / lab / drill / chest / rocket-silo / other → **`not assembling-machine`** (do **not** call Factorio `set_recipe`).

### 2. `set_recipe` MCP + mod remote

Add write tool **`set_recipe`**:

| Field | Rule |
|---|---|
| Args `x`, `y` | Required numbers — aim point (same as insert/take) |
| Arg `recipe` | Optional string. **Omit or `""` → clear** (`entity.set_recipe(nil)`). Non-empty → recipe prototype id (e.g. `iron-gear-wheel`, `automation-science-pack`) |
| Arg `name` | Optional entity name filter (same as insert) |
| Arg `surface` | Optional; default nauvis resolution via existing util |
| Quality | **Out of scope** — always engine default (`normal`); no quality arg |
| Force | Always **`player`** (no force arg) |

**Success classification (set):**

1. Resolve reachable assembling-machine (above).
2. `prototypes.recipe[recipe]` missing → `unknown recipe`.
3. Force recipe missing or `enabled ~= true` → **`recipe locked`** (do **not** cheat-enable; same spirit as `craft` / #227).
4. Entity `recipe_locked` or category / machine mismatch / `set_recipe` throws or rejects → **`cannot set recipe`**.
5. Else call `entity.set_recipe(recipe)` (normal quality).

**Clear:** `entity.set_recipe(nil)` on an assembling-machine → success with `recipe: null`.

**Success payload (compact JSON):** `{ name, position: {x,y}, unit_number, recipe }` where `recipe` is the string id or `null` after clear. Optionally echo a small `removed` array of `{name, count}` for items Factorio ejected when the recipe changed.

**Removed items (binding):** items returned by `set_recipe` must not vanish. Prefer insert into the agent character **main** inventory (in reach). Any remainder → spill as **item-on-ground** at/near the machine (player can `mine` piles — #319). Do **not** free-delete; do **not** invent a second inventory API.

**Side effects forbidden:** no free unlock, no `researched=true`, no teleport, no module edits (#163).

Wire: new domain module preferred (`recipe.lua` or `set_recipe.lua`) required from `control.lua`; remote `factogent.set_recipe`; MCP schema in `mcp_constants.py`; add to `ACTION_TOOLS` + `ANNOUNCE_TOOLS` (`mcp_announce.py`); server instructions one sentence: configure assemblers with `set_recipe`, smelt furnaces with `insert`, compose `move` when `out of range`.

### 3. Furnaces (Issue title vs engine — binding)

| Claim | Rule |
|---|---|
| Issue title “/ furnaces” | **Documented non-goal for this tool** |
| Furnace smelting | Unchanged: `insert` fuel + ore → engine auto-selects recipe |
| If `set_recipe` aims at a furnace | Stable **`not assembling-machine`** (or equivalent single string used consistently in offline guards) |

Do **not** fake furnace recipe writes with `.active` / progress hacks.

### 4. Versions / docs / optional thin skill

- Mod `info.json`: **0.3.26 → 0.3.27**
- MCP `SERVER_INFO`: **0.3.22 → 0.3.23**
- Docs: [`docs/factorio-api.md`](../factorio-api.md), [`factorio-mcp/README.md`](../../factorio-mcp/README.md), architecture tool-list bullet if it enumerates writes; `player/` / `qa/` one-liner only if it prevents “no set_recipe” dead ends.
- Staging Decision/Why/Consequences for PM backport (below) + `docs/memory.md` index row.
- **Optional thin skill** (only if it stays how-only and tiny): teach `observe` assembler → `set_recipe` → `insert` `inventory=input` → poll status / `get_entity_inventory`. Prefer extending OOS pointers on `craft-place-crafting-machine` / `goal-stack` (“recipe config now via `set_recipe`”) over a new skill ID unless the skill is ≪ ~40 lines. **No new curriculum milestones required** in this PR (defer “assembler crafting packs” critic ids).

## In scope

- Mod `set_recipe` remote + MCP tool + schemas/dispatch/announce + version bumps.
- Offline static/schema guards (tool listed; Lua calls `set_recipe`; assembling-machine type gate; furnace path returns `not assembling-machine`; version pins).
- Live (`FACTOGENT_LIVE=1`): place or fixture an `assembling-machine-1` (reuse #290 bootstrap / seed **`284042001`**); set a default-unlocked crafting recipe (e.g. `iron-gear-wheel`); assert success `recipe`; clear → `recipe` null / observe can show `no_recipe`; furnace aim → `not assembling-machine`; unknown / locked recipes → stable errors without cheat-enable. Test-only RCON place/give OK for wall-clock; play path stays honest.
- Docs + staging *why*.
- **Why one PR:** one write tool + tests/docs/versions. Expected **≈ 150–350 lines net**, ≪ 500.

## Out of scope

- Furnace recipe assignment via this tool (auto-select via `insert` only).
- Quality variants / `quality` arg.
- `#254` rotate; `#163` modules; belt/inserter factory automation of science.
- New `get_recipe` MCP tool or observe recipe field (**defer** unless auditor requires a read for SIGNOFF — success payload + status/`get_entity_inventory` are enough for this slice).
- Curriculum / critic milestones beyond optional one-liner skill/docs pointers.
- Closing umbrella history; merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (re-audit clears #360 / revises #361). Do not implement in the planning session.
2. Add domain Lua + `control.lua` remote; type-gate assembling-machine; wire clear/set + removed-item handling.
3. MCP tool schema + `ACTION_TOOLS` + announce + server instructions; bump mod **0.3.27** / MCP **0.3.23**.
4. Offline guards + live test(s); Offline CI green.
5. Docs + staging + memory index; optional tiny skill/OOS pointer refresh.
6. Open small `feat:` PR referencing #253. Different-agent review; consultant merges. Do not merge.
7. **After merge:** coordinator-dispatched **`qa`** adversarial on `set_recipe` (assembler set/clear + furnace reject); PM may open a follow-up curriculum Issue for automated science compose.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding (clears #360 / revises #361).
- [ ] MCP/`factogent.set_recipe` sets and clears recipes on reachable player-force assembling-machines.
- [ ] Furnace (and non-assembler) aims return **`not assembling-machine`**; furnace smelting still via `insert`.
- [ ] Stable errors: `bad arguments`, `no entity`, `wrong force`, `out of range`, `unknown recipe`, `recipe locked`, `cannot set recipe` — no cheat unlocks.
- [ ] Removed items preserved (character main and/or ground piles).
- [ ] Offline CI green; live gate documented on seed `284042001`.
- [ ] Mod **0.3.27** / MCP **0.3.23**; docs list the tool; PR ≪ 500 lines net; agents do not merge.
- [ ] Post-merge coordinator-dispatched **`qa`** exercises #253 (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#254](https://github.com/s1rlon/factogent/issues/254) — rotate.
2. Optional read: `get_recipe` or observe `recipe` field if players need mid-game recipe inspection without re-set.
3. Curriculum/skill for assembler-fed red science / belt lines (new Issue after the primitive ships).
4. [#163](https://github.com/s1rlon/factogent/issues/163) — module slots.

## Risks / open questions

- **Issue title says furnaces:** plan deliberately narrows to assembling-machines per Factorio 2.1 API — call out in PR body so review does not reopen scope.
- **Category mismatch** (`crafting` vs machine crafting_categories): map to `cannot set recipe`; do not special-case every category in v0.
- **Locked assembler recipes** before research: `recipe locked` — compose `get_research` / Automation path first (#252/#290).
- **Multi-tile reach:** 3×3 assembler — `can_reach_entity` + compose `move` (same as place/insert).
- **Issue Project Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip when convenient; `active-plan` on #253 is the sequencing SoT.

## Durable why (stage for PM backport)

**Target page:** `decisions/mcp-set-recipe-assembling-machine.md`

**Decision:** Ship MCP/mod **`set_recipe`** for reachable player-force **assembling-machines** only (set + clear). Furnaces stay auto-recipe via **`insert`**; aiming a furnace at `set_recipe` returns `not assembling-machine`.

**Why:** Factorio 2.1 `LuaEntity.set_recipe` is AssemblingMachine-only; furnace recipe selection is input-driven. #253’s furnace wording must not invent a non-API write. Assembler recipe config is the missing primitive after #290 place.

**Consequences:** One write tool + version bump; automated science compose becomes possible; furnace skills unchanged; rotate/modules/curriculum remain separate Issues.
