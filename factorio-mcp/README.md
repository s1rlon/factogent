# factorio-mcp

Local-only **Factorio MCP server** over `factorio-api`/RCON. Stdlib Python, stdio transport. Thirty tools: `ping`, `get_state` (read-only), `get_inventory` (full character inventory read), **`get_entity`** (unified single-entity inspect — layout + live runtime + inventories incl. `module`, 3-tier FoW, never spawns, #771), `get_entity_inventory` (deprecated machine fuel/input/output read — use `get_entity`), `observe_counts` (read-only aggregates), `observe` (read-only paginated area detail), **`observe_map`** (read-only 2D charted ASCII tile grid with rulers, footprints, arrows, `oo` drill drops, and capped legend), **`inspect_terrain`** (explored tile/walkability summary), **`find_nearest`** (explored-only nearest entity/resource/tile), **`find_patches`** (charted macro cluster overview — ore patches / water bodies / factory clusters), **`ore_patch_details`** (single charted patch deep readout — exact tile sum / bbox / optional `row_runs`), **`place_preview`** (explored-only green-box / valid-site helper), `get_craft_queue` (full craft-queue read), `get_research` (filtered technology read), `get_item` (item catalog / unlock / craft-place cost), **`get_production_stats`** (read-only live production/consumption throughput: science/sec + cumulative totals), **`get_milestones`** (read-only square-1 quest DAG: sticky `recommended` + available/done/locked + `progress`/`missing` gaps; science quests need produced AND consumed flow — #813/#818), `place`, `insert`, `take`, `mine`, `pickup_items`, `craft`, `set_research`, **`set_recipe`** (assembling-machine recipe set/clear), **`rotate`** / **`flip`** (post-place orientation / mirroring), `move`, and **`chat`** (intentional `[Clanker]` chat line via `factogent.announce`).

**Local only.** RCON is private (localhost/LAN). Cloud delivery agents never get this MCP. The RCON password stays in `.cache/rcon.password` (or `FACTOGENT_RCON_PASSWORD`); it is never a tool argument or tool output.

## Layout

| File | Role |
|---|---|
| `server.py` | Stdio entry + JSON-RPC routing (`handle_request` / `main`) |
| `mcp_constants.py` | Protocol versions, `TOOLS` schemas, fixed `ERR_*` texts |
| `mcp_rcon.py` | Host/port, remote.call wrappers, arg validation, exception map |
| `mcp_announce.py` | Optional chat announce of write tools (`FACTOGENT_ANNOUNCE`) |
| `mcp_trace.py` | Opt-in redacted JSONL tool call trace sink (`FACTOGENT_TRACE_LOG`, #482) |
| `mcp_chat.py` | Intentional `[Clanker]` chat formatter for the `chat` tool (#293) |
| `mcp_actions.py` | Tool result decode + `call_tool` / `call_action_tool` / `call_chat_tool` |
| `mcp_test_support.py` | Shared offline/live test session helpers (`version_pins` reads mod `info.json` + `SERVER_INFO`) |
| `smoke_mine_iron.py` | No-LLM mine-iron vertical (#8): MCP stdio smoke |
| `smoke_burner_plates.py` | No-LLM burner plates vertical (#10): place/fuel/load/take via MCP |
| `smoke_red_science.py` | No-LLM red science (#13/#227): 2.1 lab unlock → `automation-science-pack` via MCP |
| `smoke_lab_research.py` | No-LLM lab research (#252/#261): fixture unlock pack tech → place → power → feed → `set_research` |
| `smoke_assembler_place.py` | No-LLM assembler craft+place (#290): test-only Automation unlock → craft → place → verify |
| `smoke_move.py` | No-LLM standalone walk (#89): `move` → poll `get_state.agent.position` |
| `demo_join_watch_move_mine.py` | Join-and-watch demo (#93): move + mine loop for a human observer |
| `test_offline.py` / `test_live.py` | Unit tests (live gated on `FACTOGENT_LIVE=1`; `test_live.py` is a `load_tests` compat shim since #832) |
| `live_tests/` | Live test suite (#832 split): `support.py` shared fixtures + 5 domain modules `test_live_{core,movement,vision,building,production}.py` (53 tests) |
| `test_mcp_trace.py` | Offline unit tests for `FACTOGENT_TRACE_LOG` / `mcp_trace.py` (#482) |
| `test_smoke_mine_iron.py` | Offline sequence/filter tests + live iron vertical |
| `test_smoke_burner_plates.py` | Offline sequence tests + live burner plates vertical |
| `test_smoke_red_science.py` | Offline sequence/recipe tests + live red-science smoke |
| `test_smoke_lab_research.py` | Offline sequence tests for lab-research smoke (#252/#261; live = script entrypoint) |
| `test_smoke_assembler_place.py` | Offline sequence tests for assembler craft+place smoke (#290) |
| `test_smoke_move.py` | Offline + live smoke for standalone `move` |
| `test_demo_join_watch_move_mine.py` | Offline sequence tests for the join-and-watch demo |

## Run

From any MCP client that speaks stdio + legacy MCP:

```bash
python3 <repo>/factorio-mcp/server.py
```

Env (same as `factorio-api`):

| Variable | Default |
|---|---|
| `FACTOGENT_RCON_HOST` | `127.0.0.1` |
| `FACTOGENT_RCON_PORT` | `27015` |
| `FACTOGENT_RCON_PASSWORD` | (else `.cache/rcon.password`) |
| `FACTOGENT_ANNOUNCE` | unset/`0` (off) for bare Python / Offline CI. Set to `1` to print write-tool calls into Factorio chat via `factogent.announce` (`[factogent] <tool> <args>`). Silent for `ping` / `get_state` / `observe*` / heavy reads. OpenCode local MCP configs set `environment.FACTOGENT_ANNOUNCE=1` ([#356](https://github.com/s1rlon/factogent/issues/356)); restart the MCP process after config changes. |
| `FACTOGENT_TRACE_LOG` | unset/`0` (off) for bare Python / Offline CI. Set to `1` to append one redacted, bounded UTF-8 JSONL line per `tools/call` to `<repo-root>/.cache/mcp-events.jsonl`, or pass an explicit file path (relative paths resolve against `cwd`). Human-only observability (zero agent visibility / no MCP tool; write errors log a warning and never fail tool calls). OpenCode local MCP configs set `environment.FACTOGENT_TRACE_LOG=1` ([#482](https://github.com/s1rlon/factogent/issues/482)); restart the MCP process after config changes. |
| `FACTOGENT_LOG_LEVEL` | `WARNING` (logs → stderr only) |
| `FACTOGENT_SEED_FILE` | unset — explicit path to the launcher-recorded seed sidecar (e.g. compose run-data on a docker host: `<host run-data>/map-seed`). Wins over `FACTOGENT_CACHE` (#703). |
| `FACTOGENT_CACHE` | `<repo>/.cache` — default seed-sidecar location `<cache>/map-seed`, the path `start-server.sh` / compose entrypoint write at create (#703). |
| `FACTOGENT_LIVE_SPEED` | `12.0` for the **live test suite only** (`live_tests/` suite, #831): `game.speed` multiplier applied in `LiveTestCase.setUpClass` (clamped `[1.0, 20.0]`; `1.0` disables the speedup for real-time debugging) and restored to `1.0` in `tearDownClass` + `addClassCleanup` — covers normal exit and test failures; a mid-run Ctrl-C/SIGKILL bypasses both, and the fresh-world reset is the backstop. No effect on the MCP server or player harness. |

Stdout is JSON-RPC only. Logs go to stderr.

## Ping seed source + topology (#703)

`ping` reports `seed` + `seed_source: "launcher-recorded"` from a sidecar the **launcher** writes at save create (Factorio 2.1 exposes no Lua path to the seed; console `/seed` disables achievements — never used). One rule: `FACTOGENT_SEED_FILE` wins, else `${FACTOGENT_CACHE:-<repo>/.cache}/map-seed`. Missing/malformed/unreadable → `seed: null`, `seed_source: null` — honest unknown, never invented.

Session types per [`pm/skills/start-factorio-session/SKILL.md`](../pm/skills/start-factorio-session/SKILL.md) (the SoT for session types):

| Session type | Where MCP/harness runs | Seed source | `ping.seed` |
|---|---|---|---|
| **A / C** — QA milestone-run / per-feature (local `start-server.sh`) | co-located with the launcher (LXC / repo host) | `$CACHE/map-seed` (default path, no config) | recorded seed (null before first create) |
| **B** — live observe / join-and-watch (dedicated LAN **Compose** host) | **canonical: operator machine** over LAN RCON | none — no filesystem route into the container | **null — expected and honest, not a bug** |
| **B** — same compose world | **on the docker host itself** | entrypoint → `/factorio/run-data/map-seed` = host `${RUN_DATA_DIR}/map-seed` (bind mount) | recorded seed with `FACTOGENT_SEED_FILE=<host run-data>/map-seed` |

The type-B operator-machine **null** is by design: the MCP runs where the harness runs. An HTTP seed publisher (third-machine route) is future / out-of-scope.

## Tools

OpenCode exposes them as `factorio_<tool>` (`<server>_<tool>`).

Every `ok` tool response carries a top-level integer `tick` (the game tick — 60 ticks = 1s; mod `util.ok_result` injection plus `ping` passthrough, [#800](https://github.com/s1rlon/factogent/issues/800)) for elapsed-time / stall awareness across calls. Error responses, the RCON-down `ping`, and plain-`pong` mods carry **no** `tick` (never invented). `get_state` keeps its explicit `tick`.

| Tool | Input | Result |
|---|---|---|
| `ping` | — | compact JSON `{"ok":"pong","mcp_version":"<SERVER_INFO.version>","mod_version":"<loaded factogent-api>"}` — `mcp_version` = **running** MCP process; `mod_version` = Factorio-loaded mod (`script.active_mods`, not a Python re-read of `info.json`). Plain-`pong` mods → `mod_version: null` (QA drift). When RCON is unreachable, still **succeeds** with `mcp_version`, `mod_version: null`, and `rcon: "not connected"` (no hang / no `isError` — [#335](https://github.com/s1rlon/factogent/issues/335)). Every success path also carries `seed` + `seed_source` (int\|null / str\|null): the **launcher-recorded** sidecar seed (`FACTOGENT_SEED_FILE`, else `FACTOGENT_CACHE`/map-seed) — null when absent/malformed/**no filesystem route**; provenance of the last create, **not live game truth**, never console-read (#703; topology: [Ping seed source + topology](#ping-seed-source--topology-703)). Ping does not hard-fail on pin mismatch. When RCON is connected, the mod JSON pong also carries `tick` (game tick, #800); omitted on the RCON-down and plain-`pong` paths. |
| `get_state` | — | compact JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`, optional capped `agent`) |
| `get_inventory` | — | `{ok, unit_number, tick, inventories}` **full** five character inventories (every stack) or `isError` — not the capped `get_state` snippet |
| `get_entity` | `x`, `y` (required); optional `name`, `surface` | `{ok, name, position, unit_number, tick, visibility?, …}` — nearest valid non-character entity within ≤1 tile (#771): static layout (`direction`/`mirroring`/`bounding_box`/ports/fluidboxes/`belt_contents`/drop-pickup targets) + sparse live runtime (`recipe`/`crafting_progress`/`crafting_speed`/`effects`/`mining_progress`/`mining_target`/`burner`/`energy`/`connected_to_electric_network`) + `module_slots` + `inventories` (`fuel`/`input`/`output`/`module` — player-force only). 3-tier FoW (`agent.chunk_visibility`, find-only, **never spawns**): uncharted → error `uncharted` (checked before the lookup — never reveals existence); charted fog → static row only (`visibility: "charted"`); visible → full live payload |
| `get_entity_inventory` | `x`, `y` (required); optional `name`, `surface` | **Deprecated — use `get_entity` (#771).** `{ok, name, position, unit_number, tick, inventories}` with present `fuel`/`input`/`output`/`module` or `isError` — **live-visible FoW gate** (`agent.chunk_visibility`: 5×5 character window or engine live vision; cross-surface OK when visible); deny `uncharted` / `not visible`; no spawn |
| `observe_counts` | `x`, `y` (required) + shared filters (`type`/`name`/`ghost`/`ghost_name`/`force`/`resource_name`/`status`, `radius`, `surface`) | aggregates only (3-tier FoW): `matched`, `counts`, `status_counts` (`visible` only), optional `ghost_counts` / resource tallies — **no** row arrays |
| `observe` | same filters + `offset` (default 0) + `limit` (default 50, max 100) | paginated detail (3-tier FoW: uncharted hidden; charted fog returns resources + static entities with `visibility: "charted"` and omits live `status`/`health_ratio`/`belt_contents`/fluid `name`+`amount`/ground piles/moving enemies/live link targets/non-player-force `recipe`; visible returns full live detail): `matched`/`returned`/`has_more`/`next_offset?` + `entities` (type/ghost/`ghost_name`/status/**`unit_number` identity**/**`recipe` on crafting machines** — charted fog: player-force crafters/ghosts only/direction+mirroring/ports/nested fluidboxes/`collision_box`/`selection_box`/catalog `orientation` matching get_item/tile footprint — ghosts use inner prototype; `move_speed` on tile-ghost; **`stack` `{name,count}` on item-on-ground**; live belts may include **`belt_contents` `{lanes,total}`** from transport lines; live **`drop_target`/`pickup_target`/`belt_neighbours`/fluid connection `target` links (#732)** — compact `{unit_number?,name,position}` refs, `drop_target_kind` `"entity"`/`"ground"`, omitted on ghosts/charted); resource twins; page until both `has_more` and `resource_has_more` are false |
| `observe_map` | optional `x`, `y` pair (omit both → center on agent character), optional `radius` (default `10`, min `1`, clamped max `16`), optional `surface` (default `"nauvis"`) | `{ok, center, radius, bounds, agent_tile?, charted_tiles, uncharted_tiles, grid[], legend[], legend_truncated, symbol_key}` — 2-char-per-tile ASCII grid (1 space between columns, aligned `x`/`y` rulers with vertical digits for `x <= -10` / `x >= 100`). 3-tier FoW (#66): `uncharted` → `??`; `charted` → static terrain/ore/obstacles/buildings/ghosts only (hides `**` piles, moving non-player units, live `status`/`drop_target`/`oo`; marks `visibility: "charted"`); `visible` → full live detail (`..`/`~~`/`xx` terrain, `Fe`/`Cu`/`Co`/`St`/`Ur`/`Oi`/`Or` ore, `##`/`TT`/`RR` obstacles, `**` piles, `oo` uncovered drill drop tile, `B`/`U`/`I`+`^>v<` & `Pi`/`Pg`/`Sp`/`Wa` logistics, indexed `M1`/`F1`/`A1`/`C1`/`L1`/`P1`/`Bo`/`Se`/`Op`/`Tu`/`Gh`/`E1` machines, `@@` agent on top; capped `legend[]` at `LEGEND_CAP=60`, sparse `drop_target` `{unit_number, name}` or `"ground"`, never `null`) (#734) |
| `place` | `name`, `x`, `y` (required), `direction` (Factorio 2.1 name, default `north`), `surface`, `force` | `{ok, name, position, direction, inventory, unit_number?, mirroring?, bounding_box?, tile_width?, tile_height?}` + sparse live ports/links (`drop_position`/`drop_target`/`drop_target_kind`/`pickup_position`/`pickup_target`/`fluidboxes`/`belt_neighbours` — #732) or `isError` (spends agent inventory; tile must be within `build_distance` else `out of range`; on success vacuums footprint `item-on-ground` into main — [#598](https://github.com/s1rlon/factogent/issues/598)) |
| `insert` | `x`, `y`, `item`, `inventory` (`fuel`/`input`/`output`); optional `count` (**omit = all available** from hand, ≤1000), `name`, `surface` | `{ok, name, position, unit_number, inventory, item, count, agent_inventory}` or `isError` — character main → machine |
| `take` | same required args; optional `count` (**omit = all available** of that item, ≤1000), `name`, `surface` | same success shape — machine → character main |
| `mine` | `x`, `y` (required); optional `name` (prototype), `surface`, `duration` (seconds, default **10** = one-call tree gate; trees floor to 10), nested `move` `{x,y}` | `{ok, status, …}` or `isError` — time-gated; **no amount/loot**; **no teleport**; pile/resource under covering player-force building → sync **`blocked by entity (<name>)`**; intentional building pickup via `name=<building>`; few-second fell; quiet stop; stump remine → `no resource` |
| `craft` | `recipe` (required), optional `count` (queue depth ≤50), `surface` | `{ok, recipe, queued, inventory, crafting_queue}` or `isError` |
| `get_research` | optional `filter` (`current`/`queued`/`locked`/`researched`/`available`); optional `name`; optional `path_to` (topological prereq planner, exclusive with `name`); optional `search` / `unlocks` / `available_packs` / `limit` (1–200) | `{ok, current_research, research_progress, queue, matched, technologies[…], truncated?}` or `{ok, path_to, already_researched, missing_count, missing_prerequisites, total_science_cost, blocking_triggers, current_research, queue}` (path_to) — each tech has `prerequisites` + `science_cost` + optional `research_trigger` / `unlocks_recipes` / `other_effects` / `successors` / `level`+`max_level` (or `infinite`) — all sparse, omitted when empty / single-level; force `player` |
| `get_item` | optional exact `name`; optional `filter` (`unlocked`/`locked`/`placeable`/`hand-craftable`/`fuel`); optional `type` (`LuaItemPrototype.type` string or array); optional `prefix`; list `offset`/`limit` | `{ok, matched, items[…]}` with `type` + unlock_path + craft recipes (incl. `energy` = craft seconds at speed 1) + `place_result`/`place_result_type`/`place_cost`; fuels may include sparse `fuel` (`value_j`/`value_mj`/`categories`/`burnt_result`); placeables may include `collision_box`/`selection_box`, `orientation` (fluid ports, inserter, belt, electric-pole), and sparse `machine_stats` (`crafting_speed`, `mining_speed`, `belt_items_per_sec`, `max_energy_usage_w`/`max_energy_production_w`, `module_slots`, …); `type=module` rows may include sparse `module` `{category, effects}`; tile/equipment items may include sparse `move_speed` (`walking_speed_modifier` / `movement_bonus`); list needs `filter`, `type`, and/or `prefix`; force `player`; never spawns |
| `get_production_stats` | optional `name` (string or array); optional `type`; optional `prefix`; `window` (`5s`/`1m`/`10m`/`1h`, default `1m`); `surface` (name or `all`, default `all`); `include_zero` (default false); `offset`/`limit` | `{ok, window, surface, surfaces, matched, offset, returned, has_more, next_offset?, items[{name, type, produced_per_sec, consumed_per_sec, produced_total, consumed_total}]}` or `isError` — live Factorio 2.1 flow statistics (force `player`); explicit `name` always returns requested items even at zero flow; never spawns |
| `get_milestones` | optional `id` (quest detail); optional `filter` (`available`/`done`/`locked`/`all`, default `available`); optional `path_to` (ordered remaining chain; exclusive with `id`/`filter`); optional `include_optional` (browse-only, default true) | `{ok, tick, recommended, summary{done, available, locked, total}, milestones[{id, title, summary, hint, tier, optional, status, progress?, missing?, prerequisites, unlocks, skills}]}` (+ `path_to`/`already_done` in path mode) or `isError` (`unknown milestone` / `bad arguments`) — read-only square-1 quest DAG over `factogent.milestone_snapshot` (#813); sticky `recommended` (lowest tier → highest progress → DAG order); each row carries a 1-sentence expected-outcome `hint`; incomplete rows carry exact `missing[]` gaps; all 11 science quests require **produced AND consumed** flow (#818 anti-hand-feed; hand-craft credit shares the stats — #235); ghosts excluded; `victory` = `game.finished` under pcall; never spawns |
| `set_research` | `name` (technology id) + optional `action` (`queue` default / `prioritize` / `cancel` / `clear`) | `{ok, action, name?, queued?, cancelled?, current_research, research_progress, queue}` or `isError` — force `player` via vanilla `LuaForce` queue APIs; no `researched=true` cheats; `clear` rejects a non-nil `name` |
| `set_recipe` | `x`, `y` required; optional `recipe` (omit/`""` clears), `name`, `surface` | `{ok, name, position, unit_number, recipe}` (`recipe` string or `null`; optional `removed`) or `isError` — **assembling-machine only**; furnaces via `insert` |
| `rotate` | `x`, `y` required; optional absolute `direction` **xor** relative `reverse`; optional `name`, `surface` | `{ok, name, position, unit_number?, direction, mirroring, bounding_box?}` + sparse live ports/links (`drop_position`/`drop_target`/`drop_target_kind`/`pickup_position`/`pickup_target`/`fluidboxes`/`belt_neighbours` — #732) or `isError` — post-place reorient (#501) |
| `flip` | `x`, `y` required; absolute `mirroring` **xor** relative `horizontal`; optional `name`, `surface` | same success shape as `rotate` — post-place mirror (#501) |
| `inspect_terrain` | `x`, `y` required; optional `radius` (default 8, max 16), `surface` | `{ok, center, radius, charted_tiles, counts, walkable, blocked, flags, sample, cliff_count?, cliffs?}` — **charted chunks only** (force `player`); empty when fully fogged; omit `cliffs` when none |
| `find_nearest` | `x`, `y` required; at least one of `name` / `type` / `resource_name` / `tile` / `water`; optional `max_radius` (default 256, max 1024), `surface` | `{ok, origin, max_radius, charted_chunks_searched, hit?}` — nearest explored entity/resource/tile (`agent.is_chunk_explored`); `water=true` / `tile=` → `kind=tile`; omit `hit` when none (still `ok`) |
| `find_patches` | optional `kind` (`resources` default / `water` / `factory`), `resource_name` (resources only), `x`+`y` pair (omit both → agent character, fallback 0,0), `max_radius` (default 256, max 512), `limit` (default 20, max 30), `surface` | `{ok, kind, origin, max_radius, charted_chunks_scanned, total_clusters, truncated, scan_truncated, clusters[], ghost_count?}` — charted macro clusters (per-chunk `agent.is_chunk_explored` gate before engine queries; nearest-first `CHUNK_SCAN_CAP=400`; `WATER_TILE_CAP=20000`); resources: `name`/`total_amount`/`tile_count`/`bbox`/`centroid`/`nearest_tile`/`distance`/`bearing`; water: same minus name/amount; factory: `entity_count`/`top_entities` (top 5)/`nearest_entity` (+`ghost_count` when ghosts seen; ghosts not clustered) |
| `ore_patch_details` | `x`, `y` required (seed on a charted resource); optional `include_coords` (default false), `surface` | `{ok, found, charted, name?, resource_category?, total_amount, tile_count, min_amount, max_amount, bbox, centroid, touches_fog, truncated, row_runs?/spots?, coords_truncated?}` or `{ok, found:false, charted:false|true, center}` — **single-patch deep readout** (#737): flood-fill one connected patch (solid 8-connected tile BFS, chunk-cached; fluid spot clusters ≤12-tile links; `TILE_CAP=2000` / `CHUNK_CAP=64` → `truncated`); FoW-honest per-chunk `agent.is_chunk_explored` gate (uncharted seed → `charted:false`; fog-bounded → `touches_fog:true`); `include_coords` adds `row_runs[{y,x_min,x_max}]` (solid, cap 200) or `spots[{x,y,amount}]` (fluid, cap 400) |
| `place_preview` | `name`, `x`, `y` required; optional `direction` **or** `directions=cardinals`, `radius` (default 0 / max 16), `surface`, `force`, `cover_tile` / `drop_at` `{x,y}` filters (#733) | Single-point `{ok, name, position, radius:0, charted, checks[{direction,placeable,reason?,snapped_position?,bounding_box?,drop_position?,would_drop_on?,pickup_position?,would_pickup_from?,fluid_ports?,would_cover_resources?}]}` or scan `{ok, name, center, radius, charted_tiles_checked, valid[], truncated?}` — engine `can_place_entity` + `manual`; **every** candidate charted-only; optional single-point `reason` when charted + not placeable (#506); charted rows add snapped bounds + projected ports + `would_*` (final ≤20 scan hits; `cover_tile`/`drop_at` filter scan candidates); no inventory/reach check |
| `move` | `x`, `y` (required), optional `surface` | `{ok, status="moving"\|"arrived", move, …}` or `isError` — path/walk explore; **no travel teleport** (≤2-tile cancel micro-unstick OK) |
| `get_craft_queue` | — | `{ok, entries, size, progress, total_count, items}` **full** queue (every entry) or `isError` — not the capped `get_state` snippet |
| `chat` | `message` (required string) | `{ok:true}` or `isError` — prints `[Clanker] <message>` via `factogent.announce` / `game.print` for all players; ≤120 **UTF-8 bytes** (Unicode OK; long lines truncate with `…`); **does not** require `FACTOGENT_ANNOUNCE`; apostrophes (`'`) fail closed as `invalid arguments` (#200) |

`observe_counts` / `observe` / `observe_map` / `inspect_terrain` / `find_nearest` / `find_patches` / `ore_patch_details` / `place_preview` / `ping` / `get_state` / `get_inventory` / `get_entity` / `get_entity_inventory` / `get_craft_queue` / `get_research` / `get_item` / `get_production_stats` / `get_milestones` have `readOnlyHint: true`. `place`, `insert`, `take`, `mine`, `craft`, `set_research`, `set_recipe`, `rotate`, `flip`, `move`, and `chat` do not.

**2D ASCII tile map (`observe_map`, #734 / `tile_counts` #772):** preferred local 2D layout & terrain view. Returns a compact 2-char-per-tile grid (1 space between columns; 3-char column stride) with aligned `x`/`y` coordinate rulers (vertical-digit `x` headers whenever `x <= -10` or `x >= 100`), **`tile_counts`** (top-24 charted tile prototype counts sorted `(count desc, name asc)`, `TILE_COUNTS_CAP=24`, tallied inside the charted tile pass with zero extra engine queries; empty `{}` on uncharted fog), 3-tier FoW (`??` uncharted; `charted` hides `**`/moving enemies/live `status`/`drop_target`/`oo` and marks `visibility: "charted"`), multi-tile footprints, directional logistics (`B^`/`U>`/`Iv`/`Pi`/`Pg`/`Sp`/`Wa`), uncovered drill drops (`oo`), `@@` agent marker on top, and capped `legend[]` (`LEGEND_CAP=60`, sparse `drop_target` `{unit_number, name}` or `"ground"`):

```text
      0  1  2  3  4  5
-14| .. .. Fe Fe M1 M1
-13| .. .. Fe Fe M1 oo
-12| .. @@ .. .. .. ..
```

**Full vs capped inventory:** `get_state.agent.inventory` (and write-tool inventory snippets) stay capped at top-20 **main** only for compact polling. Prefer **`get_inventory`** when full **character** contents matter (main/guns/ammo/armor/trash); the MCP layer rejects a truncated payload (`inventory incomplete`).

**Machine inventories (#135 / [#195](https://github.com/s1rlon/factogent/issues/195) / [#196](https://github.com/s1rlon/factogent/issues/196) / [#208](https://github.com/s1rlon/factogent/issues/208) / [#229](https://github.com/s1rlon/factogent/issues/229) / omit-`take`-all [#523](https://github.com/s1rlon/factogent/issues/523) / omit-`insert`-all [#528](https://github.com/s1rlon/factogent/issues/528) / remote get [#559](https://github.com/s1rlon/factogent/issues/559) / 3-tier FoW [#66](https://github.com/s1rlon/factogent/issues/66)):** use **`insert`** / **`take`** for **hand-reach** player-force machines on the entity’s surface; use **`get_entity_inventory`** to poll **live-visible** machines without hand-reach (`agent.chunk_visibility`: 5×5 character chunk window or engine live vision, including **other surfaces** when visibly illuminated; deny **`uncharted`** on unexplored chunks and **`not visible`** on charted map-fog chunks). Keys are `fuel` / `input` / `output` for **writes**; **reads** additionally expose `module` (#771 — module **writes** stay [#163](https://github.com/s1rlon/factogent/issues/163)). Prefer **`get_entity`** (#771) for the full single-entity picture (layout + live runtime + inventories + `module_slots`, same 3-tier FoW, never spawns); `get_entity_inventory` stays as a deprecated alias. Burner drill exposes **`fuel` only** (ore dumps at `drop_position` (output port) onto the ground or into a collector chest/furnace/belt — take from that collector or clear piles with `pickup_items` / hand-`mine` adjacent ore; never drill `output`). Stone furnace keeps `fuel` + `input` + `output`. Labs expose **`input` only** (Factorio 2.1 `lab_input` — never `crafter_input`). **Crafter `output` is take-only** — `insert` into furnace/assembler/silo `output` returns `cannot insert` (no jam via coal/ore in the result slot); chests still accept `output` inserts. **`insert` `count` omit → all held of that item from hand (capped at 1000); `take` `count` omit → all available of that item in the machine inventory (capped at 1000).** Explicit counts stay all-or-nothing: `cannot insert` means **no net transfer** (full rollback even if the engine briefly accepted a partial stack). Prefer these over raw RCON. Compose `move` first when writes are `out of range`, or bring live vision to fogged chunks for `get_entity_inventory`.

**Research (#229 / [#520](https://github.com/s1rlon/factogent/issues/520) / effects+successors+levels [#779](https://github.com/s1rlon/factogent/issues/779)):** browse with **`get_research`** (`filter` = `current`/`queued`/`locked`/`researched`/`available`; each row has `prerequisites` + `science_cost` and optional **`research_trigger`** for Factorio 2.1 / Space Age unlocks — e.g. craft-item `lab` → `automation-science-pack`). Rows also carry sparse **#779** fields (omitted when empty / single-level): **`unlocks_recipes`** (sorted `unlock-recipe` names), **`other_effects`** (compact non-recipe modifiers `{type, modifier?, space_location?, quality?, ammo_category?, turret_id?}` — deliberate omission: `give-item` `item`/`count` and `change-recipe-productivity` `change` payloads are not carried), **`successors`** (sorted forward tech-graph edges), and **`level` + `max_level`** (or **`infinite: true`** when `max_level == 4294967295`) on multi-level / infinite techs only. Top-level `research_progress` is force-global (not FoW-gated). Trigger techs research **instantly** when met — do **not** `set_research` those. **#781 query surface:** **`path_to=<tech>`** plans the full prereq chain in one call (topologically ordered `missing_prerequisites` `{name, available, science_cost}`, summed `total_science_cost`, `blocking_triggers` `{name, available, research_trigger}`; exclusive with `name`); **`search`** (case-insensitive substring on tech name / unlocked recipe / space location), **`unlocks`** (exact unlocked recipe / space-location name), **`available_packs`** (keep techs whose ingredients are all in the list), and **`limit`** (1–200; omitted + `locked` included → default cap 50 + `truncated` + `matched`=total) filter browse mode — `search`/`unlocks` without `filter` search all states. Queue **pack/lab** techs with **`set_research`** (`name` = technology id on force `player`); the **#780** `action` adds **`prioritize`** (move `name` to the queue front), **`cancel`** (cancel current research — omit `name` — or remove a queued tech; `not queued` when absent) and **`clear`** (empty the queue; a non-nil `name` is rejected) — the response is a superset of the pre-#780 keys, adding `action`/`queue`. Feed packs into a lab via **`insert`** `inventory=input`, then poll **`get_research`** / **`get_state.forces[]`**. Errors on write: `bad arguments`, `unknown technology`, `cannot research`, `already researched`, `cannot queue`, `not queued`. Unpowered labs do not consume packs.

**Assembler recipes (#253):** configure a placed assembling-machine with **`set_recipe`** (`x`/`y`; optional `recipe` — omit or `""` clears; optional `name`/`surface`). Force `player` only; no quality arg. Furnaces stay auto-recipe via **`insert`** — aiming a furnace returns `not assembling-machine`. Errors: `bad arguments`, `no entity`, `wrong force`, `out of range`, `not assembling-machine`, `unknown recipe`, `recipe locked`, `cannot set recipe`. Compose `set_recipe` → `insert` `inventory=input`. Live gate is seed-agnostic (#767). **Read back (#505):** `observe` entity rows carry **`recipe`** (current recipe of crafting machines; charted fog: player-force crafters/ghosts only) and **`unit_number`** identity — verify configured recipes / cross-reference links without re-probing.

**Rotate / flip (#501):** reorient a reachable player-force entity without mine+replace. **`rotate`**: absolute `direction` (Factorio 2.1 string) **xor** relative step (`reverse` optional; reject both). **`flip`**: absolute `mirroring` **xor** relative `horizontal` (required in relative mode; reject both / neither). Success echoes live `direction` + `mirroring` (same contract as `observe` / `place`). Silent engine no-ops → `cannot rotate` / `cannot flip`. Targeting is **not** inventory-gated (belts / pipe-to-ground / boilers OK). Live gate is seed-agnostic (#767).

**Terrain (#358 / FoW #366 / headless explore #468 / starting chart #591 / cliffs [#630](https://github.com/s1rlon/factogent/issues/630) / deprecated [#772](https://github.com/s1rlon/factogent/issues/772)):** *(Deprecated — prefer `observe_map`, which includes 2D layout and `tile_counts`.)* **`inspect_terrain`** remains functional as a deprecated alias returning a compact explored-only tile/walkability summary (`counts`, `walkable`/`blocked` = **tile** collision only, `flags.water`/`flags.cliff`, capped tile `sample` ≤20). **Cliffs are entities** (`type=cliff`): when charted cliff entities exist in the radius, payload includes **`cliff_count`** and capped **`cliffs[{x,y,name}]`** ≤20 nearest-first (omit when empty); **`flags.cliff`** is FoW-gated entity SoT (tile-name `"cliff"` substring is secondary). Skips unexplored chunks (`agent.is_chunk_explored` on force `player` = engine `is_chunk_charted` **or** orphan vision bookkeeping) — not a god-view tile/cliff cheat. Prefer `observe_map` over probing **`move`** for water/cliffs; for paginated cliff lists use **`observe` / `find_nearest` `type=cliff`** (not `name=cliff`; cliffs are usually **neutral** — do not `force=player`). Soft-brick / pathfinder pocket escape is a follow-on (same Issue). **Two FoW layers:** (1) once-per-save freeplay-style **±200** starting chart around force spawn at bootstrap/ensure (#591); (2) ongoing orphan Clanker vision approximating **vanilla character continuous reveal**: **5×5 chunks** centered on the body’s current chunk (~30-tick throttle + walk settle; not camera / not radar; not a permanent ±200 walk box) with bookkeeping so charted-only tools work headless (engine chart scan never completes with 0 players on the force). Join-and-watch still needs an observer for minimap paint. Live smoke notes (seed-agnostic, #767): water discovered inside ±200 after bootstrap; fog outside; cliffs found by ring-generation from spawn (fresh 1111111111 world: nearest ~323 out).

**Nearest across explored map (#367 / #468 / cliffs [#630](https://github.com/s1rlon/factogent/issues/630) / water tiles [#570](https://github.com/s1rlon/factogent/issues/570)):** **`find_nearest`** returns the nearest matching entity/resource/**tile** from `(x, y)` within `max_radius`, searching **only** force-`player` explored chunks (`agent.is_chunk_explored` = engine charted **or** orphan vision bookkeeping). Require at least one filter (`name` / `type` / `resource_name` / **`tile`** / **`water`**). **Trees:** filter **`type=tree`** — Factorio has many tree prototypes and **no** entity named `tree` (`name=tree` always misses); then **`mine`** with the hit’s concrete prototype `name`. **Cliffs:** filter **`type=cliff`** (many `cliff-*` prototypes; usually neutral — omit force). **Water / tiles:** **`water=true`** (names containing `"water"`, same heuristic as `inspect_terrain` `flags.water`) or **`tile=`** exact prototype — do **not** use entity **`type=water`**. Tile hits: `kind=tile` (omit `type`/`unit_number`/`amount`); nearest water tile ≠ offshore-pump green — compose **`inspect_terrain`** / **`place_preview` `offshore-pump`**. No match → `ok` with **`hit` omitted** (stable empty/none) — not an error. Distinct from bounded **`observe`** (≤64) and in-box **`world-state.nearest_resource`**. Live smoke: after orphan walk/ensure, nearer explored hit wins; far fog must not appear; fully fogged query → empty hit; charted coast (discovered, #767) → `water=true` hit.

**Place preview (#369 / rename #472 / reasons [#506](https://github.com/s1rlon/factogent/issues/506) / ports+filters [#733](https://github.com/s1rlon/factogent/issues/733)):** **`place_preview`** is a **green-box / valid-site helper** (retired product name `can_place` — hard rename, no alias). Happy path: scan (`radius` >0, max 16) for capped `valid[{x,y,direction,…}]` (≤20, nearest first; **`x, y` are the snapped build centres** — pass them straight to `place`), especially multi-site greens like **`offshore-pump`** (Space Age `thruster` optional). Dry-runs `surface.can_place_entity` with **`build_check_type.manual`**. **Charted-only for every candidate** — including single-point `(x,y)` — so fog never becomes a placeability oracle. `radius` 0 → secondary one-tile `checks[{direction,placeable,reason?}]` — optional **`reason`** on charted `placeable:false` (same vocabulary as place, without `cannot place:` prefix; fog stays reason-less; scans omit reasons). **Charted rows add (#733):** `snapped_position`, world `bounding_box`, projected ports — `drop_position`/`would_drop_on` (drills+inserters), `pickup_position`/`would_pickup_from` (inserters), `fluid_ports` (fluid entities), and drills `would_cover_resources` (`[{name,tiles,amount}]`, charted ore under the mining area) — each gated on its own chunk being charted; `would_*` refs use the #732 `entity_link_ref` shape or `"ground"`. Scan runs `would_*` lookups only on the final ≤20 hits. Optional **`cover_tile` / `drop_at`** `{x,y}` filters: keep scan candidates whose bounding box covers the tile (`[floor,floor+1)` overlap — integer and `.5` coords both work) / whose projected drop tile matches (e.g. `cover_tile` = a drill's `drop_position` finds a furnace/chest catch site; `drop_at` = a chest tile finds inserter orientations). Malformed → `bad arguments`. Prefer `directions=cardinals` + scan for `offshore-pump`. Inserters near train stops → wagon-position preview, not pump multi-site greens. Does **not** spend inventory, enforce `build_distance`, or vacuum ground piles (vacuum is write-side **`place`** only — [#598](https://github.com/s1rlon/factogent/issues/598)) — compose `inspect_terrain` → `place_preview` → `move`/`place`. Empty / uncharted → `ok` (not an error). Skills coast prose stays [#375](https://github.com/s1rlon/factogent/issues/375). Live smoke is seed-agnostic (#767).

**Place cannot-place reasons ([#506](https://github.com/s1rlon/factogent/issues/506) / resource skip [#655](https://github.com/s1rlon/factogent/issues/655)):** after engine `can_place_entity` / `create_entity` reject, `place` returns a short stable error: **`cannot place: character on footprint`** → **`cannot place: occupied by <prototype>`** → **`cannot place: water`** / **`cliff`** / **`terrain`** → bare **`cannot place`** (unclassified). Occupied skips character / item-on-ground / ghosts / corpses / **resource** (ore patches); living trees, rocks, machines count. Recovery: step off pad / clear real blocker / re-aim land — do not mine ore to clear a false occupied reason.

**Item catalog (#258 / #271 / [#354](https://github.com/s1rlon/factogent/issues/354) / orientation [#546](https://github.com/s1rlon/factogent/issues/546) / move_speed FAC-301 / fuel [#670](https://github.com/s1rlon/factogent/issues/670)):** browse with **`get_item`** (`name` for one id; else `filter` and/or `prefix` + paging). Filters: `unlocked` / `locked` / `placeable` / `hand-craftable` / `fuel`. Rows expose craft `recipes` (ingredients/products/`unlock_path`/`energy` — craft seconds at speed 1, [#728](https://github.com/s1rlon/factogent/issues/728); cap 8; recipe `category` string from Factorio 2.1 `categories`), `place_result`/`place_cost`, optional sparse **`fuel`** (`value_j` / `value_mj` / `categories` / `burnt_result` when `fuel_value` > 0), **`tile_width`/`tile_height` when placeable**, optional **`collision_box`/`selection_box`** (`left_top`/`right_bottom` extents for clearance), optional **`orientation`** (prototype `fluid_ports_by_direction` + relative `fluidboxes`, inserter `pickup`/`drop`, belt `items_move=place_direction`, **`electric_pole`** `supply_area_distance` / `supply_area_span` / `maximum_wire_distance`) so agents pick clearance, `place.direction`, and pole spacing before stamp — critical when post-place rotate/flip is a no-op (steam-engine [#545](https://github.com/s1rlon/factogent/issues/545)), optional sparse **`machine_stats`** on machine placeable rows (shared `prototype_stats.lua`; omit for non-machines): `crafting_speed` / `crafting_categories`, `mining_speed` / `mining_drill_radius` / `resource_categories`, `belt_speed` + **`belt_items_per_sec`** (`belt_speed * 480`), `max_underground_distance`, `pumping_speed_per_sec`, **`max_energy_usage_w`** / **`max_energy_production_w`** (engine energy/tick **× 60** = watts), `module_slots`; optional **`module`** `{category?, effects}` on `type=module` rows (non-nil numeric `module_effects` keys); and optional sparse **`move_speed`** for floor-tile items (`walking_speed_modifier` + `tile`) and movement-bonus equipment (`movement_bonus` + `equipment`; vanilla exo `0.3`). Compose **`get_research`** for tech prereqs/science cost. Not live “craftable now” counts ([#134](https://github.com/s1rlon/factogent/issues/134)). Errors: `bad arguments`, `unknown item`.

**Production stats ([#717](https://github.com/s1rlon/factogent/issues/717)):** read live **`get_production_stats`** for item production/consumption throughput — `produced_per_sec` / `consumed_per_sec` over `window` (`5s`/`1m` (default)/`10m`/`1h`) plus cumulative `produced_total` / `consumed_total` (the counters sustained-lab gates read directly, no RCON probes). Flow direction (probed #687): engine `input` = **produced**, `output` = **consumed** (lab pack burn is OUTPUT); engine rates are items/min, the mod converts to per-second. Filters `name` / `type` (e.g. `"item"` = science packs, Factorio 2.1 probe #717) / `prefix` (AND across keys); `surface` `"all"` (default) sums every surface, or name one; quality-aware summing with base-only fallback. `include_zero` (default false) omits all-zero rows — an explicit `name` **always** returns the requested items even at zero flow. Errors: `bad arguments`, `unknown item`, `unknown surface`. Complements `get_item` (catalog, not live flow).

**Milestones (#813):** read **`get_milestones`** for the square-1 quest DAG — bite-sized single-goal quests (spawn → Space Age victory; the count lives in `mcp_milestones.py`, never hardcoded here — #886) as a pure-Python module (`mcp_milestones.py`), evaluated against a read-only `factogent.milestone_snapshot` (request `{items, entities, surfaces}` **derived from the DAG** — Lua never hardcodes quest names; never spawns). Browse `filter` `available`/`done`/`locked`/`all` (default `available`; `include_optional=false` drops side-quests), `id=<quest>` detail (unknown → `unknown milestone`), `path_to=<quest>` ordered remaining chain (exclusive with `id`/`filter` → `bad arguments`). Sticky **`recommended`** = non-optional available quest, lowest tier → highest partial `progress` → DAG order (optional fallback); incomplete rows carry `progress` 0.0–1.0 (mean of sub-check `min(1, actual/target)`; rate legs read `max(live 1m rate, latched peak)` — #873; `placed_any` progress = max over alternative setups) + exact `missing[]` gaps (`placed:furnaces 3/4`, `produced:iron-plate 0.90/1 per_sec`, or with a latched peak above live: `produced:iron-plate 0.40/s (peak 1.20/s) / 1/s`). Snapshot: per-surface + summed `"all"` production rows (same flow facts as `get_production_stats`: `input`=produced / `output`=consumed, items/min ÷60, quality-aware) **plus `peak_produced_per_sec` / `peak_consumed_per_sec`** — monotonic 1m high-water latch in mod `storage` (#873, also sampled every 10s via `on_nth_tick(600)` over the last watched `{items, surfaces}`); `placed` = `count_entities_filtered` concrete names — **ghosts excluded** (`entity-ghost`); `victory` = `game.finished` under pcall (**never achievements**). All 11 automated-science quests require **produced AND consumed** flow — hand-fed packs never count ([#818](https://github.com/s1rlon/factogent/issues/818) anti-hand-feed; pinned offline both directions + live rejection fixture); **[#235](https://github.com/s1rlon/factogent/issues/235) disclosed:** agent hand-crafts credit the same force production stats, so "produced" includes hand-craft credit (full crafted-not-produced enforcement = consultant ruling at #818 closure). **[#873](https://github.com/s1rlon/factogent/issues/873) rate-only:** the 21 throughput/scaled-science milestones after Tier 0 dropped their `OR total` fallback (thresholds strictly above hand-craft + 1 factory; `circuit-mall` stays total-only as a bootstrap island), and `peak_1m` latching keeps finished milestones done across belt back-ups. Skills migration is the named **#814** follow-up (this slice ships `skills=()`); quest `surface` (default `nauvis`) scopes both production and placed reads per the signed table. Staging *why:* [`docs/staging-milestone-quest-dag.md`](../docs/staging-milestone-quest-dag.md), [`docs/staging-873-rate-only-milestones.md`](../docs/staging-873-rate-only-milestones.md).

**Full vs capped craft queue:** `get_state.agent.crafting_queue` (and the `craft` result) stay capped at 10 items for compact polling. Prefer **`get_craft_queue`** when the whole queue matters; the MCP layer rejects a truncated payload (`craft queue incomplete`).

**Explore / position:** call standalone **`move`**, then poll **`get_state.agent.position`** (optional `agent.moving` / `last_error`). **1-tile floor (#508 / #633):** distance **`<1`** → sync **`arrived`** + **`reason=already_there`** (optional `distance`; no path / no micro-walk); distance **`≥1`** (including 1.0) **must path** and settle within **`PATH_GOAL_RADIUS=0.5`**. For displacement (step off footprint), aim an integer stand **≥1** (often ≥2) away — do not issue sub-1 nudges hoping for motion. Sync **`invalid destination`** covers water/cliff/void/**occupied exact goals** (prefer **`inspect_terrain`** for water — do not probe `move`). Vision + `move` **generate-with-FoW** ([#604](https://github.com/s1rlon/factogent/issues/604)) so headless walk is not walled at the initial gen pad. Long fog legs also **generate a start→goal chunk corridor** before `request_path` ([#627](https://github.com/s1rlon/factogent/issues/627); Bresenham + lateral 0–1; soft-fail; **no** corridor chart — charted tools stay explored-only). **Cliff pocket (#630):** when path fails near `type=cliff` entities, async **`last_error=unreachable (cliffs)`** and at most one bounded **walk** escape to a standable tile outside the local cliff cluster (no travel teleport; `#626` ≤2-tile unstick unchanged) — poll `last_error` / position, then re-aim; bare `unreachable` stays for non-cliff fails. **Stuck naming (#642):** when the walk stuck gate fires, `last_error` may be **`stuck (tree|rock|cliffs|<name>)`** (type priority; bare `stuck` when no nearby collider) — distinct from path-fail `unreachable (cliffs)`; **not** a walk-speed change. Compose `move` then `place`, `mine`, `insert`, or `take` when in range; **`get_entity_inventory`** polls charted machines remotely (no reach). Nested `mine.move` remains a short-term shim over the same shared walk (already-there skips path).

**Find ore before mine:** `observe` (filter `resource_name` and/or page via `world-state.collect_observe`) → `nearest_resource` / `richest_resource` → `move` (or nested `mine.move`) near the patch → duration `mine` + **`get_state` poll**. Prefer **`observe_counts`** for tallies / status / ghost counts. The mod only mines a real entity at/near that point and only when in range. **Ground piles (#575 / #582):** `observe` item-on-ground rows may include **`stack: {name, count}`**. Prefer **`pickup_items`** (character-centered F-like collect within `item_pickup_distance` ≈1; compose `move` first; sync; no aim). Pile/resource under a covering player-force building → sync **`blocked by entity (<name>)`** on `mine` — clear with **`move`** + **`pickup_items`**. **Placed entities (skill `pickup-placed-entities`):** `mine` on belts / inserters / poles / pipes / machines / … is expected **building pickup/deconstruct** when rearranging — returns the place-result item **plus all entity inventory contents** to character main; no separate building-deconstruct tool; intentional pickup uses `name=<building>`. MCP `place` does **not** vacuum loose piles into main — use `pickup_items`. **Trees (#390 / #474 / skill `chop-tree`):** find with **`type=tree`** on observe/`find_nearest` (never **`name=tree`**); omit `duration` (default **10s** is a one-call **gate** — trees usually fell in a **few seconds**; short explicit duration floors to 10); fell stops quietly (no async `last_error`) — verify wood via **`get_inventory`**; do not remine `*-stump` corpses or thrash on small wood deltas; leftover stumps are **buildable** (do not block `place`); optional `mine` `name` must be a prototype (e.g. `tree-07`), not type `tree`.

**`resources`:** read-only richness from the mod. Paginated with the same `offset`/`limit` as entities (independent windows); never silently truncated. Use filters / `collect_observe` so coal cannot hide iron.

**In-game chat announce (#262):** with `FACTOGENT_ANNOUNCE=1`, the MCP server calls mod remote `factogent.announce` (`game.print`) **before** write tools (`move` / `mine` / `pickup_items` / `place` / `craft` / `insert` / `take` / `set_research` / `set_recipe` / `rotate` / `flip`) so a co-present human sees `[factogent] …` in chat. Not an MCP tool in `tools/list`. Announce failures never flip the primary tool `isError`. Leave unset for Offline CI / headless smokes. **`chat` is not auto-announced** (the message is already visible).

**Intentional chat (#293):** MCP tool **`chat`** posts player-authored dialogue as `[Clanker] …` through the same `factogent.announce` remote. Independent of `FACTOGENT_ANNOUNCE`. Aligns naming with [#133](https://github.com/s1rlon/factogent/issues/133); durable human→AI `@Clanker` inbox is [#294](https://github.com/s1rlon/factogent/issues/294). Never put secrets, PII, RCON material, or host paths in `message`.

**RCON JSON-in-Lua args (#601 / #200 item 1):** argument-carrying remotes embed `helpers.json_to_table('…')` in a single-quoted console string. MCP Lua-escapes backslashes in the JSON so `\u` / `\n` from `json.dumps` reach Factorio intact (`ensure_ascii=True` remains OK). Apostrophes still fail closed as `invalid arguments`. Chat stays ≤120 UTF-8 bytes.

**Agent character (`factogent-api` / [#341](https://github.com/s1rlon/factogent/issues/341) / FoW [#366](https://github.com/s1rlon/factogent/issues/366) / [#468](https://github.com/s1rlon/factogent/issues/468) / starting chart [#591](https://github.com/s1rlon/factogent/issues/591) / generate-with-FoW [#604](https://github.com/s1rlon/factogent/issues/604) / long-fog corridor [#627](https://github.com/s1rlon/factogent/issues/627) / tree mine [#474](https://github.com/s1rlon/factogent/issues/474) / move accept [#387](https://github.com/s1rlon/factogent/issues/387)/[#389](https://github.com/s1rlon/factogent/issues/389) / mid-walk unstick [#626](https://github.com/s1rlon/factogent/issues/626) / short-move floor [#508](https://github.com/s1rlon/factogent/issues/508)/[#633](https://github.com/s1rlon/factogent/issues/633) / cliff visibility + pocket escape [#630](https://github.com/s1rlon/factogent/issues/630) / water tile search [#570](https://github.com/s1rlon/factogent/issues/570) / take-all [#523](https://github.com/s1rlon/factogent/issues/523) / insert-all [#528](https://github.com/s1rlon/factogent/issues/528) / rotate+flip [#501](https://github.com/s1rlon/factogent/issues/501) / get_item orientation [#546](https://github.com/s1rlon/factogent/issues/546) / move_speed modifiers FAC-301 / pile cover [#575](https://github.com/s1rlon/factogent/issues/575) / ground pickup [#582](https://github.com/s1rlon/factogent/issues/582) / place vacuum [#598](https://github.com/s1rlon/factogent/issues/598) / belt contents [#583](https://github.com/s1rlon/factogent/issues/583) / charted remote get [#559](https://github.com/s1rlon/factogent/issues/559)):** mod-owned **orphan** `character` (create-if-missing); product name **Clanker**. Optional map blip = force **`add_chart_tag`** text `Clanker` (soft-fail OK; ±16 first-place pad). Once-per-save freeplay-style **±200** starting chart around force spawn (#591) plus throttled **generate-with-FoW** + **`force.chart`** of vanilla **5×5-chunk** continuous reveal (chunk-centered; not camera / not radar; not a permanent ±200 walk box) and **`storage.agent_explored_chunks`** bookkeeping so charted-only tools work with zero connected players. **World-ready bootstrap** spawns/ensures the orphan headless ([#225](https://github.com/s1rlon/factogent/issues/225)). Never binds `game.get_player("Clanker")`; never hijacks a connected observer. On **first grant only** (persisted flag), grants **project baseline** starters (`wood`×1, burner drill×1, stone furnace×1, pistol in the gun slot, `firearm-magazine`×2 in ammo — **no** iron plates; not freeplay) ([#338](https://github.com/s1rlon/factogent/issues/338)); save/load re-finds the orphan and does **not** re-grant. Standalone **`move`** uses in-mod `request_path` + `walking_state` (AAI-style, no AAI mod, **no travel teleport**; after cancel ensures pathable start ≤2-tile micro-unstick [#626](https://github.com/s1rlon/factogent/issues/626); before path generates a start→goal corridor [#627](https://github.com/s1rlon/factogent/issues/627); path uses an origin-centered box + `entity_to_ignore`); sync validate **ensures** the goal chunk then uses tighter **`VALIDATE_STAND_RADIUS=0.5`** + exact-tile water/cliff gate — **`invalid destination`** for water/cliff/void/occupied exact goals ([#321](https://github.com/s1rlon/factogent/issues/321)/[#387](https://github.com/s1rlon/factogent/issues/387)/[#604](https://github.com/s1rlon/factogent/issues/604)); distance **`< ALREADY_THERE_RADIUS=1.0`** (strict `<`) → sync **`arrived`** + **`reason=already_there`** (no path — [#389](https://github.com/s1rlon/factogent/issues/389)/[#508](https://github.com/s1rlon/factogent/issues/508)); **`≥1` must path**; path arrival **`PATH_GOAL_RADIUS=0.5`** ([#633](https://github.com/s1rlon/factogent/issues/633)); no progress for `WALK_STUCK_TICKS` → named `last_error=stuck (tree|rock|cliffs|<name>)` or bare `stuck` ([#198](https://github.com/s1rlon/factogent/issues/198)/[#642](https://github.com/s1rlon/factogent/issues/642)). Missing character clears in-flight walk/mine/path jobs once (`last_error=no agent character`). `mine` is **time-gated `mining_state`** (duration seconds, tree floor 10; poll `get_state.agent.mining`; mid-job prefers `unit_number`, else name+near position for nil-`unit_number` resources/trees/item-on-ground piles — [#319](https://github.com/s1rlon/factogent/issues/319); assigns `character.selected` to the resolved target (dense-tree neighbor pick fix) — [#632](https://github.com/s1rlon/factogent/issues/632); deplete/fell stops quietly — [#474](https://github.com/s1rlon/factogent/issues/474); pile/resource under covering building → `blocked by entity` — [#575](https://github.com/s1rlon/factogent/issues/575); `out of range` when unreachable); ground piles prefer **`pickup_items`** (sync F-like; `item_pickup_distance` ≈1; [#582](https://github.com/s1rlon/factogent/issues/582)), not `take` (and not preferred via `mine`); optional nested **`mine.move`** delegates to the same walk (same sync destination + already-there skip). `craft` uses `begin_crafting`; completed agent hand-crafts credit force item production stats so Factorio 2.1 `craft-item` research_triggers (lab → pack) fire ([#235](https://github.com/s1rlon/factogent/issues/235)); **`get_inventory`** returns all five character inventories without spawning ([#105](https://github.com/s1rlon/factogent/issues/105)); **`get_craft_queue`** returns the full queue without spawning ([#106](https://github.com/s1rlon/factogent/issues/106)); **`insert`/`take`** move machine fuel/input/output when in reach; **`get_entity_inventory`** reads charted machines remotely ([#135](https://github.com/s1rlon/factogent/issues/135) / [#559](https://github.com/s1rlon/factogent/issues/559)); lab `input` uses `lab_input`; **`get_research`** / **`set_research`** browse and queue tech ([#229](https://github.com/s1rlon/factogent/issues/229)); **`get_item`** browses item unlock/craft/place cost without spawning ([#258](https://github.com/s1rlon/factogent/issues/258)); `place` deducts inventory and enforces `build_distance` (`out of range` — compose with `move`); on success vacuums footprint `item-on-ground` into main ([#598](https://github.com/s1rlon/factogent/issues/598)). Observe split [#100](https://github.com/s1rlon/factogent/issues/100); 3-tier FoW visibility (`uncharted` / `charted` / `visible`) on `observe`, `observe_counts`, and `get_entity_inventory` ([#66](https://github.com/s1rlon/factogent/issues/66)). Burner **OpenCode client skills** live under `skill-library/` ([#10](https://github.com/s1rlon/factogent/issues/10)) — not new MCP tools; no-LLM proof: `smoke_burner_plates.py`.

Output bounds: `observe` page size max 100; radius max 64. Completeness is pagination (`has_more`), not a hard row cap.

Failures return `isError: true` with a fixed short text (never a JSON-RPC error, never the password or an absolute host path):

| Text | When |
|---|---|
| `rcon unreachable` | `OSError` / `socket.timeout` / connection refused |
| `rcon auth failed` | `RconError` whose message contains `authentication` |
| `rcon error` | any other `RconError` (command rejected, connection closed, unexpected auth id) |
| `rcon password file missing` | `load_password` raises `SystemExit` |
| `empty reply (is factogent-api loaded?)` | empty RCON body after retry |
| `get_state reply was not JSON` | non-JSON `get_state` body |
| `invalid arguments` | arg string contains a single quote or exceeds the size cap |
| `action reply was not JSON` | action returned non-JSON or missing `ok` field (true garbage — not a missing remote) |
| `loaded mod too old — missing <fn>` | `factogent.<fn>` absent on the loaded mod (stale Factorio process; restart + re-copy mod) |
| `action error` | mod returned `{ok=false}` with no error string |
| `craft queue incomplete` | `get_craft_queue` payload missing `items`/`entries` or `len(items) != entries` |
| `inventory incomplete` | `get_inventory` / `get_entity_inventory` payload missing required keys, unknown machine key, or `len(items) != distinct` / `sum(count) != count` |
| `no agent character` | `get_craft_queue` / `get_inventory` / insert/take when no mod-managed character exists (does not spawn); get_entity_inventory does not require a character |
| `<short mod error>` | mod returned `{ok=false, error="<text>"}` (clamped to 120 chars) — e.g. `missing items`, `no resource`, `blocked by entity (<name>)`, `invalid destination`, `recipe locked`, `not hand-craftable`, `missing ingredients`, `no entity`, `out of range`, `uncharted`, `not visible`, `no inventory`, `cannot insert`, `wrong force`, `entity inventory error` |

## Mine-iron vertical (#8)

No-LLM operator/CI proof that the **player interface** is Factorio MCP tools (not raw `rcon_client.py`):

```text
ping / get_state → observe(resource_name=iron-ore) + collect_observe
  → nearest_resource(..., name="iron-ore")
  → mine(name="iron-ore", duration, move) → get_state poll until inventory has iron-ore
```

`world-state` runs **in-process** over observe JSON only (`collect_observe` pages detail to completion). The smoke spawns `server.py` over stdio (`McpSession`) and drives tools with JSON-RPC `tools/call` (unprefixed server names: `observe`, `mine`, …).

```bash
# offline sequence/filter tests (no Factorio)
python3 -m unittest discover -s factorio-mcp -v

# live entrypoint (headless already up; same RCON env as the server)
python3 factorio-mcp/smoke_mine_iron.py
# or the live unittest (skips unless FACTOGENT_LIVE=1):
FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -v
# live suite runs at game.speed=12 by default (#831); FACTOGENT_LIVE_SPEED=1
# forces real time. Speed is restored to 1.0 when the suite exits.
```

Iron search: `observe` with `resource_name="iron-ore"` + `collect_observe` at `(0,0)` radius 64, then a fixed 9-point grid with centers `|x|,|y| ≤ 128` (still radius ≤ 64). Filters / paging keep iron findable among other ores. `mine` `move` aims just short of the patch (reach range), not onto the resource tile. Exit `0` only when inventory gains `iron-ore`; otherwise a fixed short stderr reason (`no iron nearby`, `mine refused`, …). Map-gen without nearby iron is an explicit failure — the smoke never invents ore.

## Burner plates smoke (#10)

No-LLM proof of the early burner economy sequence (same tools the OpenCode client skills compose — skills are **not** MCP tools; see [`skill-library/`](../skill-library/)):

```text
ping / get_inventory → observe(iron-ore) → move → place burner-mining-drill
  → insert fuel → place stone-furnace → hand-mine (or collector) ore → insert fuel + iron-ore
  → poll get_entity_inventory → take iron-plate
```

```bash
python3 factorio-mcp/smoke_burner_plates.py
# offline sequence tests:
python3 -m unittest factorio-mcp.test_smoke_burner_plates -v
# live (headless up; FACTOGENT_LIVE=1):
FACTOGENT_LIVE=1 python3 -m unittest factorio-mcp.TestSmokeBurnerPlatesLive -v
```

Map-tolerant: exit with a fixed reason when no iron is nearby or place/insert fails — never invent ore or plates. Cloud must not attach Factorio MCP / RCON.

## Red science smoke (#13 / #227)

No-LLM proof of the local phase-0 gate (compose existing MCP tools; OpenCode skills `smelting-and-furnaces` / `make-red-science` are not MCP tools):

```text
ensure iron + copper plates (2.1 trigger counts)
  → craft automation-science-pack (plates-only OK when unlocked; engine intermediates)
  → if recipe locked: copper-cable → circuit → gear/belt → craft lab → retry pack
  → confirm pack (milestone gate: MCP `get_milestones` id `red-science-start`, #814)
```

```bash
python3 factorio-mcp/smoke_red_science.py
python3 -m unittest factorio-mcp.test_smoke_red_science -v
FACTOGENT_LIVE=1 python3 -m unittest factorio-mcp.TestSmokeRedScienceLive -v
```

Map-tolerant: exit with a fixed reason when copper is missing or craft fails — never invent ore or packs. Lab place/feed/research stay in `smoke_lab_research.py` (#252). Windows validation stays out of this smoke.

## Lab research smoke (#252 / #261)

No-LLM proof of first lab-consuming research (compose existing MCP tools; OpenCode skill `lab-research-automation` is not an MCP tool):

```text
test-only unlock automation-science-pack tech + give lab/packs  (or honest lab craft)
  → place lab → ensure power (live EEI fixture; play path builds steam honestly)
  → insert automation-science-pack into lab input
  → set_research automation
  → poll get_research until automation researched (never automation.researched=true)
```

**2.1 prereq (#261):** technology `automation` stays **locked** until technology `automation-science-pack` is researched. That tech’s trigger is **`craft-item: lab`** (not pack craft; pack recipe is disabled until the tech unlocks). **RCON-give of packs alone is insufficient** — `set_research automation` returns `cannot research`.

**Bootstrap path (sole documented live path):** test-only `.researched=true` on **`automation-science-pack`** (not on `automation`) + RCON-give of `lab` + packs + EEI/pole power via `live_bootstrap_lab_research` / `live_ensure_power` (same class as #251 / assembler `#290` fixtures; agent resolve via `remote.call('factogent','get_state')` — [#310](https://github.com/s1rlon/factogent/issues/310)). **Honest play/QA path:** after `electronics`, craft a **`lab` item** → trigger fires → craft packs → build steam → place/feed/`set_research` (see `make-red-science` + `lab-research-automation`). Disposable world: map-gen seed **`1111111111`** — the single QA baseline (#284/#288/#767).

```bash
python3 factorio-mcp/smoke_lab_research.py
python3 -m unittest discover -s factorio-mcp -p 'test_smoke_lab_research.py' -v
# live (headless Factorio + script bootstrap; no Live unittest class in test_smoke_lab_research.py):
FACTOGENT_LIVE=1 python3 factorio-mcp/smoke_lab_research.py
```

Exit `0` only when `get_research` shows `automation` researched.

## Assembler craft+place smoke (#290)

No-LLM proof of first assembling-machine craft+place (compose existing MCP tools; OpenCode skill `craft-place-crafting-machine` with `name=assembling-machine-1` is not an MCP tool):

```text
test-only RCON unlock automation + give plates/gears/circuits
  → get_item assembling-machine-1
  → craft assembling-machine-1 (default count 2 so one stays held after place)
  → move beside (not onto) a clear 3×3 tile → place assembling-machine-1
  → verify held + placed via observe (milestone gate: MCP `get_milestones`, #814)
```

**Bootstrap path (sole documented live path):** test-only tech unlock for `automation` + RCON-give of ingredients — **not** lab compose / pack-give ([#261](https://github.com/s1rlon/factogent/issues/261)). Ingredient give resolves the agent via `remote.call('factogent','get_state')` (not scenario `/silent-command` `storage` — [#310](https://github.com/s1rlon/factogent/issues/310) / [#248](https://github.com/s1rlon/factogent/issues/248)). Place stands **clear of the 3×3 footprint** then places at the offset ([#309](https://github.com/s1rlon/factogent/issues/309)). Skill/play path stays honest `lab-research-automation` + gather. Never `set_recipe`; never free `create_entity` on the assertion path. Disposable world: map-gen seed **`1111111111`** — the single QA baseline (#284/#288/#767).

```bash
python3 factorio-mcp/smoke_assembler_place.py
python3 -m unittest discover -s factorio-mcp -p 'test_smoke_assembler_place.py' -v
FACTOGENT_LIVE=1 python3 factorio-mcp/smoke_assembler_place.py
```

Exit `0` only when observe shows player-force `assembling-machine-1` placed (and held before place).

## Standalone move (#89)

No-LLM walk-without-mine proof:

```text
ping → move(x, y) → poll get_state.agent.position until closer to goal / settled
```

```bash
python3 factorio-mcp/smoke_move.py
# or:
FACTOGENT_LIVE=1 python3 -m unittest factorio-mcp.test_smoke_move -v
```

## Join-and-watch move + mine (#93)

Consultant **verification gate** (not Cloud e2e, not OpenCode play): demos run on a dedicated **LAN Linux** host via **Docker Compose only** (no host OS installs; hostname out of git). Human joins that game port and watches the visible AI character while a no-LLM MCP script exercises **move** and **mine**. Standing pattern + join recipe: [`docs/operations.md`](../docs/operations.md#join-and-watch-demos-capability-gates). **Not** the isolated LXC/container dev env (game port not reachable from outside). Compose stack for that host is a prerequisite. **Peaceful biters** required for demos/live tests until combat [#97](https://github.com/s1rlon/factogent/issues/97). Later gates (build, shoot, ship, planet, …) are separate Issues.

```text
ping → explore waypoints via move → observe/world-state iron|coal → mine(duration, move) → get_state poll
```

```bash
# headless already up; consultant joined on their own character
python3 factorio-mcp/demo_join_watch_move_mine.py
python3 factorio-mcp/demo_join_watch_move_mine.py --loops 2
```

Exit `0` when move and mine both succeed. Exit `4` is the **barren-map fallback** (watchable move + explicit `no_ore_nearby`) — still valid for this gate. Redacted JSON on stdout; never password or host paths.

## Tests

```bash
# offline (no Factorio)
python3 -m unittest discover -s factorio-mcp -v

# live full suite — 53 tests across 5 domain modules (headless server up)
FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -v

# live single domain module (core / movement / vision / building / production)
FACTOGENT_LIVE=1 python3 -m unittest discover -s factorio-mcp -p 'test_live_vision.py' -v
# or from factorio-mcp/: FACTOGENT_LIVE=1 python3 -m unittest live_tests.test_live_vision
```

The live suite is split per domain (#832): `live_tests/test_live_{core,movement,vision,building,production}.py` subclass `live_tests/support.py::LiveTestCase` (shared session, `FACTOGENT_LIVE_SPEED` boost/restore, `_wait_ticks`, timing report). `live_tests/__init__.py::load_tests` discovers the domain modules in plan order (`core` first — TestCore's fresh-world bootstrap assertions must run before later domains recreate/consume starter state); `factorio-mcp/test_live.py` is a `load_tests` compat shim that stays silent under broad discover patterns and loads all 5 in the same order for narrow/direct forms (offline guard in `test_offline.py` proves each test loads exactly once and core-first). The dotted/path form `python3 -m unittest factorio-mcp/test_live.py` never worked (#202 family — hyphenated dir); use the discover forms above.

The same offline discover runs on every PR/`main` push via [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (see [Offline CI vs live](../docs/operations.md#offline-ci-vs-live)). Live tests need the local headless stack (`factorio-api/scripts/start-server.sh` + RCON). Cloud Agents may run that recipe **inside their own VM** for e2e smoke; they still must not attach this MCP as a Cloud agent tool. Full Cloud start/stop recipe: [`docs/cursor-cloud.md`](../docs/cursor-cloud.md#live-mcp-tests-e2e).

## Wire into a client

Point the client at `python3 <repo>/factorio-mcp/server.py` over stdio. For OpenCode, see [`player/`](../player/).
