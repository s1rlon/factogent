# Staging: orphan Clanker FoW chart + inspect_terrain

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/366-orphan-fow-inspect-terrain.md`](plans/366-orphan-fow-inspect-terrain.md). Issues: [#366](https://github.com/s1rlon/factogent/issues/366), [#358](https://github.com/s1rlon/factogent/issues/358).

## Decision

1. **Orphan vision:** While the mod-owned orphan character exists, periodically `LuaForce.chart` a bounded area around it (default ±64 tiles, ~30-tick throttle + walk settle) so force `player` chart tracks exploration without a connected `LuaPlayer`. Chart-tag first-place pad is not enough.
2. **Terrain read:** Ship a **separate** MCP/mod tool `inspect_terrain` (not fields on `observe`) with compact, capped tile/walkability summaries.
3. **Charted-only terrain:** `inspect_terrain` skips uncharted chunks (`force.is_chunk_charted`) — same honesty as planned observe FoW (#66) and `find_nearest` (#367).

## Why

- Factorio does not give player-style chart vision to script-spawned orphan characters; without ongoing `force.chart`, join-and-watch FoW stays dark and charted-only tools have nothing to search after spawn.
- Playing agents cannot see water/cliffs/walkability today except by probing `move`; stuffing tiles into `observe` mixes two read shapes and caps.

## Consequences

- `#367 find_nearest` stays **blocked** until orphan FoW charting ships.
- Headless worlds may still need an observer for minimap paint; API `is_chunk_charted` is the Done criterion for tools.
- `#66` remains complementary (filter god-view entity peeks); this slice produces chart, it does not replace the observe filter.
