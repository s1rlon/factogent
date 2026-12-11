---
name: vulcanus-unique-properties
description: How Vulcanus-only Factorio facts work via MCP — lava offshore pumps, calcite, tungsten/big mining drill, foundry metallurgy, acid neutralisation, Vulcanus power quirks; no shared-mechanic clones.
---

# Vulcanus unique properties

**Surface-unique** how-skill for **Vulcanus only** (#418 / #375). Covers planetary properties that differ from shared mechanics — not a clone of belts, inserters, assemblers, pipes, poles, or mining tutorials. Compose surface-agnostic skills for those (`setup-mining-drill`, `fluid-pipe-networks`, `craft-place-crafting-machine`, `inserter-mechanics`, `belt-lanes-and-splitters`, `power-poles-and-steam`, …). Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `surface` | Pass **`vulcanus`** on MCP reads/writes that accept `surface` when the character is not on the tool default. Confirm live via **`get_state`** (surface name / character location) — never invent which planet you are on. |
| entity / recipe / resource ids | Confirm live via **`get_item`** / **`get_research`** / **`observe`** (`foundry`, `big-mining-drill`, `offshore-pump`, `chemical-plant`, `calcite`, `tungsten-ore`, `acid-neutralisation`, `steam-condensation`, `molten-iron-from-lava`, …). |

## When

Character is on **Vulcanus** (or procedures that only apply under Vulcanus surface conditions) and you need lava / calcite / tungsten / foundry / acid-steam / Vulcanus power mechanics — not Nauvis water-edge steam or shared pipe graphs alone.

## Workflow

### Surface and MCP honesty

1. **`get_state`** — confirm live surface / position before acting. Re-pass `surface=vulcanus` on tools that default elsewhere.
2. **Lava tiles vs water flags** — **`inspect_terrain`** `flags.water` only matches tile names containing `"water"`. Lava shores will **not** set that flag. Find lava from live **`counts`** / **`sample[].name`** (and charted exploration), then compose **`place_preview`** → **`move`** / **`place`**. Do not treat missing `flags.water` as “no fluid shore.”
3. **Fluids** — there is **no** MCP fluid `insert` / `take`. Read sparse **`observe`** **`fluidboxes[]`** (`name` / `amount` when filled; empty omits them). Temperature may be absent on rows ([#381](https://github.com/s1rlon/factogent/issues/381)) — do **not** invent °C; verify fluid **identity** and machine **`status`** live.
4. **Recipes** — **`set_recipe`** only on reachable player-force **`assembling-machine`** entities (includes `foundry` and `chemical-plant` when those prototypes are that type). Furnaces stay auto-recipe via **`insert`**. Confirm recipe ids with **`get_item`** / **`get_research`**; never invent unlocks.

### Lava offshore pumps

5. Place **`offshore-pump`** on a **lava** shoreline so the pump faces the lava body (same coast-place pattern as water pumps elsewhere, but the fluid is lava). Compose **`inspect_terrain`** (lava tile names in counts/sample) → **`place_preview`** `name=offshore-pump` with `directions=cardinals` (and optional `radius`) → **`move`** / **`place`**. Preview ignores inventory and build reach.
6. Verify with **`observe`**: pump present; connected pipe / consumer **`fluidboxes`** show fluid **`name`** `lava` when flowing. Lava is **not** barreled — do not invent barrel recipes or off-world lava shipping. Pipe the lava with `fluid-pipe-networks` (do not re-teach pipes here).
7. Items dropped into lava are destroyed — treat lava tiles as a permanent loss hazard for ground dumps; cover drill/machine drop tiles with belt/chest on land.

### Calcite

8. **`calcite`** is a mineable resource on Vulcanus. Find patches with **`observe`** / **`find_nearest`** `resource_name=calcite` (charted-only). Place drills via **`setup-mining-drill`** (`entity` + `resource_name=calcite`) — burner or electric drills mine calcite; do not mint a calcite-only drill skill.
9. Calcite is a solid **`insert`** ingredient for lava→molten and acid-neutralisation recipes. Confirm counts with **`get_inventory`** / **`get_entity_inventory`**; never invent stock.

### Tungsten and big mining drill

10. **`tungsten-ore`** patches require a **`big-mining-drill`** — ordinary burner/electric drills cannot mine it. Confirm with **`get_item`** / live place+observe (idle / no ore if wrong drill).
11. Compose **`setup-mining-drill`** with `entity=big-mining-drill` and `resource_name=tungsten-ore` (electric power dependency stays that skill’s note). Confirm footprint via **`get_item`** `tile_width`/`tile_height` — big drills are larger than electric drills; do not invent 3×3-for-everything.
12. Cover live **`drop_position`** (output port) with belt/chest/furnace (same dump/stall rules as other drills — ground dump without a cover). Crafting **`big-mining-drill`** / **`foundry`** items is Vulcanus-pressure-gated — if **`craft`** / recipe is locked off-surface, that is expected; do not invent free crafts.

### Foundry metallurgy

13. Place a **`foundry`** (craft+place via **`craft-place-crafting-machine`** / inventory **`place`** once unlocked). Confirm size and power need with **`get_item`** / **`observe`** — foundries are large electric machines; compose power from existing pole/steam skills, do not fake a grid here.
14. **`set_recipe`** on the foundry to a live metallurgy recipe (examples to confirm live, not invent): `molten-iron-from-lava`, `molten-copper-from-lava`, casting recipes, `tungsten-plate`, …. Lava→molten recipes need **lava** fluid + **calcite** item and output molten metal fluid + **stone** byproduct — clear stone from the machine or it stalls (read **`get_entity_inventory`** / observe status).
15. Pipe lava in and molten metal out with `fluid-pipe-networks`. Feed calcite with **`insert`** / inserters (`inserter-mechanics`). Verify molten fluid **`name`** on fluidboxes; never invent molten amounts.

### Acid neutralisation (steam + water)

16. Sulfuric acid on Vulcanus comes from **acid geysers** (resource / pumpjack fluid — confirm entity and fluid names live via **`observe`** / **`get_item`**, not assumptions). Pipe acid with `fluid-pipe-networks`; do not clone oil-processing tutorials here.
17. In a **`chemical-plant`** (assembling-machine), **`set_recipe`** `acid-neutralisation` when unlocked (`get_research` / `get_item`). Inputs: **calcite** item + **sulfuric-acid** fluid → output fluid **`steam`**. This recipe is **Vulcanus surface-conditioned** — off-planet it stays locked even if ingredients exist.
18. For **water**, use a **separate** chemical-plant with **`set_recipe`** `steam-condensation` (steam → water). Do **not** assume the neutralisation outlet is already water — verify each machine’s fluidboxes.
19. For **power**, pipe acid-neutralisation **steam** to **`steam-turbine`** (or **`steam-engine`** if turbines are still locked — confirm with **`get_research`** / **`get_item`**). MCP may omit steam temperature (#381); treat live fluid `name=steam` + consumer `status` as the verify path. Startup needs some other power (e.g. solar / engines already running) before electric inserters and chem plants can bootstrap the loop — verify with **`get_state`** / observe, do not invent a free battery.

### Vulcanus power quirks

20. **Solar** on Vulcanus is much stronger than Nauvis (live prototype / wiki-scale fact: 4× Nauvis solar on the surface) — place **`solar-panel`** and verify production via observe / power consumers running; do not invent MW numbers.
21. There is **no** ocean water for Nauvis-style offshore water pumps. Water is produced via acid-neutralisation → steam-condensation (above). Nauvis coast steam procedure stays in `power-poles-and-steam` (#403) — do not duplicate it for water shores here.
22. Shared pole / belt / inserter / assembler how stays in surface-agnostic skills. This skill only documents Vulcanus-unique fluid sources, drills, foundry recipes, and acid-steam power.

## Errors

| MCP / mod text or symptom | What to do |
|---|---|
| wrong / default `surface` | Re-`get_state`; pass `surface=vulcanus` |
| `flags.water` false near lava | Expected — use tile `counts`/`sample` names + `place_preview` for lava shore pumps |
| `cannot place` offshore-pump | Not on lava edge / wrong facing / blocked — re-`inspect_terrain` + `place_preview` cardinals |
| drill on `tungsten-ore` idle / no ore | Need `big-mining-drill` — wrong `entity` or no power |
| `not assembling-machine` on `set_recipe` | Aimed furnace or non-crafter — retarget foundry / chemical-plant |
| `recipe locked` / `unknown recipe` | Research / surface condition / wrong id — re-`get_research` / `get_item` |
| empty fluidboxes | No lava/acid/steam yet — check pump, pipes, recipe, power; never invent fluid |
| foundry / chem stalled | Missing calcite, full stone output, full fluid output, or no power — re-observe inventories + fluidboxes |
| `out of range` / `missing items` | **`move`** closer; craft/gather; never invent |

No Lua, shell, or raw RCON. Do not invent MCP fluid writes, demolisher APIs, or planet-prefixed belt/inserter clones. No strategy / “what next” text.

## Memory

Optional: note a failed lava-shore facing or acid/steam pipe mistake in player ai-memory (`player` / `session1`). Always re-`observe` live fluidboxes and surface before trusting stored coords or fluid names. Never write into delivery `factogent`.

## Out of scope

Shared belts/inserters/pipes/steam/lab (other skills). Other planets’ unique skills. Goals / next steps / strategy. Invented fluid-write or demolisher MCP tools.
