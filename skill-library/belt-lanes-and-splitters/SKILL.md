---
name: belt-lanes-and-splitters
description: How to place transport belts and splitters and verify two-lane / splitter behavior via Factorio MCP observe — parameterized by belt/splitter tier; no per-tier tip skills.
---

# Belt lanes and splitters

Place **transport belts** (and underground / splitter siblings) and verify two-lane and splitter mechanics. One parameterized how-skill for all belt tiers (#182 / #299 tip paraphrase). Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Belt / underground / splitter item id — confirm live via **`get_item`** (`transport-belt`, `fast-transport-belt`, `underground-belt`, `splitter`, …). |
| path | Tile sequence and facing from live **`observe`**. |

## When

Need item transport on belts, or a splitter to merge / divide flows, and must respect **lanes**.

## Workflow

1. **`get_item`** `name=<name>` — unlock / craft / place cost. When `orientation.belt.items_move` is **`place_direction`**, items travel **toward** the facing passed to **`place.direction`** (yellow arrow). Match splitter tier to adjoining belt speed when possible (slower splitter bottlenecks a faster belt). Never invent unlocks.
2. **`get_inventory`** — ensure enough of `name`. Craft/gather first.
3. **Clear path** — call **`observe_map`** first to see the 2D belt corridor, obstacles (`TT`/`RR`/`##`/`~~`), and existing belt directions (`B^`/`U>`/`Sp`) at a glance (prefer over deprecated `inspect_terrain`), then **`observe`** for exact coordinates/ports; **`move`** within build distance. Confirm `tile_width`/`tile_height` via **`get_item`** (belts are usually 1×1; splitters differ — do not invent).
4. **`place`** each segment with **`direction`** (`north` / `east` / `south` / `west`, … — Factorio 2.1 MCP enum) matching desired travel from **`get_item` `orientation.belt`**. Confirm entities with **`observe`**. Belt-chain continuity is engine-confirmed: **`belt_neighbours` `{inputs, outputs}`** (compact `{name, position}` refs) on **`observe`** and **`place`** / **`rotate`** rows (#732) names the actually-connected belt-family entities — verify a chain without coordinate tracing (a missing side means nothing is connected there). For the whole connected section in one call — **`trace_network(x, y)`** on any belt / splitter / underground (an unnamed seed on a building’s tiles is that building) (`kind="belt"`, #786): `belt_count`/`bbox`, `heads`/`tails`, dead-ended `open_ends`, `splitters`/`undergrounds` (underground pairs bridge via `underground_belt_neighbour`), tile-matched `feeders`/`consumers`, and `contents.total` of visible items — FoW-honest (charted-only sections return static topology + `partial_visibility`, no live contents). Wrong segment / rearrange path → **`mine`** the belt/underground/splitter (expected pickup — **`pickup-placed-entities`**), then re-`place`; no separate deconstruct tool. For straight belt runs prefer **`place_line`** (one axis-aligned call, ≤50 sites; `direction` omitted auto-infers travel; `skip_existing=true` when extending a run — verify with `observe`/`trace_network`, #910).
5. **Two lanes** — every belt has a **left** and **right** lane relative to travel (`orientation.belt` / live `direction`). Items stay on the lane they occupy. Inserters drop onto one lane depending on which side of the belt they stand on. Verify occupancy via observe **`belt_contents.lanes`** / **`total`** — `side` is the engine lane id (`left` / `right`, plus underground/splitter extras); empty lane → `items: []`. Do **not** invent compass rotations of `side` from facing.
6. **Splitters** — a splitter takes up to two inputs and feeds up to two outputs, roughly even when both outputs can accept items; if one output backs up, flow continues on the other. **Lane preservation:** an item on the right lane stays on the right through the splitter (same for left). Priority and item-filter controls are **GUI-only** today — do **not** invent MCP filter/priority tools; verify sides/outputs via observe **`belt_contents`**.
7. **Inventory rule** — belts (and splitters as belt-family transport) have **no** MCP `fuel`/`input`/`output`. Do **not** `take` / `get_entity_inventory` them (same rule as `setup-mining-drill`). Read items-on-belt via observe **`belt_contents`** (not bare entity rows / `status` alone). When you need inventory insert/take, place a **chest** and move items with an **inserter** (`inserter-mechanics`) — or character `insert`/`take` on the chest `output`.
8. **Belts do not insert into chests** — vanilla transport belts only hand items to **connected belt-family** tiles (belt / underground / splitter). An adjacent **chest** (or machine inventory) at a belt end does **not** receive items; packs park on the last belt. To unload a belt into a chest/machine, place an **inserter** whose observe `pickup_position` hits the belt and `drop_position` hits the chest/machine (`inserter-mechanics` / `machine-to-machine-feed`). Do **not** treat belt-end→chest adjacency as a transfer. (Mining-drill **`drop_position`** cover into a chest/belt is a **different** mechanic — `setup-mining-drill`.)

Do **not** mint per-tier tip skill IDs (`transport-belt-*`, `fast-transport-belt-*`, …).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place |
| `missing items` | Craft/gather the named belt/splitter; never invent |
| `cannot place` | Clear footprint / pick another tile; re-`observe`; mine blocking belts you own if rearranging (`pickup-placed-entities`) |
| `no inventory` / `no entity` on belt/splitter | Expected — not an inventory machine; read **`belt_contents`**; use chest `output` for inventory reads |
| items parked at belt end beside a chest/machine | Expected without an **inserter** — belts do not dump into inventories; place inserter belt→chest/machine and re-`observe` |
| items only on one lane / one output | Side of inserter, upstream lane mix, or backed-up splitter output — re-`observe` **`belt_contents.lanes`** and adjust place side / second output |

No Lua, shell, or raw RCON. Underground pairing / drag-build tips stay later batches. No strategy text.

## Memory

Optional: note a blocked tile in player ai-memory (`player` / `session1`). Always re-`observe` live before place — never trust stored belt maps. Never write into delivery `factogent`.

## Out of scope

Inserter how (`inserter-mechanics`). Goals / next milestones. Per-tier tip skill IDs.
