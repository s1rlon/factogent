---
name: fulgora-unique-properties
description: How to handle Fulgora-only night lightning rods/collectors, scrap recycling, holmium/electromagnetic path, and oilsand islands via Factorio MCP — no shared-mechanic clones.
---

# Fulgora unique properties

**Surface-unique** how for **Fulgora** only (#420 / #375). Covers planetary properties that differ from other surfaces: night lightning + attractors, scrap → recycle, holmium / electromagnetic crafting, and plateau vs oilsand islands. Act only through Factorio MCP (`factorio_*`). Pass `surface` when tools accept it (default elsewhere is often `nauvis` — never assume).

Do **not** clone shared mechanics here. Belts / inserters / pipes / drills / assemblers / steam poles stay in their surface-agnostic skills (`belt-lanes-and-splitters`, `inserter-mechanics`, `fluid-pipe-networks`, `setup-mining-drill`, `craft-place-crafting-machine`, `power-poles-and-steam`, …). This skill only teaches what is **unique on Fulgora**.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `surface` | Live surface id — confirm agent is on Fulgora before acting (`fulgora`). |
| attractor `name` | `lightning-rod` or `lightning-collector` — confirm via **`get_item`**. |
| scrap / recycle | Resource `scrap`; machine `recycler`; products from live **`take`** / observe — never invent yields. |
| EM path entities | e.g. `electromagnetic-plant` and holmium intermediates — confirm unlock/recipe via **`get_item`** / **`get_research`**. |

## When

Character is on (or about to act on) **Fulgora**, and the missing how is lightning protection/power from storms, scrap mining+recycling, holmium / electromagnetic crafting, or building on plateau islands beside oilsands — not a shared belt/inserter/pipe tutorial.

## Workflow

### 1. Confirm Fulgora + chart

1. **`get_state`** / live position — know where the agent stands; pass the real **`surface`** on subsequent tools.
2. Chart with **`move`** + **`observe`** / **`inspect_terrain`** (charted-only; no fog oracle). Prefer **`find_nearest`** for charted scrap / entities when exploring a known area.

### 2. Oilsand islands (plateau vs oil ocean)

1. **`inspect_terrain`** around candidate tiles — read `counts` / `sample` tile names, `walkable` / `blocked`, and `flags`. Oilsand / oil-ocean tiles are **not** normal factory land: most buildings cannot place there (exceptions are live engine facts — rail supports, later foundation tech — confirm with **`place_preview`**, never invent).
2. **Factories belong on plateau islands.** Before **`place`**, compose **`inspect_terrain` → `place_preview` → `move`/`place`**. Green `place_preview` ≠ inventory or build reach.
3. **Island gaps** — islands are often farther apart than poles/roboports can bridge without foundation. Treat each island’s power/logistics as local until live **`observe`** shows a real connection. Do **not** invent cross-oilsand place for poles.
4. **Heavy oil coast** — an **`offshore-pump`** on the **edge** of oil ocean yields **heavy oil** (not water). Preview with **`place_preview`** (`directions=cardinals` when useful). Pipe the fluid with **`fluid-pipe-networks`**; do not restate the full pipe tutorial here. Verify fluid identity from live **`fluidboxes`** (`name`/`amount`) — never invent `heavy-oil`.

### 3. Night storms + lightning rods / collectors

1. Night storms strike unprotected metal/buildings (electric damage). Natural Fulgoran attractors / ruins may absorb some strikes — still **`observe`** coverage needs; do not assume the whole island is safe.
2. **`get_item`** `name=lightning-rod` or `lightning-collector` — unlock (planet discovery / Fulgora techs), craft cost, footprint. Both craft **only on Fulgora** (magnetic-field lock) — if `craft` / `get_item` says locked elsewhere, that is expected. Prefer one parameterized attractor `name` (#182) — do **not** mint separate tip skills per tier.
3. Craft/gather → **`place`** attractors on **plateau** tiles with clear footprints; connect them into the island electric network (poles via existing power skills — not duplicated here).
4. **Power from strikes** — rods/collectors convert captured strikes into electricity into the grid, then drain. Storms are **night-biased**; daytime needs stored energy. Place **`accumulator`** (shared entity — confirm with `get_item`) on the same network and verify with **`observe`** / machine **`status`**. There is **no** MCP lightning-coverage overlay or “hover protection GUI” — do **not** invent one. Infer protection from attractors placed with overlapping reach (live prototype reach via `get_item` / observe) and from buildings **not** losing `health_ratio` after night ticks.
5. **`lightning-collector`** is the larger-reach / higher-capture attractor; same place → power-network → verify loop as the rod.

### 4. Scrap mining + recycling

1. Scrap is Fulgora’s mineable resource (`resource_name`: **`scrap`**). Find with **`observe`** / **`find_nearest`**; mine with **`setup-mining-drill`** (`entity` + `resource_name=scrap`) or hand-**`mine`** — do not fork a Fulgora-only drill skill.
2. Scrap is **not** smelted like ore. Unlock/place a **`recycler`** via **`get_item`** → craft/place (compose `craft-place-crafting-machine` only when that entity is a crafting-machine placeable; otherwise craft + **`place`** directly after `get_item`).
3. **Recycler recipes are furnace-style (auto from input)** on current MCP — **`insert`** the item to recycle into `input`; do **not** call **`set_recipe`** on a recycler (assembling-machine-only; furnaces return `not assembling-machine`). Confirm live with observe / errors — never invent a `recycle` MCP tool.
4. **`take`** / **`get_entity_inventory`** outputs. Scrap recycling yields a **random weighted mix** (gears, ice, circuits, **holmium-ore**, …) — treat each craft’s product as live inventory fact; do **not** hardcode guaranteed outputs per craft.
5. Further recycling of intermediates (gears → plates, ice → water recipes, etc.) uses the same recycler/`insert` pattern or fluid/chem machines — confirm each recipe with **`get_item`** (fluid rows are catalog-visible too: `get_item(name="water")` resolves #807). Pipe water/oil with **`fluid-pipe-networks`**.

### 5. Holmium / electromagnetic path

1. **Holmium ore** comes from scrap recycling (no holmium patch). Collect via recycler output; never invent free holmium.
2. Holmium intermediates (**holmium solution**, **electrolyte**, plates, …) and **electromagnetic science pack** — browse with **`get_item`** / **`get_research`**; fluid steps are catalog-checkable (`get_item(name="holmium-solution")` resolves a `type='fluid'` row with producing recipes — #807). Fluid steps need real pipes + live `fluidboxes` (compose `fluid-pipe-networks`).
3. Place **`electromagnetic-plant`** (Fulgora-craft-locked crafting machine) with the usual craft→**`place`** path; configure recipes with **`set_recipe`** when the entity is an assembling-machine, then **`insert`** ingredients. Verify with **`observe`** / inventories / `status`.
4. Do **not** invent quality, module, or GUI-only EM controls. Module slots stay OOS (#163).

## Errors

| MCP / mod text | What to do |
|---|---|
| `cannot place` on oilsand / ocean | Move to plateau; re-`inspect_terrain` + `place_preview` |
| `out of range` | **`move`** closer; retry |
| `missing items` / `recipe locked` | Craft/gather or finish unlock techs via live `get_item` / `get_research`; never invent |
| `not assembling-machine` on recycler `set_recipe` | Expected — use **`insert`** for auto-recipe recycle |
| empty `fluidboxes` / wrong fluid `name` | No fluid or wrong network — fix pipes/pump; never invent `heavy-oil` / water |
| attractors placed but buildings damaged at night | Coverage gap — add rods/collectors from live reach; re-`observe` `health_ratio` |
| craft of rod/collector/EM plant fails off Fulgora | Magnetic-field / planet craft lock — craft on Fulgora |

## Memory

Optional: note a failed island edge tile or recycle stall in player ai-memory (`player` / `session1`). Always re-`observe` / re-`inspect_terrain` live — never trust stored scrap amounts, fluid names, or lightning coverage. Never write into delivery `factogent`.

## Out of scope

Shared belts/inserters/pipes/steam/lab feed (other skills). Space platforms (#422). Other planets’ unique skills. Strategy / “what to build next.” Lua, shell, raw RCON. Inventing lightning-GUI, fluid-insert, or recycle MCP tools.
