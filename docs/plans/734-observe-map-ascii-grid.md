# Plan: Compact 2D ASCII tile map tool (`observe_map`) with rulers, orientation, and port markers

**GitHub issue:** [#734](https://github.com/s1rlon/factogent/issues/734)  
**After merge:** [#727](https://github.com/s1rlon/factogent/pull/727) @ `0de0a1b` on `main` (mod **0.3.71** / MCP **0.3.69**)

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#66](https://github.com/s1rlon/factogent/issues/66) | Current sole **`active-plan`** foundation (3-tier `agent.chunk_visibility`: `uncharted` / `charted` / `visible`; plan PR [#741](https://github.com/s1rlon/factogent/pull/741)). `observe_map` reuses `agent.chunk_visibility`: `uncharted` → `??`; `charted` (mapped-fog) → static terrain/ore/buildings only (hide ground piles `**`, moving enemies, and live `status`/`drop_target` in legend; mark `visibility: "charted"`); `visible` → full live detail. |
| [#732](https://github.com/s1rlon/factogent/issues/732) | **`parallel`** (live `drop_target`/`pickup_target`/`belt_neighbours` on `observe` + `place`/`rotate`/`flip`; plan PR [#738](https://github.com/s1rlon/factogent/pull/738)). |
| [#733](https://github.com/s1rlon/factogent/issues/733) | **`parallel`** (`place_preview` snapped bounds, projected ports, `cover_tile`/`drop_at` filters; plan PR [#739](https://github.com/s1rlon/factogent/pull/739)). |
| **#734 (this plan)** | **`parallel`** — adds a new standalone read-only Lua module (`observe_map.lua`) + MCP tool (`observe_map`). |

## Goal

Give text-only and multimodal agents immediate 2D spatial gestalt over the MCP by adding a read-only, charted-only **`observe_map`** tool that renders a compact **2-char-per-tile ASCII grid** with explicit `x`/`y` coordinate rulers, terrain/ore/obstacle layers, multi-tile entity footprints, directional arrows, uncovered miner drop-tile markers, and a compact entity legend — sized to fit cleanly inside ~500–1000 tokens for 128k-context local models. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`0de0a1b`)

| Surface | Today |
|---|---|
| [`observe.lua`](../../factorio-api/mod/factogent-api/observe.lua) | Returns paginated flat JSON arrays of `{name, position, direction, collision_box, ...}` — requires mental rasterization to see adjacency, gaps, or footprints. |
| [`inspect_terrain.lua`](../../factorio-api/mod/factogent-api/inspect_terrain.lua) | Returns tile-name counts, walkability totals, and a capped `sample` of 20 tiles — no 2D spatial layout. |
| [`control.lua`](../../factorio-api/mod/factogent-api/control.lua) & [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py) | Read-only spatial tools (`observe_counts`, `observe`, `inspect_terrain`, `find_nearest`, `place_preview`) are registered in `control.lua` remote interface and `ACTION_TOOLS` in `mcp_constants.py`. |

## Factorio 2.x Lua API verification

Verified against <https://lua-api.factorio.com/latest/> (Factorio 2.1.25/2.1.27 runtime docs):

- **`LuaSurface::find_tiles_filtered{area=...}`** (`classes/LuaSurface.html`): returns `array[LuaTile]` with `.position` (`{x, y}` integer tile corner) and `.name`; already used in [`inspect_terrain.lua`](../../factorio-api/mod/factogent-api/inspect_terrain.lua#L70).
- **`LuaSurface::find_entities_filtered{area=...}`** (`classes/LuaSurface.html`): returns `array[LuaEntity]` with `.name`, `.type`, `.position`, `.bounding_box`, `.direction`, `.unit_number`, `.drop_position` (drills/inserters), `.pickup_position` (inserters), `.drop_target` (drills/inserters), `.status`. Guard type-specific properties with `pcall` (strict userdata indexing).
- **`LuaEntity.bounding_box`** (`classes/LuaEntity.html`): world `BoundingBox` `{left_top = {x, y}, right_bottom = {x, y}}`; tile range covered by an entity is `tx ∈ [math.floor(lt.x), math.ceil(rb.x) - 1]`, `ty ∈ [math.floor(lt.y), math.ceil(rb.y) - 1]` (clamped to the map window).
- **FoW gate:** existing `agent.is_chunk_explored(force, surface, chunk)` in [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) where `chunk = {x = math.floor(tx / 32), y = math.floor(ty / 32)}`.

## Contract (binding)

### 1. Tool signature (`observe_map`)

Read-only (`annotations: {"readOnlyHint": True}`), registered in `ACTION_TOOLS` (`mcp_constants.py`) and `remote.add_interface("factogent", ...)` (`control.lua`):

```json
{
  "x": 10,
  "y": -4,
  "radius": 10,
  "surface": "nauvis"
}
```

| Arg | Type | Rule |
|---|---|---|
| `x`, `y` | `number` (optional pair) | Map center. If **both** omitted, default to the agent character's current position (`character.position`). If only one is provided or non-numeric/NaN → `bad arguments`. |
| `radius` | `number` (optional) | Half-width in tiles; default **`10`** (21×21 grid), min `1`, clamped max **`16`** (33×33 grid). Negative/NaN/non-number → `bad arguments`. |
| `surface` | `string` (optional) | Surface name (default `"nauvis"`). |

### 2. 2-char-per-tile encoding & layer priority

Each integer tile `(tx, ty)` covering `[tx, tx+1) × [ty, ty+1)` renders as **exactly 2 ASCII characters** (separated by 1 space between columns for readability, or compact 2-char cells with matching ruler spacing — pick **no inter-cell space** if keeping width tight, or **1 space** so `x` rulers align cleanly; **binding choice: 1 space between 2-char cells** → each column is 3 chars wide, fitting signed 3-digit `x` labels directly over columns and keeping a 21-wide grid at ~70 chars per line, very readable for LLMs).

Layer priority (lowest → highest):

1. **Uncharted fog (hard FoW gate):** `??` whenever `not agent.is_chunk_explored(force, surface, chunk)`. Never inspect tiles, resources, or entities in uncharted chunks.
2. **Base terrain:** `..` walkable; `~~` water; `xx` other non-walkable tile (`move.tile_blocks_player(tile)`).
3. **Resources (`type == "resource"`):** `Fe` (`iron-ore`), `Cu` (`copper-ore`), `Co` (`coal`), `St` (`stone`), `Ur` (`uranium-ore`), `Oi` (`crude-oil`), `Or` (other resource).
4. **Natural obstacles:** `##` (`type == "cliff"`), `TT` (`type == "tree"`), `RR` (`simple-entity` rocks / `*-rock*`).
5. **Ground items (`type == "item-entity"`):** `**` (visible when not covered by a building — makes ground spills next to drills obvious).
6. **Uncovered drill drop tile marker:** `oo` on the tile containing a live `mining-drill`'s `drop_position` **only** when that tile has no covering building/belt/chest (i.e. spilling to ground). Never overwrites a covering furnace/chest/belt.
7. **Buildings, logistics, and ghosts (all tiles in `bounding_box`):**
   - Directional 1-tile logistics (use `^`, `>`, `v`, `<` for N/E/S/W; `?` if non-cardinal):
     - `transport-belt` / `fast-*` / `express-*` / `turbo-*`: `B^` `B>` `Bv` `B<`
     - `underground-belt`: `U^` `U>` `Uv` `U<`
     - `inserter` (`burner-inserter`, `inserter`, `long-handed-inserter`, `fast-inserter`, …): `I^` `I>` `Iv` `I<`
     - `pipe` / `pipe-to-ground`: `Pi` / `Pg`
     - `splitter`: `Sp`
   - Indexed machines & structures (assigned deterministic sequential 2-char IDs in top-left-to-bottom-right order: `M1`..`M9`/`Ma`.. for `mining-drill`, `F1`.. for `furnace`, `A1`.. for `assembling-machine`/other crafters, `C1`.. for `container`/`logistic-container`, `L1`.. for `lab`, `P1`.. for `electric-pole`, `Bo` boiler, `Se` steam-engine, `Op` offshore-pump, `Tu` turret, `Wa` wall, `Gh` entity-ghost, `E1`.. other player/force entities).
8. **Agent character (`Clanker`):** `@@` on the character's tile (always drawn on top so Clanker's standing tile is unmistakable).

### 3. Coordinate rulers & response shape

```json
{
  "center": {"x": 10, "y": -4},
  "radius": 10,
  "bounds": {"x_min": 0, "x_max": 20, "y_min": -14, "y_max": 6},
  "agent_tile": {"x": 10, "y": -4},
  "charted_tiles": 441,
  "uncharted_tiles": 0,
  "grid": [
    "     0  1  2  3  4 ...",
    "-14| .. .. Fe Fe M1 ...",
    "-13| .. .. Fe Fe M1 oo ..."
  ],
  "legend": [
    {
      "id": "M1",
      "unit_number": 17,
      "name": "burner-mining-drill",
      "position": {"x": 4.0, "y": -13.0},
      "direction": "east",
      "drop_position": {"x": 5.5, "y": -13.5},
      "drop_target": null,
      "status": "working"
    }
  ],
  "legend_truncated": false,
  "symbol_key": "..=walk ~~=water ##=cliff TT=tree RR=rock **=pile oo=drill-drop Fe/Cu/Co/St/Ur/Oi=ore B/U/I+^>v<=belt/ug/ins Pi=pipe @@=agent ??=fog"
}
```

- **Ruler alignment:** pad `y` labels to a uniform width (e.g. `%4d| `) and align column `x` header labels to the exact 3-char column stride (`%2d ` or staggered two-row header when `|x| >= 100` so alignment never drifts at large coordinates!).
- **Legend scope & cap:** include indexed machines/structures (`M1`, `F1`, `A1`, `C1`, `L1`, `P1`, `E1`, `Bo`, `Se`, `Op`, `Gh`, etc.) + optionally inserters/belts only if needed? **Keep legend compact:** list all indexed entities (drills, furnaces, assemblers, chests, labs, boilers, steam engines, pumps, ghosts, other non-belt/non-pipe/non-wall machines) sorted deterministically by `(id)`, capped at **`LEGEND_CAP = 60`** with `legend_truncated: true` if exceeded. (Belts/pipes/walls are already self-describing via `B>`/`Pi`/`Wa` on the grid; omitting individual belt/pipe rows keeps the legend tiny on large factories!)
- **Sparse legend fields:** omit `unit_number`, `direction`, `drop_position`, `pickup_position`, `status` when N/A; include `drop_target` (`{unit_number, name}` or `"ground"`) under `pcall` for drills/inserters.

### 4. Rendering in Lua (not Python)

Implement grid assembly directly inside **`factorio-api/mod/factogent-api/observe_map.lua`** so:
- Only one RCON call is needed and the returned payload is tiny (~2–5 KB instead of shipping 1,089 tile JSON objects over RCON).
- `factorio-mcp/` wires `observe_map` directly via `ACTION_TOOLS` (`call_action_tool`), matching `inspect_terrain` and `place_preview`.

### 5. Version pins

Bump `factogent-api` patch and MCP `SERVER_INFO` patch together sequentially from `main` at implement time.

## In scope

- **Mod (`factorio-api/mod/factogent-api/`):**
  - New `observe_map.lua` module: FoW-gated tile/resource/entity scan, 2-char grid renderer with aligned `x`/`y` rulers (including `|x| >= 100` multi-digit alignment), uncovered drill drop marker (`oo`), compact `legend[]` + `symbol_key`.
  - `control.lua`: require `observe_map` and register `observe_map` on the `factogent` remote interface.
  - `info.json`: patch bump.
- **MCP (`factorio-mcp/`):**
  - `mcp_constants.py`: add `"observe_map"` to `ACTION_TOOLS`, add tool schema to `TOOLS` (`readOnlyHint: True`), update `SERVER_INSTRUCTIONS`, bump `SERVER_INFO`.
  - `server.py`: update module docstring tool list.
  - `README.md`: document `observe_map` args, symbols, and example output.
- **Docs & staging:**
  - `docs/architecture.md` & `docs/factorio-api.md`: add `observe_map` to tool inventories.
  - `docs/staging-observe-map.md`: short cloud-staged Decision/Why/Consequences for PM backport.
- **Player instructions & skills** (below).
- **Tests:**
  - `factorio-mcp/test_offline.py`: schema registration, `ACTION_TOOLS`, `readOnlyHint`, docstring/README/Lua contract guards.
  - `factorio-mcp/test_live.py`: live tests (`FACTOGENT_LIVE=1`) verifying (a) default center on Clanker renders `@@` at agent tile, (b) placed 2×2 burner drill + uncovered `oo` drop tile + legend entry, (c) placing a furnace/belt over `drop_position` replaces `oo` with `F1`/`B>`, (d) uncharted chunks render strictly as `??` with zero entity/resource leak, (e) large coordinates (`|x| >= 100`) keep ruler columns aligned, and (f) `radius` clamping / invalid args reject cleanly.

Expected size: ~550–850 lines net across `observe_map.lua`, `control.lua`, `factorio-mcp/`, tests, docs, and skills — fits in **one** reviewable PR (<1000 lines).

## Out of scope

- Live `drop_target`/`pickup_target`/`belt_neighbours` enrichment on `observe`/`place`/`rotate`/`flip` ([#732](https://github.com/s1rlon/factogent/issues/732)).
- `place_preview` snapped bounds / port projection / `cover_tile` & `drop_at` filters ([#733](https://github.com/s1rlon/factogent/issues/733)).
- Macro patch/region finder `find_patches` ([#735](https://github.com/s1rlon/factogent/issues/735)) and `ore_patch_details` ([#737](https://github.com/s1rlon/factogent/issues/737)).
- Top-down PNG schematic renderer ([#736](https://github.com/s1rlon/factogent/issues/736)).
- `world-state` typed parsing of ASCII grids (grid is human/LLM-facing text; `world-state` remains typed over `observe`/`observe_counts`).

## Player skills

**Required** (adds a new primary spatial observation MCP tool). Ship in the **same** implement PR; how-only, surface-agnostic, no new skill IDs or allowlist churn:

| File | Update |
|---|---|
| `player/instructions.md` | Add `observe_map` to the today's Factorio tools line (compact 2D charted ASCII grid with coordinate rulers, orientations, and drill drop markers — prefer for spatial layout / adjacency / finding gaps). |
| `qa/instructions.md` | Sync tool list if enumerated. |
| `skill-library/coordinates-and-terrain/SKILL.md` | Teach using `observe_map` for 2D local layout (water, cliffs, ore edges, multi-tile footprints, and exact tile coordinates from rulers) alongside `inspect_terrain` and `observe`. |
| `skill-library/setup-mining-drill/SKILL.md` | Mention using `observe_map` to visually confirm drill footprint on ore, uncovered `oo` drop tile vs covering collector (`F1`/`C1`/`B>`), and nearby space. |

## Steps

1. **Mod (`observe_map.lua` & `control.lua`):** implement FoW-gated tile/resource/entity grid builder, layered 2-char encoding, aligned `x`/`y` coordinate rulers (handling negative and ≥100 coords), `oo` uncovered drill drop marker, capped `legend[]`, and `symbol_key`; wire into `control.lua`; bump `info.json`.
2. **MCP (`factorio-mcp/`):** register `observe_map` in `mcp_constants.py` (`ACTION_TOOLS`, `TOOLS`, `SERVER_INSTRUCTIONS`, `SERVER_INFO`), `server.py`, and `factorio-mcp/README.md`.
3. **Docs & skills:** update `docs/architecture.md`, `docs/factorio-api.md`, `player/instructions.md`, `qa/instructions.md`, `skill-library/coordinates-and-terrain/SKILL.md`, `skill-library/setup-mining-drill/SKILL.md`, and add `docs/staging-observe-map.md`.
4. **Tests:** add offline schema/contract tests in `factorio-mcp/test_offline.py` and live tests in `factorio-mcp/test_live.py`.

## Done when

- [ ] Offline CI green ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)) — `factorio-mcp` offline tests, `world-state` tests, lint, and PR-size gate (<1000 net lines).
- [ ] `observe_map` renders a deterministic 2-char-per-tile ASCII grid with aligned `x`/`y` rulers, terrain/ore/obstacle layers, multi-tile footprints, directional arrows, `@@` agent marker, uncovered `oo` drill drop markers, and capped `legend[]`.
- [ ] Uncharted chunks render strictly as `??` with zero fog leakage.
- [ ] Live `FACTOGENT_LIVE=1` tests pass for default center, 2×2 drill + `oo` → covered transition, FoW masking, and large/negative coordinate ruler alignment.
- [ ] Player/QA instructions and skills updated (how-only, surface-agnostic) and `docs/staging-observe-map.md` staged.

## Risks / open questions

- **Multi-digit `x` ruler alignment (`x <= -100` or `x >= 100`):** A single-row `%2d` header breaks column alignment once `|x| >= 100`. **Mitigation:** render a 2-row or 3-row vertical-digit `x` ruler (or a base-offset header `x_base=100` + `00..32` two-digit column offsets, or signed every-5th-column ruler with `+` ticks) — prefer **vertical digits** (sign/hundreds, tens, ones) above each column so every single column has an unambiguous exact `x` coordinate regardless of magnitude.
- **Overlapping entities on the same tile:** Trees/rocks/piles can share a tile with ore, and pipes/poles/characters can sit adjacent to multi-tile footprints. Strict layer priority (`fog > agent > buildings/logistics > uncovered oo > pile > obstacle > resource > terrain`) keeps rendering deterministic and guarantees `@@` and machines are never hidden by ore or piles.
- **Token budget at `radius=16`:** A 33×33 grid at 3 chars/col + 6-char `y` prefix is `~105 chars × 36 lines ≈ 3.8 KB` (~900–1100 tokens). Defaulting `radius=10` (21×21 → `~70 chars × 24 lines ≈ 1.7 KB`, ~450 tokens) keeps routine calls very cheap while still allowing `radius=16` when surveying a wider block.
