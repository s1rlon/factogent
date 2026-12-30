---
name: fast-replace
description: How to fast-replace compatible entities in place via Factorio MCP place fast_replace and fulfill queued upgrades with build_ghosts — parameterized by replacement name; surface-agnostic.
---

# Fast-replace

Upgrade or reorient a compatible occupant **in place** with engine
fast-replace, without mine+place. One parameterized how-skill for
tier upgrades, same-entity direction change, belt↔splitter, and
belt↔underground where the engine allows (#182 / #414). Act only
through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Replacement entity/item id — confirm live via **`get_item`**. |
| target | Live position / facing from **`observe`**. |
| `direction` | Optional Factorio 2.1 direction name for the new entity. |

## When

Need to swap a placed belt, underground, splitter, inserter, chest,
furnace, or assembler for a compatible occupant, change facing of
the same entity, or fulfill a queued `to_be_upgraded()` mark before
construction bots are online.

## Workflow

1. **`observe`** / **`get_entity`** the occupant — confirm prototype,
   position, facing, recipe, and inventories. Never invent unlocks.
2. **`get_item`** `name=<replacement>` — unlock / place cost.
3. **`get_inventory`** — hold the replacement item (`missing items`
   otherwise). Craft/gather first.
4. **`move`** within `build_distance` of the target tile.
5. Direct in-place replace: **`place`** with `name`, `x`, `y`,
   optional `direction`, and **`fast_replace: true`**. Engine
   `can_fast_replace` decides compatibility. Success may carry
   sparse `fast_replaced` / `replaced_name`. The replaced building
   item returns to character main; recipes, inventories, and belt
   items stay on the upgraded entity.
6. Same-entity **direction change** where the engine allows:
   `place` the **same** `name` at the same tile with a new
   `direction` and `fast_replace: true`. Prefer **`rotate`** when a
   post-place rotate is enough and fast-replace is not required.
7. **Belt ↔ splitter** and **belt ↔ underground**: `place` the
   replacement `name` on the occupied belt-family tile with
   `fast_replace: true` where the engine allows. Re-`observe` /
   `trace_network` after.
8. Queued upgrades (blueprint / upgrade marks): call
   **`build_ghosts`** in reach. It fulfills `to_be_upgraded()`
   entities with real items (`upgraded_count` / `upgraded` /
   `remaining_upgrades`). Underground pairs upgrade together —
   hold **two** replacement items. Once roboports and construction
   bots are online, bots fulfill queued upgrades automatically.
9. Verify with **`observe`** / **`get_entity`** and
   **`get_inventory`**. Empty-tile `place` (no occupant) still
   works when `fast_replace` is true and `can_fast_replace` is
   false.

Do **not** label **`mine` then `place`** as fast-replace.

## Errors

| MCP / mod text | What to do |
|---|---|
| `missing items` | Craft/gather the replacement; underground pairs need two |
| `out of range` | **`move`** closer; retry |
| `cannot place` | Incompatible footprint/terrain — re-`observe`; mine only if rearranging (`pickup-placed-entities`) |
| `bad arguments` | `fast_replace` must be a boolean |

## Memory

Optional: note a blocked upgrade tile in player ai-memory
(`player` / `session1`). Always re-`observe` live. Never write
into delivery `factogent`.

## Out of scope

`place_line` fast-replace. MCP `order_upgrade` / upgrade-planner
tool. Forced blueprint stamp. Strategy / which tiers to upgrade.
