# Staging: #914 `place_tiles` — tile rectangle placement

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/place-tiles-tool.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #915 round-2 SIGNOFF; implemented per plan)

1. **One-call tile rectangle placement.** New `place_tiles` MCP tool +
   `factorio-api/mod/factogent-api/place_tiles.lua` domain module place a
   tile-placing **item** (`place_as_tile_result`) across an inclusive
   integer tile rectangle `(x1, y1)..(x2, y2)` (`math.floor`-normalized,
   corners may be reversed) — walkways (1-wide/2-wide/3-wide), rectangular
   pads, landfill, and Space Age ice platforms. `MAX_TILES = 100` hard cap
   (`bad arguments: rectangle exceeds max 100 tiles`). Tiles are a separate
   mechanism from entity `create_entity` (walkways/landfill/platforms are
   `surface.set_tiles` writes), so this is a tool, not a `place` overload.
2. **Legality is enforced in-module — `set_tiles` is a raw setter.** Per
   tile, in order: **forbidden mask** (`pat.condition.layers` →
   `cur.collides_with(layer)` per true layer; 2.1 data: stone-brick/
   concrete carry `water_tile` → blocked on water; landfill carries
   `ground_tile` → blocked on land), **allowed-source membership**
   (non-empty `pat.tile_condition` ⇒ `cur.name` must be listed —
   load-bearing for `foundation` (empty condition layers), `ice-platform`,
   `landfill`), then **truthy `invert` rejected** (`unsupported tile
   condition`; the only data-stage `invert = true` tile item is
   `space-platform-foundation`, out of scope). No ghost-based tile
   validation: the inner tile field is documented entity-ghost-only
   (#806 invented-field trap class) and a bare tile carries no identity —
   a negative static assert pins the absence of both tokens in the module.
3. **Honest mechanics reuse #910 (reuse-not-absorb).** Real
   `build_distance` reach per tile center (`util.dist2`; out-of-range
   tiles blocked, the rectangle still paves reachable ones), real
   inventory budget + `stopped_reason` convention (stop `missing items`
   with `remaining_count`), same-tile skip without spend, atomic commit
   (`inv.remove` verify → `surface.set_tiles(to_place, true)`), replaced
   **minable** tiles refund via `mineable_properties.products`
   (stone-path → stone-brick x1; surplus spills), partial progress +
   fail-closed parity with `place`/`place_line` (all-skipped ok; else
   `err_result(first_reason)`). Reach-gated write — no charted gate
   (place precedent); tile reads fail closed on ungenerated/invalid.
4. **Registration/parity.** `control.lua` pcall-wrapped interface entry
   (#919 reviewer-sanctioned pattern); `TOOLS` + `ACTION_TOOLS` +
   `SERVER_INSTRUCTIONS` in `mcp_constants.py`; `mcp_announce.ANNOUNCE_TOOLS`
   write-tool parity (+ offline assert); generic `call_action_tool`
   dispatch (no `mcp_actions.py`/`server.py` change — payload carries no
   empty-list fields needing decode normalization).
5. **Docs / skills same PR.** `docs/factorio-api.md` row; README tool
   table + count-word advance **"Thirty-four" → "Thirty-five"** (hand-edit;
   lenient guard `assertIn("Thirty", …)` @ test_offline.py); player/qa
   instructions writes lists; skills: `concrete-and-engines` (lay walkways
   with `place_tiles`), `coordinates-and-terrain` (walkways + `landfill`),
   `aquilo-unique-properties` (retire the four stale tile-gap sites; keep
   the still-true "tile item, not entity place" fact), `fluid-pipe-networks`
   one-liner (`landfill` paves former water so pipe runs extend across it;
   fluid identity still only from live `fluidboxes` / `trace_network`).
   How-only, no new skill IDs, no allowlist change.

## Why

- Agents had no MCP tile write: run-speed walkways, water landfill, and
  Aquilo ice platforms stayed human/GUI — the #910 decision page explicitly
  handed tile placement to this SIGNOFF'd slice.
- `surface.set_tiles` validates nothing (raw setter), so the collision-mask
  + source-list gate is the only legality defense; leaving it to the engine
  would silently pave landfill on Aquilo ice / `ice-platform` on Nauvis
  water / `foundation` on grass.
- Reusing #910's reach/inventory/announce machinery keeps one honesty
  contract across write tools (real items, real reach, no cheats).

## Consequences / ops state

- Pins claimed: mod **0.3.103 → 0.3.104** / MCP **0.3.108 → 0.3.109**
  (sequential from post-#919 `main` @ `60e8474`; tags
  `factogent-api-v0.3.104` / `v0.3.109` verified absent pre-push).
- `LIVE_TEST_COUNT` **75 → 76** (read-from-file guard); README
  "Thirty-five" (hand-edit).
- **Live gate deferred** until the LAN world is back (precedent
  #807/#823/#910): `test_place_tiles` in `live_tests/test_live_building.py`
  pins the 2×3 stone-path pave + skip re-run + concrete-upgrade refund +
  non-tile-item reject + concrete-on-water legality reject (discovered
  positions, seed-agnostic; original tiles restored in teardown). Field
  shapes verified against the **runtime-stage** official docs
  (`.cache/factorio-docs/runtime-api.json` 2.1.25 + live 2.1.28 runtime
  pages): `LuaItemPrototype.place_as_tile_result` → `PlaceAsTileResult
  {result :: LuaTilePrototype, condition :: CollisionMask, invert,
  tile_condition :: array[LuaTilePrototype]}` (2.1 changelog: tile_condition
  "returns arrays of LuaPrototypes instead of arrays of strings"),
  `LuaTilePrototype.mineable_properties {minable :: boolean, products ::
  array[Product]}`, `LuaTile.collides_with(layer)`. The **data stage**
  uses different names (`ItemPrototype.place_as_tile` with `TileID`
  strings; `TilePrototype.minable :: MinableProperties{result/results/
  count}`) — those are not the runtime accessors; shipped precedents:
  `move_speed_modifiers.lua` (`iproto.place_as_tile_result`),
  `prototype_stats.lua` / `mine.lua` (`mineable_properties.minable` /
  `.products`). Review #921 findings 1–4 conflated the two stages; the
  offline guard now bans the data-stage accessor in module code. The
  plan's live-verify hedge stays appropriate.
- Ops: restart Factorio for mod 0.3.104 **and** fresh MCP for 0.3.109;
  QA runs `test_place_tiles` at world restart.