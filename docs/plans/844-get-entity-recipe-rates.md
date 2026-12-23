# Plan: Expose effective `recipe_rates` (inputs/outputs per sec) on `get_entity`

**GitHub issue:** [#844](https://github.com/s1rlon/factogent/issues/844)
**After merge:** `main` @ `d688f54` (mod **0.3.99** / MCP **0.3.104**) — re-targeted from the original `1bc0c6e` base per audit #845 (audit base was `d9e77ce` = #905 merge; the 7 commits `d9e77ce`→`d688f54` are docs-only plan-PR merges #830/#843 — pins, `entity_runtime.lua`, `get_entity.lua` unchanged, so the `:76`/`:78`/`:193` cites still hold).

> **Queue note:** `P3, parallel`. Tiny, self-contained addition inside [`factorio-api/mod/factogent-api/entity_runtime.lua`](../../factorio-api/mod/factogent-api/entity_runtime.lua) (surfaced automatically by `get_entity.lua` in the `"visible"` tier only). File-level independence from the #829 impl (`entity_connections.lua`, plan PR #830 merged) and the #842 impl (`prototype_stats.lua`/`item.lua`, plan PR #843 merged); shared sites (pins/docs/tests) follow standard sequential-pin discipline, and impl merge order vs those slices is re-sequenced at implement time. This plan **supersedes** the stale product shape in issue #844's body (correction comment posted there; precedent: #829's plan superseding its body's removed `LuaFluidBox` shape).

## Goal

Match Factorio 2.1's live crafting-machine hover tooltip on `get_entity`: whenever a crafting machine or furnace has an active recipe, return exact per-second **input consumption** and **output production** rates (`recipe_rates`), factoring in effective `crafting_speed`, recipe `energy`, `productivity_bonus`, and catalyst `ignored_by_productivity` — so agents never have to cross-query `get_item` or do manual ratio math.

*(Quality chance is **not** exposed: the `effects.quality` read at `entity_runtime.lua:78` targets `ent.quality_bonus`, which does not exist on `LuaEntity` in 2.1 (2.1.25 + 2.1.28 verified) — a dead field since #771, tracked as **#906** (disclose-not-absorb; not fixed in this slice).)*

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Contract

### 1. `entity_runtime.live_state(ent)` (`factorio-api/mod/factogent-api/entity_runtime.lua`)

Inside `live_state(ent)` (already called strictly in `get_entity.lua`'s `"visible"` tier — the `live_state` call is `get_entity.lua:193`; the charted tier returns at `:159–175` and never leaks live state under fog):

1. Resolve the active recipe (**type fix, audit finding 4**):
   - Try `ent.get_recipe()` — first return value is **`LuaRecipe`** (force-scoped; carries `energy` / `ingredients` / `products` / `prototype` → `LuaRecipePrototype`; second return `LuaQualityPrototype?` is ignored here). **Not** `LuaRecipePrototype`.
   - For furnaces where `get_recipe()` is nil, fall back to `ent.previous_recipe` (attribute; `RecipeIDAndQualityIDPair` = `{name = RecipeID, quality}`, `RecipeID` = `LuaRecipePrototype | LuaRecipe | string`) — handle `{name = prototype}` / string via `prototypes.recipe[name]`, matching the existing `entity_runtime.recipe_name` (#505) pcall/dot-call discipline. **`recipe_of` does not exist and is a banned name** (`test_offline.py` `assertNotIn`); the real shared helper is `recipe_name` — which resolves `get_recipe()` only, so the `previous_recipe` fallback is new logic in `live_state`.
   - Furnace nuance (audit N5): furnaces auto-pick the smelting recipe from solid input, so `get_recipe()` is non-nil whenever input is valid; `previous_recipe` ("the previous recipe this furnace was using") matters when input runs out — the fallback order above is sound.
2. Require `rproto ~= nil`, `type(speed) == "number" and speed > 0`, and `type(energy) == "number" and energy > 0` (docs: "Recipe's energy is exactly its crafting time in seconds, when crafted in an assembling machine with crafting speed exactly equal to one" → `cycles_per_sec = speed / energy`).
   - `prod_bonus = math.max(0, effects.productivity or 0)`. `ent.productivity_bonus` in 2.1 already includes force + beacon + module bonuses (docs: "includes force based bonuses as well as beacon/module bonuses"). **Do NOT add `LuaRecipe.productivity_bonus` on top** — it is the **force-level** bonus (double-count trap; the entity value already includes it).
   - Cap (audit N3): when readable from the prototype side (`rproto.prototype.maximum_productivity` on the `LuaRecipe` branch; `maximum_productivity` directly on the `LuaRecipePrototype` branch — `LuaRecipe` does not carry it), clamp `prod_bonus = math.min(prod_bonus, maximum_productivity)`. Vanilla recipes rarely hit it.
3. **Inputs (`rproto.ingredients`)** (auditor-verified, unchanged): for each ingredient with string `name` and numeric `amount > 0`: `per_sec = amount * cycles_per_sec` (unaffected by productivity). Emit `{ name = ing.name, per_sec = round4(per_sec) }`, sorted by `name`.
4. **Outputs (`rproto.products`)** — **real-field fix, audit finding 1** (verified against official `runtime-api.json` v2.1.25 + 2.1.28 docs: a bare `probability` field does **not** exist on `ItemProduct`/`FluidProduct`):
   - For each product with string `name`:
     - Expected base amount per cycle: numeric `amount`, else `(amount_min + amount_max) / 2` midpoint (audited shape).
     - Multiply by **`independent_probability`** (double, **required**, range `[0,1]`; vanilla = 1.0) — read via `pcall_read` with a numeric guard.
     - **`shared_probability` decision (disclosed):** `{min, max}` is a per-craft shared roll range. Trivial `{min=0, max=1}` → always passes. **Non-trivial range (`min > 0` or `max < 1`) → the product is EXCLUDED from `outputs`**, disclosed in `docs/factorio-api.md` + the staging page. Rationale: no invented numbers (this finding is the #806 trap — a fabricated field silently defaulting to `1.0`), no unverifiable roll-distribution assumption needed for an approximation, and honest sparse-payload convention. If a world recipe ever uses a non-trivial shared range, revisit with a live-verified expectation formula.
     - `extra_count_fraction` (numeric, else `0.0`) + catalyst-aware productivity (audited shape): `catalyst = math.min(base, math.max(0, prod.ignored_by_productivity or 0))`; `effective_per_cycle = catalyst + (base - catalyst) * (1 + prod_bonus)`.
     - `per_sec = effective_per_cycle * cycles_per_sec`; emit `{ name = prod.name, per_sec = round4(per_sec) }`, sorted by `name`.
5. Attach `state.recipe_rates = { inputs = inputs, outputs = outputs }`:
   - **Omit empty sub-lists** (audit N1 — sparse convention; a recipe with one empty list must not ship `[]`); omit `recipe_rates` completely when no active recipe or both lists empty.
   - **Increment `emitted`** when attaching (audit N2 — contract: nil when nothing emitted).
   - `round4(v) = math.floor(v * 10000 + 0.5) / 10000` avoids ugly IEEE-754 tails while keeping exact precision for standard Factorio rates (`0.3125`, `0.625`, `1.5`, `3.75`) (audited).

### 2. Version pins

- Bump `factorio-api/mod/factogent-api/info.json` and `factorio-mcp/mcp_constants.py` `SERVER_INFO` sequentially from `main` at implement time (mechanism audited correct — no literals; merge order vs the #829/#842 impls re-sequenced at implement time).
- Add a concise mention of `recipe_rates` (`inputs` / `outputs` `{name, per_sec}` with speed + productivity; note the `shared_probability` exclusion) in `get_entity`'s description in `mcp_constants.py`.

## Player skills

Required (B.8 gate — this slice adds a player-facing `get_entity` field). Candidates verified against their skill bodies:

- **`craft-place-crafting-machine`** (`skill-library/craft-place-crafting-machine/SKILL.md:24` — "machine throughput = `crafting_speed * products / energy`"): **verify-note update, same implement PR** — for a placed machine, `get_entity` → `recipe_rates` is the live per-second answer (modules/beacons included); the `get_item` catalog math stays for pre-placement planning. No new skill ID.
- **`science-pack-crafting`** (`skill-library/science-pack-crafting/SKILL.md:25` — same formula): same verify-note update, same PR. No new ID.
- **`setup-mining-drill`: N/A** — drills have no recipe and are explicitly out of scope (verified: no throughput formula in the body).
- **`smelting-and-furnaces` / `advanced-crafting-intermediates`: N/A** — no formula guidance to point at `recipe_rates` ("never invent ratios" — verified at `smelting-and-furnaces/SKILL.md:29` / `advanced-crafting-intermediates/SKILL.md:26`).
- No allowlist/README changes (both updated skills are already registered). #904's skill updates are merged and on `main` — nothing pending from there.

## Scope

### In scope

- `factorio-api/mod/factogent-api/entity_runtime.lua` — compute and attach sparse `recipe_rates` inside `live_state(ent)`.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — document `get_entity` `recipe_rates` (incl. the `shared_probability` exclusion note). *(The original "note `effects.quality` for quality chance" doc bullet is **dropped** — that field is dead, #906; documenting it would document a dead field.)*
- `skill-library/craft-place-crafting-machine/SKILL.md` + `skill-library/science-pack-crafting/SKILL.md` — verify-notes (above).
- `docs/staging-get-entity-recipe-rates.md` + `docs/memory.md` — stage cloud decision/fact for PM backport (incl. the `shared_probability` decision + the #906 dead-field disclosure).
- `factorio-mcp/test_offline.py` — static/contract guards: `recipe_rates` wiring, `pcall_read` dot-calls, visible-tier-only exposure, and **real-field iteration** (`independent_probability` present; `shared_probability` handled explicitly — non-trivial range skipped, no silent default; bare `probability` read absent — word-boundary scan that still allows the `independent_`/`shared_`-prefixed names; `recipe_of` absent — existing `assertNotIn` pattern). Also bump `LIVE_TEST_COUNT` for the new live checks — **read the constant from file at implement time** (currently **68** at `d688f54`, `test_offline.py:6857`; this plan adds 4 live checks; never a literal — #731/#807/#829/#842 convention).
- `factorio-mcp/live_tests/test_live_production.py` (#832 merged — `test_live.py` is a `load_tests` shim; target the domain module directly) — live Factorio 2.1 checks:
  - `assembling-machine-1` (`crafting_speed = 0.5`) with `iron-gear-wheel` (`2 iron-plate -> 1 iron-gear-wheel`, `energy = 0.5`): `inputs = [{name: "iron-plate", per_sec: 2.0}]`, `outputs = [{name: "iron-gear-wheel", per_sec: 1.0}]`. (The arithmetic only holds if vanilla products carry `independent_probability == 1.0` + trivial `shared_probability` — the gate implicitly confirms the real field shapes.)
  - `assembling-machine-2` with a productivity module (e.g. `productivity-module` `+4%` prod, `-5%` speed): verify output `per_sec` reflects **both** reduced `crafting_speed` AND `+4%` `productivity_bonus`, while input `per_sec` reflects reduced `crafting_speed` only (no productivity multiplier).
  - Unconfigured assembler / chest: `recipe_rates` omitted.
  - Charted-only (fog) `get_entity`: `recipe_rates` strictly absent.

### Out of scope

- Mining drill ore/sec rate on `get_entity` (separate, and `#802` already exposes `mining_time` on `get_item` / `ore_patch_details`).
- Quality chance / quality-tier probability breakdown — **not** exposed: `effects.quality` reads a dead field (`ent.quality_bonus` does not exist on `LuaEntity` in 2.1.25/2.1.28; **#906**, disclose-not-absorb — fixing it is #906's slice, not this one).
- Products with non-trivial `shared_probability` (excluded + disclosed above; revisit only with a live-verified expectation formula if a world recipe ever uses one).

## Acceptance & Verification

1. Offline CI green (`factorio-mcp`, `world-state`, `factorio-api`, lint). PR-size gate: `scripts/check_pr_contract.py` `SIZE_TARGET = 2000` **churn** lines (additions+deletions; open audit **#852** tracks the docs "net"-wording mismatch) — the ~160–240 estimate is fine under either reading.
2. Live Factorio 2.1 verification confirms exact `recipe_rates` without modules, with a productivity module, omitted when idle/unconfigured, and absent under `"charted"` fog.

## Risks & Notes

- **Factorio 2.1 `ent.productivity_bonus`:** verify in the live test that `ent.productivity_bonus` is a fraction (e.g. `0.04` for +4% productivity module, matching `effects.productivity` already in `entity_runtime.lua:76`) and that `rproto.products` exposes `independent_probability` / `ignored_by_productivity` cleanly under `pcall_read`.
- **`shared_probability` exclusion is a disclosed gap, not a silent one:** a modded recipe with a non-trivial shared range yields an incomplete `outputs` list (documented in `docs/factorio-api.md` + staging page); the offline guard pins the skip path so it cannot regress to a silent `1.0` default.
- **Expected diff size:** ~160–240 lines — tiny, clean PR well under the 2000-churn CI gate.
