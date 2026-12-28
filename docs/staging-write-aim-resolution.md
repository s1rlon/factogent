# Staging: #770 write tools resolve the same entity as `get_entity`

> **PM backport note:** backport into `default` / `factogent` `decisions/` (suggest `decisions/write-aim-resolution.md`) on the next local PM session. Cloud delivery agents stay git-only.

**Source:** Issue [#770](https://github.com/s1rlon/factogent/issues/770); plan [`plans/770-write-aim-matches-get-entity.md`](plans/770-write-aim-matches-get-entity.md) (plan PR [#964](https://github.com/s1rlon/factogent/pull/964), SIGNOFF).

## Decision

1. **One scan, two readers.** `entity_inventory.scan_aim` returns the nearest entity per class. `get_entity` reads `target` (results unchanged); `insert` / `take` / `set_recipe` / `get_entity_inventory` read `machine` and apply vetoes.
2. **Vetoes on an aim without `name`:**
   - A building without a fuel/input/output inventory: when strictly nearer, or on an exact tie unless the aim's tile `(floor x, floor y)` is the machine's.
   - A pile: when as near or nearer, even inside the machine's footprint ([#319](https://github.com/s1rlon/factogent/issues/319)).
   - Ore or a tree: only when strictly nearer and the aim is outside the machine's tile footprint.
3. **The error names the blocker:** `no entity (nearest: <name>)`, only when the blocker's chunk is live-visible. The `no entity` prefix is kept.

## Why

- Ore sits at every tile centre, so the old "as near or nearer" veto failed on machines standing on ore. The middle side tile of a 3x3 machine ties with an adjacent inserter in the same way.
- #319 only needs the veto for aims that are really at a pile, ore or tree.
- The footprint uses whole tiles because `bounding_box` is inset, and a 2x2 furnace's own corner falls outside it. Giving each aim to one tile makes ties independent of engine order.

## Consequences

- Writes still differ from `get_entity` on purpose at piles, at ore or trees beside a machine, on building ties, and at stumps.
- Some aims over ore that used to fail now reach a neighbouring machine, as they already did on clear ground. A nearer neighbour, or an equally near burner inserter, can still win: [#965](https://github.com/s1rlon/factogent/issues/965).
- Pins: mod 0.3.109 → **0.3.110**, MCP 0.3.116 → **0.3.117**; `LIVE_TEST_COUNT` 80 → **81**. Restart Factorio and start a fresh MCP process.
