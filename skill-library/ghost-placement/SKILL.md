---
name: ghost-placement
description: How to reason about Factorio ghosts for place / build / reach / collision via Factorio MCP — construction ghosts vs place_preview greens; get_item/observe boxes; blueprint capture → ghost-only stamp → pre-bot hand revival.
---

# Ghost placement

How **ghosts** relate to **`place`**, build reach, and collision on Factorio MCP. Two different meanings — do not mix them. Compose with **`coordinates-and-terrain`** for center-aim / odd-even snap / FoW. Act only through Factorio MCP (`factorio_*`). Surface-agnostic.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Place-result / inner entity id (`ghost_name` when reading a construction ghost; `place` / `place_preview` / `get_item` item or entity id). |
| `x`, `y` | Focus / **`place` entity-center aim** (never footprint NW corner). |
| `direction` | Optional Factorio 2.1 facing for `place` / `place_preview` — pick from **`get_item` → `orientation`** when ports/facing matter. |

## When

Need to know whether a construction ghost blocks place, how far you must stand, what collision extent to clear, how to read ghost rows vs green preview sites, or how to run the blueprint capture → ghost-stamp → revival loop — without inventing bot-construction verbs.

## Workflow

### Two meanings of “ghost”

1. **Construction ghost** — world entity `name`/`type` is `entity-ghost` or `tile-ghost`. Observe row: **`ghost: true`**, inner prototype in **`ghost_name`**. Not a finished machine.
2. **Placement preview** — vanilla “holding an item” green/red boxes. MCP analogue is **`place_preview`** (charted `valid[]` / `checks[]`). That is **not** an observe `entity-ghost` row.

### What MCP `place` actually does

