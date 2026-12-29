---
name: chop-tree
description: How to chop living trees for wood via Factorio MCP — few-second fell, optional stump corpse (buildable / does not block place), inventory wood check; duration is a one-call gate not a 10s ritual; surface-agnostic.
---

# Chop tree

Hand-chop a **living** tree into **wood** with Factorio MCP `mine`. Shared mechanic — surface-agnostic (Nauvis forests are common; same verbs anywhere trees exist). Compose this skill when you need fuel wood, chests, or poles — not for ore patches (`setup-mining-drill`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| Tree prototype | Live entity **name** from a prior hit (e.g. `tree-05`, `dry-hairy-tree`). There is **no** entity named `tree`. |
| Count / fuel need | How much wood you need is the caller’s choice; this skill only teaches one fell cycle. |

## When

Need wood from trees (boiler/drill/inserter fuel, `wooden-chest`, poles, …). Starter inventory already has **wood×1** — chop when that is gone or thin.

## Workflow

### Expected flow (not a 10s ritual)

Vanilla trees typically **fall in a few seconds**, leave loot in character main, and often leave a remnant:

1. Living `tree-…` / `*-hairy-tree` → **`mine`** starts (`ok` + `status=mining`).
2. Within ~**1–3s** wall-clock the tree depletes → wood lands → mining clears (often **before** the 10s gate ends).
3. Tile afterward: either **empty** or a `*-stump` **`type=corpse`** — not a second wood source. That stump **does not block `place`** — you can build on the same tile (confirm with **`place_preview`** / **`place`**; do not treat stump as a living tree or a blocked footprint).
4. Success SoT is **`get_inventory` wood went up** (and the living prototype is gone). Do **not** wait out all 10s, and do **not** remine the same spot hoping for more.

**`duration` guidance:** default **10** is a **safe one-call budget** so one gated `mine` finishes a common tree without mid-fell. It is **not** “trees take 10 seconds.” Prefer **omit `duration`**. Explicit short `duration` on a living tree is **floored to 10** (#474) so `duration:1` cannot mid-fell into an unminable stump.

### Prototype variance (do not thrash on deltas)

Trees are **not** identical. Wood yield and stump leftover **vary by prototype** — never assume a fixed `+N` wood or that a stump must appear.

Illustrative play examples (shape, not a loot table):

| Kind (examples) | After a full fell | Rough wood shape |
|---|---|---|
| Dry / dead hairy trees | Often **no stump** (tile empty; some have **no** `*-stump` prototype) | Small gain (e.g. about **+2**) |
| Common `tree-NN` (e.g. `tree-05`) | Often `tree-NN-stump` **`type=corpse`** | Larger gain (e.g. about **+8**) |

Live deltas differ — a surprising `+2` / `+4` / `+6` is still a **successful chop**. Remining the same tile because the delta “looked small” causes `no resource` thrash.

### MCP sequence

1. **`get_inventory`** — note current `wood`.
2. **Find a living tree** — **`observe`** / **`observe_counts`** / **`find_nearest`** with **`type=tree`** (category filter — preferred first search). Factorio has many tree prototypes (`tree-01`…, `dry-hairy-tree`, …) and **no** entity named `tree`; **`name=tree` always misses**. After a hit, use that row’s concrete **`name`** for later filters / **`mine`**. Optional: filter `name` with a known live prototype only. Skip names ending in `-stump`.
3. **`move`** to a **clear stand beside** the tree, within **resource reach ≈2.7** (trees use the same **`resource_reach_distance`** as ore — not building **`reach_distance` 10**; see **`coordinates-and-terrain`**). Do **not** pass the living tree’s entity **`position` (center)** as the `move` goal — trees collide with the player; exact centers sync **`invalid destination`**. Pick an open neighbor tile (≥1 away from the center for a real walk; closer than ≈2.7 to the collision box); settle with **`wait(until="move")`**. (Optional nested `mine.move` to that stand when already targeting one tree; follow that `mine` with **`wait(until="mine")`**, which covers both the walk and the mining.)
4. **`mine`** at the **tree** coords (entity center is fine for `mine` aim) with the live prototype **`name`** (never type id `tree`) — **omit `duration`**. Sync reply is prompt: `ok` + `status=mining` (and usually `duration_ticks=600` as the gate). Dense forests are OK — the engine mines the named target entity. Do **not** cancel mid-job with a new `move`/`mine` (cancel can leave a stump).
5. **Wait** with **`wait(until="mine")`** until mining clears (typically a few seconds). Then **`get_inventory`** — confirm wood increased (success SoT is wood delta / living name gone — not `health_ratio`).
6. **Stop on that tile.** If `observe` shows `*-stump` (`type=corpse`) or the living name is gone, pick **another living** tree for more wood. Sync `no resource` on remine is **expected**, not a broken tool. A leftover stump is fine to **`place`** over — compose place skills; do not chop again just to “clear” it.

**Do not** treat post-fell quiet stop as “chop failed” — deplete clears the job **without** `last_error` (#474). Re-check inventory first.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** within ≈2.7 resource reach of the trunk; retry |
| empty `find_nearest` / observe with `name=tree` | Wrong filter — there is no entity named `tree`. Retry with **`type=tree`**, then mine the hit’s prototype `name` |
| `unknown entity (use prototype…)` | Pass live tree prototype from observe/`find_nearest` hit — not type id `tree`; also common when remine invents a non-existent `*-stump` name |
| `no resource` right after wood gained / living tree gone | **Success path done** — do not remine stump or same coords; chop a **new** living tree |
| `no resource` on `*-stump` | Expected — stumps are not trees; leave them (they are **buildable** corpses, not blockers) |
| empty wood delta after settle | Wrong target, cancelled mid-mine, or out of range — re-search with **`type=tree`**; omit `duration` (short values floor to 10 on trees) |
| `invalid destination` / walk errors | Often aimed at the **tree center** (or another entity blocker) — re-`observe`, pick a **clear stand beside** the tree (do not trust `inspect_terrain.walkable` alone under forests); then mine |
| `stuck (tree)` after `move` | Walk ended in a tree-collision pocket — fell a **living** tree that collides the pocket, then re-`move`. Not a mine-duration bug. |

No Lua, shell, or raw RCON. No goals / next milestones.

## Memory

Optional: note a failed mid-fell duration or stump thrash in player ai-memory (`player` / `session1`). Always re-`observe` / re-`get_inventory` live — never store wood counts or stump coords as truth. Never write into delivery `factogent`.

## Out of scope

Ore / ground-pile `mine` loops (`setup-mining-drill`). Mining **placed** buildings / belts / poles / pipes to rearrange (`pickup-placed-entities` — same MCP `mine`, different target). Nauvis-only coast/cliff facts (`nauvis-unique-properties` — cross-link only). Strategy / how much wood to stockpile.
