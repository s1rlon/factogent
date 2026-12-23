# Staging: #910 `place_line` — axis-aligned drag placement

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/place-line-axis-drag.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #911 SIGNOFF round 3; implemented per plan)

1. **One-call axis-aligned line placement.** New `place_line` MCP tool +
   `factorio-api/mod/factogent-api/place_line.lua` domain module place an
   axis-aligned line of entities from `(x1, y1)` to `(x2, y2)` (single point
   valid; diagonal rejected), mirroring Factorio's in-game drag-to-build.
   `MAX_SITES = 50` hard cap (`bad arguments: line exceeds max 50
   placements`). Fixes the 10–30-call asymmetry vs `craft`/`insert` that
   pushed agents toward hand-built islands.
2. **Per-site walk mirrors `place.lua` exactly — honest, no cheats.** Each
   site: real `build_distance` reach check (stop `out of range`), real
   inventory spend (`inv.remove` + partial refund; stop `missing items`),
   real `can_place_entity(..., build_check_type.manual)` with
   `place_cannot_place.place_error` classification, `create_entity` with
   nil-refund, and `ground_items.collect_in_area` footprint vacuum (#598).
   **Never `update_connections()`** (#732 corruption guard). Shared item
   lookup is exported from `place.lua`
   (`place.place_item_for_entity`) — no copy-paste.
3. **Synchronous within `build_distance` — no auto-walk/teleport.** Longer
   lines compose `move` first (out-of-scope list keeps character movement
   explicit; no async job queueing). The agent character position is
   updated once after the loop (`storage.agent_character_position`).
4. **Direction inference when `direction` is omitted.** `transport-belt`
   lines infer travel direction (`x2>x1` → east, `x2<x1` → west, `y2>y1` →
   south, `y2<y1` → north — Factorio belt drag); `straight-rail` lines
   infer track orientation (horizontal → east, vertical → north — rails are
   180°-symmetric, so either end is honest); everything else (and single
   points) default north via `util.resolve_direction(nil)`. Explicit
   `direction` resolves through `util.resolve_direction` as before.
5. **Default `step` = oriented footprint span along the travel axis**
   (`tile_width` along X / `tile_height` along Y, East/West 90° swap —
   same convention as `placeable_orientation.snap_position`; unknown dims
   fall back to pcall-guarded `build_grid_size` > 1, then 1). Explicit
   `step` (> 0) supports spaced layouts (poles `step=7`, 2-wide furnace
   rows `step=2`). **Straight-rail tile dims are live-gated**: the plan's
   nit disclosure defers confirmation to the live test (LAN world stopped);
   the `build_grid_size` fallback keeps rails at step 2 without assuming
   tile dims, and the deferred live test asserts `placed_count >= 2` on a
   horizontal rail run.
6. **Partial progress + fail-closed parity.** Blockers stop the line with
   what was placed kept (`stopped_at.reason`, `remaining_count`); only
   `#placed == 0 and skipped_count == 0` with a stop reason returns
   `err_result` (place parity). `skip_existing=true` skips sites already
   holding a same-name `place_force` entity without spending (line
   extension).
7. **Registration/parity:** `control.lua` pcall-wrapped interface entry
   (repo convention — the plan's `place_line = place_line.run` shorthand
   reads as "interface key calls the module run function"); `TOOLS` +
   `ACTION_TOOLS` + `SERVER_INSTRUCTIONS` in `mcp_constants.py`; generic
   `call_action_tool` dispatch (no `server.py` change);
   `mcp_announce.ANNOUNCE_TOOLS` write-tool parity with `place`;
   `decode_action_result` normalizes empty Lua `placed` `{}` → `[]`.

## Why

- Tool-call parity with `craft`/`insert` removes the structural incentive
  to hand-build; belt lines are the backbone of every automated factory
  (north star: an AI completes Factorio).
- Reusing `place.lua`'s invariants verbatim keeps the honesty contract
  (real items, real reach, no link-wiring corruption) — a line tool that
  teleported or free-placed would poison QA/play state.
- Direction/step inference matches Factorio's own drag-build UX, so the
  agent's mental model stays one mechanic.

## Consequences

- Pins: mod **0.3.101 → 0.3.103** + MCP **0.3.106 → 0.3.108** re-sequenced
  from post-#917 `main` (`275213a`); open PR #918 claims 0.3.102/0.3.107
  (kept distinct — #901 silent-collapse lesson).
- `LIVE_TEST_COUNT` 70 → 71 (one new live test in
  `live_tests/test_live_building.py`).
- **Live gate deferred** until the LAN world is available (precedent
  #807/#823): belt inference + skip_existing + partial stop + diagonal /
  out-of-range rejects + straight-rail step-2 all verify there.
- Skills updated in the same PR (how-only, surface-agnostic):
  `belt-lanes-and-splitters`, `fluid-pipe-networks`, `turrets-and-walls`,
  `power-poles-and-steam`, `inserter-mechanics`, `smelting-and-furnaces`;
  `player/` + `qa/` instructions writes lists mention `place_line`.
- Tile placement stays out of scope — the SIGNOFF'd #914 `place_tiles`
  slice owns it (separate mechanism, lands after #910; reuse-not-absorb).