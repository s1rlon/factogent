# Staging: #844 `get_entity` effective `recipe_rates` (inputs/outputs per sec)

> **PM backport note:** backport this decision into `default` / `factogent`
> `decisions/` (suggest `decisions/get-entity-recipe-rates.md`) on the next
> local PM session. Cloud delivery agents stay git-only and never tunnel LAN
> `ai-memory`.

## Decision (plan PR #845 round-2 SIGNOFF 2026-12-23T08:24:45Z; implemented per plan)

1. **`recipe_rates` is the live crafting-machine hover tooltip, attached on
   the visible tier only.** `get_entity(x, y)` on a **visible**-tier crafting
   machine/furnace with an active recipe gains a sparse
   `recipe_rates = {inputs?, outputs?}` block — per-second input consumption
   and output production (`{name, per_sec}` rows, sorted by `name`) — so
   agents never cross-query `get_item` or do manual ratio math. Computed in
   `entity_runtime.lua` (`compute_recipe_rates`, called from `live_state`),
   which `get_entity.lua` composes **after** the charted-tier return — the
   charted/uncharted branches never leak rates under fog (zero-token
   zero-leak, same invariant as #771/#829).

2. **Rate math (audited).** `rproto.energy` = "craft time in seconds at
   speed 1" → `cycles_per_sec = ent.crafting_speed / energy`
   (`ent.crafting_speed` is the **effective** value: force + beacon + module
   bonuses included). Inputs: `amount * cycles_per_sec` (unaffected by
   productivity). Outputs: catalyst-aware productivity —
   `catalyst = min(base, max(0, ignored_by_productivity or 0))`;
   `effective = catalyst + (base - catalyst) * (1 + prod_bonus)`;
   `per_sec = effective * cycles_per_sec * independent_probability`.
   `round4` (4-decimal floor) avoids IEEE-754 tails while staying exact for
   standard rates (`0.3125`, `0.625`, `1.5`, `3.75`).

3. **Type discipline (audit finding 4 — the double-count trap).**
   `ent.get_recipe()` returns a force-scoped **`LuaRecipe`** (carries
   `energy` / `ingredients` / `products` / `prototype` → `LuaRecipePrototype`),
   **not** a `LuaRecipePrototype`. `LuaRecipe.productivity_bonus` is the
   **force-level** bonus and is **never** added on top of
   `ent.productivity_bonus` (the entity value already includes it). The
   `maximum_productivity` clamp reads the **prototype** side (`LuaRecipe`
   lacks the attribute). Furnace fallback: `previous_recipe`
   (`RecipeIDAndQualityIDPair`; `RecipeID` = `LuaRecipePrototype | LuaRecipe
   | string`, resolved via `prototypes.recipe[name]`) when `get_recipe()` is
   nil — furnaces auto-pick the smelting recipe from solid input, so the
   fallback matters when input runs out. `recipe_of` does not exist and is a
   **banned name** (#904); the shared helper is `recipe_name` (resolves
   `get_recipe()` only — the `previous_recipe` fallback is new `live_state`
   logic).

4. **Real probability fields only (audit finding 1 — the #806 trap).**
   A bare `probability` field does **not** exist on `ItemProduct`/
   `FluidProduct` in 2.1. Outputs multiply **`independent_probability`**
   (required, `[0,1]`, vanilla 1.0; `pcall_read` + numeric guard — a
   non-numeric read means the field is absent → the product is excluded,
   never defaulted to 1.0). **`shared_probability` `{min, max}`** is a
   per-craft shared roll range: trivial `{0,1}` always passes; a
   **non-trivial range (`min > 0` or `max < 1`) excludes the product from
   `outputs`** — a disclosed gap, not a silent one. Rationale: no invented
   numbers and no unverifiable roll-distribution assumption; revisit only
   with a live-verified expectation formula if a world recipe ever uses one.
   The offline guard pins the skip path (trivial-gate comparisons) + bans
   bare `probability` via a word-boundary scan that still allows the
   `independent_`/`shared_`-prefixed names.

5. **Sparse convention (nits N1/N2).** Empty sub-lists are omitted (a
   recipe with one empty list must not ship `[]`); `recipe_rates` is omitted
   entirely when there is no active recipe or both lists are empty;
   `emitted` increments when attaching (contract: nil when nothing emitted).

6. **No quality claim (disclose-not-absorb).** Quality chance is **not**
   exposed: the `effects.quality` read (`ent.quality_bonus`) is a **dead
   field** — `quality_bonus` does not exist on `LuaEntity` in 2.1
   (2.1.25 + 2.1.28 verified); dead since #771, tracked as **#906** (one-line
   cleanup, its own slice — NOT fixed here). The dropped doc bullet is not
   re-added.

7. **Pins:** mod **0.3.101 → 0.3.102**, MCP **0.3.106 → 0.3.107** (tags
   `factogent-api-v0.3.102` / `v0.3.107` verified unused; #917 (#842)
   **merged** with 0.3.101/0.3.106 — pins exactly sequential after it, no
   collision; #915/#911 docs-only plans, #916 run-monitor only — no file
   overlap). The plan's pin text is stale (written at 0.3.99/0.3.104) — the
   mechanism (claim sequentially from `main` at implement time) self-heals;
   `main` moved to `275213a` @ 0.3.101/0.3.106 (#917 merged) and the branch
   was rebased onto it. README
   tool count unchanged ("Thirty-three" — no new tool); `get_entity`
   description + row updated in `mcp_constants.py`, `factorio-mcp/README.md`,
   `docs/factorio-api.md` (incl. the `shared_probability` exclusion note;
   the dead quality bullet stays dropped).

8. **Player skills (same PR, how-only, no new IDs/allowlist changes):**
   one-line verify notes in `craft-place-crafting-machine` (SKILL.md:24) and
   `science-pack-crafting` (SKILL.md:25) — both encode the
   `crafting_speed * products / energy` catalog math; for a **placed**
   machine, `get_entity` → `recipe_rates` is the live per-second answer
   (modules/beacons included), the `get_item` catalog math stays for
   pre-placement planning. Justified **N/A**: `setup-mining-drill` (drills
   have no recipe — `recipe_rates` never attaches; `items/sec ≈ mining_speed
   / mining_time` stays as-is), `smelting-and-furnaces` /
   `advanced-crafting-intermediates` ("never invent ratios" — no formula to
   point at).

## Why

- Play agents need exact per-second rates to plan throughput/feeding without
  manual ratio math or cross-querying `get_item` — the hover tooltip is the
  ground truth players see; `get_entity` is the deep-inspect endpoint.
- Effective values (modules/beacons/force) are exactly what the machine
  actually does — a catalog-math answer would drift from reality on any
  module setup.

## Consequences

- `get_entity` visible-tier payloads grow by one sparse optional key;
  charted/uncharted payloads are unchanged (no fog leak).
- `test_offline.py` guards the contract (real-field iteration, bare-
  `probability` word-boundary ban, skip-path pin, `recipe_of` ban,
  prototype-side clamp, visible-tier-only attach ordering, empty-sub-list
  omission + `emitted` increment, doc/description/skill sync);
  `LIVE_TEST_COUNT` 70 → 74 for the four new live gates
  (`live_tests/test_live_production.py`: vanilla gear arithmetic,
  productivity-module composition, idle omission, charted absence —
  **deferred, LAN world stopped at implement time**; a non-trivial
  shared-range exclusion case is not fixture-able in vanilla, the offline
  guard pins the path instead).
- No MCP tool/schema change; `recipe_rates` rides the existing
  `decode_action_result` path.
- Known approximation: products with a non-trivial `shared_probability`
  range are excluded from `outputs` (disclosed above + in
  `docs/factorio-api.md`); `extra_count_fraction` (recycling-style extra
  products) is not folded into the expectation — the plan's audited formula
  governs; revisit both only with a live-verified expectation formula.