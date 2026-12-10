# factorio-api

Bridge between Factorio and its local clients: the Factorio MCP server (`factorio-mcp/`, the player's game interface; exists v0) and dev scripts. Primary in-repo consumer of `rcon_client.py` is `factorio-mcp/server.py`.

## Pieces

| Path | Role |
|---|---|
| `factorio-api/mod/factogent-api/` | Factorio mod; `remote` interface name `factogent` (domain modules: `control.lua` entry + `util`/`agent`/`announce`/`observe_common`/`observe`/`observe_counts`/`place`/`move`/`mine`/`craft`/`craft_stats`/`craft_queue`/`inventory`/`entity_inventory`/`research`/`item`/`tick`) |
| `factorio-api/mod/mod-list.json` | Enables official mods + `factogent-api` (Factorio may rewrite whitespace on server start — content matters, formatting does not) |
| `factorio-api/rcon_client.py` | Stdlib Source-RCON client |
| `factorio-api/scripts/start-server.sh` | Local headless server + RCON on localhost; creates saves with peaceful biters; `FACTOGENT_FRESH_SAVE=1` deletes disposable saves before create (refuses while RCON live) |
| `factorio-api/scripts/reset-qa-world.sh` | Operator wipe of `.cache/saves/agent.zip` + `_autosave*.zip` for QA fresh baseline ([#284](https://github.com/s1rlon/factogent/issues/284)); refuses while RCON live; does not start Factorio |
| `factorio-api/scripts/fresh-save-lib.sh` | Shared live-RCON refuse + disposable-save delete helpers |
| `factorio-api/map-gen-settings.dev.json` | Map-gen for `--create`: `peaceful_mode: true` until combat [#97](https://github.com/s1rlon/factogent/issues/97); fixed **`seed`: `284042001`** so wipe+recreate maps are identical for QA **and** scripted/`FACTOGENT_LIVE` tests with stable coords ([#284](https://github.com/s1rlon/factogent/issues/284); scripts also pass `--map-gen-seed`) |

## Remote API (v0.3.24)

### Zero-argument calls

| Function | Returns |
|---|---|
| `factogent.ping` | JSON `{"ok":"pong","mod_version":"<script.active_mods factogent-api>"}` (`mod_version` may be JSON `null` / omitted if the mod entry is missing). The Factorio MCP `ping` tool merges that with process `mcp_version` → compact `{"ok":"pong","mcp_version":"<SERVER_INFO.version>","mod_version":"…"}`. `mcp_version` = **Python MCP process**; `mod_version` = **loaded Lua mod** (Factorio does not hot-reload — restart after mod updates). Plain text `pong` from older mods is still accepted with `mod_version: null`. |
| `factogent.get_state` | JSON (`tick`, `speed`, `surface_count`, `player_count`, `forces`, optional capped `agent`) |
| `factogent.get_inventory` | JSON `{ok, unit_number, tick, inventories}` (full five inventories) or `{ok=false, error}` |
| `factogent.get_craft_queue` | JSON `{ok, entries, size, progress, total_count, items}` (full queue) or `{ok=false, error}` |

Call pattern over RCON:

```text
/silent-command rcon.print(remote.call("factogent", "ping"))
```

**`get_state` `agent` (v0.3.24):** present when **Clanker** is connected with a valid character (including after **world-ready bootstrap** — see Agent character). Includes `unit_number`, `position` `{x,y}` (SoT for verifying walk), capped `inventory` (top 20 by count from **main** inventory — gun/ammo slots are omitted here; for the **full** contents of all five inventories use `get_inventory`), capped `crafting_queue` (`size`, `progress`, up to 10 items — compact polling only; for the **full** queue use `get_craft_queue`), optional `mining` (progressive job: `remaining_ticks`, name, position), optional `moving` (path/walk goal / pathing), and `last_error` when an async walk/mine step failed (`unreachable`, `stuck`, `no resource`, `out of range`, `no agent character`). `get_state` does **not** create a character — it is the SoT for polling multi-tick mine/move. Per-force `current_research` / `research_progress` remain a compact progress poll; prefer **`get_research`** for filtered tech listings (prereqs + science cost).

**`get_inventory` ([#105](https://github.com/s1rlon/factogent/issues/105)):** read-only **full** contents of every player-equivalent inventory on the existing mod-managed agent character. Lookup matches `get_craft_queue` / `get_state` (nauvis/`player` force; **never** spawns). Always returns five keys under `inventories`: `main`, `guns`, `ammo`, `armor`, `trash`. Each inventory object carries:

| Field | Meaning |
|---|---|
| `slots` / `free_slots` | `#inv` and `inv.count_empty_stacks()` (nil inventory → `0`/`0`) |
| `distinct` | number of `(name, quality)` rows emitted — **completeness denominator** |
| `count` | engine `inv.get_item_count()` (independent of the rows) |
| `items` | every row from `get_contents()`, sorted by `name` then `quality`; `quality` only when not `"normal"`; MCP rejects `len(items) != distinct` or `sum(count) != count` as `inventory incomplete` |

Nil inventory (e.g. trash before logistics) → `{slots=0, free_slots=0, distinct=0, count=0, items=[]}`. Empty `items` reach MCP clients as `[]` (Lua `{}` normalized). Missing character → `{ok=false, error="no agent character"}`. Out of contract: armor equipment grid, `cursor_stack`, vehicle inventory, per-slot indices / gun↔ammo pairing.

**`get_craft_queue` ([#106](https://github.com/s1rlon/factogent/issues/106)):** read-only full crafting queue for the existing mod-managed agent character. Lookup matches `get_state` (nauvis/`player` force; **never** spawns). Returns every queue entry (`index`, `recipe`, `count`, `prerequisite`) plus:

| Field | Meaning |
|---|---|
| `entries` | `#character.crafting_queue` (0 when empty/`nil`) — **completeness denominator** |
| `items` | all entries in queue order; MCP rejects `len(items) != entries` as `craft queue incomplete` |
| `size` | passthrough of `character.crafting_queue_size` (same field as the capped `get_state` snippet). Completeness is always proven by `entries`/`items`, not `size` — Factorio's docs do not clearly say whether `crafting_queue_size` is entry count or total crafts; live `FACTOGENT_LIVE=1` logs whether `size == entries` |
| `progress` | `character.crafting_queue_progress` (0–1, current craft) |
| `total_count` | Σ `count` over `items` |

Empty queue → `{ok=true, entries=0, size=0, progress=0, total_count=0, items=[]}`. Missing character → `{ok=false, error="no agent character"}`.

### Argument-carrying calls (v0.3.19)

Actions take a **single Lua table** (decoded from a JSON string) and return a JSON `{ok, ...}` / `{ok=false, error}` envelope.

Shared observe filters (both `observe` / `observe_counts`): `type` / `name` / `ghost_name` / `resource_name` / `status` (string or short array; AND across keys, OR within a key), `ghost` (`true`/`false`/omit), optional `force` (**no** default force filter), `radius` (default 16, max 64), `surface` (default `nauvis`).

| Function | Key args | Returns |
|---|---|---|
| `factogent.announce` | `message` (required string; unknown keys → `bad arguments`; capped at 120 chars) | `{ok=true}` or `{ok=false, error}` — `game.print` to chat console for all players; **not** an MCP `tools/list` tool (server-internal when `FACTOGENT_ANNOUNCE=1`) |
| `factogent.observe_counts` | `x`, `y` (required) + shared filters (**no** `offset`/`limit`) | `{ok, center, radius, matched, counts, status_counts}` plus optional `ghost_counts` / `resource_matched` / `resource_counts` / `resource_amounts` — **no** entity/resource row arrays |
| `factogent.observe` | `x`, `y` (required) + shared filters + `offset` (default 0) + `limit` (default 50, max 100) | `{ok, center, radius, matched, offset, returned, has_more, next_offset?, entities}` plus resource twins (`resource_matched`, `resource_offset`, `resource_returned`, `resource_has_more`, `resource_next_offset?`, `resources?`). One `offset`/`limit` applied **independently** to both lists. Stable order `(name, x, y)`. **No** aggregate `counts`/`status_counts` on detail pages |
| `factogent.place` | `name`, `x`, `y` (required); optional `direction` (Factorio 2.1 string name, default `north`), `surface`, `force` | `{ok=true, name, position, direction, inventory}` or `{ok=false, error}` |
| `factogent.insert` | `x`, `y`, `item`, `inventory` (`fuel`/`input`/`output`) required; optional `count` (default 1, max 1000), `name`, `surface` | `{ok=true, name, position, unit_number, inventory, item, count, agent_inventory}` or `{ok=false, error}` — character main → machine |
| `factogent.take` | same args as `insert` | same success shape — machine → character main |
| `factogent.get_entity_inventory` | `x`, `y` (required); optional `name`, `surface` | `{ok=true, name, position, unit_number, tick, inventories}` with present `fuel`/`input`/`output` completeness objects, or `{ok=false, error}` — **never** spawns; **no** `module` key |
| `factogent.move` | `x`, `y` (required), optional `surface` | `{ok=true, status="moving", move={x,y}, …}` or `{ok=false, error}` |
| `factogent.mine` | `x`, `y` (required); optional `name`, `surface`, `duration` (seconds, default 1, max 30), `move` `{x,y}` | `{ok=true, status, name, position, …}` or `{ok=false, error}` |
| `factogent.craft` | `recipe` (required), optional `count` (queue depth, default 1, max 50), `surface` | `{ok=true, recipe, queued, inventory, crafting_queue}` or `{ok=false, error}` |
| `factogent.get_research` | optional `filter` (`current`/`queued`/`locked`/`researched`/`available`, string or array; default `current+queued+available`); optional `name` | `{ok=true, current_research, research_progress, research_enabled, queue, filter, matched, technologies}` or `{ok=false, error}` — force `player`; each tech row has `prerequisites` + `science_cost` |
| `factogent.get_item` | optional exact `name`; optional `filter` (`unlocked`/`locked`/`placeable`/`hand-craftable`, string or array; OR); optional `prefix`; list `offset`/`limit` (default 50, max 100) | `{ok=true, filter?, prefix?, matched, offset?, returned, has_more, next_offset?, items}` or `{ok=false, error}` — force `player`; list mode requires `filter` and/or `prefix` (no full dump); never spawns |
| `factogent.set_research` | `name` (required technology id, e.g. `automation`) | `{ok=true, name, queued=true, current_research, research_progress}` or `{ok=false, error}` — always force `player`; wraps `LuaForce.add_research` (**no** `researched=true` cheats) |

**Agent character (v0.3.24 / [#133](https://github.com/s1rlon/factogent/issues/133)):** SoT is the connected multiplayer player **`Clanker`** (`game.get_player("Clanker")` + `player.connected` + `player.character`). On join/ensure the mod sets **`player.show_on_map = true`** so observers see the vanilla map/minimap name+circle. Storage still caches unit number / surface / position for snippets, but lookup never falls back to “any orphan character.” **Ensure:** if Clanker is connected without a character → `player.create_character()` (grant freeplay starters at most once via `agent_starters_granted`); if Clanker is **not** connected → **`Clanker not connected`** (no orphan `create_entity`). **World-ready bootstrap ([#225](https://github.com/s1rlon/factogent/issues/225) amended by #133):** `on_init` / first ticks / `on_player_joined_game` sync when Clanker is already present; otherwise **wait** (do not mark bootstrapped / do not spawn an orphan). `on_load` never creates entities. Read remotes stay **find-only**. Legacy pre-Clanker orphan characters are destroyed once when Clanker connects. **Tick-loop reliability ([#198](https://github.com/s1rlon/factogent/issues/198) remainder / [#319](https://github.com/s1rlon/factogent/issues/319)):** walks without progress for `WALK_STUCK_TICKS` (300) stop with `last_error=stuck` (no auto-repath); missing/invalid character clears in-flight walk/mine/path jobs once with `last_error=no agent character` (no per-tick flog spin); timed mine re-resolves the target each tick — prefer `unit_number` when present; when `unit_number` is **nil** (resources / trees / item-on-ground on Factorio 2.1.25) fall back to **name + tight area around last `job.position`** — and stops early with `last_error=no resource` (gone/depleted) or `out of range`. Tools **never** assign or drive a non-Clanker connected player’s character.

**Create-time starters ([#102](https://github.com/s1rlon/factogent/issues/102), one-time flag [#198](https://github.com/s1rlon/factogent/issues/198).4 / [#225](https://github.com/s1rlon/factogent/issues/225)):** on create, the mod grants vanilla freeplay-equivalent items **at most once** per `storage.agent_starters_granted` lifetime — prefer `remote.call("freeplay", "get_created_items")` when that interface exists, else the freeplay default table (`iron-plate`×8, `wood`×1, `pistol`×1, `firearm-magazine`×10, `burner-mining-drill`×1, `stone-furnace`×1). Guns go into `character_guns` (pistol equipped in the weapon slot); ammo into `character_ammo`; the rest into main. Find / ensure-after-find / save→load / recreate while the grant flag is set **do not** wipe or re-grant. Live/test recreate helpers clear the grant flag when a fresh starter dump is required. Burner path skills remain [#10](https://github.com/s1rlon/factogent/issues/10).

**`move` (binding [#89](https://github.com/s1rlon/factogent/issues/89), stuck [#198](https://github.com/s1rlon/factogent/issues/198), destination check [#321](https://github.com/s1rlon/factogent/issues/321)):** first-class walk/explore. Ensures the agent character, then **`move.validate_goal`** — chunk generated + character-standable within path `radius` (`PATH_GOAL_RADIUS` = 1.5 via `find_non_colliding_position`) — **before** canceling in-flight walk/mine or starting pathing. Invalid goals (water / cliff / void / ungenerated / no standable footprint in radius) return sync `{ok=false, error="invalid destination"}` with **no** `status=moving` and **no** `request_path`. Valid goals cancel in-flight walk **or mine**, then pathfind to `(x, y)` via in-mod **AAI-style** `surface.request_path` + per-tick `walking_state` (**no teleport**). Returns promptly with `status=moving`. Verify with **`get_state.agent.position`** (and optional `agent.moving` / `last_error`). No progress for `WALK_STUCK_TICKS` → stop walking, clear walk (+ pending mine), `last_error=stuck` (model re-issues `move`; no auto-repath). Factorio 2.1 path shape lives in `move.request_walk` (origin-centered box, layers, `entity_to_ignore`, `PATH_TRY_AGAIN_MAX`). Errors: sync `bad arguments`, `invalid destination`; async `unreachable` / `stuck` on `last_error` (standable-but-unreachable or mid-walk jam). A new valid `move` cancels an in-flight mine; a new `mine` may still nest walk.

**`mine` (binding [#77](https://github.com/s1rlon/factogent/issues/77), nil identity [#319](https://github.com/s1rlon/factogent/issues/319)):** finds a real mineable entity within ≤1 tile of `(x, y)` (optional `name` filter) — including **resources, trees, and item-on-ground** piles. Starts progressive **`mining_state`** for **`duration` seconds** (default 1, max 30 → ticks via ×60); returns promptly (`status=mining` or `moving`). Loot lands in character main via Factorio mining. **Do not** block RCON for the full duration — poll **`get_state.agent.mining`** (`remaining_ticks`, position, name). **No `amount` argument**; never invents loot or edits `entity.amount`; never teleports. **No separate pickup MCP** — ground piles use `mine`.

- **Reach:** without nested `move`, requires `can_reach_entity` else `{ok=false, error="out of range"}`.
- **Optional nested `move` `{x,y}`:** compatibility **shim** over the same shared walk API as `factogent.move` (not a second pathfinder) — including sync **`invalid destination`** via `move.validate_goal` before cancel/path. Prefer standalone `move` for exploration, then `mine` when already in range. After arrival, mines only if in range; path failure → `unreachable` (surfaced on later `get_state.agent.last_error` when async).
- **Mid-job identity:** prefer stored `unit_number` when non-nil; else re-resolve by **name + `MINE_RADIUS` around last position** (resources/trees/piles often have nil `unit_number` on 2.1.25).

Errors: `no resource`, `out of range`, `bad arguments`, `invalid destination`, `unreachable` / `stuck` (async on `last_error`). Mid-job: depleted/missing target → `last_error=no resource`; target valid but unreachable → `last_error=out of range`.

**`craft`:** calls `character.begin_crafting` so ingredients leave inventory and crafts take game time / queue deps. `count` is queue depth, not free items. Classification order ([#227](https://github.com/s1rlon/factogent/issues/227)): `unknown recipe` → **`recipe locked`** (force recipe missing/`enabled ~= true`) → **`not hand-craftable`** (category / fluids / `force.get_hand_crafting_disabled_for_recipe`) → **`missing ingredients`** (enabled + hand-craftable but `get_craftable_count < 1` or `begin_crafting` queues 0) → `bad arguments`. Do not treat locked recipes as ingredient shortages. On Factorio **2.1**, `automation-science-pack` starts locked until the force crafts a **`lab`** item after `electronics` (research_trigger). **Agent hand-craft completion credits force item production statistics** (`on_flow`) so those `craft-item` research_triggers fire without a connected `LuaPlayer` ([#235](https://github.com/s1rlon/factogent/issues/235)). Once unlocked, crafting the pack from **plates-only** relies on engine intermediate crafting (`allow_intermediates` — e.g. autocraft `iron-gear-wheel`); this is not a factogent multi-step planner. The craft result embeds a **capped** `crafting_queue` snippet (same as `get_state`); for the **full** queue poll **`get_craft_queue`**. Rich “missing: item xN” payloads stay out of this surface ([#134](https://github.com/s1rlon/factogent/issues/134)).

**`place` ([#198](https://github.com/s1rlon/factogent/issues/198) reach):** requires the place-result item in the agent character inventory, removes it, then places (or fails `missing items` / rolls back on place failure). Tile must be within the character’s **`build_distance`** else `{ok=false, error="out of range"}` with **no** inventory mutation (empty-tile place has no entity for `can_reach_entity`). Keeps `can_place_entity` / `unknown entity` / `cannot place`. Optional `direction` is a Factorio **2.1** `defines.direction` **string name** (`north`, `east`, `south`, `west`, octants, and fine 16-way names); omit → `north`. Numbers (legacy `0/2/4/6` or raw `0/4/8/12`) are rejected as `bad arguments`. Success echoes the canonical string `direction`. Agent character is always force `player`; `force` arg only owns the placed entity. No nested `place.move` — **compose** `move` then `place`.

**`insert` / `take` / `get_entity_inventory` ([#135](https://github.com/s1rlon/factogent/issues/135), alias fix [#195](https://github.com/s1rlon/factogent/issues/195), crafter output take-only [#208](https://github.com/s1rlon/factogent/issues/208), lab feed [#229](https://github.com/s1rlon/factogent/issues/229), pile aim [#319](https://github.com/s1rlon/factogent/issues/319)):** move or read **machine** inventories on a nearest player-force entity within ≤1 tile of `(x, y)` (optional `name` filter). **Piles → `mine`; `take` is machine inventories only** — aiming at item-on-ground / resource / tree (closer than any machine) returns sync `no entity` instead of snapping to a nearby empty machine as `missing items`. Inventory keys are type-gated (Factorio `defines.inventory` constants collide across entity types): `fuel` → `get_fuel_inventory()`; `input` → `lab_input` **only** on `lab`, else `crafter_input` **only** on assembling-machine / furnace / rocket-silo; `output` → `get_output_inventory()`, else `crafter_output` on those crafter types, else `chest` **only** on container-like types. Labs expose **`input` only** (`fuel`/`output` → `no inventory`). **Never** fall back from `lab_input` to `crafter_input`, and never chest-fallback or crafter keys on `mining-drill` / `pumpjack` (avoids aliasing fuel or module slots). **Module inventory is out of scope** ([#163](https://github.com/s1rlon/factogent/issues/163)). Writes (`insert`/`take`) ensure the agent character; **read never spawns**. All three require `can_reach_entity` else `out of range` — compose standalone `move` first. Early-game: burner mining drill (`fuel` only; `input`/`output` → `no inventory` — ore dumps at `drop_position`; place a chest/belt collector or hand-`mine` piles/adjacent ore) and stone furnace (`fuel` + ore `input` + plate `output`). **Crafter `output` is take-only:** `insert` with `inventory=output` on assembling-machine / furnace / rocket-silo returns `cannot insert` with no transfer (avoids jamming result slots with fuel/ore); chests still use `output` as their inventory key and accept inserts. `insert` pulls from character main; `take` deposits into character main; partial rejects roll back and return `cannot insert` / `missing items`. On `cannot insert`, there is **no net transfer** — any items the engine briefly accepted into the destination are removed and the full requested `count` is restored to the source (including when `0 < moved < count`). Success echoes capped `agent_inventory` (distinct from the machine `inventory` key). `get_entity_inventory` returns every non-nil of fuel/input/output with the same completeness object as `get_inventory`. Errors: `bad arguments`, `no agent character`, `no entity`, `wrong force`, `out of range`, `no inventory`, `missing items`, `cannot insert`, `entity inventory error` (pcall).

**`get_research` / `set_research` ([#229](https://github.com/s1rlon/factogent/issues/229), consultant expand on PR):** **`get_research`** is a read-only filtered technology browser on force **`player`**. Optional `filter` is `current` / `queued` / `locked` / `researched` / `available` (string or short array; **OR** across values). Default filter is `current+queued+available`. Optional `name` narrows to one technology (`unknown technology` if missing). Each matched row includes sorted `prerequisites`, `science_cost` `{count, energy, ingredients[{name,amount}]}`, and boolean flags (`researched` / `enabled` / `current` / `queued` / `available` / `locked`). Envelope also echoes `current_research`, `research_progress`, `research_enabled`, ordered `queue`, applied `filter`, and `matched`. **`available`** = not researched, `enabled`, research enabled, all prereqs researched. **`locked`** = not researched and (disabled / research off / unmet prereqs). **`set_research`** queues via `LuaForce.add_research`. Required arg `name` is the technology prototype id. Success returns `{name, queued=true, current_research, research_progress}`. Failures: `bad arguments`, `unknown technology`, `cannot research` (already researched, prerequisites unmet, research disabled, or `add_research` returned false). Does **not** set `researched=true`, grant packs, spawn labs, or unlock recipes. Compose: `get_research` → place a lab → `insert` science packs with `inventory=input` → `set_research` → poll `get_research` / `get_state.forces[]`. Unpowered labs do not consume packs (progress stays 0 until powered — power via compose/`place`, not a free-energy cheat).

**`get_item` ([#258](https://github.com/s1rlon/factogent/issues/258), Factorio 2.1 categories [#271](https://github.com/s1rlon/factogent/issues/271)):** read-only **item prototype browser** on force **`player`**. Exact `name` → one row or `unknown item`. List mode requires **`filter` and/or `prefix`** (unbounded full-catalog dump is `bad arguments`); sort by name; page with `offset`/`limit` (default 50, max 100). Filters (`unlocked` / `locked` / `placeable` / `hand-craftable`) **OR** across values. Each item row: `stack_size`, `place_result` / `place_cost` (from `items_to_place_this` / name fallback, same spirit as `place`), booleans `unlocked` / `locked` / `hand_craftable`, and up to **8** producing `recipes` (prefer recipe name == item, then alpha) with `ingredients` / `products` / `unlock_path` (tech ids with `unlock-recipe` for that recipe — no full tech prereq trees; compose **`get_research`**). Each recipe row’s string **`category`** is a deterministic primary from Factorio 2.1 `LuaRecipePrototype.categories` (prefer `"crafting"`, else lex-first; never the removed 1.1 `.category` key). Filter booleans use the **full** producing-recipe set; the recipes array cap is payload-only. **`hand-craftable`** mirrors `craft` category/fluid/`get_hand_crafting_disabled_for_recipe` rules via the default **`character` entity prototype** (never spawns). Raw ores with no craft recipe are neither unlocked nor locked. Errors: `bad arguments`, `unknown item`. Complementary to future live craftable counts ([#134](https://github.com/s1rlon/factogent/issues/134)): this is catalog/unlock/cost, not “what can I craft right now.”

**`observe` / `observe_counts` ([#100](https://github.com/s1rlon/factogent/issues/100)):** prefer **`observe_counts`** for tallies / machine health / ghost counts; use **`observe`** for positions and page with the same `offset`/`limit` until **both** `has_more` and `resource_has_more` are false (nothing silently dropped — no top-N hide). Detail entity rows: `{name, type, position, ghost, ghost_name?, force?, health_ratio?, status?}`. Ghosts are first-class (`ghost` + `ghost_name`); place verify ([#96](https://github.com/s1rlon/factogent/issues/96)) remains stamp SoT. Resource rows: `{name, position={x,y}, amount}`. Never creates or mutates resources. `world-state.collect_observe` pages detail to completion for smokes/skills; then `nearest_resource` / `richest_resource` → `move` / `mine`.

**Status names:** `defines.entity_status` values mapped to stable lowercase snake strings (`working`, `normal`, `no_fuel`, `no_power`, `no_recipe`, `waiting_for_source_items`, `full_output`, `ghost`, … — full set follows Factorio 2.1 `defines.entity_status`). Entities without status omit the field and do not enter `status_counts`.

Call pattern — the JSON arg is single-quoted (JSON only uses double quotes) so it cannot break out of the console command:

```text
/silent-command rcon.print(remote.call("factogent", "observe", helpers.json_to_table('{"x":0,"y":0,"radius":16}')))
```

**Result envelope:** every argument-carrying call returns either `{ok=true, ...}` on success or `{ok=false, error="<short>"}` on failure. The mod wraps calls in `pcall`; a bad argument returns `{ok=false, error="bad arguments"}` rather than throwing across RCON.

**Injection safety (MCP server side):** the MCP server rejects any argument JSON that contains a single quote or exceeds a small byte cap (`invalid arguments`), so the console command string can never be broken out of.

## Design rules

- Logic lives in the mod; RCON only triggers `remote.call` and prints JSON.
- Prefer programmatic factory primitives as the surface grows.
- Do not commit Factorio binaries, saves, or RCON passwords.

## Logging

| Component | How |
|---|---|
| `rcon_client.py` | stderr via stdlib logging: `-v` (INFO), `-vv` (DEBUG), or `FACTOGENT_LOG_LEVEL`. Never logs the RCON password. |
| `factogent-api` mod | Factorio `log()` lines prefixed `[factogent-api]` → server console-log / `factorio-current.log` |
| `start-server.sh` | Progress on stderr; does not print the password |

```bash
python3 factorio-api/rcon_client.py -vv --ping
```

`--ping` / `--state` retry once on an empty body, then exit non-zero — so a silent first-Lua-command swallow cannot look like success.
