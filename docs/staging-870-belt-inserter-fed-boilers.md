# Staging: belt -> inserter fed boiler check (`placed_from_belt_inserter`, #870)

- **Target ai-memory page:** `decisions/milestone-belt-inserter-fed-boilers.md` (PM backport)
- **Issue / Plan:** #870 / `docs/plans/870-power-expansion-belt-fed-boilers.md`

## Decision

Tighten the steam branch of `power-expansion` (Tier 3) so only `boiler` entities fed by a concrete player-force **belt -> inserter** chain count toward `>= 4` boilers, via `milestone_snapshot.lua`'s `belt_inserter_fed_entities` -> `placed_from_belt_inserter` counter:

1. Search concrete player-force `type = "inserter"` entities within `ent.bounding_box` expanded by `3.5` tiles (covers normal and `long-handed-inserter`).
2. Read `ins.drop_position` and `ins.pickup_position` under `pcall`.
3. Count `ent` when at least one inserter has `drop_position` inside `ent.bounding_box` **and** `pickup_position` covered by `surface.count_entities_filtered({ force = force, position = pp, type = { "transport-belt", "underground-belt", "splitter" } }) > 0`.

## Why

- Raw placed boiler counts let agents satisfy `power-expansion` with 4 un-belted / hand-fed boilers instead of automating coal delivery.
- **`drop_target` / `pickup_target` are intentionally NOT used:** `#732` (`docs/staging-732-script-path-links.md`) proved idle/unpowered script-placed entities can leave target references `nil` even when aligned.
- **Inserter electric power is intentionally NOT required:** `burner-inserter` is the canonical, blackout-proof inserter for coal boiler lines and self-fuels directly from the coal belt.

## Consequences

- `power-expansion` steam branch emits `placed_from_belt_inserter:belt-fed boilers <n>/4` when incomplete; Tier 1 `steam-power` and the solar/nuclear alternatives in `power-expansion` stay unchanged.
- The `placed_from_belt_inserter` helper is quest-agnostic and reusable for any future belt-fed machine check.
