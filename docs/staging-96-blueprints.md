# Staging: #96 Blueprint tools — `capture_blueprint` / `place_blueprint` / `build_ghosts`

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/blueprint-tools.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #926 SIGNOFF; implemented per plan)

1. **Blueprint strings live in ai-memory `layouts/`, never the backpack.**
   Consultant decision 2026-12-23: no blueprint books, no character-inventory
   blueprint items, no in-game blueprint library GUI storage in v0.
   `capture_blueprint` returns the native `0eNr...` string + a compact BOM
   summary (`width`/`height`, `entity_count`, `tile_count`, `entities`,
   optional `tiles`/`recipes`/`cost_to_build`, optional `label`) so the
   playing model stores proven factory blocks in `player`/`session1`
   ai-memory `layouts/<slug>.md` alongside RSI ratings. Deconstruction /
   upgrade planners and `forced`/`superforced` modes stay out (consultant
   #96 lock: no force-build, no surprise deconstruction markers).

2. **Ghost-only stamp through a temporary script inventory.**
   `place_blueprint` imports via `game.create_inventory(1)` +
   `set_stack("blueprint")` + `import_stack`, stamps with
   `build_blueprint({build_mode = defines.build_mode.normal,
   skip_fog_of_war = false})`, and **guarantees `inv.destroy()` on every
   exit path** (`with_temp_blueprint` pcall wrapper) — zero leaked script
   inventories, character backpack never touched. `build_mode.normal` is
   the lock: zero free entities, zero force-build. Import ladder:
   `import_stack` code `1` / `!valid_for_read` → `invalid blueprint
   string`; `!is_blueprint` → `not a blueprint` (blocks books / decon /
   upgrade planners in v0); `!is_blueprint_setup()` → `empty blueprint`;
   code `-1` → sparse `import_warning`. `#ghosts == 0` classifies a
   foreign blocker (`cannot place blueprint: blocked by <name> at
   (<bx>,<by>)` / bare `blocked`) vs `already_present` (every site already
   holds an identically-named entity) — the engine reports no collision in
   that case, so the module scans the rotated bbox itself.

3. **Headless FoW gate on the rotated bbox + `skip_fog_of_war=false`
   (#468).** `place_blueprint` requires no character, no `build_distance`,
   no items (cross-surface map-view ghost stamping, #560), so the only
   honest FoW gate is the mod's: every chunk covered by the **rotated**
   blueprint bbox around `(x, y)` must pass `agent.is_chunk_explored`
   (engine charted OR orphan vision bookkeeping) **before** stamping,
   fail-closed `uncharted`. `skip_fog_of_war = false` is deliberate: in
   headless zero-player saves `force.is_chunk_charted` stays false, and
   the engine would silently drop ghosts on chunks it considers
   uncharted — the mod's own explored gate is the authority. Cardinal-only
   `direction` (N/E/S/W; 16-way rejected `bad arguments`) keeps the
   rotation math small and the bbox conservative.

4. **No flip fields — do not invent them (#806 trap class).** Factorio
   2.1 `LuaItemCommon::build_blueprint` exposes **no** flip parameters and
   the stack exposes no flip methods (verified against the 2.1.25/2.1.28
   runtime docs at plan time). `place_blueprint` therefore has no
   `flip_horizontal`/`flip_vertical` args; individual placed entities can
   still be flipped post-build via `flip`. Offline guard asserts the
   negative.

5. **`build_ghosts` = authentic pre-bot hand revival (zero cheat).**
   Within normal character `build_distance`, revive entity/tile ghosts by
   spending **real** character-main items — the programmatic equivalent of
   holding left-click over blueprint ghosts. Item costs resolve from
   `ghost_prototype.items_to_place_this` (with `place.place_item_for_entity`
   fallback for entity-ghosts); missing items are **tallied, not spent**;
   spend happens via `inv.remove` **before** `LuaEntity::revive({
   raise_revive = false, overflow = inv })`, and a failed revival
   (`collided == nil`) refunds. Revived entities get the vanilla
   hand-build vacuum (`ground_items.collect_in_area` over the new
   entity's bounding box — shared remainder rules with `place`, #598).
   **Never `update_connections()` (#732).** Deterministic order
   (distance² asc, then x/y/name), cap `MAX_BUILD_GHOSTS = 100` per call.
   Character must be on the target surface (`character on different
   surface`); module-request-proxy writes stay deferred with #163 (bots
   fulfill module requests automatically once unlocked).

6. **Capture is read-only and find-only.** `capture_blueprint` never
   spawns the agent character (read-tool convention #105/#225): the FoW
   gate is `agent.is_chunk_explored` per overlapping chunk
   (`uncharted` fail-closed), boxes are normalized (min ≤ max) and capped
   (degenerate or >4096 tiles → `bad arguments`), empty capture →
   `empty blueprint`, export over `BLUEPRINT_STRING_MAX_BYTES = 15872` →
   `blueprint too large`. `label` is trimmed, ≤80 bytes, no apostrophes
   (console-safety parity with `map_tag` text).

7. **Transport: one-tool args-cap lift.** `validate_args_json` gains a
   keyword-only `max_bytes` (default `ARG_MAX_BYTES = 4096` unchanged for
   every other tool); only `place_blueprint` passes
   `BLUEPRINT_ARG_MAX_BYTES = 16384`. The blueprint string itself is
   validated in Python (`^0[A-Za-z0-9+/=]+$`, ≤15872 bytes) **before**
   RCON — apostrophes/quotes/newlines/non-base64 never reach the console
   command; the single-quote rejection stays unconditional. Announce:
   `place_blueprint`/`build_ghosts` announce, `capture_blueprint` stays
   silent (read-only); long strings abbreviate to `<bp:N chars>` so
   `x`/`y`/`direction` stay visible within `MESSAGE_MAX = 120`. Empty Lua
   `recipes` list normalizes to `[]` (`_normalize_empty_list_field`).

## Pins

- `factorio-api` mod `0.3.105` → **`0.3.106`** (`info.json`; sequential
  from `main` at implement time — plan text's `.104→.105` predated #919).
- `factorio-mcp` `SERVER_INFO` `0.3.110` → **`0.3.111`**.
- `LIVE_TEST_COUNT` `77` → **`78`** (one blueprint round-trip live test).
- README tool count "Thirty-five tools" → **"Thirty-eight tools"**.

## Live gate

Plan Done-when allows deferral per the #910 precedent when the LAN world
is stopped. This slice ran the gate on a **second Factorio instance**
(separate RCON/game ports + separate cache, coordinator stack untouched);
verbatim results are in the PR body.