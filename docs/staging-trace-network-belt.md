# Staging: #786 `trace_network` Slice 2 — belt/underground/splitter section tracing

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/trace-network-belt-section.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #788 SIGNOFF round 2; implemented per plan)

1. **One-call connected belt-section trace.** `trace_network(x, y)` now
   dispatches by seed `ent.type`: belt-family seeds
   (`transport-belt`, `underground-belt`, `splitter`, `loader`, `loader-1x1`,
   `linked-belt`, `lane-splitter` — the TransportBeltConnectablePrototype
   children, incl. hidden types) route to the sibling
   `trace_network_belt.lua` **before** the Slice-1 `fluids_count` gate
   (belts have no fluidbox). Returns `kind="belt"`: `belt_count`, `bbox`,
   `heads[]`/`tails[]` (0 visited upstream inputs / downstream outputs),
   `open_ends[]` (tails with no consumer inserter on their tiles —
   dead-ended runs), `splitters[]`/`undergrounds[]`, tile-matched
   `feeders[]`/`consumers[]`, and `contents.total` aggregated from visible
   transport lines. `kind="fluid"` path is byte-unchanged → Slice-1
   consumers back-compat. No new MCP tool; `trace_network(x, y)` surface
   extended.
2. **Traversal = `belt_neighbours` + `underground_belt_neighbour`.** BFS
   walks `belt_neighbours.inputs`/`.outputs` plus, for `underground-belt`
   seeds/nodes, the paired `underground_belt_neighbour` end — the official
   2.1 successor to the **removed** `LuaEntity.neighbours` (absent from
   2.1.25/2.1.27 runtime-api.json; verified at implement time). Guard
   discipline (audit): subclass-scoped key raises on other belt types →
   type gate FIRST, then pcall, then require `nb ~= nil and nb.valid`.
   `belt_neighbours` explicitly excludes the paired end, so the pair read is
   the only bridge — live test (c) fails loudly on a regression to the
   removed API. Classification counts a visited pair on BOTH sides (it is a
   bidirectional graph edge) so paired undergrounds are bridges, never
   heads/tails.
3. **Feeder/consumer discovery by tile match, not lazy links.** One bounded
   `find_entities_filtered{area = bbox+3, type = {"inserter",
   "mining-drill"}}` scan (covers long-handed inserters), strictly FoW-
   gated; a mining-drill whose `drop_position` tile, or an inserter whose
   `drop_position`/`pickup_position` tile, lands on a visited belt tile
   (`belt_tiles` from `bounding_box` floor ranges — 2-tile splitters
   contribute both tiles) becomes a feeder/consumer row. Tile matching
   avoids the #732 lazy-wiring false-miss; `source`/`target` machine refs
   (entity_link_ref shape) attach on visible rows only.
4. **Strict #66 3-tier FoW (Slice-1 honesty, unchanged).** Uncharted nodes
   set `touches_fog` and are never traversed; charted nodes yield static
   topology only (`partial_visibility`, live `contents` omitted); visible
   nodes carry `contents.total` (per-item sums over
   `get_max_transport_line_index`/`get_transport_line`/`get_contents`,
   DOT-called inside pcall, aggregated via the exported
   `observe_entity_detail.contents_to_items`). Find-only — never spawns a
   character; never `update_connections` (#732).
5. **Caps (payload honesty, not world counts — #885/#886):** `NODE_CAP=500`
   → `truncated`; heads/tails cap 20; splitters/undergrounds cap 40 each;
   `ENDPOINT_CAP=60` feeders/consumers → `feeders_truncated`/
   `consumers_truncated`. Per-call `vis_cache` memoizes `chunk_visibility`
   (dense belt graphs re-hit the same chunks).
6. **MCP layer:** tool description + `SERVER_INSTRUCTIONS` cover both
   kinds; `decode_action_result` normalizes the empty-Lua-`{}` belt arrays
   (`heads`/`tails`/`open_ends`/`splitters`/`undergrounds`/`feeders`/
   `consumers` + nested `contents.total`) to `[]`. No `ANNOUNCE_TOOLS`
   entry (read-only).
7. **Version pins bumped (rule 9):** mod `info.json` 0.3.91 → 0.3.92 (mod
   Lua genuinely changes: new `trace_network_belt.lua` + dispatch +
   `observe_entity_detail.lua` exports `contents_to_items` for reuse) and
   MCP `mcp_constants.SERVER_INFO` 0.3.96 → 0.3.97, sequentially from main
   @ `30f46f0` (re-checked at implement time; shared pin sites only, no
   literals).

## Why

- Belt diagnosis previously needed many `observe` calls per run (hop-by-hop
  `belt_neighbours` chasing) to answer "how long is this belt line / where
  does it dead-end / which inserters feed and consume it / what's on it".
  `open_ends` + `feeders`/`consumers` in one bounded call makes stalled-
  line and dead-ended-run diagnosis a single call — the belt analogue of
  Slice 1's dry-boiler diagnosis.
- Sibling module (not fattening `trace_network.lua`) keeps both tracers
  reviewable; dispatch-by-type ahead of the fluidbox gate keeps Slice 1's
  error taxonomy untouched.
- Tile matching instead of `drop_target`/`pickup_target` reliance is the
  #732 finding applied: script-placed entities can have unwired links;
  positions are always authoritative.

## Consequences

- Agents inspect a whole connected belt section with one `trace_network`
  call; `observe` `belt_contents` rows stay the per-tile lane SoT (no
  per-tile dumps here — `contents.total` is aggregated, out of scope by
  plan).
- `contents.total` appears only for visible sections — charted-fog traces
  are topology-only by design (`partial_visibility: true`), never live
  counts.
- Future slices (electric/circuit tracing) extend the same dispatch +
  bounded-BFS scaffold; the sibling-module pattern is the template.

## Files

- Mod: `factorio-api/mod/factogent-api/trace_network_belt.lua` (new),
  `trace_network.lua` (dispatch), `observe_entity_detail.lua`
  (`contents_to_items` export), `info.json` (pin).
- MCP: `mcp_constants.py` (description + `SERVER_INFO`),
  `mcp_actions.py` (empty-list normalization), `README.md`.
- Tests: `factorio-mcp/test_offline.py` (Lua contract + decoder + docs
  sync), `factorio-mcp/live_tests/test_live_building.py` (live
  belt/splitter/underground/feeder/consumer + FoW gates; LAN world stopped
  at implement time — live gates pending world restart).
- Docs/skills: `docs/factorio-api.md`, `docs/architecture.md`,
  `docs/memory.md` (index row), `player/instructions.md`,
  `qa/instructions.md`, `skill-library/belt-lanes-and-splitters/SKILL.md`,
  `skill-library/machine-to-machine-feed/SKILL.md`.