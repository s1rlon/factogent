# Plan: #96 Factorio blueprint tools (`capture_blueprint`, `place_blueprint`, `build_ghosts`)

**GitHub issue:** #96
**After merge:** #924 @ `d825304` (`factogent-api` `0.3.104`, `factorio-mcp` `0.3.109`)
**Commit type:** `feat(mcp):` (mod + MCP + skills + tests)

## Goal

Give the playing model 100% authentic Factorio 2.1 blueprint mechanics in one focused, reviewable PR:

1. **`capture_blueprint`** (read-only): capture an explored in-world bounding box via Factorio's native blueprint API into a standard `0eNr...` blueprint string + compact summary (dimensions, entity/tile counts, recipes, `cost_to_build` BOM) so proven factory blocks can be stored in `player` / `session1` ai-memory (`layouts/<slug>.md`) alongside RSI ratings.
2. **`place_blueprint`** (write): import a `0eNr...` blueprint string via a temporary script inventory and stamp **ghosts only** (`defines.build_mode.normal` — zero free entities, zero force-build) at `(x, y)` with cardinal `direction`, respecting charted-only FoW (`#468`) and cross-surface remote ghost placement (`#560`), returning ghost counts, stamped bbox, and material BOM (or a clear collision error when blocked).
3. **`build_ghosts`** (write): early-game pre-bot construction path that revives entity and tile ghosts within normal character `build_distance` by spending real items from character main inventory (authentic equivalent of holding left-click over blueprint ghosts). Once construction robots unlock, bots build stamped ghosts automatically.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New domain module `blueprint.lua` (~350–450 lines) implementing `capture_blueprint`, `place_blueprint`, and `build_ghosts`.
  - Register the three remotes (`capture_blueprint`, `place_blueprint`, `build_ghosts`) in `control.lua` with the standard `pcall` wrappers.
  - Patch-bump `info.json` sequentially from `main` at implement time (`0.3.105` from current `0.3.104`).
- **MCP server (`factorio-mcp/`):**
  - `mcp_constants.py`: add `BLUEPRINT_ARG_MAX_BYTES = 16384` (leaving `ARG_MAX_BYTES = 4096` unchanged for all existing tools), add schemas for `capture_blueprint` (`readOnlyHint: true`), `place_blueprint`, and `build_ghosts` in `TOOLS` (`additionalProperties: False`), register all three in `ACTION_TOOLS`, update `SERVER_INSTRUCTIONS`, and patch-bump `SERVER_INFO["version"]` (`0.3.110` from current `0.3.109`).
  - `mcp_rcon.py`: add optional `max_bytes: int = ARG_MAX_BYTES` parameter to `validate_args_json` so `place_blueprint` can carry valid `0eNr...` strings up to `BLUEPRINT_ARG_MAX_BYTES` while preserving the 4 KiB cap for every other tool.
  - `mcp_actions.py`: pre-validate `place_blueprint.blueprint_string` in Python (ASCII `^0[A-Za-z0-9+/=]+$`, length `<= BLUEPRINT_STRING_MAX_BYTES = 15872`, rejecting apostrophes/control chars before RCON) and pass `max_bytes=BLUEPRINT_ARG_MAX_BYTES`; normalize empty Lua `{}` list fields (`recipes`) in `decode_action_result`.
  - `mcp_announce.py`: add `"place_blueprint"` and `"build_ghosts"` to `ANNOUNCE_TOOLS` (keep read-only `"capture_blueprint"` silent); abbreviate long `blueprint_string` values (e.g. `<bp:N chars>`) in `format_announce_message` so `x`, `y`, and `direction` remain visible within `MESSAGE_MAX = 120`.
  - `mcp_trace.py`: no schema change needed — existing `_bounded_args` already truncates any args JSON exceeding `ARGS_MAX_BYTES = 512`, preventing `place_blueprint` strings from bloating `.cache/mcp-events.jsonl`.
- **Docs & memory staging:**
  - `docs/factorio-api.md`: document `factogent.capture_blueprint`, `factogent.place_blueprint`, and `factogent.build_ghosts`.
  - `factorio-mcp/README.md`: update tool count ("Thirty-five tools" → "Thirty-eight tools") and add all three tools to the tool table and readOnly/write summary.
  - `docs/staging-96-blueprints.md` + index link in `docs/memory.md`: stage durable *why* (temp script inventory lifecycle, `defines.build_mode.normal` lock, headless FoW check vs `skip_fog_of_war`, omission of unexposed 2.1 flip args, `ai-memory` `layouts/` storage, `build_ghosts` pre-bot revival).
  - `player/instructions.md` and `qa/instructions.md`: document `capture_blueprint`, `place_blueprint`, and `build_ghosts` (and storing captured `0eNr...` strings in `layouts/<slug>.md` for the RSI loop).
