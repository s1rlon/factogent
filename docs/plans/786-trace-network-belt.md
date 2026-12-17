# Plan: Extend `trace_network` (Slice 2: belt/underground/splitter section tracing, feeders, consumers, and contents)

**GitHub issue:** [#786](https://github.com/s1rlon/factogent/issues/786)  
**After merge:** [#891](https://github.com/s1rlon/factogent/pull/891) @ `30f46f0` on `main` (mod **0.3.91** / MCP **0.3.96**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / dependency note

- Labeled **`P2, parallel`** — **depends on [#785](https://github.com/s1rlon/factogent/issues/785) (Slice 1; implemented in PR [#891](https://github.com/s1rlon/factogent/pull/891), merged — `trace_network.lua` and the `trace_network` MCP tool are live on `main`)**. Slice 2 adds belt-family tracing (as a clean sibling module `trace_network_belt.lua` called from `trace_network.lua` so neither file becomes a megafile).

## Goal

Extend **`trace_network(x, y, name?, surface?)`** (default `surface="nauvis"` for Space Age multi-surface support) so targeting any **belt-family entity** (`transport-belt`, `underground-belt`, `splitter`, loaders) walks the full connected belt section upstream and downstream in Lua and returns its `belt_count`, `bbox`, `heads`, `tails`, `splitters`, `undergrounds`, `feeders` (drills/inserters putting items onto the belt), `consumers` (inserters pulling items off), dead-ended `open_ends`, and aggregated live `contents` — all strictly respecting `#66`'s 3-tier `agent.chunk_visibility`. **No implement until auditor `Plan signoff: SIGNOFF` and #785 has landed. Agents do not merge.**

## Today on `main` (`30f46f0`)

| Surface | Today |
|---|---|
| [`observe_entity_detail.lua`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | Exposes per-tile `belt_contents` (lanes + total) and `belt_neighbours` (`inputs` / `outputs`, `#732`) on `"visible"` rows — requires many `observe` calls to trace a multi-tile belt run, spot splitters, or find which inserters/drills feed or consume from the line. |
| [`trace_network.lua`](../785-trace-network-fluid.md) *(Slice 1, #785 — live on `main` via #891)* | Provides shared seed lookup, FoW checks, and fluid-segment dispatch. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/classes/LuaEntity.html> (Factorio 2.1.25/2.1.27; all `LuaObject` methods dot-called inside `pcall` closures):

- **`LuaEntity.belt_neighbours :: R table`** (`{inputs :: array[LuaEntity], outputs :: array[LuaEntity]}` — already verified live in `#732` / PR #758!).
- **`LuaEntity.underground_belt_neighbour :: R LuaEntity?`** on `underground-belt` (`UndergroundBelt` subclass only): the paired opposite-end underground belt entity (symmetric — reading from either end returns the other end), `nil` when unpaired. `belt_neighbours` explicitly excludes the paired end and points here. **The old `LuaEntity.neighbours` was REMOVED in Factorio 2.1** (absent from the official 2.1.25/2.1.27 API) — indexing it raises, and a `pcall` guard would silently swallow that, breaking underground bridging with no error. Guard discipline: read only when `ent.type == "underground-belt"` (subclass-scoped key raises on other belt types), wrap in `pcall`, then require `nb ~= nil and nb.valid`.
- **`LuaEntity::get_max_transport_line_index()`** & **`LuaEntity::get_transport_line(i)`** → **`line.get_contents()`** (already used in `observe_entity_detail.lua`).
- **`LuaEntity.drop_position`** (`mining-drill`, `inserter`) & **`pickup_position`** (`inserter`) — used to match adjacent feeders/consumers whose drop/pickup tile lands on a visited belt tile (works reliably even for script-placed entities where lazy `drop_target` hasn't wired yet — see `#732` `docs/staging-732-script-path-links.md`!).

## Contract (binding)

### 1. Dispatch in `trace_network.lua`

When the seed entity at `(x, y)` on `surface` (default `"nauvis"`) is belt-family (`type` in `{"transport-belt", "underground-belt", "splitter", "loader", "loader-1x1", "linked-belt", "lane-splitter"}`), dispatch to **`trace_network_belt.trace(seed, surface, chart_force, char, vis_cache)`**.

### 2. Bounded belt-section BFS & feeder/consumer discovery (`trace_network_belt.lua`)

1. **Graph traversal (`NODE_CAP = 500` belt-family entities):**
   - Walk `ent.belt_neighbours.inputs` (upstream), `ent.belt_neighbours.outputs` (downstream), and for `underground-belt`, the paired `ent.underground_belt_neighbour` end (when valid — 2.1 successor to the removed `neighbours`; see API verification above).
   - Gate every node on `agent.chunk_visibility(chart_force, surface, chunk_of(ent.position), char)`:
     - `"uncharted"` → set `touches_fog = true` and skip (do not traverse into fog).
     - `"charted"` → set `partial_visibility = true`, include in static topology (`belt_count`, `bbox`, `heads`, `tails`, `splitters`, `undergrounds`), **omit** live `belt_contents` for that tile.
     - `"visible"` → accumulate `line.get_contents()` across `1..get_max_transport_line_index()` into `contents.total` (summed by item name).
   - Record every visited belt tile `(math.floor(x), math.floor(y))` in a Lua tile-key set `belt_tiles` (for 2-tile splitters, cover both tiles of `bounding_box`!).
   - Classify topology:
     - **`heads[]`**: visited belts with 0 visited upstream inputs (capped at `20`).
     - **`tails[]`**: visited belts with 0 visited downstream outputs (capped at `20`).
     - **`splitters[]`** / **`undergrounds[]`**: compact `{unit_number, name, position, direction}` lists (capped at `40` each).
2. **Adjacent feeder & consumer scan (single bounded area query over `bbox` expanded by `3` tiles — fast, covers long-handed inserters too!):**
   - Query `surface.find_entities_filtered{area = expanded_bbox, type = {"inserter", "mining-drill"}}` (strictly filtering each entity through `agent.chunk_visibility ~= "uncharted"`!).
   - **`mining-drill`:** if `drop_position` tile is in `belt_tiles` → add to `feeders[]` as `{via = "mining-drill", unit_number, name, position}`.
   - **`inserter`:**
     - If `drop_position` tile is in `belt_tiles` → add to `feeders[]` as `{via = "inserter", unit_number, name, position[, source = pickup_target_ref]}` (include `source` only when `vis == "visible"` and `pickup_target` is present).
     - If `pickup_position` tile is in `belt_tiles` → add to `consumers[]` as `{via = "inserter", unit_number, name, position[, target = drop_target_ref]}` (include `target` only when `vis == "visible"` and `drop_target` is present), and mark that belt tile as consumed.
   - Cap `feeders` and `consumers` at `ENDPOINT_CAP = 60` (`feeders_truncated` / `consumers_truncated`).
3. **`open_ends[]`:** any belt in `tails[]` whose tile has no consumer inserter attached (immediately highlights dead-ended belt runs!).

### 3. Response shape

```json
{
  "kind": "belt",
  "surface": "nauvis",
  "seed": {"unit_number": 55, "name": "transport-belt", "position": {"x": 8.5, "y": 2.5}},
  "belt_count": 24,
  "bbox": {"left_top": {"x": 2, "y": 2}, "right_bottom": {"x": 18, "y": 6}},
  "heads": [{"unit_number": 50, "name": "transport-belt", "position": {"x": 2.5, "y": 2.5}, "direction": "east"}],
  "tails": [{"unit_number": 73, "name": "transport-belt", "position": {"x": 18.5, "y": 6.5}, "direction": "south"}],
  "open_ends": [{"unit_number": 73, "name": "transport-belt", "position": {"x": 18.5, "y": 6.5}, "direction": "south"}],
  "splitters": [{"unit_number": 61, "name": "splitter", "position": {"x": 10.0, "y": 2.5}, "direction": "east"}],
  "undergrounds": [],
  "feeders": [{"via": "mining-drill", "unit_number": 14, "name": "burner-mining-drill", "position": {"x": 1.0, "y": 2.0}}],
  "consumers": [{"via": "inserter", "unit_number": 68, "name": "inserter", "position": {"x": 14.5, "y": 3.5}}],
  "contents": {"total": [{"name": "iron-ore", "count": 42}]},
  "touches_fog": false,
  "partial_visibility": false,
  "truncated": false
}
```

### 4. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `trace_network_belt.lua`: bounded belt/underground/splitter BFS, `heads`/`tails`/`open_ends`, `splitters`/`undergrounds`, expanded-bbox `feeders`/`consumers` scan, `"visible"`-only aggregated `contents.total`, `#66` 3-tier visibility.
  - `trace_network.lua`: dispatch belt-family seeds to `trace_network_belt.trace`; bump `info.json`.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: update `trace_network` description to cover both fluid segments and belt sections; bump `SERVER_INFO`.
  - `mcp_actions.py`: normalize empty Lua `{}` belt arrays (`heads`, `tails`, `open_ends`, `splitters`, `undergrounds`, `feeders`, `consumers`, `contents.total`) to `[]`.
  - `README.md`: document `kind="belt"` response shape.
- **Docs & skills:** `docs/factorio-api.md`, `docs/memory.md`, `docs/staging-trace-network-belt.md`, `skill-library/belt-lanes-and-splitters/SKILL.md`, `skill-library/machine-to-machine-feed/SKILL.md`.
- **Tests:** `factorio-mcp/test_offline.py` guards + `factorio-mcp/test_live.py` verifying (a) 3-belt chain + splitter + feeder inserter + consumer inserter returns exact `belt_count`, `splitters`, `feeders`, `consumers`, and `contents.total`, (b) dead-ended tail appears in `open_ends`, (c) paired underground belt bridges the gap in one trace — asserting the far side beyond the underground is reached, which only works via `underground_belt_neighbour` (the 2.1 successor API; a regression to the removed `neighbours` must fail this test, not silently drop the bridge), and (d) FoW gating hides uncharted continuations (`touches_fog: true`) and charted-fogged `contents`.

Expected size: ~480–720 lines net — fits cleanly in **one** reviewable PR (<1000 lines).

## Out of scope

- Fluid/pipe segment tracing (Slice 1: [#785](https://github.com/s1rlon/factogent/issues/785)).
- Per-tile item coordinate dumps along the belt (aggregated `contents.total` keeps payloads compact; use `observe` for per-tile lane detail).

## Player skills

**Required** (adds belt-section tracing to `trace_network`). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `skill-library/belt-lanes-and-splitters/SKILL.md` | Teach calling `trace_network(x, y)` on any belt/splitter/underground to inspect the full connected section (`belt_count`, `splitters`, `undergrounds`, `heads`/`tails`, `open_ends`, `contents`). |
| `skill-library/machine-to-machine-feed/SKILL.md` | Mention `trace_network(x, y)` to verify `feeders`, `consumers`, and `open_ends` along a belt line in one call when diagnosing stalls. |

## Steps

1. **Mod (`trace_network_belt.lua` & `trace_network.lua`):** implement belt-section BFS, underground pairing (via `underground_belt_neighbour`), expanded-bbox feeder/consumer matching, `"visible"`-only `contents.total`, and dispatch from `trace_network.lua`; bump `info.json`.
2. **MCP (`mcp_constants.py`, `mcp_actions.py`, `README.md`):** update description, normalize empty arrays, bump `SERVER_INFO`.
3. **Docs & skills:** update `docs/factorio-api.md`, `docs/memory.md`, add `docs/staging-trace-network-belt.md`, and update the 2 `skill-library/` files.
4. **Tests:** add offline guards in `factorio-mcp/test_offline.py` and live belt/splitter/underground/feeder/consumer test in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp`, `world-state`, `factorio-api`, lint, and PR-size gate (<1000 net lines).
- [ ] `trace_network(x, y, surface?)` traces a connected belt/underground/splitter section in one Lua call with `heads`, `tails`, `open_ends`, `splitters`, `undergrounds`, `feeders`, `consumers`, and `"visible"`-only `contents.total`.
- [ ] Strictly honors `#66` 3-tier `agent.chunk_visibility` and never spawns a character.
- [ ] Live `FACTOGENT_LIVE=1` test verifies belt+splitter+underground trace, feeder/consumer detection, `open_ends`, and FoW gating.
- [ ] Docs, staging doc (+ `docs/memory.md`), and 2 skills updated.

## Risks / open questions

- **Large main-bus belt networks (`NODE_CAP = 500`):** If two parallel bus belts merge through a balancer/splitter, BFS can traverse both lanes; `NODE_CAP = 500` bounds Lua tick time cleanly and sets `truncated: true`.
- **Feeder/consumer matching by `drop_position`/`pickup_position` tile:** Using tile-match against `belt_tiles` (instead of relying solely on `drop_target` / `pickup_target`) avoids false misses on freshly script-placed entities (`#732` lazy-wiring finding), while still attaching `source`/`target` machine refs when live-visible.
