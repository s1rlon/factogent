# Staging: orphan Clanker FoW chart + inspect_terrain

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/366-orphan-fow-inspect-terrain.md`](plans/366-orphan-fow-inspect-terrain.md). Issues: [#366](https://github.com/s1rlon/factogent/issues/366), [#358](https://github.com/s1rlon/factogent/issues/358).

## Decision

1. **Orphan vision (pin):** While the mod-owned orphan character exists, periodically `LuaForce.chart` the **vanilla character continuous reveal**: **5×5 chunks (160×160 tiles) centered on the chunk the character occupies** (Factorio wiki Player / Radar — same as connected player / spidertron / roboport continuous coverage). Chunk-aligned; ~30-tick throttle + walk settle. **Not** camera zoom, **not** radar local 7×7, **not** radar long-range sector scan, **not** a blunt tile-centered ±64 box. Chart-tag first-place pad (±16) remains separate chrome.
2. **Terrain read:** Ship a **separate** MCP/mod tool `inspect_terrain` (not fields on `observe`) with compact, capped tile/walkability summaries.
3. **Charted-only terrain:** `inspect_terrain` skips uncharted chunks (`force.is_chunk_charted`) — same honesty as planned observe FoW (#66) and `find_nearest` (#367).

## Why

- Factorio does not give player-style chart vision to script-spawned orphan characters; without ongoing `force.chart`, join-and-watch FoW stays dark and charted-only tools have nothing to search after spawn.
- Consultant: the agent character should behave as close to a human as possible — approximate vanilla character chart/vision, not an arbitrary smaller tile pad.
- Playing agents cannot see water/cliffs/walkability today except by probing `move`; stuffing tiles into `observe` mixes two read shapes and caps.

## Consequences

- `#367 find_nearest` was **blocked** until orphan FoW charting shipped (#376); charted-only nearest may now be planned/implemented after SIGNOFF.
- Headless worlds may still need an observer for minimap paint; API `is_chunk_charted` is the Done criterion for tools.
- `#66` remains complementary (filter god-view entity peeks); this slice produces chart, it does not replace the observe filter.
- Vision chart region steps when the orphan crosses chunk boundaries (vanilla chunk-centering), not a smooth tile disk.