- **Player skills:** update `skill-library/ghost-placement/SKILL.md` + `skill-library/README.md` (see [Player skills](#player-skills)).
- **Tests:** offline guards in `factorio-mcp/test_offline.py` + live Factorio 2.1 round-trip tests in `factorio-mcp/live_tests/test_live_building.py`.
- **Expected PR size:** ~900–1,300 lines net across ~15 files — cleanly under the 2,000-line CI ceiling, with all blueprint Lua logic isolated in `blueprint.lua`.

## Out of scope

- Blueprint books, character-inventory blueprint items, or in-game blueprint library GUI storage (deferred; blueprint strings live in `player` / `session1` ai-memory `layouts/<slug>.md` per consultant 2026-12-23 decision).
- Deconstruction planners, upgrade planners, and `forced` / `superforced` blueprint modes (consultant #96 lock: no force-build / no surprise deconstruction markers).
- Blueprint mirroring/flipping (`flip_horizontal` / `flip_vertical`) on `place_blueprint` — Factorio 2.1 `LuaItemCommon::build_blueprint` exposes no flip parameters or stack flip methods (verified against Factorio 2.1.28 runtime docs; do not invent fields per `#806`). Individual placed entities can still be flipped post-build via `flip`.
- Inventing blueprints from scratch without in-world capture.
- Separate `#93` join-and-watch demo scripts (filed separately after the capability ships).
- Module insertion into revived `item-request-proxy` entities during `build_ghosts` (deferred with `#163` module writes; construction bots still fulfill module requests automatically).

## Factorio 2.1 Lua API & Design Details

All runtime API calls below are verified against <https://lua-api.factorio.com/latest/> (2.1.27 / 2.1.28; dot-call syntax only — never colon-call):

### Shared temp script-inventory helper (`blueprint.lua`)

```lua
local function with_temp_blueprint(fn)
  local inv = game.create_inventory(1)
  local ok, res = pcall(function()
    local stack = inv[1]
    stack.set_stack("blueprint")
    return fn(stack)
  end)
  if inv and inv.valid then
    inv.destroy()
  end
  if not ok then
    error(res, 0)
  end
  return res
end
```

`game.create_inventory(1)` + guaranteed `inv.destroy()` in every exit path ensures zero leaked script inventories and never touches the character's backpack.

### 1. `capture_blueprint` (read-only)

- **Args:**
  - `x1`, `y1`, `x2`, `y2` (required finite numbers): normalized to `min_x <= max_x`, `min_y <= max_y`. Reject degenerate (`max_x <= min_x` or `max_y <= min_y`) or oversized (`(max_x - min_x) * (max_y - min_y) > 4096`) with `bad arguments`.
  - `surface` (optional string, default `"nauvis"`), `force` (optional string, default `"player"`).
  - `include_tiles` (optional boolean, default `false`), `include_modules` (optional boolean, default `true`), `include_station_names` (optional boolean, default `false`).
  - `label` (optional string, trimmed `<= 80` bytes, no apostrophes).
- **FoW & spawn safety:** find-only (**never spawns** the agent character). Check every chunk `(cx, cy)` overlapping `[min_x, max_x] × [min_y, max_y]` with `agent.is_chunk_explored(surface, force, cx, cy)`; if any chunk is unexplored, fail closed with `util.err_result("uncharted")`.
- **Engine calls (`LuaItemCommon` / `LuaItemStack`):**
  - `stack.create_blueprint({ surface = surface, force = force, area = { { min_x, min_y }, { max_x, max_y } }, always_include_tiles = include_tiles, include_entities = true, include_modules = include_modules, include_station_names = include_station_names })`.
  - If `not stack.is_blueprint_setup()`, return `util.err_result("empty blueprint")`.
  - If `label` is non-empty, set `stack.label = label`.
  - `local bp_string = stack.export_stack()`. Reject if `type(bp_string) ~= "string"` or `#bp_string == 0` or `#bp_string > 15872` (`"blueprint too large"`).
- **Summary payload:**
  - `entity_count` (`stack.get_blueprint_entity_count()`), `tile_count` (`#(tiles or {})`), `width`, `height` (tile span of captured entities/tiles), `entities` (`{ [name] = count }`), optional `tiles` (`{ [name] = count }`, omitted if 0), optional `recipes` (sorted unique recipe names from `get_blueprint_entities()`), `cost_to_build` (`{ [item_name] = count }` aggregated from `stack.cost_to_build` under `pcall`), optional `label`, `surface`, and `blueprint_string`.

### 2. `place_blueprint` (write — ghosts only)

- **Args:**
  - `blueprint_string` (required non-empty string): validated in Python **and** Lua (`^0[A-Za-z0-9+/=]+$`, length `<= 15872` bytes — automatically rejects apostrophes, quotes, newlines, and non-base64 payloads).
  - `x`, `y` (required finite numbers): anchor `MapPosition`.
  - `direction` (optional string, default `"north"`): **cardinal only** (`"north"`, `"east"`, `"south"`, `"west"`; reject non-cardinal 16-way directions with `bad arguments`).
  - `surface` (optional string, default `"nauvis"`), `force` (optional string, default `"player"`).
- **Import validation (`LuaItemStack::import_stack`):**
  - `local code = stack.import_stack(bp_string)` returns `int32`: `0` = success with no errors, `-1` = success with errors (e.g. missing modded prototype), `1` = import failed.
  - Reject `code == 1` or `not stack.valid_for_read` with `util.err_result("invalid blueprint string")`.
  - Reject `not stack.is_blueprint` with `util.err_result("not a blueprint")` (blocks blueprint books / deconstruction / upgrade planners in v0).
  - Reject `not stack.is_blueprint_setup()` with `util.err_result("empty blueprint")`.
  - Record `import_warning = true` (sparse) if `code == -1`.
- **FoW & cross-surface ghost placement (`#468`, `#560`):**
  - Does **not** require character `build_distance`, character presence on the target surface, or inventory items (cross-surface map-view ghost stamping).
  - **Headless FoW gate (`#468`):** compute the rotated blueprint bounding box around `(x, y)` from `get_blueprint_entities()` and `get_blueprint_tiles()` and check `agent.is_chunk_explored(surface, force, cx, cy)` on every covered chunk **before** stamping; fail closed with `util.err_result("uncharted")` if any covered chunk is unexplored. Pass `skip_fog_of_war = false` to `build_blueprint` so headless zero-player saves (where `force.is_chunk_charted` stays false) do not silently drop ghosts on explored chunks.
- **Engine stamp (`LuaItemCommon::build_blueprint`):**
  - `local ghosts = stack.build_blueprint({ surface = surface, force = force, position = { x = x, y = y }, direction = direction, build_mode = defines.build_mode.normal, skip_fog_of_war = false })`.
  - **Primary verify path (`#96` Q9):**
    - If `#ghosts > 0`: count `entity_ghosts` (`g.type == "entity-ghost"`), `tile_ghosts` (`g.type == "tile-ghost"`), `total_ghosts = #ghosts`, tally `ghost_counts` (`{ [ghost_name] = count }`), compute world `bbox = { min_x, min_y, max_x, max_y }`, and attach `cost_to_build` from `stack.cost_to_build`. Return `util.ok_result(...)`.
    - If `#ghosts == 0`: inspect the target bbox for non-ghost colliding entities / unbuildable terrain (`surface.can_place_entity` with `defines.build_check_type.ghost_place` or colliding entity lookup). If blocked, return `util.err_result("cannot place blueprint: blocked by <name> at (<bx>,<by>)")` (or `"cannot place blueprint: blocked"` if terrain/water); if every entity already exists identically at target with no collision, return `util.ok_result({ ..., entity_ghosts = 0, tile_ghosts = 0, total_ghosts = 0, already_present = true, cost_to_build = ... })`.

### 3. `build_ghosts` (write — early-game pre-bot hand revival)

- **Args:**
  - `x`, `y` (optional finite numbers, must be provided as a pair; omit both → center on agent character position).
  - `radius` (optional number, default `10`, min `1`, clamped max `16`).
  - `name` (optional string): optional `ghost_name` filter (e.g. revive only `"transport-belt"` ghosts).
  - `surface` (optional string, default `"nauvis"`), `force` (optional string, default `"player"`).
- **Honest revival loop (zero cheat):**
  - Ensure agent character via `agent.ensure_agent_character(surface, agent_force)`. If `character.surface ~= surface`, return `util.err_result("character on different surface")`.
  - Read `inv = character.get_main_inventory()` and `build_distance = character.prototype.build_distance or 0`.
  - Query ghosts via `surface.find_entities_filtered({ force = place_force, type = { "entity-ghost", "tile-ghost" }, position = center, radius = radius })`.
  - Sort deterministically (distance² from character asc, then `x`, `y`, `ghost_name`) and cap revivals at `MAX_BUILD_GHOSTS = 100` per call.
  - For each ghost `g` (skipping invalid or non-matching `args.name`):
    1. **Reach check:** if `util.dist2(character.position, g.position) > build_distance * build_distance`, increment `out_of_range_count` and continue.
    2. **Item cost lookup:** read `proto = g.ghost_prototype` under `pcall`; extract `item_name, item_count` from `proto.items_to_place_this[1]` (with `place.place_item_for_entity(g.ghost_name)` fallback for `entity-ghost`). If unresolvable, increment `blocked_count` and continue.
    3. **Inventory check:** if `not inv or inv.get_item_count(item_name) < item_count`, tally `missing_items[item_name]` and increment `missing_items_count`, then continue (other ghosts with held items still build).
    4. **Spend & revive (`LuaEntity::revive`):**
       - Remove `item_count` of `item_name` from `inv` (verify `removed == item_count`).
       - Call `local collided, revived, _proxy = g.revive({ raise_revive = false, overflow = inv })`.
       - Per Factorio 2.1 `LuaEntity::revive` (`→ array[ItemWithQualityCount]?, LuaEntity?, LuaEntity?`), revival succeeded iff `collided ~= nil` (for both `entity-ghost` and `tile-ghost`; `revived` is non-nil only for `entity-ghost` while `tile-ghost` returns `(collided, nil, nil)` and invalidates `g`).
       - If revival **failed** (`collided == nil`): refund `inv.insert({ name = item_name, count = item_count })`, increment `blocked_count`, and continue.
       - If revival **succeeded**: increment `built_count` (`built_entities` / `built_tiles`), tally `built[gname]`, and if `revived and revived.valid`, vacuum ground piles via `ground_items.collect_in_area(surface, inv, revived.bounding_box)`. **Never call `update_connections()`** (`#732`).
  - Update `storage.agent_character_position`, log `util.flog(...)`, and return:
    `{ ok = true, built_count, built_entities, built_tiles, built?, missing_items_count, missing_items?, out_of_range_count, blocked_count, remaining_ghosts }`.

## Player skills

Ship in the **same implement PR** (how-only, surface-agnostic; no new skill ID or allowlist change needed — `ghost-placement` is already allowlisted in `player/opencode.jsonc` and `qa/opencode.jsonc`):

- **`skill-library/ghost-placement/SKILL.md`**:
  - Update frontmatter `description` and Workflow to retire the stale "no blueprint stamp / not MCP yet (#96)" lines.
  - Document the authentic blueprint workflow: `capture_blueprint` (capture explored box → `0eNr...` string + BOM) → `place_blueprint` (stamp ghosts on charted tiles at `(x, y)` + cardinal `direction`, no reach/items required, `build_mode.normal` collision) → **`build_ghosts`** (pre-bot hand-revival within `build_distance` spending character main inventory; or let construction robots build once unlocked).
  - Keep the critical distinction: ghosts are still **not** finished buildings (`observe` `ghost=false` / `get_milestones` still require real entities).
  - Add error-table rows for `empty blueprint`, `invalid blueprint string`, `not a blueprint`, `blueprint too large`, `cannot place blueprint: …`, and `uncharted`.
- **`skill-library/README.md`**: update the one-line summary for `ghost-placement` to reflect blueprint capture/stamp + `build_ghosts`.

## Steps

1. **Mod (`factorio-api/mod/factogent-api/`):**
   - Create `blueprint.lua` with `with_temp_blueprint`, `capture_blueprint`, `place_blueprint`, and `build_ghosts` following all Factorio 2.1 API, FoW, inventory-spend, refund, and `#732` invariants.
   - Register the three remotes in `control.lua`.
   - Bump `info.json` version (+1 patch from `main` at implement time).
2. **MCP server (`factorio-mcp/`):**
   - Add `BLUEPRINT_ARG_MAX_BYTES = 16384`, `BLUEPRINT_STRING_MAX_BYTES = 15872`, tool schemas, `ACTION_TOOLS` entries, `SERVER_INSTRUCTIONS` summary, and version bump in `mcp_constants.py`.
   - Extend `validate_args_json(args_json, *, max_bytes=ARG_MAX_BYTES)` in `mcp_rcon.py`.
   - Add `place_blueprint` pre-RCON base64/length validation + `recipes` list normalization in `mcp_actions.py`.
   - Add `"place_blueprint"` and `"build_ghosts"` to `ANNOUNCE_TOOLS` and abbreviate `blueprint_string` in `mcp_announce.py`.
3. **Docs, instructions, and skills:**
   - Update `docs/factorio-api.md`, `factorio-mcp/README.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/ghost-placement/SKILL.md`, `skill-library/README.md`.
   - Add `docs/staging-96-blueprints.md` and link it in `docs/memory.md`.
4. **Offline & live tests:**
   - Add offline unit tests + static Lua contract guards in `factorio-mcp/test_offline.py` (schema validation, `readOnlyHint` on `capture_blueprint` only, `ANNOUNCE_TOOLS` parity + `blueprint_string` abbreviation, base64/apostrophe/length rejection before RCON, `ARG_MAX_BYTES` unchanged for other tools, `blueprint.lua` static checks for `create_inventory` + `destroy`, `import_stack` code checks, `defines.build_mode.normal`, `is_chunk_explored`, `build_distance`, `inv.remove`, `revive`, no `update_connections`, and `LIVE_TEST_COUNT` bump).
   - Add live Factorio 2.1 round-trip test(s) in `factorio-mcp/live_tests/test_live_building.py`:
     - Place a small real multi-entity pattern (e.g. `stone-furnace` + `inserter` + `transport-belt` + `assembling-machine-1` with a recipe set via `set_recipe`), call `capture_blueprint` → assert `ok=True`, `blueprint_string` starts with `"0"`, `entity_count == 4`, `recipes` includes the assembler recipe, `cost_to_build` matches.
     - Stamp the captured blueprint at a clear offset with `place_blueprint(..., direction="east")` → assert `ok=True`, `entity_ghosts == 4`, zero real entities created yet, character inventory unchanged.
     - Verify collision rejection: re-stamp over a real blocker → assert `isError=True` (`cannot place blueprint: ...`).
     - Verify `build_ghosts`: seed partial items (e.g. only belts + furnace), call `build_ghosts` within reach → assert partial revival (`built_entities == 2`, `missing_items_count == 2`, items spent from inventory, remaining ghosts still present); then seed remaining items and call `build_ghosts` → assert `remaining_ghosts == 0`, real assembler retains its captured recipe!
     - Verify `place_blueprint` rejects malformed strings (`"not-a-bp"`, apostrophe) and `capture_blueprint` rejects empty/uncharted boxes.
     - Clean up test entities/ghosts.

## Done when

- [ ] **Offline CI green** ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)) — including all new offline schema, transport, announce, trace, and static Lua contract tests, with `LIVE_TEST_COUNT` matching `live_tests/` discovery.
- [ ] `blueprint.lua` cleanly separated as a domain module, no `update_connections()`, temp script inventory always destroyed, `defines.build_mode.normal` only, no invented 2.1 flip fields.
- [ ] `skill-library/ghost-placement/SKILL.md`, `skill-library/README.md`, `player/instructions.md`, `qa/instructions.md`, `docs/factorio-api.md`, `factorio-mcp/README.md`, `docs/staging-96-blueprints.md`, and `docs/memory.md` updated in the same PR.
- [ ] Net PR churn well under 2,000 lines; different-agent PR review Verdict posted.
- [ ] **Live gate (local / LAN Factorio 2.1):** `FACTOGENT_LIVE=1` passes the new blueprint capture → stamp → collision → partial/full `build_ghosts` round-trip test(s) (may be gated on LAN world availability if stopped, per `#910` precedent).

## Risks / open questions

- **Large RCON `SERVERDATA_EXECCOMMAND` payloads:** `rcon_client.py` already reassembles multi-packet >4 KiB responses, and Factorio's RCON server accepts command packets well above 4 KiB; capping `BLUEPRINT_STRING_MAX_BYTES = 15872` keeps payloads safe and bounded while covering full mid-game factory blocks. Confirm exact round-trip behavior in the live test.
- **Blueprint bounding-box FoW check under rotation:** when rotating a blueprint by `east`/`south`/`west` around `(x, y)`, entity offsets rotate 90°/180°/270°. Computing the rotated bbox conservatively (or checking all chunks in the rotated `[min_x, max_x] × [min_y, max_y]`) ensures no ghost ever lands in an unexplored chunk.
- **Reviving `tile-ghost` items (`items_to_place_this`):** confirm in live test that `g.ghost_prototype.items_to_place_this` resolves cleanly for `tile-ghost` (e.g. `stone-path` → `stone-brick`) and that `g.revive({ raise_revive = false, overflow = inv })` returns non-nil `collided` on tile revival in Factorio 2.1.25+.
