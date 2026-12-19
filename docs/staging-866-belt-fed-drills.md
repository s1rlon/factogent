# Staging: powered belt-fed mining drill check (`placed_to_belt`, #866)

- **Target ai-memory page:** `decisions/milestone-belt-fed-drills.md` (PM backport)
- **Issue / Plan:** #866 / `docs/plans/866-electric-mining-belt-drop.md`

## Decision

Count electric and big mining drills for `electric-mining` (`>= 4`) and `scale-mining` (`>= 10`) only when each drill is **both powered and dropping onto a concrete player-force belt**, via `milestone_snapshot.lua`'s `belt_fed_entities` -> `placed_to_belt` counter:

1. **Powered:** `ent.is_connected_to_electric_network() == true` **and** `ent.energy > 0` (both read under `pcall`).
2. **Belt-drop:** `ent.drop_position` (read under `pcall`) covered by `surface.count_entities_filtered({ force = force, position = dp, type = { "transport-belt", "underground-belt", "splitter" } }) > 0`.

## Why

- Bare placement counts let agents plop 4 unpowered drills next to each other without wiring power or laying output belts.
- Requiring `energy > 0` alongside `is_connected_to_electric_network()` rejects drills placed beside a dead/unwired electric pole (`energy == 0`), while still passing when the output belt is backed up (`full_output` keeps the internal electric buffer charged).
- **`ent.drop_target` is intentionally NOT used:** `#732` (`docs/staging-732-script-path-links.md`) proved that script-placed idle drills can leave `ent.drop_target == nil` even when a belt sits directly under the chute. `ent.drop_position` is always populated on placed drills, and filtering concrete belt `type`s excludes belt ghosts (`entity-ghost`).

## Consequences

- `electric-mining` and `scale-mining` emit `placed_to_belt:powered electric drills dropping onto a belt <n>/<target>` when incomplete.
- `milestone_snapshot.lua` stays quest-agnostic and guards `prototypes.entity[entity_name]` so base-only saves lacking `big-mining-drill` never raise.
