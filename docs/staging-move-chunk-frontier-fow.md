# Staging: move / vision generate frontier with FoW

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/604-move-chunk-frontier-fow.md`](plans/604-move-chunk-frontier-fow.md). Issues: [#604](https://github.com/s1rlon/factogent/issues/604) (canonical; upgrades [#599](https://github.com/s1rlon/factogent/issues/599), [#602](https://github.com/s1rlon/factogent/issues/602)). Amends [#321](https://github.com/s1rlon/factogent/issues/321) ungenerated language — see [`staging-move-destination-validation.md`](staging-move-destination-validation.md).

## Decision

1. **Generation follows FoW removal:** when orphan vision expands (`agent.chart_vision`, same **5×5** footprint / `VISION_CHART_CHUNK_RADIUS = 2`), the mod **`request_to_generate_chunks` + `force_generate_chunk_requests`** for that neighborhood (generate-only when missing), then keeps `#468` explored mark + soft `force.chart`.
2. **`move.validate_goal`:** before exact-tile / stand probes, if the goal chunk is not generated, **ensure** a small goal neighborhood (binding **0** chunk radius = goal chunk), then continue. Still sync-`invalid destination` for water/cliff/void/entity-blocked and rare post-ensure gen failure. Nested `mine.move` shares the helper.
3. **Not** a permanent blunt gen box, **not** raising continuous vision, **not** a substitute for freeplay ±200 starting chart (#591). Charted-only tools stay fog-honest — generate does not auto-mark explored beyond vision bookkeeping.

## Why

- Headless orphan does not expand Factorio’s generation frontier the way a connected player clearing fog does. `move.validate_goal` fail-closed on `!is_chunk_generated` imprisoned Clanker in the initial pad ≈`[-224,223]²` while `#468` + charted reads looked fine near/past the edge.
- Consultant: the world is endless; generation must follow player FoW removal like a character — not a hard wall at the starting gen rect.

## Consequences

- Live gate (seed `284042001`): from the initial-gen edge, adjacent `move` outside → sync `moving` and the goal chunk becomes generated.
- Amend #321 staging/docs: “ungenerated” is no longer the default player-facing explanation for the ±224 wall.
- #591 starting chart remains complementary (initial fog lift only). #570 water search / #603 huge-rock stay separate.