1. **`place`** spends the place-result item from character **main** and **`create_entity`s a real building** — it does **not** stamp construction ghosts.
2. Success → re-**`observe`** with **`ghost: false`** (or match the real `name`); `ghost: true` / `ghost_name` alone is **not** place verify.
3. Loose **item-on-ground** piles on the footprint are usually non-blockers. On **successful** **`place`**, piles inside the new footprint vacuum into character **main** (inventory-full leaves remainder). **`place_preview`** is placeability-only (product SoT — retired MCP name `can_place` is migration-only); green ≠ vacuum. Use **`pickup_items`** for intentional F-collect / leftovers outside the stamp (geometry SoT → **`coordinates-and-terrain`**).
4. **Blueprint loop (#96).** **`capture_blueprint`** (read-only explored-box capture → native `0eNr...` string + compact BOM summary; **store captured strings in player / `session1` ai-memory `layouts/<slug>.md`**, never the character backpack — no blueprint books in v0) → **`place_blueprint`** (stamp **ghosts only**: `build_mode.normal`, cardinal `direction`, charted-only FoW on the rotated bbox, **no** reach / items / character presence needed — cross-surface map-view stamping OK) → **`build_ghosts`** (pre-bot hand revival within `build_distance`, spending real character-main items; once construction robots unlock, bots build stamped ghosts automatically). Ghosts are still **not** finished buildings — `observe` keeps `ghost=true` / `get_milestones` still needs real entities. Hand path without blueprints stays: craft/hold items → **`place_preview`** → **`move`** → **`place`**.

### Read boxes before place (collision)

1. **`get_item`** `name=<item>` when `place_result` is set → **`tile_width`/`tile_height`** plus optional **`collision_box`/`selection_box`** (`left_top`/`right_bottom` relative to entity center, +x east / +y south). Boxes are usually **inset** vs the full tile square (character can slip beside buildings).
2. Same dims/boxes appear on **`observe`** rows for **placed** entities and for **construction ghosts** (footprint/boxes/orientation come from the inner placeable named by **`ghost_name`**). Observe boxes rotate for live **cardinal** `direction` only; non-cardinal 16-way leave north-reference; **mirroring not applied**.
3. Use live boxes + tile footprint for **stand-off and clearance planning**. Do **not** invent offsets or assume “everything is 3×3.”
4. Engine placeability SoT remains **`place_preview`** / **`place`** (`can_place_entity` `manual` → green or `cannot place`). Boxes explain *how big*; they do not replace the preview.
5. **Do construction ghosts block place?** Treat `entity-ghost` / `tile-ghost` as **markers**, not solid blockers like living trees or finished machines. Manual **`place`** / **`place_preview`** usually succeed on a ghost tile (engine replaces the ghost when the real entity stamps). Do **not** invent “mine the ghost first” unless live `place_preview`/`place` says `cannot place` — then re-`observe` for a real blocker.

### Build reach vs collision vs inventory

| Check | Tool / field | Fail string / signal |
|---|---|---|
| Inventory held | `get_inventory` / place spend | `missing items` |
| Within character **`build_distance`** (vanilla **≈10**) of the aim | `place` (before spend) | **`out of range`** — **`move`** closer, still **outside** the footprint (resource `mine` is shorter ≈2.7 — see **`coordinates-and-terrain`**) |
| Tile / collision / character-on-pad / terrain | `place_preview` then `place` | green ≠ success; charted single-point may include `reason`; `cannot place: …` suffixes on place |
| Fog | charted-only `place_preview` / `inspect_terrain` | empty/`ok` — explore; do not treat fog as clearance |

Compose: **`get_item`** (dims + boxes + orientation) → **`inspect_terrain`** / **`place_preview`** (charted) → **`move`** in range off the pad → **`place`** → **`observe`** real (non-ghost) entity.

### Construction ghosts in observe

1. Tallies: **`observe_counts`** → optional **`ghost_counts`** keyed by inner name; `counts` may still show `entity-ghost` / `tile-ghost`.
2. Detail: **`observe`** `ghost=true` pages only ghosts; each row has **`ghost_name`**, position, force, and when available the same footprint/boxes/orientation as the inner placeable.
3. Filter **`ghost=false`** (or omit ghosts) when verifying a finished building. Critic / milestone proofs reject ghosts — a ghost of a lab is not a lab.
4. Do **not** treat a construction ghost as proof that **`place`** already succeeded. Finish ghosts with **`build_ghosts`** (pre-bot, items in hand, within `build_distance`) or let construction robots build once unlocked — never invent other bot-build verbs.
5. Clearance planning: prefer **`ghost=false`** / real entity names when hunting blockers; a lone `ghost=true` + **`ghost_name`** row is unfinished intent, not a finished pad.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | Beyond **`build_distance` ≈10** for `place` — **`move`** nearer; stay off the footprint; retry `place` |
| `cannot place: character on footprint` | **`move`** off the pad; retry; optional **`place_preview`** `reason` |
| `cannot place: occupied by <name>` | Re-`observe` / **`mine`** owned blockers or re-aim; ghosts/stumps/piles/`type=resource` ore patches are not this class — do not mine ore to clear a false occupied reason |
| `cannot place: water` / `cliff` / `terrain` | **`inspect_terrain`** + re-aim land/coast |
| `cannot place: no resource in mining area` / preview `reason` `no resource in mining area` | Drill mining area missed ore — re-aim onto the patch; do not clear the pad |
| `cannot place` (bare) | Unclassified engine reject — re-`place_preview` / re-read **`collision_box`** / tile dims; do not invent fog reasons |
| `missing items` | Craft/gather the place-result; preview ignores inventory |
| `place_preview` green but `place` fails | Preview ignores inventory, reach, and character body — gather, move in range off pad, retry |
| only `entity-ghost` / `ghost_name` after “place” | Stamp did not land a real entity — re-`place` or re-`observe` with `ghost=false`; do not invent bot build |
| empty `place_preview` / fogged inspect | Uncharted — **`move`** to chart; not an invented green box |
| `empty blueprint` | Capture box held nothing capturable (or an import had empty setup) — widen / re-`capture_blueprint` a real box |
| `invalid blueprint string` | Not a Factorio `0eNr...` payload (import failed) — re-`capture_blueprint`; never hand-edit strings |
| `not a blueprint` | v0 accepts blueprint strings only — no blueprint books / deconstruction / upgrade planners |
| `blueprint too large` | Capture export exceeded 15872 bytes — capture a smaller box |
| `cannot place blueprint: blocked by <name> at (<x>,<y>)` / `cannot place blueprint: blocked` | Foreign entity (or unbuildable terrain) in the stamp area — re-`observe`, clear / move, or re-anchor |
| `uncharted` (capture / stamp) | FoW gate: the box or the **rotated** stamp bbox touches unexplored chunks — explore / **`move`** closer first |
| `character on different surface` (build_ghosts) | Revival needs the agent body on the ghost surface — **`move`** there first |

No Lua, shell, or raw RCON. No goals / “what to build next.”

## Memory

Optional: note a repeated bad pad or fog edge in player ai-memory (`player` / `session1`). Captured blueprint strings belong in player ai-memory `layouts/<slug>.md` (never the character backpack). Always re-read live **`get_item` / `observe` / `place_preview`**. Never write into delivery `factogent`.

## Out of scope

Blueprint **books** / in-game library GUI / deconstruction & upgrade planners / `forced` / `superforced` modes / bot-construction verbs beyond `build_ghosts` (#96 v0 scope). In-place fast-replace (`fast-replace`). Center-aim / odd-even snap detail (**`coordinates-and-terrain`**). Machine-specific place loops (steam, inserters, …). Strategy / milestones.
