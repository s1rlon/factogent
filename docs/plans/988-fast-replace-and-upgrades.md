# Plan: Support engine `fast_replace` in `place` and queued upgrades in `build_ghosts`

**GitHub issue:** #988 (also unblocks #414; resolves #994)
**After merge:** #990 @ `67ab28b`

## Goal

Let agents upgrade belts, assemblers, furnaces, chests, inserters, splitters, and undergrounds **in place** without spilling belt items or losing recipes/inventories, using Factorio 2.1.28's native engine APIs:
1. Optional `fast_replace: boolean` (default `false`) on `place` (using `surface.can_fast_replace` + `surface.create_entity{..., fast_replace=true}` with exact inventory spend/rollback/refund and zero item loss or duplication).
2. Queued upgrade fulfillment inside `build_ghosts` (`blueprint.lua` + small helper if needed) using `ent.to_be_upgraded()`, `ent.get_upgrade_target()`, `ent.underground_belt_neighbour`, and positional `ent.apply_upgrade(nil, inv)` so pre-bot agents can also execute upgrades marked by blueprints or upgrade planners.
3. Activate and allowlist the parameterized `skill-library/fast-replace/SKILL.md` how-skill (#414).

## In scope

- **`factorio-api/mod/factogent-api/place.lua`:**
  - Accept optional `args.fast_replace` (`boolean`, default `false`; reject non-boolean non-nil with `bad arguments`).
  - When `fast_replace` is `false` (default): preserve existing `place.run` behavior completely unchanged.
  - When `fast_replace` is `true`:
    1. Check `surface.can_fast_replace({ name = ename, position = pos, direction = direction, force = place_force })`.
       - If `can_fast_replace` is `true`: snapshot pre-existing player-force entity (if any) at `pos` (`old_ent.valid`, `old_ent.name`, `place_item_for_entity(old_ent.name)`), remove `item_count` of `item_name` from `inv` (fail closed `missing items` if short, restoring partial removal if any), then call:
         ```lua
         local entity = surface.create_entity({
           name = ename,
           position = pos,
           direction = direction,
           force = place_force,
           fast_replace = true,
           spill = true,
         })
         ```
         - **Fail-closed rollback on `entity == nil`:** immediately refund `inv.insert({ name = item_name, count = item_count })` and return `util.err_result(place_cannot_place.place_error(surface, ename, pos, direction_name, character))` — identical rollback to empty-tile `place` so a failed fast-replace never loses the spent item.
         - **Item return & conservation (`spill = true`):** because our orphan character is not a `LuaPlayer` (`player = nil`), `spill = false` **deletes** fast-replace overflow/replaced items; `spill = true` drops replaced/overflow items as `item-on-ground` so `ground_items.collect_in_area(surface, inv, expanded_box)` vacuums them cleanly into `inv`. (During implementation, live-verify whether passing `character = character` on `create_entity` is supported and whether `spill = true` drops the replaced building item itself or only overflow contents: refund `old_item_name` × `old_item_count` explicitly ONLY if the engine did not already deposit/spill it, pinning exact item conservation in the live test with zero double-refund and zero leftover ground piles.)
       - If `can_fast_replace` is `false`: fall back cleanly to normal empty-tile `surface.can_place_entity(...)` (so `fast_replace=true` works seamlessly on mixed empty + existing tiles, or returns the standard `place_cannot_place.place_error` when blocked by an incompatible entity/terrain).
    2. Include sparse `fast_replaced = true` (and `replaced_name = old_name` when an existing entity was replaced) on the `place` success payload.
- **`factorio-api/mod/factogent-api/blueprint.lua` (`build_ghosts`, optionally factoring the upgrade pass into a small helper module such as `upgrade_apply.lua` to keep 797-line `blueprint.lua` compact):**
  - After the existing ghost-revival pass (still sharing the `MAX_BUILD_GHOSTS` budget / remaining slots so total work per call stays bounded), scan player-force entities in `(center, radius)` for entities where `ent.to_be_upgraded()` is `true` (guarded by `pcall`).
  - For each candidate entity in the scan list:
    1. **Skip invalidated / already-upgraded entities:** re-check `ent.valid` and `ent.to_be_upgraded()` (under `pcall`); skip immediately if false (e.g. a paired underground belt whose partner was already upgraded and destroyed earlier in the same pass).
    2. Enforce `build_distance` reach gate (increment `out_of_range_count` when out of reach).
    3. Read `local target_proto, target_quality = ent.get_upgrade_target()` (dot-called, under `pcall`), filter against optional `name_filter` (`target_proto.name`), and resolve single-entity item cost via `target_proto.items_to_place_this` (fallback `place.place_item_for_entity(target_proto.name)`).
    4. **Compute `needed_count` (check only — do not remove yet):** for `ent.type == "underground-belt"`, read `ent.underground_belt_neighbour` under `pcall` (`LuaEntity` has **no** `neighbours` attribute, and `belt_neighbours` excludes the paired underground end). Set `is_paired_ug = (ug_partner ~= nil and ug_partner.valid and pcall_ok_to_be_upgraded)` and `needed_count = (is_paired_ug and 2 or 1) * item_count` (since `apply_upgrade` upgrades both ends atomically and returns `(upgraded_1, upgraded_2)`).
    5. **Single spend + apply:** verify `inv.get_item_count(...) >= needed_count` (else record in `missing_items` and continue), remove `needed_count` **once** (respecting `target_quality.name` when non-normal; rollback partial removal if `< needed_count`), then call positional **`ent.apply_upgrade(nil, inv)`** (`override_target = nil`, `buffer = inv` — verified in 2.1.28 `runtime-api.json`: `takes_table: false`, deposits leftover items straight into `inv`).
    6. **Rollback on failure:** if `upgraded_1 == nil`, refund the exact `needed_count` that was removed to `inv` and increment `blocked_count`.
    7. **Success reconciliation:** if `is_paired_ug` and `upgraded_2 == nil`, refund `item_count` (the unused second item); refund old building item(s) (`1` or `2` matching how many ends were upgraded) only if `apply_upgrade(nil, inv)` did not already deposit them into `buffer` (live-verified for exact conservation); increment `upgraded_count` (and `built_count`, `upgraded[target_name]`); and vacuum any ground piles under `upgraded_1.bounding_box` (and `upgraded_2.bounding_box` if present).
  - Add sparse `upgraded_count`, `upgraded` (map of `target_name -> count`), and `remaining_upgrades` to `build_ghosts`'s return payload (preserving all existing ghost-revival fields for full backward compatibility).
- **Version pins (re-read `origin/main` at implement time):**
  - `factorio-api/mod/factogent-api/info.json`: `0.3.114` → **`0.3.115`**.
  - `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]`: `0.3.121` → **`0.3.122`**.
- **MCP schema & docs sync:**
  - `factorio-mcp/mcp_constants.py`: add optional `fast_replace` boolean property to `place` inputSchema + update `place`, `build_ghosts`, and `SERVER_INSTRUCTIONS` descriptions.
  - `docs/factorio-api.md` and `factorio-mcp/README.md`: document `place(fast_replace=true)` and `build_ghosts` queued-upgrade fulfillment (`to_be_upgraded` / `apply_upgrade`).
- **Tests:**
  - `factorio-mcp/test_offline.py`: static guards asserting `place.lua` validates `fast_replace`, calls `surface.can_fast_replace`, passes `fast_replace = true, spill = true` to `surface.create_entity`, rolls back `inv.insert` on `entity == nil`, and the upgrade pass calls `to_be_upgraded()`, `get_upgrade_target()`, `underground_belt_neighbour` (not nonexistent `ent.neighbours`), and positional `apply_upgrade(nil, inv)`; schema assertion for `place.inputSchema.properties.fast_replace`; allowlist assertion for `fast-replace` in `player/opencode.jsonc`.
  - `factorio-mcp/live_tests/test_live_production.py` (or `test_live_blueprints.py`, bumping `LIVE_TEST_COUNT` from **83** if adding new test methods): live tests verifying:
    1. `place(fast_replace=true)` upgrades `assembling-machine-1` (with an active recipe + input items) → `assembling-machine-2` in place, preserving the recipe/inventories, deducting 1 `assembling-machine-2`, returning 1 `assembling-machine-1` to `inv`, and leaving **zero** `item-on-ground` spills.
    2. `place(fast_replace=true)` upgrades `transport-belt` → `fast-transport-belt` in place.
    3. **Queued upgrade fixture path:** use test-only RCON `_rcon_exec` to mark an `assembling-machine-1` via `ent.order_upgrade({ target = "assembling-machine-2", force = "player" })` (`takes_table: true`, since there is no MCP `order_upgrade` tool), then call MCP `build_ghosts` and verify `apply_upgrade(nil, inv)` fulfills the upgrade in place preserving the recipe, with exact inventory conservation (`-1` target, `+1` old, 0 spills).
    4. **Underground-belt pair conservation:** mark a connected `underground-belt` pair via RCON `order_upgrade({ target = "fast-underground-belt", force = "player" })`, call MCP `build_ghosts`, and verify both ends upgrade atomically with exact conservation (`-2` `fast-underground-belt`, `+2` `underground-belt`, 0 spills, partner skipped cleanly without double-spend).
- **Reviewable PR size:** ~300–420 lines net across ~11–12 files (mod Lua, MCP constants/docs, skill/allowlist, offline + live tests); well under the 2,000-line CI churn gate.

## Out of scope

- Adding `fast_replace` to `place_line` (keep this slice focused on single-entity `place` + `build_ghosts`; `place_line` fast-replace can be a small follow-up if needed).
- Adding an `order_upgrade` / upgrade-planner MCP tool (deferred to blueprints v2 / #928; this slice makes `build_ghosts` fulfill any queued upgrade in place).
- Changing `place_blueprint` from `defines.build_mode.normal` to `forced`/`superforced` (keep `place_blueprint` strictly ghost-only / non-destructive).
- Any `run-monitor` changes.

## Player skills

Activate the deferred `fast-replace` skill (#414) in the **same** implement PR, covering all four #414 shared mechanics in one parameterized, surface-agnostic, how-only skill:
- **`skill-library/fast-replace/SKILL.md`:** replace the deferred stub with a concise procedure covering:
  - Compatible-tier upgrades via `place` with `fast_replace: true` (belts, undergrounds, splitters, inserters, chests, furnaces, assemblers; preserves recipes/inventories/belt items; returns replaced item to character main).
  - Same-entity direction change via `place(fast_replace=true)` where the engine allows (complementing `rotate`).
  - Belt ↔ splitter and belt ↔ underground replacement via `place(fast_replace=true)` where the engine allows.
  - Pre-bot fulfillment of queued upgrades via `build_ghosts` (and noting construction bots handle them automatically once roboports are online).
  - MCP errors (`missing items`, `out of range`, `cannot place` for incompatible footprints).
- **`player/opencode.jsonc`:** add `{ "action": "skill", "resource": "fast-replace", "effect": "allow" }` (`qa/opencode.jsonc` already allows `skill: "*"`).
- **`skill-library/README.md` & `player/instructions.md`:** move `fast-replace` from deferred stub to active how-skill in the README table and remove the "Deferred stub `fast-replace` ... not allowlisted" sentence in `player/instructions.md`.

## Engine / API facts

Verified directly against official Factorio **2.1.28** `runtime-api.json` (<https://lua-api.factorio.com/latest/runtime-api.json>):
- **`LuaSurface.can_fast_replace{name, position, direction?, force?}`** → `boolean` (dot-called table param).
- **`LuaSurface.create_entity{..., fast_replace=true, spill=true}`** → `LuaEntity?`:
  - `spill` (default `true`): *"If false while `fast_replace` is true and `player` is nil any items from fast-replacing will be deleted instead of dropped on the ground."* Since our orphan character is not a `LuaPlayer` (`player = nil`), we use `spill = true` + `ground_items.collect_in_area` (and optionally live-check `character` param) to guarantee zero item deletion and zero leftover ground piles.
- **`LuaEntity.underground_belt_neighbour`** (`LuaEntity?`, read-only): the paired underground belt end (`LuaEntity` has **no** `neighbours` attribute, and `belt_neighbours` explicitly excludes the paired underground end). Guard with `pcall`.
- **`LuaEntity.to_be_upgraded()`** → `boolean` (dot-called, 0 args).
- **`LuaEntity.get_upgrade_target()`** → `(LuaEntityPrototype?, LuaQualityPrototype?)` (dot-called, 0 args; `target_quality.name` inherited from `LuaPrototypeBase`).
- **`LuaEntity.order_upgrade{target, force, player?, undo_index?}`** → `boolean` (table param; used in live-test RCON fixture only).
- **`LuaEntity.apply_upgrade(override_target?, buffer?)`** → `(LuaEntity?, LuaEntity?)` (**positional args**, `takes_table: false`, dot-called):
  - Parameter 1 (`order: 0`): `override_target :: EntityWithQualityID?` (pass `nil` to use the entity's queued upgrade target).
  - Parameter 2 (`order: 1`): `buffer :: LuaInventory?` (*"If provided - any items left over from the upgrade are put into this inventory"* — pass `character.get_main_inventory()`).
  - Returns `(upgraded_1, upgraded_2)` where `upgraded_2` is the paired underground belt end when upgrading an underground belt.

## Steps

1. In `factorio-api/mod/factogent-api/place.lua`, add optional `fast_replace` boolean support using `surface.can_fast_replace`, `surface.create_entity{..., fast_replace=true, spill=true}`, fail-closed `inv.insert` rollback on `entity == nil`, and `ground_items.collect_in_area` (verifying exact item conservation against live Factorio so replaced building items are neither lost nor double-refunded), emitting sparse `fast_replaced` / `replaced_name`.
2. In `factorio-api/mod/factogent-api/blueprint.lua` (`build_ghosts`, factoring a small helper module such as `upgrade_apply.lua` if appropriate), add the bounded `to_be_upgraded()` pass using `get_upgrade_target()`, `underground_belt_neighbour` for underground-belt pair cost, and positional `ent.apply_upgrade(nil, inv)` with reach/inventory checks, rollback on nil, and sparse `upgraded_count` / `upgraded` / `remaining_upgrades` return fields.
3. Bump `factorio-api/mod/factogent-api/info.json` (`0.3.114` → `0.3.115`) and `factorio-mcp/mcp_constants.py` `SERVER_INFO["version"]` (`0.3.121` → `0.3.122`), updating `place`, `build_ghosts`, and `SERVER_INSTRUCTIONS`.
4. Activate `skill-library/fast-replace/SKILL.md` (covering compatible-tier upgrades, same-entity direction change, belt↔splitter, belt↔underground, and queued `build_ghosts`), add `fast-replace` to `player/opencode.jsonc`, and sync `skill-library/README.md`, `player/instructions.md`, `docs/factorio-api.md`, and `factorio-mcp/README.md`.
5. Add offline static guards in `factorio-mcp/test_offline.py` and live conservation/preservation tests in `factorio-mcp/live_tests/` (bumping `LIVE_TEST_COUNT` from 83 if adding methods): assembler-1→2 recipe preservation, belt upgrade, and RCON `ent.order_upgrade{target=..., force="player"}` → MCP `build_ghosts`.
6. Verify Offline CI is green (`.github/workflows/ci.yml`) and run live tests against local/in-VM Factorio.

## Done when

- [ ] `place(fast_replace=true)` upgrades compatible entities in place using `surface.can_fast_replace` + `surface.create_entity{fast_replace=true, spill=true}` with fail-closed rollback on `entity == nil`, exact inventory conservation (`-1` new, `+1` old, 0 lost items, 0 ground spills), and recipe/inventory preservation.
- [ ] `build_ghosts` fulfills in-reach `to_be_upgraded()` entities via `get_upgrade_target()`, `underground_belt_neighbour` pair accounting, and positional `ent.apply_upgrade(nil, inv)` with exact inventory conservation.
- [ ] `info.json` bumped `0.3.114` → `0.3.115` and `SERVER_INFO["version"]` bumped `0.3.121` → `0.3.122`.
- [ ] `skill-library/fast-replace/SKILL.md` is active (covering tier upgrades, direction change, belt↔splitter, belt↔underground, and `build_ghosts`), `fast-replace` is allowlisted in `player/opencode.jsonc`, and `skill-library/README.md`, `player/instructions.md`, `docs/factorio-api.md`, and `factorio-mcp/README.md` are in sync.
- [ ] Offline CI green (`.github/workflows/ci.yml`).
- [ ] Live gate (local LAN/in-VM Factorio): live tests pass for assembler-1→2 fast-replace, belt fast-replace, and RCON `order_upgrade` → MCP `build_ghosts`, asserting exact item counts and zero leftover `item-on-ground`.

## Risks / open questions

- **Exact `spill=true` / `apply_upgrade(nil, inv)` item-return behavior:** Factorio 2.1.28's `runtime-api.json` confirms `spill=true` drops fast-replace items on the ground (when `player=nil`) and `apply_upgrade(nil, inv)` puts leftover items in `buffer`, but the exact boundary of whether the replaced entity's own `items_to_place_this` is included in `spill` / `buffer` (and whether `create_entity`'s `character` param behaves identically on our orphan character) must be corroborated in the live test during implementation so we neither drop nor double-refund the replaced building item.
- **Full character main inventory:** If `inv` is full when collecting spilled/refunded items, leftover items remain on the ground (`pickup_items` recovers them) rather than being silently deleted — strictly safer than `spill=false`.
- **Mod reload reminder:** Because mod Lua changes (`0.3.115`), restart/sync the Factorio server after merge.

## Durable decision (for PM backport to `decisions/`)

- **Decision:** Add optional `fast_replace: boolean` to `place` (using `surface.can_fast_replace` + `create_entity{fast_replace=true, spill=true}`) and extend `build_ghosts` to fulfill `to_be_upgraded()` entities via positional `ent.apply_upgrade(nil, inv)`, rather than minting a separate `fast_replace` MCP tool.
- **Why:** Keeps the MCP surface small, matches Factorio's own click-to-replace and ghost/upgrade-revival model, unblocks #414 (`fast-replace` skill), and lets pre-bot agents upgrade tiers cleanly without spilling belts or resetting machine recipes.
- **Consequences:** In-place tier/direction/belt-splitter-underground replacements work directly via `place(fast_replace=true)` and queued blueprint/planner upgrades work via `build_ghosts`, with zero item deletion and full recipe/inventory preservation.
