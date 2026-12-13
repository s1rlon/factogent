# Staging: observe `recipe` + `unit_number` on entity rows

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/505-observe-recipe-and-unit-number.md`](plans/505-observe-recipe-and-unit-number.md). Issue: [#505](https://github.com/s1rlon/factogent/issues/505). Intended ingest path: `decisions/observe-recipe-unit-number.md`.

## Decision

1. Enrich `observe` detail rows with sparse **`recipe`** (current recipe of crafting machines, via shared `entity_runtime.recipe_name` → pcall'd `ent.get_recipe()`) and **`unit_number`** (entity identity, both FoW tiers; nil on trees/rocks/resources → omit).
2. `#66` 3-tier FoW honesty: `uncharted` rows stay excluded; `charted` emits `recipe` only for **player-force** crafting machines / ghosts (vanilla Alt-mode map-view spirit — own factory's configured recipes are static layout info; omitted on non-player forces); `visible` emits whenever set. `unit_number` is identity, not live state — both tiers.
3. `observe_counts` unchanged (no row arrays); heavy runtime state (inventories / progress / burner / modules) deferred to `get_entity` (#771), which reuses the same `entity_runtime.recipe_name` helper.

## Why

Agents could not answer "what is this machine set to?" without re-probing, and observe rows did not cross-reference cleanly with `drop_target` / `pickup_target` / `belt_neighbours` / `place` / `observe_map` legend entries (all keyed by `unit_number`). Additive fields on entity rows only — existing consumers unaffected.

## Consequences

- `entity_runtime.lua` is the single recipe-extraction site; `get_entity` (#771) extends it — do not fork a second extraction.
- Charted-fog recipe leaks are the honesty crux: non-player-force crafters must never expose recipes under fog; live tests cover the tier-gating cases.
- Furnace `get_recipe()` returns the smelting recipe (nil when idle) — skills must treat absent `recipe` on a furnace as "idle / unset", not an error.