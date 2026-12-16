# Staging: #785 `trace_network` Slice 1 — fluid/pipe segment tracing

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/trace-network-fluid-segment.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #787 SIGNOFF; implemented per plan)

1. **One-call connected fluid segment trace.** New read-only MCP tool
   `trace_network(x, y, name?, fluidbox_index?, surface?)` walks the
   connected **fluid/pipe segment** from a seed entity and returns
   `entity_count`/`pipe_count`/`bbox`, non-pipe machine `endpoints[]`
   (`production_type`/`filter` + live `fluid` on visible nodes only), open
   `unconnected_ports[]` (fluidbox connections with no engine `target`,
   #732 shape), and a `fluid` summary — immediately diagnosing dry boilers,
   1-tile-off pipe joins, and tank levels without paging `observe`.
2. **Bounded BFS, honest caps.** States are `(entity, fluidbox_index)`
   keyed `unit_number .. ":" .. fb_idx` (position fallback) so a multi-box
   machine (boiler water=1 vs steam=2) never crosses boxes
   (`fluidbox_index` selects the seed box; default 1). FIFO queue with head
   pointer (no LIFO `table.remove`, ore_patch_details review pattern);
   `NODE_CAP=500` → `truncated`, `ENDPOINT_CAP=60` →
   `endpoints_truncated`, `PORT_CAP=40` → `unconnected_ports_truncated`.
3. **Strict #66 3-tier FoW via `agent.chunk_visibility`.** Uncharted seed →
   error `uncharted` **before** entity lookup (fog never reveals existence);
   uncharted nodes/targets → `touches_fog`; charted-only segment → static
   topology + `partial_visibility`, **no** live fluid; visible nodes may
   carry live fluid. Find-only — never spawns a character; read-only —
   never `update_connections` (#732 corruption guard).
4. **Fluid summary = 2.1 segment APIs, sum fallback.** Prefer
   `get_fluid_segment_fluid`/`get_fluid_segment_capacity` on the first
   visible node (pcall); fall back to summing per-entity `get_fluid`/
   `get_fluid_capacity` across visible nodes. `FluidAmount` is a bare
   double (2.1 runtime docs) — never a `.amount` wrapper. Omitted when the
   segment is dry or all-charted.
5. **MCP layer:** `trace_network` registered in `ACTION_TOOLS` + `TOOLS`
   (`readOnlyHint: true`), `SERVER_INSTRUCTIONS` updated; empty Lua `{}`
   `endpoints`/`unconnected_ports` normalized to `[]` in
   `decode_action_result`. Not in `ANNOUNCE_TOOLS` (read-only).
6. **Version pins bumped (rule 9):** mod `info.json` 0.3.88 → 0.3.89 (mod
   Lua genuinely changes: new `trace_network.lua` + `control.lua` wiring +
   `observe_entity_detail.lua` exports `production_type_of`/`filter_of` for
   reuse) and MCP `mcp_constants.SERVER_INFO` 0.3.93 → 0.3.94, sequentially
   from main @ `ad1f8a6` (PR #890 merged base — re-pinned per the dispatch
   drift warning; the dispatch's 0.3.87/0.3.92 assumption was stale).
7. **Slice boundary (#785 Slice 1 only).** Fluid/pipe segment tracing with
   endpoints, unconnected ports, and contents. **No** belt/underground/
   splitter section tracing (Slice 2, #786) and **no** electric/circuit
   tracing. Skills stay how-only + surface-agnostic (no new IDs).

## Why

- QA-loop context: the coordinator-led milestone-run loop is paused at
  `oil-processing`; pipe/pumpjack fluid tracing is directly useful for the
  oil phase (verify pump → pipe → refinery connectivity and fluid contents
  in one call instead of hop-by-hop `observe` `target` chasing).
- Agents previously had to follow `conn.target` hop-by-hop across multiple
  `observe` calls to answer "is this pipe network connected / what's in it
  / which ports are open". One bounded call with FoW honesty removes that
  paging and the dry-boiler / 1-tile-off-join guesswork.
- Segment APIs (2.1) give the shared-segment fluid directly; the per-entity
  sum fallback keeps the tool working if a runtime lacks them.

## Consequences

- Agents diagnose fluid networks with one `trace_network` call; `observe`
  fluidbox rows stay the per-tile SoT for port geometry.
- `endpoints[].fluid` appears only on visible segments — charted-fog traces
  are topology-only by design (`partial_visibility: true`), never live
  levels.
- Future slices extend the same module/bounded-BFS scaffold (belt sections
  #786); the `(entity, fluidbox_index)` state key + caps pattern is the
  template.

## Files

- Mod: `factorio-api/mod/factogent-api/trace_network.lua` (new),
  `control.lua`, `observe_entity_detail.lua` (exports), `info.json` (pin).
- MCP: `mcp_constants.py`, `mcp_actions.py`, `server.py`, `README.md`.
- Tests: `factorio-mcp/test_offline.py` (Lua contract + decoder + docs
  sync), `factorio-mcp/live_tests/test_live_building.py` (live segment /
  unconnected-port / FoW gates).
- Docs/skills: `docs/architecture.md`, `docs/factorio-api.md`,
  `docs/memory.md` (index row), `player/instructions.md`,
  `qa/instructions.md`, `skill-library/fluid-pipe-networks/SKILL.md`,
  `skill-library/power-poles-and-steam/SKILL.md`.