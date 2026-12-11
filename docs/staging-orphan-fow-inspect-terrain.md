# Staging: orphan Clanker FoW chart + inspect_terrain

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/366-orphan-fow-inspect-terrain.md`](plans/366-orphan-fow-inspect-terrain.md). Issues: [#366](https://github.com/s1rlon/factogent/issues/366), [#358](https://github.com/s1rlon/factogent/issues/358).

## Decision

1. **Orphan continuous vision (pin):** While the mod-owned orphan character exists, periodically `LuaForce.chart` the **vanilla character continuous reveal**: **5×5 chunks (160×160 tiles) centered on the chunk the character occupies** (Factorio wiki Player / Radar — same as connected player / spidertron / roboport continuous coverage). Chunk-aligned; ~30-tick throttle + walk settle. **Not** camera zoom, **not** radar local 7×7, **not** radar long-range sector scan, **not** a permanent blunt tile-centered ±N box for walk vision. Chart-tag first-place pad (±16) remains separate chrome.
2. **Freeplay starting chart (separate layer — [#591](https://github.com/s1rlon/factogent/issues/591)):** one-shot ±200 tile AABB around force spawn at orphan bootstrap / first ensure — parity with vanilla freeplay `chart_starting_area`, not a replacement for continuous 5×5. See [`staging-freeplay-starting-chart.md`](staging-freeplay-starting-chart.md).
3. **Terrain read:** Ship a **separate** MCP/mod tool `inspect_terrain` (not fields on `observe`) with compact, capped tile/walkability summaries.
4. **Charted-only terrain:** `inspect_terrain` skips uncharted chunks (`force.is_chunk_charted` / later `agent.is_chunk_explored`) — same honesty as planned observe FoW (#66) and `find_nearest` (#367).

## Why

- Factorio does not give player-style chart vision to script-spawned orphan characters; without ongoing `force.chart`, join-and-watch FoW stays dark and charted-only tools have nothing to search after spawn.
- Consultant: the agent character should behave as close to a human as possible — approximate vanilla character **continuous** chart/vision, not an arbitrary smaller tile pad. Freeplay’s **initial** ±200 pad is a different vanilla layer (restored in #591 for headless orphan).
- Playing agents cannot see water/cliffs/walkability today except by probing `move`; stuffing tiles into `observe` mixes two read shapes and caps.

## Consequences

- `#367 find_nearest` was **blocked** until orphan FoW charting shipped (#376); charted-only nearest may now be planned/implemented after SIGNOFF.
- Headless worlds may still need an observer for minimap paint; API explore Done is `is_chunk_explored` (engine charted or vision bookkeeping — #468).
- `#66` remains complementary (filter god-view entity peeks); this slice produces chart, it does not replace the observe filter.
- Continuous vision chart region steps when the orphan crosses chunk boundaries (vanilla chunk-centering), not a smooth tile disk.
- Do **not** “fix” water-find friction by raising continuous radius to a permanent ±200 — that gutted this pin; use the named starting-chart layer instead.
- **Generate-with-FoW ([#604](https://github.com/s1rlon/factogent/issues/604)):** the same 5×5 vision footprint also `request_to_generate_chunks` + `force_generate_chunk_requests` so headless exploration is not imprisoned in the initial gen pad — see [`staging-move-chunk-frontier-fow.md`](staging-move-chunk-frontier-fow.md). Chart/explored honesty unchanged.
