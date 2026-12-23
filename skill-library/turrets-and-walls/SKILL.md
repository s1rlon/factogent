---
name: turrets-and-walls
description: How to place early walls and gun turrets and feed turret ammo via Factorio MCP — parameterized by entity/ammo name; MCP-honest ammo path (no invented turret inventory key); surface-agnostic; no combat strategy.
---

# Turrets and walls

Place **walls** / **gates** and **turrets**, then feed **ammo** so automated defenses can fire. One parameterized how-skill for shared early-defense place + ammo logistics on any surface (#182 / #416 / #375). Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Wall / gate / turret item id — confirm live via **`get_item`** (`stone-wall`, `gate`, `gun-turret`, …). |
| `ammo` | Ammo item id for the turret type — confirm live via **`get_item`** (e.g. `firearm-magazine` for `gun-turret`). |
| path / tiles | Live positions from **`observe`** (clear land tiles; line of wall segments; turret footprint). |

Character combat / shoot / flee stay out of scope ([#97](https://github.com/s1rlon/factogent/issues/97)). This skill is place + ammo feed only — no threat ranking, nest clearing, or “when to defend” strategy.

## When

Need walls, gates, or turrets on the map, or need magazines delivered into a placed turret’s ammo slots. Practice place/feed without enemies present — verification is entity + inventory/observe, not combat outcome.

## Workflow

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, `tile_width`/`tile_height`. Re-`get_research` if locked. Never invent unlocks or footprints (walls/gates are usually 1×1; turrets differ — read live dims).
2. **`get_item`** `name=<ammo>` when feeding a gun turret — confirm the ammo type matches the turret. Never invent ammo ids or free magazines.
3. **`get_inventory`** — ensure enough of `name` (and `ammo` in **main** when you will `insert` into a chest). Craft/gather first. Character **`ammo`** inventory is for the character’s own guns — it is **not** a turret fill API.
4. **Clear tiles** — **`observe`** / optional **`place_preview`**; **`move`** within build distance. Walls need contiguous clear land tiles; leave turret footprint clear of trees/rocks/machines.
5. **`place`** each wall / gate / turret with **`direction`** when the entity supports it (`north` / `east` / `south` / `west`, … — Factorio 2.1 MCP enum). Confirm player-force entities via **`observe`** / **`observe_counts`**. Wrong gate facing → MCP **`rotate`** (when the engine allows) then re-`observe`; if `cannot rotate`, re-place. For straight `stone-wall` segments prefer **`place_line`** (one axis-aligned call, default step 1 — verify with `observe`, #910).
6. **Ammo feed (MCP-honest)** — machine `insert` / `take` / `get_entity_inventory` only accept **`fuel` / `input` / `output`**. Turret ammo is **not** those keys — do **not** invent `inventory=ammo` on `insert`. Feed a gun turret by composing:
   - Place a **chest** beside the turret (or use an existing one).
   - **`insert`** `inventory=output` `item=<ammo>` into the chest (chests use `output` as their inventory key).
   - Place an **inserter** from chest → turret (`inserter-mechanics`); verify pickup/drop with live **`observe`**.
   - Confirm delivery by **`observe`** / **`observe_counts`** on the turret (and chest remaining via **`get_entity_inventory`** `inventory=output`). Do not assume magazines forever — re-check live.
7. **Powered / fluid turrets** — later turret `name`s may need electric poles or fluid pipes. Compose existing power / pipe skills; never invent power or fluid into the entity. Early `gun-turret` + magazine path needs neither.
8. **Verify place** — **`observe`** walls/turrets at the intended tiles; **`observe_counts`** for tallies. Empty ammo / wrong ammo stall firing — re-check chest + inserter handoff, not character gun slots.

Do **not** mint per-entity tip skill IDs (`gun-turret-*`, `stone-wall-*`, planet-prefixed defense twins). Surface-agnostic: same place/feed procedure on any planet/platform; unique surface properties stay in `*-unique-properties` skills.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather the named wall/turret/ammo; never invent |
| `cannot place` | Clear footprint / pick another tile; re-`observe`; optional **`place_preview`** |
| `no inventory` / `cannot insert` on a **turret** | Expected for `fuel`/`input`/`output` — use chest `output` + inserter feed; do not invent a turret ammo inventory key |
| `no inventory` on wall/gate | Expected — walls/gates are not machine inventories |
| placed but turret idle | No / wrong ammo, inserter facing miss, chest empty, or (for electric/fluid tiers) no power/fluid — re-`observe` and adjust feed; do not invent shoot tools |

No Lua, shell, or raw RCON. No character combat MCP. Laser/flamethrower/artillery specifics beyond parameterized `name` + composed power/fluid stay later; do not sprawl per-tier skills (#182). No strategy text.

## Memory

Optional: note a failed wall tile or inserter facing in player ai-memory (`player` / `session1`). Always re-`observe` live before place/feed — never trust stored coords or ammo counts. Never write into delivery `factogent`.

## Out of scope

Goals / base layout strategy. Invented turret-ammo MCP keys. Per-tier tip skill IDs.
