# Staging: #829 `get_entity` sparse reverse-topology `connections` (feeders / fluid / logistic / circuit)

> **PM backport note:** backport this decision into `default` / `factogent`
> `decisions/` (suggest `decisions/get-entity-connections-reverse-topology.md`)
> on the next local PM session. Cloud delivery agents stay git-only and never
> tunnel LAN `ai-memory`.

## Decision (plan PR #830 round-3 SIGNOFF 2026-12-22T18:44:17Z; implemented per plan)

1. **`connections` is reverse topology, attached on the visible tier only.**
   `get_entity(x, y)` on a **visible**-tier, player-force, non-ghost entity
   gains a sparse `connections` block answering "who targets THIS entity?" —
   distinct from `trace_network` (#785/#786, multi-hop walk) and from
   `get_entity`'s own forward ports/links (`drop_target`/`pickup_target`/
   `fluidboxes[].connections[]` on the entity itself). The **charted** and
   **uncharted** branches of `get_entity.lua` return before the attach, so
   neighbor/network state never leaks under map fog (zero-token zero-leak).
   New module `entity_connections.lua` (single export
   `entity_connections.read(ent, surface, chart_force)` → sparse table or
   `nil`); `get_entity.lua` attaches only when non-`nil`.

2. **Four blocks, each omitted when empty; whole key omitted when all four
   are empty.**
   - **`feeders`** — `surface.find_entities_filtered` over the entity's
     `bounding_box` ±3 tiles (covers normal/fast/bulk + long-handed
     inserters and mining drills), `force = chart_force`,
     `type = {"inserter", "mining-drill"}`; a neighbor `n` is a feeder when
     `n.drop_target == ent` → `role = "in"` **or** `n.pickup_target == ent`
     → `role = "out"` (drills have no `pickup_target` — a drill covering a
     chest/furnace is `"in"`). Row `{name, unit_number?, position, role}` +
     optional `held = stack.name` (inserter `held_stack.valid_for_read`).
     Sorted by `(role, position.x, position.y, name)`.
   - **`fluid_connections`** — real 2.1 API only: `ent.fluids_count` +
     `ent.get_fluid_box_neighbours(i)` → `FluidBoxNeighbourRecord
     {entity, index}`; rows `{fluidbox_index, name, unit_number?, position}`,
     sorted by `(fluidbox_index, position.x, position.y, name)`. The 1.x
     `LuaFluidBox` / `ent.fluidbox` / `get_connections` shapes were removed
     in 2.0 — never implement them (offline guard bans the names).
   - **`logistic_network`** — `ent.logistic_network` membership summary
     `{cells, available/all_logistic_robots, available/all_
     construction_robots}` (nil numerics skipped). Field is **`cells`**
     (`LuaLogisticNetwork.cells` = logistic cells); **no roboport-count
     attribute exists** — never label it `roboports`.
   - **`circuit_connections`** — `ent.get_wire_connectors(false)` (dict keyed
     by `defines.wire_connector_id`, `or_create = false` so no connector is
     created); per `circuit_red`/`circuit_green`, `real_connections` entries
     → `.target.owner` (skipping self) → `{name, unit_number?, position}`
     rows, sorted by `(position.x, position.y, name)`.

3. **Chunk-visibility asymmetry (plan §1) — `feeders` only is gated.**
   `feeders` is the only block carrying **live** entity state (held stacks,
   roles), so each feeder neighbor must sit in a chunk whose
   `agent.chunk_visibility(...) == "visible"` — a chunk boundary never leaks
   fogged neighbors. `fluid_connections` / `circuit_connections` /
   `logistic_network` are **static topology the charted tier already shows**
   (pipe runs, wire runs, roboport/network membership are not fog-hidden
   state), so they need no per-neighbor gate. The character is looked up
   find-only once per `read` call (never spawned).

4. **Caps + `truncated` (#772 precedent).** `FEEDERS_CAP` /
   `FLUID_CONN_CAP` / `CIRCUIT_CONN_CAP` = **24** per list (circuit cap is
   per color); a cut list sets top-level `connections.truncated = true`, so
   an agent seeing exactly 24 rows can tell "24" from "capped". Deterministic
   sorts everywhere; Lua omits every empty sub-key (`helpers.table_to_json`
   encodes empty tables as `{}`, so omit-empty keeps the MCP decoder clean —
   no `decode_get_entity_result` exists and none was invented; the generic
   `decode_action_result` + `_normalize_empty_list_field` convention covers
   any future change).

5. **Discipline guards held:** every `LuaObject` read is a `pcall` closure
   **dot-call** (#721/#891 — colon shifts the receiver into the first
   optional param); **never `update_connections()`** (#732: it corrupted the
   server on script-placed covers); no spawns; `read` fails closed on
   invalid/ghost/non-player-force entities. Lazy-wiring honesty (#732) is
   unchanged: script-placed links wire lazily, so absence within a short
   window is evidence, not proof — live gate polls before asserting.

6. **Pins:** mod **0.3.99 → 0.3.100**, MCP **0.3.104 → 0.3.105** (tags
   `factogent-api-v0.3.100` / `v0.3.105` re-verified absent at implement
   time; open PRs #845/#877 are docs-only). The plan's "#904 holds
   0.3.98/0.3.103" pin-chain text is stale — #905 (map_tag) merged and took
   0.3.99/0.3.104; the mechanism (claim sequentially from `main` at
   implement time) self-heals, so this slice claims **0.3.100 / 0.3.105**.
   README tool count unchanged ("Thirty-three" — no new tool); `get_entity`
   description + row updated in `mcp_constants.py`, `factorio-mcp/README.md`,
   `docs/factorio-api.md`.

7. **Player skills (same PR, how-only, no new IDs):** one-line verify notes
   in `inserter-mechanics`, `fluid-pipe-networks`, `machine-to-machine-feed`,
   `logistic-chest-roles`, `oil-processing-basics`, `setup-mining-drill`
   (`role = "in"`), `smelting-and-furnaces`; justified **N/A** for
   `belt-lanes-and-splitters` (no belt behavior change) and
   `coordinates-and-terrain` (map-geometry skill; topology data does not
   alter coordinate procedure; also avoids the #904 Macro-row file).

## Why

- Play agents inspect a starved/stalled machine and need the **inverse**
  answer (who feeds/pipes/wires THIS machine) without extra `observe` scans
  or coordinate math; `observe` rows stay compact by design (out of scope per
  plan), `get_entity` is the deep-inspect endpoint.
- Reverse topology ≠ multi-hop: `trace_network` owns full pipe/belt graphs;
  `connections` is strictly 1-hop adjacency + membership, which is what
  "is this inserter actually wired to my furnace?" needs.

## Consequences

- `get_entity` visible-tier payloads grow by one sparse optional key;
  charted/uncharted payloads are byte-identical to before (no fog leak).
- `test_offline.py` guards the module contract (pcall/dot-call, caps +
  `truncated`, real fluid-API names, `cells` not `roboports`, visible-tier
  attach, no `update_connections`, no spawn) + doc/description sync;
  `LIVE_TEST_COUNT` 68 → 69 and the vision-module count guard 15 → 16 for
  the new live gate (`live_tests/test_live_vision.py`, deferred — LAN world
  stopped at implement time).
- No MCP tool/schema change; `connections` rides the existing
  `decode_action_result` path.