# Plan: Expose live effective character stats on `get_state.agent` via `prototype_stats.lua`

**GitHub issue:** [#805](https://github.com/s1rlon/factogent/issues/805)
**After merge:** [#803](https://github.com/s1rlon/factogent/pull/803) @ `d0fc3c3` on `main` (mod **0.3.90** / MCP **0.3.95**)

> **Queue note:** `P3, parallel`. Reuses [`factorio-api/mod/factogent-api/prototype_stats.lua`](../../factorio-api/mod/factogent-api/prototype_stats.lua) (shipped in `#728`; `#893` added mining-metadata helpers to the same file — different functions). Independent of the `#800` / `#802` / `#873` / `#882` / `#891` / `#893` slices — no overlap with character stats.

## Goal

Give the player agent live, modifier-aware character stats on `get_state.agent.stats` without adding a new MCP tool (saving ~80–120 tokens/turn of tool schema and ensuring agents always see up-to-date numbers on routine `get_state` polls):

- **`mining_speed`** — effective hand-mining speed (`0.5` base, `1.0` after Steel Axe, etc.)
- **`crafting_speed`** — effective hand-crafting speed (`1.0` base + character/force modifiers)
- **`running_speed_tiles_per_sec`** — effective movement speed in tiles/sec (`9.0` base on grass, updating live with exoskeletons, current tile `walking_speed_modifier`, and stickers/modifiers)
- **`reach_distance`** — effective interact/build reach distance (`10` base + modifiers)
- **`resource_reach_distance`** — effective resource-mining reach distance (`2.7` base + modifiers)

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`d0fc3c3`)

| Surface | Today |
|---|---|
| [`control.lua`](../../factorio-api/mod/factogent-api/control.lua) | `get_state` (lines 80–99) builds `payload.agent` (`unit_number`, `position`, `inventory`, `crafting_queue`, `mining`, `moving`, optional `last_error`) only when the character already exists (never spawns). No character speed or reach fields. |
| [`prototype_stats.lua`](../../factorio-api/mod/factogent-api/prototype_stats.lua) | Pure `pcall`-guarded prototype stat builders (`machine_stats`, `module_stats`, plus `#893`'s `resource_mining_for_entity` / `resource_mining_for_item` mining-metadata helpers) with `read(fn)`, `positive(value)`, and `TICKS_PER_SECOND = 60`. |
| [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) | `get_item(name="character")` returns `unknown item` (`character` is an entity prototype, not an item). |

## Contract

### 1. Shared helper in `factorio-api/mod/factogent-api/prototype_stats.lua`

Add **`prototype_stats.character_stats(character, force)`**:
- Pure, read-only, never spawns a character, returns `nil` if `not character` or `not character.valid` or no fields can be read.
- Every `LuaObject` property read goes through the existing `read(function() ... end)` (`pcall` closure wrapper — never unguarded userdata indexing or colon calls).
- Computes and emits a compact sparse table:
  1. **`mining_speed`:**
     - Base from `character.prototype.mining_speed` (positive number; vanilla `0.5`).
     - Modifiers: `char_mod = character.character_mining_speed_modifier or 0` + `force_mod = force and force.manual_mining_speed_modifier or 0` (numeric, guarded by `read`).
     - `effective = base * (1 + char_mod + force_mod)`; emit when `> 0`.
  2. **`crafting_speed`:**
     - Base `1.0` (or `character.prototype.crafting_speed` if present and positive, falling back to `1.0`).
     - Modifiers: `char_mod = character.character_crafting_speed_modifier or 0` + `force_mod = force and force.manual_crafting_speed_modifier or 0`.
     - `effective = base * (1 + char_mod + force_mod)`; emit when `> 0`.
  3. **`running_speed_tiles_per_sec`:**
     - Prefer live `character.character_running_speed` (tiles/tick, includes exoskeletons, current tile `walking_speed_modifier`, stickers, and character/force modifiers); fall back to `character.prototype.running_speed` if nil/absent.
     - Multiply by `TICKS_PER_SECOND` (`60`) and round cleanly (e.g., to 3 decimal places or raw float — avoid ugly binary noise if helpful, or keep exact float matching `belt_items_per_sec` / `pumping_speed_per_sec` in `prototype_stats.lua`).
  4. **`reach_distance`:**
     - Prefer live `character.reach_distance` (positive number); fall back to `character.prototype.reach_distance`.
  5. **`resource_reach_distance`:**
     - Prefer live `character.resource_reach_distance` (positive number); fall back to `character.prototype.reach_resource_distance` (note prototype field spelling vs runtime spelling, already documented in `factorio-mcp/mcp_constants.py:12`).
- **Modifier stacking is a live-probe gate, not a documented fact:** the composition above assumes character + force modifiers stack additively (`1 + char_mod + force_mod`). The official 2.1 runtime-api / prototype-api refs do **not** document additive-vs-multiplicative stacking of `character_*_speed_modifier` with `LuaForce.manual_*_speed_modifier` — verify with a live probe (apply a known modifier, compare effective values) in `test_live.py` **before** documenting the formula in `factorio-mcp/README.md` / `docs/factorio-api.md`. Never write stacking semantics from memory (see Risks).

### 2. Wire into `get_state` (`factorio-api/mod/factogent-api/control.lua`)

- Require `prototype_stats` in `control.lua`.
- Inside `get_state` (`control.lua:80-99`), when `character and character.valid`:
  ```lua
  local stats = prototype_stats.character_stats(character, force)
  if stats ~= nil then
    agent_payload.stats = stats
  end
  ```
- **No-spawn invariant preserved:** when the agent character has not been spawned yet, `payload.agent` remains absent — `get_state` still never spawns the character.
- **No new MCP tool or argument changes.**

### 3. Version pins

- Bump `factorio-api/mod/factogent-api/info.json` patch version sequentially from `main` at implement time.
- Bump `factorio-mcp/mcp_constants.py` `SERVER_INFO` patch version sequentially from `main` at implement time and mention `agent.stats` (`mining_speed`, `crafting_speed`, `running_speed_tiles_per_sec`, `reach_distance`, `resource_reach_distance`) concisely in the `get_state` tool description.

## Scope

### In scope
- `factorio-api/mod/factogent-api/prototype_stats.lua` — add `prototype_stats.character_stats(character, force)`.
- `factorio-api/mod/factogent-api/control.lua` — require `prototype_stats` and attach `agent_payload.stats` in `get_state`.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py` — sequential `SERVER_INFO` bump + concise `get_state` description update.
- `factorio-mcp/README.md` and `docs/factorio-api.md` — document `get_state.agent.stats` fields and units; document modifier stacking only after live verification (see Risks).
- `docs/staging-character-stats-on-get-state.md` + `docs/memory.md` — stage cloud decision/fact for PM backport into `ai-memory`.
- `factorio-mcp/test_offline.py` — static/contract guards for `prototype_stats.character_stats`, `pcall`-guarded reads, and `control.lua` wiring into `get_state.agent.stats`.
- `factorio-mcp/test_live.py` — live Factorio 2.1 verification (see Acceptance).

### Out of scope
- New `get_character_stats` MCP tool (explicitly rejected to keep tool schema lean and surface stats automatically on `get_state`).
- Full character equipment/armor grid or health/combat dump (belongs on `get_entity` `#771` if ever needed).
- Spawning the character inside `get_state`.

## Player skills

- `skill-library/coordinates-and-terrain/SKILL.md` — short how-only, surface-agnostic update: live `get_state.agent.stats` reports effective `running_speed_tiles_per_sec`, `reach_distance`, `resource_reach_distance`, `mining_speed`, and `crafting_speed`, so the thumb rules (≈9 tiles/s, ≈10, ≈2.7) can be replaced by live values when modifiers/tiles/exoskeletons change. Ships in the **same** implement PR.
- No other skill hardcodes the old `get_state.agent` shape — the new `stats` field is sparse/additive; other skills' ≈9/≈10/≈2.7 thumb rules live in `coordinates-and-terrain` (updated here) or cite it, so nothing breaks.

## Acceptance & Verification

1. **Offline tests:** offline CI suite passes, verifying `prototype_stats.character_stats` exists with `pcall`-guarded reads, `control.lua` wires `agent_payload.stats`, and `info.json` / `SERVER_INFO` version bumps are consistent.
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - After character exists (e.g. after `get_inventory` or `move`), `get_state()` returns `agent.stats` with:
     - `mining_speed` ≈ `0.5` (base vanilla, positive number)
     - `crafting_speed` ≈ `1.0` (base vanilla, positive number)
     - `running_speed_tiles_per_sec` > `0` (≈ `9.0` on grass; verify live `character.character_running_speed` works on an unattached character entity!)
     - `reach_distance` ≈ `10`
     - `resource_reach_distance` ≈ `2.7`
   - Verify `get_state()` before character spawn still does not spawn the character.

## Risks & Notes

- **Unattached character entity properties in Factorio 2.1:** our agent character is an unattached `LuaEntity` (not bound to a connected `LuaPlayer`). Verify in `test_live.py` that `character.character_running_speed`, `character.character_mining_speed_modifier`, `character.character_crafting_speed_modifier`, `character.reach_distance`, and `character.resource_reach_distance` all read cleanly on an unattached `LuaEntity` in Factorio 2.1 (all reads are `pcall`-guarded with prototype fallbacks so absent properties never raise). Watch for sentinel values on the orphan character (e.g. `reach_distance` reading as max-uint) — the live ≈10 / ≈2.7 expectations in Acceptance are the real gate, not field presence.
- **Modifier stacking semantics undocumented (hypothesis — verify live before documenting):** additive-vs-multiplicative stacking of `character_*_speed_modifier` with `LuaForce.manual_*_speed_modifier` is not stated in the official 2.1 API refs. The `1 + char_mod + force_mod` composition in §1 is a hypothesis — confirm it with a live probe in `test_live.py` first; only then document it in `factorio-mcp/README.md` / `docs/factorio-api.md`. Never write stacking claims from memory (repo rule: never accept API shapes from memory).
- **Expected diff size:** ~160–280 lines net — small, focused PR well under the 1,000-line CI gate.
