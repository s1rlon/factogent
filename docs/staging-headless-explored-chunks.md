# Staging: headless orphan explored-chunk bookkeeping

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the fix lands. Issue: [#468](https://github.com/s1rlon/factogent/issues/468). Builds on [#366](https://github.com/s1rlon/factogent/issues/366) / [`staging-orphan-fow-inspect-terrain.md`](staging-orphan-fow-inspect-terrain.md).

## Decision

1. Keep orphan **continuous** vision as vanilla **5×5-chunk** `force.chart` around Clanker (#366 pin unchanged — not camera / not radar).
2. **Also** persist that footprint in mod `storage.agent_explored_chunks` on every `chart_vision`.
3. **Starting chart (#591):** the once-per-save freeplay ±200 AABB also marks every intersecting chunk via the same bookkeeping (`mark_chunk_explored` loop) **before** `force.chart` — see [`staging-freeplay-starting-chart.md`](staging-freeplay-starting-chart.md).
4. Charted-only tools (`inspect_terrain`, `find_nearest`, `place_preview`) gate on **`agent.is_chunk_explored`** = engine `is_chunk_charted` **or** vision bookkeeping — not engine chart alone.
5. Documented exception to “approximate vanilla FoW via engine chart only”: headless forces with **zero players** never complete chart *scan* (Rseding); bookkeeping is required for QA / Cloud live without a connected client. Join-and-watch minimap paint still needs an observer.

## Why

- Live repro on seed `284042001`: after bootstrap + walk, `force.chart` / `chart_all` leave `is_chunk_charted` false while `is_chunk_requested_for_charting` is true and `place` still succeeds — so `place_preview` / `inspect_terrain` / `find_nearest` contradict the engine.
- Preference remains human-like continuous vision radius; the exception is persistence of that radius (and the freeplay starting AABB) when the engine refuses to scan.

## Consequences

- Fresh QA worlds get usable charted-only reads after ensure/walk without joining a client; starting ±200 adds ~13×13 chunk keys once per save (no eviction in #591).
- Minimap FoW paint remains observer-dependent; API Done criterion for tools is `is_chunk_explored`, not minimap pixels.
- Live fixtures must not assert raw `is_chunk_charted` under headless; prefer tool payloads / vision footprint.
- `#472` rename of product `can_place` → `place_preview` stays separate (product naming); does not replace this bugfix.
- **Generate vs explored ([#604](https://github.com/s1rlon/factogent/issues/604)):** materializing chunks for the vision/move frontier does **not** by itself mark them explored — bookkeeping still follows the same vision AABB / starting chart. See [`staging-move-chunk-frontier-fow.md`](staging-move-chunk-frontier-fow.md).
