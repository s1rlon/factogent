# Staging: orphan freeplay ±200 starting chart

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/591-orphan-freeplay-starting-chart.md`](plans/591-orphan-freeplay-starting-chart.md). Issue: [#591](https://github.com/s1rlon/factogent/issues/591). Amends continuous-vision pin [#366](https://github.com/s1rlon/factogent/issues/366) carefully; keeps explored bookkeeping [#468](https://github.com/s1rlon/factogent/issues/468). Root cause notes: Project Library `internal/starting-chart-radius.md`.

## Decision

1. **Two FoW layers (do not conflate):**
   - **Starting chart (this slice):** once per save, on orphan bootstrap / first successful ensure, `force.chart` + `#468` explored bookkeeping for a tile AABB **±200** around **force spawn** (vanilla freeplay `chart_distance` default). Soft-fail; storage flag `agent_starting_chart_done` after the attempt.
   - **Continuous reveal (unchanged):** `#366` `chart_vision` / `VISION_CHART_CHUNK_RADIUS = 2` — **5×5 chunks** centered on the character’s current chunk while the body exists. Not replaced by ±200.
2. Chart-tag first-place pad stays **±16** ([#341](https://github.com/s1rlon/factogent/issues/341)). Do **not** honor freeplay `get_chart_distance` remote in this slice (hardcode 200).
3. `#366` still forbids a *permanent* blunt tile box for **walk vision**; freeplay’s starting pad is allowed as a **named one-shot parity** layer only.

## Why

- Headless / QA orphan worlds have **zero connected players**, so freeplay’s `on_player_created` → `chart_starting_area()` never runs — usual Factorio starts get ±200, orphan QA did not.
- Continuous 5×5 matches wiki character reveal correctly; water-find friction on seed `284042001` (lake near (-64,-57) on the west edge of 5×5) is the **missing freeplay starting pad**, not an undersized walk radius.
- Raising continuous vision to a permanent ±200 would violate the `#366` pin and diverge from vanilla walk reveal.

## Consequences

- Fresh QA worlds after bootstrap: charted-only tools see coast/lake inside ±200 without multi-hundred-tile scouting; points outside ±200 stay fogged until `move` extends 5×5 vision.
- Explored bookkeeping keys grow by ~13×13 chunks once per save — fine for v0; no eviction in this slice.
- Complementary tile/water search ([#570](https://github.com/s1rlon/factogent/issues/570)) remains separate (query charted water efficiently).
- Minimap paint still needs an observer (`#468` exception); API Done = `is_chunk_explored` / tool payloads.
