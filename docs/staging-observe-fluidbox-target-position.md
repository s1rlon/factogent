# Staging: observe fluidbox `target_position`

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/491-observe-fluidbox-target-position.md`](plans/491-observe-fluidbox-target-position.md). Issue: [#491](https://github.com/s1rlon/factogent/issues/491).

## Decision

1. Keep existing observe `fluidboxes[]` connection **`position`** (port / connection point, often inside the machine footprint).
2. Add optional world **`target_position`** on the same row from live `get_fluid_box_pipe_connections` — the abut tile where a pipe should be placed.
3. Omit `target_position` when the engine does not provide it; do not invent offsets from facing or footprint tables.
4. Teach skills to place pipes on **`target_position`** (how-only); leave live neighbour topology (#492) and water/steam isolation skill depth (#495) for follow-ups.

## Why

Port `position` alone steers agents onto unplaceable footprint tiles (`cannot place` / `placeable: false`). RCON already exposes `target_position` as the abut tile; MCP must match so steam-power and other fluid graphs work without RCON tutoring.

## Consequences

- Skills that say “pipe along fluidbox port positions” must switch to abut/`target_position` guidance (#493 with the feature PR).
- `#492` neighbours and `#381` temperature stay separate enrichments on the same rows.
- Sparse contract: additive field only; `observe_counts` unchanged.
