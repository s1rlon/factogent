# Plan: Live `drop_target`, `pickup_target`, and belt/pipe neighbours on `observe` and `place`/`rotate`/`flip`

**GitHub issue:** [#732](https://github.com/s1rlon/factogent/issues/732)  
**After merge:** [#726](https://github.com/s1rlon/factogent/pull/726) @ `5169b05` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff. Foundation dependency: [#66](https://github.com/s1rlon/factogent/issues/66) (`active-plan`, PR [#741](https://github.com/s1rlon/factogent/pull/741)) establishes 3-tier `agent.chunk_visibility`; live link fields below (`drop_target`, `drop_target_kind`, `pickup_target`, `belt_neighbours`, fluid `conn.target`) are emitted only on `"visible"` chunks and omitted when `visibility == "charted"`.)

## Goal

Eliminate mental bounding-box coordinate math for "is this miner/inserter/belt/pipe actually connected?" by enriching live `observe` detail rows with engine-computed target/neighbour links (`drop_target`, `pickup_target`, `belt_neighbours`, and fluidbox connection `target`) and returning the placed/reoriented entity's `unit_number`, snapped world bounds, and live port/target fields directly from `place`, `rotate`, and `flip`. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`5169b05`)

| Surface | Today |
|---|---|
| [`observe_entity_detail.lua`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | Emits `direction`, `mirroring`, `drop_position` (drills/inserters), `pickup_position` (inserters), `fluidboxes[].connections[]` (`position`, `target_position`, `flow_direction`), `tile_width`/`tile_height`, `collision_box`/`selection_box`, `belt_contents` — **no** `drop_target`, `pickup_target`, `belt_neighbours`, or fluidbox `conn.target`. |
| [`place.lua`](../../factorio-api/mod/factogent-api/place.lua) | Returns `{name, position, direction, inventory}` only — omits `unit_number`, world `bounding_box`, and live ports/targets, forcing a follow-up `observe` call after every placement. |
| [`rotate_flip.lua`](../../factorio-api/mod/factogent-api/rotate_flip.lua) | `success_payload` returns `{name, position, unit_number, direction, mirroring}` only — omits updated `drop_position`/`pickup_position`/`drop_target`/`pickup_target`/`fluidboxes`. |
| [`world-state/models.py`](../../world-state/models.py) & [`parse.py`](../../world-state/parse.py) | `EntityRef` and `FluidBoxConnectionRef` do not yet parse `unit_number`, `drop_target`, `pickup_target`, `belt_neighbours`, or fluid connection `target`. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs):

- **`LuaEntity.drop_target`** (`classes/LuaEntity.html`): `:: RW LuaEntity?` — *"The entity this entity is putting its items into, if any"* (applies to `inserter` and `mining-drill`). Guarded with `pcall` (strict userdata indexing).
- **`LuaEntity.pickup_target`** (`classes/LuaEntity.html`): `:: RW LuaEntity?` — *"Where the inserter will pick up items from"* (applies to `inserter`). Guarded with `pcall`.
- **`LuaEntity.belt_neighbours`** (`classes/LuaEntity.html`): `:: R table` with `{inputs :: array[LuaEntity], outputs :: array[LuaEntity]}` on belt-connectable entities (`transport-belt`, `underground-belt`, `splitter`, loaders). Guarded with `pcall`.
- **`PipeConnection.target`** (`concepts/PipeConnection.html`, returned by `LuaEntity::get_fluid_box_pipe_connections(index)`): **`target :: LuaEntity?`** — *"The connected fluidbox, if any."* (In Factorio 2.1, `conn.target` is directly a `LuaEntity?`, **not** a `LuaFluidBox` with `.owner`; also exposes `target_fluidbox_index :: uint32?`.)
- **`LuaEntity.bounding_box`** (`classes/LuaEntity.html`): `:: R BoundingBox` (`{left_top = {x, y}, right_bottom = {x, y}}` in world coordinates).

## Contract (binding)

### 1. Compact entity link reference (`EntityLinkRef`)

Every live entity reference emitted in `drop_target`, `pickup_target`, `belt_neighbours.inputs[]`, `belt_neighbours.outputs[]`, and `fluidboxes[].connections[].target` uses the same compact shape:

```json
{
  "unit_number": 42,
  "name": "stone-furnace",
  "position": {"x": 12.0, "y": -4.0}
}
```

- `unit_number`: integer when `target.unit_number` is a number (omit if nil, e.g. entities without unit numbers).
- `name`: `target.name` string.
- `position`: `{x, y}` from `target.position`.
- Only emit if `target` is valid (`target.valid == true`).

### 2. `observe` detail row enrichment (`observe_entity_detail.lua`)

All new fields are **sparse** (omit on non-applicable entity types and on ghosts):

| Field | Applies to (live, non-ghost) | Rule |
|---|---|---|
| `drop_target` | `mining-drill`, `inserter` | `EntityLinkRef` when `ent.drop_target` is a valid `LuaEntity`; omit when `nil`. |
| `drop_target_kind` | `mining-drill`, `inserter` | `"entity"` when `drop_target` is present; `"ground"` when `drop_position` is present and `ent.drop_target == nil` (makes ground-spill explicit so agents never confuse missing key with "not a drill"). |
| `pickup_target` | `inserter` | `EntityLinkRef` when `ent.pickup_target` is a valid `LuaEntity`; omit when `nil`. |
| `belt_neighbours` | belt-family (`transport-belt`, `underground-belt`, `splitter`, loaders) | `{inputs: [EntityLinkRef, ...], outputs: [EntityLinkRef, ...]}` when `pcall` on `ent.belt_neighbours` succeeds. **Lua empty-array note:** keep empty arrays serializing cleanly (or omit empty `inputs`/`outputs` vs normalize in Python — match repo convention; note open #592 for Lua `{}` vs `[]`, so prefer omitting empty sub-keys or using `helpers.table_to_json` safe array handling documented in the PR). |
| `fluidboxes[].connections[].target` | any entity with fluidboxes | `EntityLinkRef` when `conn.target` is a valid `LuaEntity`; omit when unconnected. |

- **`observe_counts`**: unchanged (no new per-entity links).
- **Ghosts**: omit all live link fields (`drop_target`, `drop_target_kind`, `pickup_target`, `belt_neighbours`, `conn.target`).

### 3. `place`, `rotate`, and `flip` response enrichment

Reuse a shared helper in `observe_entity_detail.lua` (e.g. `observe_entity_detail.attach_live_ports(payload, entity)`) so `place.lua` and `rotate_flip.lua` never duplicate port/link extraction:

- **`place.lua` (`place` ok payload):** keep existing `{name, position, direction, inventory}` and add:
  - `unit_number` (when present)
  - `mirroring` (when `supports_direction` / readable)
  - `bounding_box` (world `{left_top, right_bottom}` via `entity.bounding_box`)
  - `tile_width`, `tile_height` (when readable)
  - Live ports/targets via `attach_live_ports`: `drop_position`, `drop_target`, `drop_target_kind`, `pickup_position`, `pickup_target`, `fluidboxes`, `belt_neighbours` (sparse — omitted when N/A).
- **`rotate_flip.lua` (`rotate` / `flip` ok payload):** keep existing `{name, position, unit_number, direction, mirroring}` and add `bounding_box` + live ports/targets via `attach_live_ports` (so rotating a miner, inserter, belt, or boiler immediately confirms its new `drop_position`, `drop_target`, `pickup_target`, or `fluidboxes`).

### 4. Version pins

Bump `factogent-api` patch (**0.3.71 → 0.3.72**) and MCP `SERVER_INFO` (**0.3.69 → 0.3.70**) together (or next sequential patch on `main` at implement time).

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - `observe_entity_detail.lua`: add `entity_link_ref`, `belt_neighbours_summary`, `drop_target`/`drop_target_kind`/`pickup_target`, fluidbox `conn.target`, and exported `attach_live_ports(row, ent)` helper.
  - `place.lua`: attach `unit_number`, `mirroring`, world `bounding_box`, `tile_width`/`tile_height`, and `attach_live_ports` to ok result.
  - `rotate_flip.lua`: attach `bounding_box` and `attach_live_ports` to `success_payload`.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: bump `SERVER_INFO`; update `observe`, `place`, `rotate`, and `flip` tool descriptions (and `SERVER_INSTRUCTIONS` if enumerated) to document the new live link/port fields.
  - `README.md`: document new response fields.
- **`world-state/`:**
  - `models.py` & `parse.py`: add `EntityLinkRef`, `BeltNeighboursRef`, optional `target` on `FluidBoxConnectionRef`, and optional `drop_target`, `drop_target_kind`, `pickup_target`, `belt_neighbours` on `EntityRef`.
  - `test_world_state.py`: round-trip parse tests for present, ground-spill, and omitted link fields.
- **Tests:**
  - `factorio-mcp/test_offline.py`: Lua/schema/description checks for `drop_target`, `pickup_target`, `belt_neighbours`, fluid `target`, and `place`/`rotate`/`flip` enrichment.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) covering (a) burner drill dropping onto ground (`drop_target_kind="ground"`), (b) burner drill covered by furnace/chest/belt (`drop_target` matches placed cover), (c) inserter `pickup_target` + `drop_target` before and after `rotate`, (d) belt chain `belt_neighbours`, (e) connected pipe fluidbox `target`, and (f) `place` returning `unit_number`, `bounding_box`, and live ports immediately.
- **Docs & staging:**
  - `docs/factorio-api.md` (response field notes).
  - `docs/staging-live-port-targets.md` (short cloud-staged Decision/Why/Consequences for PM backport to ai-memory).
- **Player skills** (below).

Expected size: ~450–700 lines net across mod Lua, `world-state/`, `factorio-mcp/`, tests, docs, and skills — fits comfortably in **one** reviewable PR (<1000 lines).

## Out of scope

- Pre-placement port projection and `cover_tile` / `drop_at` filters on `place_preview` (tracked in [#733](https://github.com/s1rlon/factogent/issues/733)).
- 2D ASCII map tool `observe_map` ([#734](https://github.com/s1rlon/factogent/issues/734)), macro `find_patches` ([#735](https://github.com/s1rlon/factogent/issues/735)), schematic PNG ([#736](https://github.com/s1rlon/factogent/issues/736)), and `ore_patch_details` ([#737](https://github.com/s1rlon/factogent/issues/737)).
- `observe_counts` schema changes.
- Electric-pole wire neighbours / circuit network links (separate future slice if needed).
- Writing/mutating `drop_target` or `pickup_target` (read-only observation only).

## Player skills

**Required** (touches MCP `observe`, `place`, `rotate`, `flip` and drill/inserter/belt connection verification). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| Skill | Update |
|---|---|
| `skill-library/setup-mining-drill/SKILL.md` | Teach reading `drop_position`, `drop_target`, and `drop_target_kind` directly from `place`/`rotate` and `observe`: `drop_target_kind="ground"` means the drill is spilling to ground and needs a cover (belt/chest/furnace); `drop_target` naming the collector confirms capture without manual coordinate math. |
| `skill-library/inserter-mechanics/SKILL.md` | Teach checking `pickup_target` and `drop_target` directly from `place`/`rotate`/`flip` and `observe` to confirm source/destination handoff before troubleshooting power/inventory. |
| `skill-library/belt-lanes-and-splitters/SKILL.md` | Mention `belt_neighbours` (`inputs`/`outputs`) on `observe` and `place`/`rotate` to verify belt-chain continuity without coordinate tracing. |
| `skill-library/fluid-pipe-networks/SKILL.md` | Mention `fluidboxes[].connections[].target` on `observe` and `place`/`rotate` to verify pipe/boiler/pump joins directly. |

## Steps

1. **Mod (`observe_entity_detail.lua`):** implement `entity_link_ref(ent)`, `belt_neighbours_summary(ent)`, `drop_target`/`drop_target_kind`/`pickup_target`, fluidbox `conn.target`, and exported `attach_live_ports(row, ent)`; call from `observe_entity_detail.enrich` (live non-ghost only).
2. **Mod (`place.lua` & `rotate_flip.lua`):** enrich `place` and `rotate`/`flip` success payloads with `unit_number`, `bounding_box`, `tile_width`/`tile_height` (on `place`), and `attach_live_ports`; bump `info.json`.
3. **MCP (`factorio-mcp/`):** bump `SERVER_INFO`; update tool descriptions in `mcp_constants.py` and `factorio-mcp/README.md`.
4. **`world-state/`:** add `EntityLinkRef`, `BeltNeighboursRef`, and optional fields on `FluidBoxConnectionRef` and `EntityRef` in `models.py` + `parse.py`; add unit tests in `test_world_state.py`.
5. **Docs & skills:** update `docs/factorio-api.md`, add `docs/staging-live-port-targets.md`, and update the 4 `skill-library/` files listed above.
6. **Tests:** add offline unit/contract tests in `factorio-mcp/test_offline.py` and live integration tests in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `observe` emits `drop_target`, `drop_target_kind`, `pickup_target`, `belt_neighbours`, and fluidbox `connections[].target` on live entities and omits them on ghosts / non-applicable entities.
- [ ] `place`, `rotate`, and `flip` return `unit_number`, `bounding_box`, and live port/target fields in their ok payload.
- [ ] Live `FACTOGENT_LIVE=1` tests pass for drill→ground, drill→cover, inserter pickup/drop + rotate, belt neighbours, and pipe connection target.
- [ ] Player skills updated (how-only, surface-agnostic) and `docs/staging-live-port-targets.md` staged.

## Risks / open questions

- **Lua empty-table JSON encoding (#592):** `helpers.table_to_json` encodes empty Lua tables `{}` as JSON objects `{}` rather than `[]`. For `belt_neighbours`, omit empty `inputs` / `outputs` keys (or normalize in Python if ever empty) so consumers never hit `{}`-instead-of-`[]` surprises; verify in live test.
- **Same-tick `drop_target` on `create_entity`:** In Factorio 2.x, `surface.create_entity` normally wires `drop_target` / `pickup_target` immediately, but if a drill/inserter is placed *before* its target, the existing entity's `drop_target` updates when the target is placed. Confirm in live test that placing a furnace/belt at a drill's `drop_position` updates the drill's `drop_target` on the next `observe`, and placing a drill facing an existing furnace populates `drop_target` immediately in `place`'s response (call `entity.update_connections()` if needed — verified in `LuaEntity.html`).
- **Payload size on dense belt observations:** Each `EntityLinkRef` is ~55 bytes. On a page of 50 belts, `belt_neighbours` adds ~4–6 KB, well within RCON/context bounds; keep `EntityLinkRef` strictly to `{unit_number, name, position}` (no nested fields).
