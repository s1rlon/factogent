---
name: pickup-placed-entities
description: How to pick up / deconstruct placed entities via Factorio MCP mine — machines, belts, inserters, poles, pipes, chests, …; mine returns the place-result item plus all entity inventory contents to character main; no separate building-deconstruct tool; ground piles use pickup_items; mine then re-place when rearranging; surface-agnostic.
---

# Pickup placed entities

**`mine`** on a **placed, minable building** is the expected **building pickup / deconstruct** path — same as vanilla hand-mining a machine. There is **no** separate building-deconstruct MCP. Mining / picking up a placed entity returns the **place-result item** and **all of that entity’s inventory contents** (fuel, input, output, chest stacks, lab packs, …) into character **main**, then **`place`** again is how you rearrange a factory. That success is **not a bug**. Verify with **`get_inventory`** — do not invent loot tables or assume the machine was empty. **Loose ground piles** → **`pickup_items`** (not this skill).

Shared mechanic — surface-agnostic. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Live placed entity **prototype** from **`observe`** (`transport-belt`, `inserter`, `small-electric-pole`, `pipe`, `assembling-machine-1`, `burner-mining-drill`, …). |
| `x`, `y` | Aim near the entity body **`position`** (prefer live observe coords; see **`coordinates-and-terrain`**). |

## When

Need to clear a tile, move a belt/inserter/pole/pipe run, fix a wrong placement, or recover a machine into inventory before rebuilding. Facing-only mistakes → prefer MCP **`rotate`** / **`flip`** then re-`observe` (do not mine just to turn). Wrong tile / rearrange / clear a blocker → **mine → re-place**.

## Workflow

### What `mine` covers here

1. **Anything you placed that Factorio will hand-mine** — including **belts** (and underground / splitters), **inserters**, **electric poles**, **pipes** / pipe-to-ground / pumps, chests, furnaces, drills, assemblers, boilers, engines, walls/gates/turrets, logistic chests, … — not only “big machines.”
2. Progressive **`mining_state`** returns the **place-result item** **and all inventory contents** from that entity into character **main** (fuel + every machine/chest/lab stack the engine hand-mines with the building). Confirm before/after with **`get_inventory`** / live observe — do not invent loot tables.
3. **Not** this skill: living **trees** → **`chop-tree`**; **item-on-ground** piles → **`pickup_items`** (compose `move` into ≈1 tile); **resources** → miner / plate skills (`setup-mining-drill`, …).

### MCP sequence (one entity)

1. **`observe`** the entity — confirm `name`, `position`, footprint. Unnamed aim on the building’s tiles mines that building. Prefer **`name=`** when anything is close; prefer aiming the body center, not an adjacent ore tile under a covering machine.
2. **`get_inventory`** — note counts for the place-result item **and** any fuel / input / output / chest stacks you expect to recover so you can verify the full pickup.
3. **`move`** within **reach ≈10** tiles (same as place / `set_recipe` interact — not ore’s **≈2.7**; see **`coordinates-and-terrain`**); settle with **`wait(until="move")`**.
4. **`mine`** at the entity coords with optional **`name=<prototype>`** so find prefers that building. Omit short tree-style duration rituals — a placed building usually finishes quickly under the default gate; settle with **`wait(until="mine")`**.
5. **`get_inventory`** — confirm the place-result item **and** the entity’s former inventory contents landed in **main**. **`observe`** — entity gone from that tile.
6. **Re-`place`** at the new tile when rearranging (compose the matching place skill: belts → `belt-lanes-and-splitters`, inserters → `inserter-mechanics`, poles/steam → `power-poles-and-steam`, pipes → `fluid-pipe-networks`, assemblers → `craft-place-crafting-machine`, …). Clearance / `.5` centers → **`coordinates-and-terrain`**.

### Intentional vs accidental

| Intent | Expected |
|---|---|
| Mine a belt / inserter / pole / pipe / machine you mean to move | Pickup — place-result item **plus all its inventory contents** in character main; re-place. Prefer **`name=<machine>`** / body aim |
| Mine ore / piles **under** a drill **or assembler / other machine** footprint | Accidental deconstruct risk. Sync **`blocked by entity (<name>)`** when find is the pile/resource under a covering building — do **not** mine. Clear piles with **`pickup_items`** after **`move`** into ≈1 tile; hand-mine **adjacent uncovered** ore only; or intentionally pick up the machine with **`name=<machine>`** |

Do **not** file “mine destroyed my building” as a tool bug when you aimed a placed entity (or its footprint) on purpose. Do **not** invent mining under cover to clear piles — walk in range and **`pickup_items`**.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** within ≈10 tiles; retry |
| `no resource` | Wrong aim / already gone / unminable remnant — re-`observe`; ground piles → **`pickup_items`**, not a second building tool |
| `blocked by entity` | Pile/resource under a covering building — do not remine; **`move`** next to the pile and **`pickup_items`** |
| `unknown entity (use prototype…)` | Pass the live prototype from observe — not a type id |
| inventory gained the building unexpectedly while “mining ore” | Under-footprint selection (pre-cover-reject) — stop; re-place the machine; clear drop piles with **`pickup_items`**; mine uncovered ore only |
| `cannot place` after pickup | Footprint still blocked or wrong tile — **`coordinates-and-terrain`** / **`place_preview`**; leftover tree **stumps** are buildable (`chop-tree`) |

No Lua, shell, or raw RCON. No goals / next milestones.

## Memory

Optional: note a bad rearrange tile in player ai-memory (`player` / `session1`). Always re-`observe` / re-`get_inventory` live — never store entity presence as truth. Never write into delivery `factogent`.

## Out of scope

Tree fell (`chop-tree`). Ground-pile collect (`pickup_items` / `setup-mining-drill`). In-place fast-replace (`fast-replace`). Strategy / which buildings to tear down.
