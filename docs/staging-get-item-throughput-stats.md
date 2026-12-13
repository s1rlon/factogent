# Staging: get_item recipe craft time (`energy`), machine stats, and module specs — #728 decisions

**Intended ai-memory path:** `decisions/get-item-throughput-module-stats.md` (new page;
complements `decisions/get-item-catalog.md`, `decisions/get-item-placeable-orientation.md`).
**Origin:** plan [#728](https://github.com/s1rlon/factogent/issues/728) — plan PR
[#773](https://github.com/s1rlon/factogent/pull/773) (signoff: Tree PASS WITH NITS /
SIGNOFF + pin re-base note). Staged by the implementor session (git-only) for PM backport.

## Decision

`get_item` gains **additive-only** catalog fields via a new shared domain module
`factorio-api/mod/factogent-api/prototype_stats.lua` (two pure, read-only, sparse
builders — no megafile, sibling-module shape):

- `recipes[].energy` — `LuaRecipePrototype.energy`, craft **seconds at crafting speed 1**,
  present even while the recipe is **locked** (exact pre-build ratio math from the catalog).
- `machine_stats` on item rows with a `place_result` whose entity prototype carries any
  machine stat (nil → omitted): `crafting_speed` + `crafting_categories`, `mining_speed` +
  `mining_drill_radius` + `resource_categories`, `belt_speed` (raw tiles/tick) +
  `belt_items_per_sec` (`belt_speed * 480`), `max_underground_distance`,
  `pumping_speed_per_sec` (`pumping_speed * 60`), `max_energy_usage_w` /
  `max_energy_production_w` (engine energy/tick **× 60** = watts), `module_slots`.
- `module` `{category?, effects}` on `type == "module"` rows — non-nil numeric
  `LuaItemPrototype.module_effects` keys (speed / productivity / consumption /
  pollution / quality).

Binding choice (plan §3): `crafting_speed` lives **inside** `machine_stats` (no duplicate
top-level key); `machine_stats` stays flat/compact so `get_item` rows stay clean and the
#264 payload bound holds. Every `LuaObject` read is `pcall`-guarded (userdata `__index`
raises on absent fields); nil/zero/empty fields are omitted; `machine_stats` returns nil
for non-machines (chests, walls, trees).

## Why

- Agents need exact factory ratio / throughput / power / module math **before** building —
  including for **locked** recipes — without RCON probes or guesswork. `get_item` is the
  catalog SoT; adding these fields keeps that boundary (catalog/unlock/cost, not live flow
  — `get_production_stats` remains live throughput).
- **Module-shape rule:** downstream `get_entity` (#771) will reuse `machine_stats(eproto)`
  without duplicating prototype extraction — a shared helper, not a copy in `item.lua`
  (and `placeable_orientation.lua` stays geometry-only per the plan).
- **Unit conversions are live-gated**, not doc claims: watts = energy/tick × 60 and belt
  items/s = belt_speed × 480 are asserted with concrete expected values
  (assembling-machine-1 75,000 W usage; boiler 1,800,000 W; steam-engine 900,000 W
  production; transport-belt 15 items/s; science-pack craft times 5 s / 6 s) in
  `test_live.py` under `FACTOGENT_LIVE=1` — if a constant is off, the live suite
  adjudicates (plan explicitly delegates this).
- FoW/charted rules do **not** apply: prototype/recipe data is global, not world-state;
  the builders are pure reads over `prototypes.*` and never spawn or mutate anything.
- Back-compat: additive fields only — existing `get_item` consumers see no change when the
  sparse objects are absent.

## Consequences

- Pins bumped together: mod **0.3.78** / MCP **0.3.77** (sequential from main
  0.3.77 / 0.3.76 at implement time — plan header pins were stale per the auditor's
  sequencing note; #778 consumed 0.3.77 first).
- New module file `prototype_stats.lua` (domain module, not `item.lua` fat).
- Docs updated same PR: `docs/factorio-api.md`, `factorio-mcp/README.md`, MCP
  `get_item` tool description + SERVER_INSTRUCTIONS.
- Player skills (plan gate, same PR): `skill-library/craft-place-crafting-machine` and
  `skill-library/science-pack-crafting` now reference `recipes[].energy` +
  `machine_stats` for throughput / assembler-count ratio math.
- Out of scope (unchanged): installed-module / beacon-adjusted **live** speeds on placed
  entities (#771 `get_entity`), `insert`/`take` `inventory="module"` writes (#163),
  `get_item` substring search (#731).
