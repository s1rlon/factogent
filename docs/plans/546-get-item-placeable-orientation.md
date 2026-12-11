# Plan: `get_item` placeable orientation (fluids, inserter, belt)

**GitHub issue:** [#546](https://github.com/s1rlon/factogent/issues/546)  
**After merge tip at plan author:** tip `main` @ `20eae24` (post [#543](https://github.com/s1rlon/factogent/pull/543) rotate+flip; skills pickup [#544](https://github.com/s1rlon/factogent/pull/544); plan [#516](https://github.com/s1rlon/factogent/pull/516))  
**Evidence:** [#545](https://github.com/s1rlon/factogent/issues/545) — steam-engine post-place rotate/flip is a vanilla silent no-op; agents must pick correct `place.direction` at stamp time.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#501](https://github.com/s1rlon/factogent/issues/501) | Current sole **`active-plan`** (rotate+flip feature — PR merged; PM may clear). **Do not steal `active-plan`.** |
| **#546 (this plan)** | Pre-place catalog orientation on `get_item`. Label **`parallel`**. May audit / implement after `SIGNOFF` without occupying `active-plan`. |
| [#545](https://github.com/s1rlon/factogent/issues/545) | Engine limitation report — **motivates** this slice; do not “fix” steam-engine rotate in this PR. |
| [#363](https://github.com/s1rlon/factogent/issues/363) / [#491](https://github.com/s1rlon/factogent/issues/491) / [#500](https://github.com/s1rlon/factogent/issues/500) | Live **`observe`** ports — post-place SoT; **do not** re-implement or change observe shape here. |
| [#486](https://github.com/s1rlon/factogent/issues/486) | Steam pipe thrash — skills may improve after this lands; do not expand into pipe-budget tutorial. |

## Goal

Extend read-only **`get_item`** so every placeable row (`place_result` set) can carry one sparse **`orientation`** object derived from the **entity prototype**, enough for agents to choose **`place.direction`** (and understand flip) **before** place for:

1. **Fluid machines** — relative fluidbox pipe ports + **ports per place direction** (boilers, steam engines, offshore pumps, …).
2. **Inserters** — which side/tile they take from vs put to relative to `place.direction`.
3. **Belts** — which way items move relative to `place.direction`.

Done means: one coherent catalog contract (not three unrelated dumps); offline CI guards; docs + how-skills teach pre-place reads; MCP/`SERVER_INFO` + mod bumps; steam-engine place can be planned without post-place rotate. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`20eae24`)

| Surface | Today |
|---|---|
| [`item.lua` `build_item_row`](../../factorio-api/mod/factogent-api/item.lua) | `place_result`, `place_cost`, `tile_width`/`tile_height` — **no** ports / pickup-drop / belt travel |
| Live `observe` (#363/#491/#500) | World `direction`/`mirroring`, nested `fluidboxes`, inserter pickup/drop — **after** place only |
| MCP rotate/flip (#501/#543) | Post-place writes; **steam-engine** returns `cannot rotate` / `cannot flip` (#545) |
| Skills | Steam / inserter / belt how still place then verify, or invent facing from prose |

## Contract (binding)

Add optional top-level **`orientation`** on each `get_item` item row when `place_result` resolves to an entity prototype that has meaningful orientation data. **Omit** the whole object (or omit empty subsections) when nothing applies (e.g. `stone-furnace` with no fluids / not inserter / not belt).

### Shared frame

| Key | Rule |
|---|---|
| `supports_direction` | `LuaEntityPrototype.supports_direction` when readable |
| `reference_direction` | Always the string **`north`** — all relative geometry below is for this facing |
| `reference_mirroring` | Always **`false`** — unmirrored prototype frame |

Coordinate convention (document in API docs + skills): Factorio entity-local — **+x east, +y south**; rotate vectors with `place.direction` the same way the engine rotates entities.

### 1. Fluids — relative + per-direction (required when proto has fluidboxes)

Source: `eproto.fluidbox_prototypes` → each `LuaFluidBoxPrototype.pipe_connections` (`PipeConnectionDefinition`).

**A. `fluidboxes[]` (relative, nested like observe)** — one object per box with at least one mappable connection:

| Key | Meaning |
|---|---|
| `index` | Prototype fluidbox index |
| `production_type` | When string (`input` / `output` / `input-output`, …) |
| `filter` | Fluid prototype name when set; **omit** when nil (do not invent from recipe — #499 stays separate) |
| `connections[]` | Sparse entries with relative **`position` `{x,y}`** (from connection `position`, or the north entry of `positions` when that is the SoT), optional face **`direction`** (Factorio 2.1 string), optional **`flow_direction`** |

**B. `fluid_ports_by_direction` (agent-facing SoT for place)** — object keyed by **`north` / `east` / `south` / `west`** only. Each value is an array of port rows:

| Key | Meaning |
|---|---|
| `box_index` | Fluidbox index |
| `position` | Relative `{x,y}` for that port **when `place.direction` equals the map key** |
| `production_type` / `filter` / `flow_direction` | Echo when known (same as box/connection) |

Rules:

1. Prefer engine **`positions`** 4-tuple when present (one entry per cardinal) over hand-rolling rotation; otherwise rotate the reference `position` with the four cardinals in Lua (deterministic; do not leave rotation to the model).
2. Do **not** emit world/abs coords (no fake entity). Do **not** invent abut `target_position` tiles from footprint tables — observe remains post-place abut SoT (#491).
3. Omit underground/`linked` connection types that lack normal relative positions rather than inventing.
4. Payload: skip empty direction arrays only if **all** are empty (then omit `fluid_ports_by_direction`); normally all four keys present for fluid machines.

### 2. Inserters — pickup vs drop (required when inserter vectors exist)

| Key | Source |
|---|---|
| `inserter.pickup` | `eproto.inserter_pickup_position` → `{x,y}` |
| `inserter.drop` | `eproto.inserter_drop_position` → `{x,y}` |

Relative to entity center in the **reference** frame. Skills/docs: rotate both vectors with chosen `place.direction` (and note flip/`mirroring` when the agent will flip — do not invent a second H/V vector pair unless live proves needed; default omit mirrored duplicates).

Omit `inserter` when either vector is missing.

### 3. Belts — travel vs `place.direction` (required for belt family)

When the place_result prototype exposes **`belt_speed`** (transport-belt / underground-belt / related belt movers — not splitters unless they also expose belt_speed):

```json
"belt": { "items_move": "place_direction" }
```

Meaning: items travel **toward** the facing given to `place.direction` (yellow arrow / belt travel). No per-lane geometry in this slice.

Omit `belt` for non-belts. Splitter lane prose stays in skills; no new splitter orientation dump here.

### 4b. Placeable boxes — collision / selection (consultant add-on on feature PR)

When `place_result` is set, also emit prototype **`collision_box`** and **`selection_box`** as top-level row fields (peer to `tile_width`/`tile_height`, not nested under `orientation`):

```json
"collision_box": { "left_top": { "x": -0.4, "y": -0.4 }, "right_bottom": { "x": 0.4, "y": 0.4 } },
"selection_box": { "left_top": { "x": -0.5, "y": -0.5 }, "right_bottom": { "x": 0.5, "y": 0.5 } }
```

Relative to entity center (+x east, +y south). Omit empty `{{0,0},{0,0}}`. Use for clearance / stand-off; tile footprint remains the integer tile grid SoT for multi-tile buildings.

**Shared module + observe:** `placeable_orientation.lua` is the single SoT helper for **get_item** and **observe** detail rows. Observe attaches the same `orientation` blob plus `collision_box`/`selection_box` (boxes rotated to live **cardinal** `direction` only — non-cardinal 16-way leaves north-reference; **mirroring not applied**) alongside existing live `direction`/`mirroring`/world fluidboxes/ports.

### 4. Electric poles — supply area + wire reach (consultant add-on on feature PR)

When `place_result.type == "electric-pole"`, emit:

```json
"electric_pole": {
  "supply_area_distance": 2.5,
  "supply_area_span": 5,
  "maximum_wire_distance": 7.5,
  "maximum_circuit_wire_distance": 7.5,
  "wire_connects_within": "min_maximum_wire_distance"
}
```

| Key | Meaning |
|---|---|
| `supply_area_distance` | Engine radius (`get_supply_area_distance`); tooltip “supply area” ≈ `2×` |
| `supply_area_span` | Convenience square coverage side = `2 * supply_area_distance` |
| `maximum_wire_distance` | Prototype / tooltip “wire reach” (`get_max_wire_distance`) when > 0 — **not** a `wire_reach` alias key |
| `maximum_circuit_wire_distance` | Circuit wire reach when > 0 |
| `wire_connects_within` | Constant `"min_maximum_wire_distance"` — two poles connect when distance ≤ min of their `maximum_wire_distance` |

Omit for non-poles. No live network topology.

### Shape example (illustrative, not golden fixture)

```json
{
  "name": "steam-engine",
  "place_result": "steam-engine",
  "tile_width": 3,
  "tile_height": 5,
  "orientation": {
    "supports_direction": true,
    "reference_direction": "north",
    "reference_mirroring": false,
    "fluidboxes": [ { "index": 1, "filter": "steam", "connections": [ … ] } ],
    "fluid_ports_by_direction": {
      "north": [ { "box_index": 1, "position": { "x": 0, "y": -2.5 }, "filter": "steam" }, … ],
      "east": [ … ],
      "south": [ … ],
      "west": [ … ]
    }
  }
}
```

Inserter / belt examples omit fluid keys; fluid machines omit `inserter`/`belt`.

### Non-goals inside the object

- Live fluid amounts / temperature (#381).
- Recipe-derived expected fluid (#499).
- Observe shape changes; neighbour topology (#492).
- Fixing steam-engine `rotate`/`flip` engine no-ops (#545).
- Miner `vector_to_place_result` / drop — **optional** only if the same helper can emit `miner.drop` cheaply without growing scope; default **out** unless free.

## In scope

- New domain Lua module (e.g. `placeable_orientation.lua`) required from `item.lua` — **do not** further megafile `item.lua` ([module shape](../architecture.md#code-structure-module-shape)).
- Wire into `build_item_row` when `place_result` is set; bump `factogent-api` `info.json` patch.
- MCP: tool description / `SERVER_INSTRUCTIONS` one-liner; bump **`SERVER_INFO`** patch (required).
- Docs: `docs/factorio-api.md`, `factorio-mcp/README.md`; short staging Decision/Why for PM backport.
- Offline: extend `factorio-mcp/test_offline.py` static/guards (Lua mentions `fluidbox_prototypes` / `inserter_pickup_position` / `belt_speed` / `orientation`; docs mention keys). Optional tiny fixture decode if MCP normalizes lists.
- Live (`FACTOGENT_LIVE=1`) spot-check preferred: `get_item` `steam-engine` / `boiler` expose `fluid_ports_by_direction`; `burner-inserter` exposes `inserter`; `transport-belt` exposes `belt` — add assertions to `test_get_item_catalog` or a sibling live test when practical.
- **Player skills** in the **same** feature PR (below).

Expected size: small–medium (≪ 500 lines net) — one new Lua module + thin item hook + docs/skills/tests/version bumps.

## Out of scope

- Changing `observe` / `rotate` / `flip` behavior.
- Teaching full steam island layout strategy / pipe budgets (#486).
- Splitter priority/filter GUI; underground belt type input/output pairing beyond `items_move`.
- `world-state` Item models (get_item is MCP/mod catalog — only touch world-state if an existing parser already mirrors get_item rows; do not invent a parallel ItemRef unless already present).
- New MCP tool.

## Player skills

**Required** (MCP catalog surface + place facing).

| Skill | Change in **this** feature PR |
|---|---|
| `skill-library/power-poles-and-steam/SKILL.md` | How-only: before `place` boiler / steam-engine / offshore-pump, read **`get_item` → `orientation.fluid_ports_by_direction[place.direction]`** (and relative `fluidboxes` if useful). Explicit: **steam-engine cannot post-place rotate/flip** (#545) — pick axis at place; boilers may still `rotate` after. Keep observe abut/`target_position` for piping after place. For poles, read **`orientation.electric_pole`** (`supply_area_distance` / `maximum_wire_distance`) — do not hardcode tier reaches. |
| `skill-library/fluid-pipe-networks/SKILL.md` | How-only: when placing fluid machines, compose catalog `orientation` for facing; observe remains live pipe abut SoT. |
| `skill-library/inserter-mechanics/SKILL.md` | How-only: read `orientation.inserter.pickup`/`drop` from `get_item` before place; rotate with `place.direction`; still confirm live observe pickup/drop after place; rotate/flip recovery when engine allows. |
| `skill-library/belt-lanes-and-splitters/SKILL.md` | How-only: `orientation.belt.items_move = place_direction` means travel toward `place.direction`; still verify with observe. |

Rules: how-only; surface-agnostic; no new skill IDs; allowlist/README only if paths already registered.

## Steps

1. Land this plan file (`docs:` PR); keep `#546` **`parallel`**; Status **`Todo`** when Projects write works. Hand to auditor. **No feature coding** in the planning session.
2. After auditor **`Plan signoff: SIGNOFF`**, implementor branches from tip `main`.
3. Add `placeable_orientation.lua` (or equivalent); call from `build_item_row`; bump mod + `SERVER_INFO`; docs + staging; offline (+ live) gates; skill edits.
4. Open small `feat:` PR referencing #546 (+ #545 context); different-agent review; consultant merges.

## Done when

- [ ] Placeable `get_item` rows expose optional `orientation` per Contract (fluids relative + `fluid_ports_by_direction`; inserter pickup/drop; belt `items_move`).
- [ ] Non-placeables / irrelevant prototypes omit empty orientation junk.
- [ ] Mod patch + MCP `SERVER_INFO` bumped; docs list the fields.
- [ ] Offline CI green (static Lua/docs guards); live spot-check when `FACTOGENT_LIVE=1` available.
- [ ] Player skills updated as above.
- [ ] Different-agent PR Verdict; consultant merges; agents did not merge.

## Risks / open questions

- **Merged crafting-machine fluidboxes** may return array-ish prototypes (observe already handles) — reuse the same defensive walks; omit rather than invent.
- **`positions` vs `position`** on `PipeConnectionDefinition` — prefer engine 4-tuple when present; document if a prototype only has `position`+`direction`.
- **Flip / mirroring:** catalog emits unmirrored reference only; skills say re-`get_item` is not enough for mirrored layouts — use observe after flip, or mine+replace when flip is no-op.
- Payload size on list `get_item` with many placeables — keep sparse; fluid_ports_by_direction is the main cost; acceptable for steam/chem counts; if list mode bloats, still emit (catalog already pages ≤100).

## Staging (PM backport)

Ship [`docs/staging-get-item-placeable-orientation.md`](../staging-get-item-placeable-orientation.md) in the **feature** PR (Decision/Why/Consequences). Optional stub in plan PR if useful; full staging with feature.
