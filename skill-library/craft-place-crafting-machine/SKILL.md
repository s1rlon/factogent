---
name: craft-place-crafting-machine
description: How to craft and place crafting-machine entities via Factorio MCP — parameterized by name (assembling-machine-1|2|…); get_item → craft → clear footprint → place → observe; set_recipe after place; no per-tier one-off skills.
---

# Craft + place crafting machine

One how-only skill for **crafting-machine** placeables — same consolidation shape as parameterized miner/drill (#182): **parameters select the entity**, not a new skill per machine tier.

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Vanilla item / placeable entity id (`assembling-machine-1`, later `-2` / `-3`, …). Confirm live via **`get_item`**. |

Never invent unlocks, costs, or footprints. Curriculum gate (#290) uses **`name=assembling-machine-1`** after Automation. Placed machines may have **no recipe** — configure afterward with MCP **`set_recipe`** (#253), then `insert` ingredients; this skill stops at place.

## When

You already need a crafting-machine item or entity on the map (caller chose `name`). For `assembling-machine-1`, technology **`automation`** must be researched first.

## Workflow

1. **`get_item`** `name=<name>` — confirm unlocked / ingredients / `place_result` / live **`tile_width`×`tile_height`**. Re-`get_research` if locked. Never invent sizes (assembler-1 is 3×3; drills/furnaces differ). The same row carries catalog throughput math: `recipes[].energy` (craft seconds at speed 1) and sparse **`machine_stats`** (`crafting_speed`, `module_slots`, `max_energy_usage_w`, …) — machine throughput = `crafting_speed * products / energy` (products from the recipe row); size lines from the catalog, never from guesses (#728). For a **placed** machine, `get_entity` → `recipe_rates` is the live per-second answer (modules/beacons included) (#844) — the catalog math stays for pre-placement planning.
2. **`get_inventory`** — prefer **leaf** ingredients for the unlocked recipe (compose plate skills as needed). Engine **`allow_intermediates`** autocrafts gears/circuits/cables — see **`hand-craft`**. Never invent.
3. **`craft`** `recipe=<name>` → **`wait(until="craft")`** → confirm ≥1 held with **`get_inventory`**.
4. **Clear footprint** — compose **`coordinates-and-terrain`**: call **`observe_map`** first to spot open 2D land, water `~~`, obstacles (`TT`/`RR`/`##`), and neighbor footprints (prefer over deprecated `inspect_terrain`); read live **`tile_width`/`tile_height`**; clear that rectangle around the planned **entity center** (not an NW-corner guess). **`observe`** / **`move`** within **build distance ≈10** but **stand outside** the pad. Avoid **living** trees, rocks, water, and existing machines. After **`chop-tree`**, a leftover `*-stump` **`type=corpse`** is **buildable** — it does **not** block **`place`** / **`place_preview`**; do not remine or relocate just to clear a stump.
5. **`place`** `name=<name>` with **`x,y` = entity-center aim** (assembler-1 is odd 3×3 → prefer `.5`; `place_preview` `valid[]` integers are pre-snap). Confirm player-force entity via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count); trust returned/`observe` **`position`** + `tile_*` for the real snapped center and occupied tiles. Wrong center / need to rearrange → **`mine`** the placed machine (expected pickup — item returns to main; **`pickup-placed-entities`**), then re-`place`; there is no separate deconstruct MCP.

Optional: skill **`critic-check`** for the caller’s quest gate (e.g. `belt-mall` when `name=assembling-machine-1`; gate = `get_milestones(id)` → `status == "done"`, #814).

## Errors

| MCP / mod text | What to do |
|---|---|
| `recipe locked` | Required tech not researched — re-`get_item` / `get_research`; for assembler-1 finish Automation first |
| `missing ingredients` | Gather/craft the named ingredients; never invent |
| `cannot place: …` / bare `cannot place` | Step off pad / clear occupied / re-aim land — see **`coordinates-and-terrain`**; re-`observe` |
| `out of range` | **`move`** within build ≈10 (off the pad); retry place. After place, **`set_recipe`** / insert also need reach ≈10 |
| `missing items` | Craft the machine first; never invent the item |

No same-tick assumptions. Recipe config is **`set_recipe`** after place (not part of this skill). To **verify** a configured recipe, **`observe`** the machine — entity rows now carry **`recipe`** (current recipe; charted fog: player-force crafters/ghosts only) plus **`unit_number`** identity, so no `set_recipe` re-call is needed to confirm what a machine is set to (#505). Do **not** add sibling skills per assembler tier.

## Memory

Optional: note failed place tiles in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store inventory/map as truth. Never write into delivery `factogent`.

## Out of scope

Recipe set/clear (use MCP **`set_recipe`** after place — furnaces stay `insert`-only), post-place **`rotate`** / **`flip`** via MCP, ore/pile `mine` loops, belt/inserter factory lines, module slots. Placed-entity pickup/deconstruct SoT is **`pickup-placed-entities`**. Parameterized miner skill is `setup-mining-drill` ([#182](https://github.com/s1rlon/factogent/issues/182)); smelt/plates consolidation remains deferred on that Issue.
