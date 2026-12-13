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
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) covering (a) burner drill dropping onto ground (`drop_target_kind="ground"`; drill fixture discovers the nearest placeable ore — 2.1 `require_resources_to_place`, default `true`), (b) **target-first (amended)**: cover chest placed first, then drill placed facing it → `drop_target` matches the cover, (c) **target-first (amended)**: belt at pickup position + chest at drop position placed first, then inserter → `pickup_target` + `drop_target`, then `rotate` confirms updated ports in the response, (d) belt chain `belt_neighbours` (each belt placed after its predecessor — already target-first), (e) connected pipe fluidbox `target`, and (f) `place` returning `unit_number`, `bounding_box`, and live ports immediately. See [Amendment](#amendment-2026-12-13-script-path-link-reality).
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
| `skill-library/setup-mining-drill/SKILL.md` | Teach reading `drop_position`, `drop_target`, and `drop_target_kind` directly from `place`/`rotate` and `observe`: `drop_target_kind="ground"` means the drill is spilling to ground and needs a cover (belt/chest/furnace); `drop_target` naming the collector confirms capture without manual coordinate math. **Amended (script path):** place the cover *before* the drill (target-first) — the engine does not wire `drop_target` for a cover placed later on an existing script-placed drill (live evidence, #732); never call `update_connections()` to force it. |
| `skill-library/inserter-mechanics/SKILL.md` | Teach checking `pickup_target` and `drop_target` directly from `place`/`rotate`/`flip` and `observe` to confirm source/destination handoff before troubleshooting power/inventory. **Amended (script path):** place the source/destination entities *before* the inserter (target-first) — links for neighbours placed later are not wired for the script path (live evidence, #732). |
| `skill-library/belt-lanes-and-splitters/SKILL.md` | Mention `belt_neighbours` (`inputs`/`outputs`) on `observe` and `place`/`rotate` to verify belt-chain continuity without coordinate tracing. |
| `skill-library/fluid-pipe-networks/SKILL.md` | Mention `fluidboxes[].connections[].target` on `observe` and `place`/`rotate` to verify pipe/boiler/pump joins directly. |

## Steps

1. **Mod (`observe_entity_detail.lua`):** implement `entity_link_ref(ent)`, `belt_neighbours_summary(ent)`, `drop_target`/`drop_target_kind`/`pickup_target`, fluidbox `conn.target`, and exported `attach_live_ports(row, ent)`; call from `observe_entity_detail.enrich` (live non-ghost only).
2. **Mod (`place.lua` & `rotate_flip.lua`):** enrich `place` and `rotate`/`flip` success payloads with `unit_number`, `bounding_box`, `tile_width`/`tile_height` (on `place`), and `attach_live_ports`; bump `info.json`.
3. **MCP (`factorio-mcp/`):** bump `SERVER_INFO`; update tool descriptions in `mcp_constants.py` and `factorio-mcp/README.md`.
4. **`world-state/`:** add `EntityLinkRef`, `BeltNeighboursRef`, and optional fields on `FluidBoxConnectionRef` and `EntityRef` in `models.py` + `parse.py`; add unit tests in `test_world_state.py`.
5. **Docs & skills:** update `docs/factorio-api.md`, add `docs/staging-live-port-targets.md`, and update the 4 `skill-library/` files listed above.
6. **Tests:** add offline unit/contract tests in `factorio-mcp/test_offline.py` and live integration tests in `factorio-mcp/test_live.py`.

## Amendment (2026-12-13): script-path link reality

Context: PR [#758](https://github.com/s1rlon/factogent/pull/758) implemented this plan (plan signoff: PR [#738](https://github.com/s1rlon/factogent/pull/738) — Tree verdict PASS / Plan signoff SIGNOFF). The reviewer posted REQUEST CHANGES solely for the unrun live test; the implementor then ran it live against the QA world (Factorio 2.1.25, mod 0.3.74, seed `1111111111`) and posted evidence ([issuecomment-7668219706](https://github.com/s1rlon/factogent/pull/758#issuecomment-7668219706), commit `9892f33`). This amendment aligns the plan with that engine reality. **No engine behavior is asserted beyond the live evidence.**

### Live evidence (from the #758 run)

1. **`update_connections()` is unsafe and useless here.** On a drill whose drop tile holds a script-created entity it **corrupts the server** (every `LuaEntity` write method then fails `"bad self"` persistently until restart), and it never wires links for script-placed covers. PR #758 `9892f33` removed the call with an offline guard (`assertNotIn(".update_connections(", place_lua)`). **Keep this removal.**
2. **The engine never wires drop/pickup links for script-placed covers.** After a cover chest landed on the drill's drop tile, `drop_target` stayed **nil for 10+ min / thousands of ticks**. Plan case (b) as originally written (drill first, cover later) fails for the script path; the risk-2 assumption is disproven (see Risks).
3. **`belt_neighbours` `{inputs, outputs}` sub-shape is unconfirmed live** — the test never reached case (d) (blocked by #2). Auditor note #2 stays open until the re-run observes it or it is honestly deferred.
4. **2.1 `require_resources_to_place` (default `true`)** — drills can only be hand-placed touching ore. The test's `_nearest_placeable_ore()` discovery (map-tolerant) is verified live (case (a) assertions passed: `unit_number`, `bounding_box`, tile dims, `drop_position`, `drop_target_kind="ground"`, no `drop_target`). **Keep.**

### Decision (chosen option: (a) + honest fallback (b)/(c))

- **(a) Fixture reordering — primary.** Cases (b)–(c) become **target-first**: the target/neighbour entity is created *before* the linking entity, so any link wiring must happen at creation time. Case (b): place the cover chest first, then place the drill facing it. Case (c): place the belt at the pickup position and the chest at the drop position first, then place the inserter. Case (d) is already target-first (each belt is placed after its predecessor). Rationale: the `place` tool's manual gate (`can_place_entity(build_check_type=manual)`) is the honest player-path check, and the player path computes links at placement — so target-first ordering is the hypothesis the re-run must confirm, **not** a pre-asserted fact. Fixture geometry for the cover tile in case (b) derives from the observed case-(a) row (2×2 drill at `(ox, oy)` facing north → cover tile ≈ `(ox-1, oy-2)`); if the re-run shows the chest missed the drop tile, fall back to: place drill → read its real `drop_position` → pick the drill up → place cover on the exact drop tile → re-place the drill.
- **(b) Honest reporting — binding if (a) fails.** If the re-run shows links are *not* wired even target-first, the mod keeps emitting exactly what the engine wired (sparse omission — already implemented), and **docs/skills document the script-placement limitation** instead of asserting links exist: place the cover/belt *before* the drill/inserter, then verify via `drop_target`/`pickup_target`/`belt_neighbours` on `observe`/`place`.
- **(c) Criteria adjustment — applies now.** The Done-when live-test criteria are amended to target-first wording (above); `belt_neighbours` sub-shape must be **confirmed live or honestly deferred** in the re-run — never asserted verified while unobserved.

### Why

The original plan assumed post-hoc link wiring with `update_connections()` as a safety net. Live evidence disproved both halves of that assumption and showed the safety net is actively harmful (server corruption). Reordering fixtures costs nothing, keeps the test on the honest player path, and turns the open question into a falsifiable re-run check. Inventing "the engine will wire it eventually" behavior would violate the evidence bar; deleting the link fields entirely would throw away a verified feature (case (a) metadata passed live).

### Consequences

- Implementor (PR #758 branch) reorders the case (b)–(c) fixtures to target-first and re-runs live against the fresh QA server (seed `1111111111`, mod 0.3.74) — a fresh server is being provisioned for this re-run.
- `update_connections()` stays removed from `place.lua`; the offline guard stays.
- `docs/staging-live-port-targets.md` (PR #758) records the `update_connections` removal; the durable *why* is staged in [`docs/staging-732-script-path-links.md`](../staging-732-script-path-links.md) for PM backport to ai-memory (`decisions/script-placed-entity-links.md`).
- `skill-library/setup-mining-drill` / `inserter-mechanics` gain the script-placement honesty note (cover/belt before drill/inserter; verify via link fields) if option (b) is triggered.
- Auditor re-signoff on this amendment before the implementor continues (workflow step 8).

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `observe` emits `drop_target`, `drop_target_kind`, `pickup_target`, `belt_neighbours`, and fluidbox `connections[].target` on live entities and omits them on ghosts / non-applicable entities.
- [ ] `place`, `rotate`, and `flip` return `unit_number`, `bounding_box`, and live port/target fields in their ok payload.
- [ ] Live `FACTOGENT_LIVE=1` tests pass for drill→ground, **target-first** drill→cover, **target-first** inserter pickup/drop + rotate, belt neighbours, and pipe connection target. `belt_neighbours` `{inputs, outputs}` sub-shape **confirmed live or honestly deferred** (documented in docs/skills — never asserted as verified while unobserved).
- [ ] Player skills updated (how-only, surface-agnostic) and `docs/staging-live-port-targets.md` staged.

## Risks / open questions

- **Lua empty-table JSON encoding (#592):** `helpers.table_to_json` encodes empty Lua tables `{}` as JSON objects `{}` rather than `[]`. For `belt_neighbours`, omit empty `inputs` / `outputs` keys (or normalize in Python if ever empty) so consumers never hit `{}`-instead-of-`[]` surprises; verify in live test.
- **~~Same-tick `drop_target` on `create_entity`~~ → DISPROVEN for the script path (see [Amendment](#amendment-2026-12-13-script-path-link-reality)).** The original assumption — that `surface.create_entity` normally wires `drop_target`/`pickup_target` immediately and that placing a cover later updates the drill's `drop_target`, with `entity.update_connections()` as a safe fallback — was tested live (Factorio 2.1.25, mod 0.3.74) and **failed**. `update_connections()` never wired links for a script-placed cover (`drop_target` stayed nil 10+ min / thousands of ticks after) and **corrupted the server** when the drill's drop tile held a script-created entity (every `LuaEntity` write method then failed `"bad self"` persistently until restart). PR #758 commit `9892f33` removed the call and flipped the offline guard to `assertNotIn(".update_connections(", place_lua)`. The plan now uses **target-first fixture ordering** (create the linking entity last so links compute at creation) and honest reporting; the target-first edge is re-verified in the live re-run, not assumed.
- **Payload size on dense belt observations:** Each `EntityLinkRef` is ~55 bytes. On a page of 50 belts, `belt_neighbours` adds ~4–6 KB, well within RCON/context bounds; keep `EntityLinkRef` strictly to `{unit_number, name, position}` (no nested fields).
