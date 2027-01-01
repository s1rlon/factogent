# Staging: #770 / #965 / #971 aim resolution shared by `get_entity` and the write tools

> **PM backport note:** backport into `default` / `factogent` `decisions/` (suggest `decisions/write-aim-resolution.md`) on the next local PM session. Cloud delivery agents stay git-only.

**Source:** Issue [#770](https://github.com/s1rlon/factogent/issues/770); plan [`plans/770-write-aim-matches-get-entity.md`](plans/770-write-aim-matches-get-entity.md) (plan PR [#964](https://github.com/s1rlon/factogent/pull/964), SIGNOFF). Extended by Issue [#965](https://github.com/s1rlon/factogent/issues/965); plan [`plans/965-aim-resolves-to-covering-entity.md`](plans/965-aim-resolves-to-covering-entity.md) (plan PR [#970](https://github.com/s1rlon/factogent/pull/970), SIGNOFF). Extended by Issue [#971](https://github.com/s1rlon/factogent/issues/971); plan [`plans/971-covering-aim-mine-rotate-trace.md`](plans/971-covering-aim-mine-rotate-trace.md) (plan PR [#1014](https://github.com/s1rlon/factogent/pull/1014), SIGNOFF).

## Decision

1. **One scan, two readers.** `entity_inventory.scan_aim` returns the nearest entity per class. `get_entity` reads `target`; `insert` / `take` / `set_recipe` / `get_entity_inventory` read `machine` and apply vetoes.
2. **Vetoes on an aim without `name`:**
   - A building without a fuel/input/output inventory: when strictly nearer, or on an exact tie unless the aim's tile `(floor x, floor y)` is the machine's.
   - A pile: when as near or nearer, even inside the machine's footprint ([#319](https://github.com/s1rlon/factogent/issues/319)).
   - Ore or a tree: only when strictly nearer and the aim is outside the machine's tile footprint.
3. **The error names the blocker:** `no entity (nearest: <name>)`, only when the blocker's chunk is live-visible. The `no entity` prefix is kept.
4. **The building under the aim wins (#965).** If the nearest entity is not under the aim but a building is, that building is used, in all five tools and with or without `name`. Buildings beside the aim cannot win, tie or veto.
   - "Under the aim" uses `position` ± half of `tile_width` / `tile_height`. Entities off the building grid (`placeable-off-grid`: vehicles, robots, rocks, land mines, and their ghosts through `ghost_prototype`) and diagonals have no known tiles. They still win, but only when nearer than everything else.
   - An exact tie between a machine and a building without an inventory uses the veto rule above, now in `get_entity` too. A vehicle tied with the building under it goes through the same rule, so a locomotive beats its own rail.
   - Ore or a tree is not named as the blocker when a building is under the aim.
5. **Unnamed `mine`, `rotate` / `flip`, and `trace_network` use the same covering-entity aim as `get_entity` (#971).** `rotate` / `flip` and `trace_network` take `scan_aim(...).target`. `mine` keeps today’s minable-or-resource set: a pile or resource stays, then the #575 `covering_building` / `blocked by entity` guard runs; otherwise a covering building wins when the nearest candidate is not under the aim. Named lookups stay. Uncovered ore, trees, and piles stay reachable.

## Why

- Ore sits at every tile centre, so the old "as near or nearer" veto failed on machines standing on ore. The middle side tile of a 3x3 machine ties with an adjacent inserter in the same way.
- #319 only needs the veto for aims that are really at a pile, ore or tree.
- The footprint uses whole tiles because `bounding_box` is inset, and a 2x2 furnace's own corner falls outside it. Giving each aim to one tile makes ties independent of engine order.
- A machine larger than one tile has outer tiles whose centre is nearer to a neighbour, so centre distance alone put items in the wrong machine (#965). Failing instead would have broken aims that are correct.
- Inspect-then-act disagreed with `get_entity`: unnamed `mine` / `rotate` / `trace_network` still picked the nearest centre after #965 (#971).

## Consequences

- On a building's tiles, writes use or name the entity `get_entity` returns, except at piles. Elsewhere they still differ on purpose at piles, ore, trees, stumps and building ties.
- An aim at a building without an inventory (electric drill, big pole) now fails instead of writing to the chest beside it.
- Those four tools share `scan_aim` / `covers`; mine keeps ore/tree/pile and #575; named lookups stay.
- Pins: mod 0.3.109 → **0.3.110**, MCP 0.3.116 → **0.3.117**; `LIVE_TEST_COUNT` 80 → **81**. #965: mod **0.3.112**, MCP **0.3.118**, `LIVE_TEST_COUNT` unchanged. #971: mod **0.3.117**, MCP **0.3.125**, `LIVE_TEST_COUNT` 89 → **90**. Restart Factorio and start a fresh MCP process.
