---
name: aquilo-unique-properties
description: How to handle Aquilo-only heat pipes / freezing, ice platforms, and cryogenic lithium–fluorine paths via Factorio MCP — no shared-mechanic clones.
---

# Aquilo unique properties

**Surface-unique** how for planet **Aquilo** only (#421 / #375). Shared belts, pipes, inserters, assemblers, mining, poles, and chests stay in surface-agnostic skills — do **not** clone them here (#182). Act only through Factorio MCP (`factorio_*`). Confirm live prototypes with **`get_item`** / **`get_research`**; never invent unlocks, fluids, or temperatures. Fluid names are catalog-checkable (#807): **`get_item(name="ammonia")`** / **`get_item(name="ammoniacal-solution")`** resolve `type='fluid'` rows, and **`get_item(ingredient="ammoniacal-solution")`** surfaces the `ammoniacal-solution-separation` recipe's products (ice + ammonia) — live fluidboxes stay SoT for amounts/temperature.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `surface` | Live surface id when not default — pass through MCP tools that accept it. |
| entity / recipe `name` | Confirm live (`heating-tower`, `heat-pipe`, `cryogenic-plant`, `pumpjack`, …). |

## When

On Aquilo (or an Aquilo surface): machines show **`frozen`**, need heat adjacency, ice/ocean tiles block build, or cryogenic / lithium–fluorine fluids are in play. Not for Nauvis water steam, Vulcanus lava, or other planets’ unique skills.

## Workflow

### Freezing and heat pipes

1. **Detect freeze** — **`observe`** / **`observe_counts`** with `status=frozen` (and re-check without the filter). Stable Factorio status name is `frozen`. Do not invent a “thaw” write tool.
2. **Heat sources** — placeable heat generators include **`heating-tower`** (burns chemical fuel via **`insert`** `inventory=fuel`) and **`nuclear-reactor`** (imported fuel). Confirm costs with **`get_item`**. Burner / heat-producing machines are freeze-immune — verify with live status, not assumptions.
3. **Heat pipes** — **`place`** `name=heat-pipe` to extend heat. Heated adjacency is **orthogonal or diagonal** (one-tile neighborhood touching a warm heat source or connected heat-pipe network). Underground belts / pipe-to-ground are large heat drains — prefer above-ground links when verifying freeze recovery.
4. **Verify thaw** — re-**`observe`**: status leaves `frozen` when the entity is warmed enough. There is **no** MCP heat-temperature / circuit-heat read — do **not** invent °C values or a heat GUI tool. If still `frozen`, extend heat pipes, fuel the source, or check power for electric heat consumers.
5. **Compose** — machine place / fuel / recipe / pipe graph stay in `craft-place-crafting-machine`, `inserter-mechanics`, `fluid-pipe-networks`, `power-poles-and-steam`, etc. This skill only adds the Aquilo heat/freeze constraint.

### Ice platforms and build surface

1. **Terrain** — **`inspect_terrain`** (charted-only) for tile name counts / walkability on iceberg vs ammoniacal ocean. Prefer this over blind **`move`** probes.
2. **Ice platform craft** — ocean expansion uses item **`ice-platform`** (craft from ice + ammonia — confirm live **`get_item`** / recipe). Upstream fluids: **`offshore-pump`** on ammoniacal ocean yields **`ammoniacal-solution`** (not water); separate via recipe **`ammoniacal-solution-separation`** (ice + ammonia) in a chemistry/cryogenics machine — verify fluids only via observe **`fluidboxes`**.
3. **Tile place** — **`place_tiles`** lays tile items across an integer rectangle (≤100 tiles, within build reach): **`ice-platform`** for ocean expansion and insulating **`concrete`** / **`refined-concrete`** pads. Legality is engine data (source-tile list): `ice-platform` is accepted on its listed ocean/ice tiles only; real inventory spend; replaced minable tiles refund. Tile items are **not** entity-placeable via `place` (row below).
4. **Entity place on ice** — most buildings need concrete (or refined) insulation on ice / ice-platform tiles before **`place_preview`** / **`place`** succeeds; snowy land may accept builds without that pave. Stone brick does **not** insulate ice. Always **`place_preview`** then **`place`**; `cannot place` → wrong tile / missing insulation / footprint — re-`inspect_terrain` / `observe`.
5. **Resources** — Aquilo has **no** ore drills for iron/copper/coal/stone. Charted fluid resources: **`lithium-brine`**, **`fluorine-vent`**, crude oil — **`find_nearest`** / **`observe`** then **`pumpjack`** (compose shared pumpjack/oil how elsewhere). Lithium ice formations are limited scavenges — confirm live, never invent patches.

### Cryogenic / lithium–fluorine path (notes)

How notes only — recipe amounts and unlocks from live **`get_item`** / **`get_research`**; pressure/surface locks are engine facts when recipes refuse.

1. **Lithium** — pumpjack **`lithium-brine`** → recipe **`lithium`** (brine + ammonia) → smelt/craft **`lithium-plate`** per live recipes. Fluids stay on Aquilo (not barrel-exportable) — verify with **`fluidboxes`**, never invent fluid `insert`.
2. **Fluorine → fluoroketone** — pumpjack **`fluorine-vent`** → fluid **`fluorine`**. Recipe **`fluoroketone`** (in **`cryogenic-plant`**) makes **`fluoroketone-hot`**; **`fluoroketone-cooling`** turns hot → **`fluoroketone-cold`**. Confirm ingredient list live (includes fluorine, ammonia, solid fuel, lithium when that is the unlocked recipe).
3. **Cryogenic plant** — entity **`cryogenic-plant`** is an **`assembling-machine`**: place via shared craft/place how (`name=cryogenic-plant`), then MCP **`set_recipe`**, solids via **`insert`** `inventory=input`, fluids via pipe graph + observe **`fluidboxes`**. Footprint is live **`tile_width`/`tile_height`** (typically 5×5 — do not hardcode if `get_item` differs).
4. **Cryogenic science pack** — recipe **`cryogenic-science-pack`** (Aquilo pressure lock): ice + lithium plate + **`fluoroketone-cold`** → pack + returned **`fluoroketone-hot`**. Cooling the return does **not** replace consumed cold coolant — observe fluid balances; never invent fluid counts.
5. **Heating fuel loop** — ammonia → **`solid-fuel-from-ammonia`** (and related) can feed **`heating-tower`** fuel; verify with **`get_entity_inventory`** fuel + machine status. Solar on Aquilo is ~1% Nauvis — treat as a live power fact, not a strategy plan.

## Errors

| MCP / mod / live fact | What to do |
|---|---|
| `status=frozen` persists | Extend **`heat-pipe`** adjacency, fuel **`heating-tower`** / reactor, check electric power; re-`observe` |
| `cannot place` on ice | Need concrete/refined insulation or different tile; lay insulation/pads with **`place_tiles`** (source-tile legality enforced) |
| `unknown entity` for `ice-platform` via **`place`** | Expected — tile item, not entity place |
| empty / wrong `fluidboxes` `name` | Re-check pump, pipes (`fluid-pipe-networks`), recipe; never invent ammoniacal-solution / fluorine / fluoroketone |
| `not assembling-machine` on **`set_recipe`** | Aim a real assembling-machine (e.g. `cryogenic-plant`); furnaces stay insert-only |
| `recipe locked` / surface refuse | Re-`get_research` / `get_item`; cryogenic science is Aquilo-pressure locked |
| `no heat temperature` in MCP | Expected gap — use `frozen` vs working status only |

No Lua, shell, or raw RCON. No planet-prefixed clones of shared skills. No goals, next steps, or strategy text.

## Memory

Optional: note a failed heat-pipe adjacency or tile-legality reject in player ai-memory (`player` / `session1`). Always re-`observe` / `inspect_terrain` live — never trust stored freeze maps or fluid amounts. Never write into delivery `factogent`.

## Out of scope

Shared belts/pipes/assemblers/steam (other skills). Other planets’ unique skills. Goals / next steps / strategy. Invented heat-temperature MCP tools.
