---
name: science-pack-crafting
description: How to craft science packs in assembling machines via Factorio MCP — parameterize pack name (red-in-assembler / green / blue / …); set_recipe + insert/take; surface-agnostic; no research-next strategy.
---

# Science pack crafting

Craft **science packs in machines** (assemblers) with Factorio MCP. One parameterized how-skill (#182 / #408) — do **not** mint per-color tip IDs (`green-science-*`, `blue-science-*`, …). Surface-agnostic shared mechanics. Act only through `factorio_*`.

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Pack **recipe / item** id — confirm live via **`get_item`**. Common vanilla examples (not a curriculum): `automation-science-pack` (red, including **in an assembler**), `logistic-science-pack` (green), `chemical-science-pack` (blue). Later packs reuse the same procedure with a different `name`. |
| assembler | Placed assembling-machine entity (any tier that accepts the pack recipe) — place via **`craft-place-crafting-machine`** (`name=assembling-machine-1` / `-2` / …). |

Early **hand-craft** unlock for red packs stays in **`make-red-science`**. This skill is the **machine** path (including red after assemblers exist).

## When

You already need packs of a chosen `name` produced by an assembling machine (not hand-craft). Confirm unlocks and ingredients live — never invent tech, ratios, or “research X next.”

## Workflow

1. **`get_item`** `name=<name>` — confirm the pack is unlocked, list producing **`recipes`** / ingredients / products, and whether it is hand-craftable. Re-`get_research` if locked. Never invent ingredient lists or craft times: `recipes[].energy` gives exact craft **seconds at speed 1** and the machine's `machine_stats.crafting_speed` (same `get_item` catalog, e.g. on `assembling-machine-1`) gives assembler-count ratio math (`crafting_speed * products / energy`) — compute, don't guess (#728). For a **placed** assembler, `get_entity` → `recipe_rates` is the live per-second answer (modules/beacons included) (#844) — the catalog math stays for pre-placement planning.
2. **Assembler present** — if none on the map, compose **`craft-place-crafting-machine`** for a crafting-machine `name` the pack recipe can run in (confirm categories / unlock via **`get_item`** / **`get_research`**; never invent tier requirements). Confirm player-force machine via **`observe`** / **`observe_counts`**.
3. **Power** — assemblers need electricity. Compose **`power-poles-and-steam`** (or an existing live network) so the machine shares power with a generator. Do **not** invent free power or duplicate the steam tutorial here.
4. **`set_recipe`** at the assembler coords with `recipe=<name>` (optional entity `name` filter). Assembling-machines only (#253); furnaces stay insert-auto. Clear with omit/`""` if swapping packs — expect optional `removed` spill into character main / ground piles.
5. **Feed ingredients** — from live **`get_item`** rows for `name`, ensure ingredients in character main (**`get_inventory`**) or upstream machines. **`insert`** each item into assembler `inventory=input` (never into `output`). For continuous lines, compose **`inserter-mechanics`** / **`belt-lanes-and-splitters`** / **`machine-to-machine-feed`** when those skills are loaded — this skill does not redesign factory layouts.
6. **Oil / chem intermediates** (when `get_item` lists them for the chosen pack, e.g. many blue-pack paths) — compose **`oil-processing-basics`** / plate / circuit / engine skills as needed. Do not re-teach oil or steel here.
7. **Poll** — **`get_entity_inventory`** / **`observe`** / **`observe_counts`** until `output` holds the pack `name`. Crafting is real-time; no same-tick products. Bound the wait; if empty, check power, recipe, input, and blocked output.
8. **`take`** packs from `output` into character main (omit `count` to take all available packs, capped at 1000), or leave them for inserters feeding labs. Lab **place / feed / `set_research`** stays in **`lab-research-automation`** — this skill stops at packs in machine output or held main.

Live throughput check: **`get_production_stats`** (`type="item"`) verifies pack production vs lab consumption rates (`produced_per_sec` vs `consumed_per_sec`, cumulative `consumed_total`).

Do **not** mint per-pack sibling skills. Same procedure on any surface; planet-unique quirks belong in `*-unique-properties` skills.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry set_recipe / insert / take |
| `missing items` / `missing ingredients` | Craft/gather the named ingredients from live **`get_item`**; never invent |
| `recipe locked` / `unknown recipe` | Re-`get_item` / `get_research`; unlock via honest tech path — never cheat-enable; do not invent “research X next” |
| `not assembling-machine` | Aim **`set_recipe`** at an assembler, not a furnace / lab / chest |
| `no inventory` / `cannot insert` | Wrong entity/slot, full input, or insert into crafter `output` (take-only) |
| placed but idle / empty `output` | No power, wrong/cleared recipe, missing inputs, or output jammed — re-`observe` / `get_entity_inventory` |
| `cannot place` / blocked footprint | Clear tiles for the assembler; re-`observe` / compose craft-place skill |

No Lua, shell, or raw RCON. Module slots OOS (#163). No strategy text or milestone picking.

## Memory

Optional: note a failed recipe swap or jammed output tile in player ai-memory (`player` / `session1`). Always re-`get_item` / re-read inventories before acting — never store pack counts or recipes as truth. Never write into delivery `factogent`.

## Out of scope

Goals / which technology to research next / curriculum choice. Early red **hand-craft** unlock (`make-red-science`). Lab place/feed/`set_research` (`lab-research-automation`). Assembler craft+place only (`craft-place-crafting-machine`). Oil/chem how (`oil-processing-basics`). Belt/inserter line design details (`machine-to-machine-feed` / belt / inserter skills). Surface-unique science quirks.
