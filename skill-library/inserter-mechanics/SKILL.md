---
name: inserter-mechanics
description: How to place, fuel, and verify inserters between machines/chests/belts via Factorio MCP — parameterized by inserter name; insertion limits and burner self-fuel; no per-tier tip skills.
---

# Inserter mechanics

Place and fuel **inserters** so they move items between entities. One parameterized how-skill for all vanilla inserter tiers (#182 / #299 tip paraphrase). Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Inserter item / entity id — confirm live via **`get_item`** (`burner-inserter`, `inserter`, `long-handed-inserter`, `fast-inserter`, …). |
| source / target | Live positions from **`observe`** (machine, chest, or belt tiles). |

## When

Need an inserter handoff between machines, chests, and/or belts — including burner fuel and stop-when-full behavior. Belts **do not** move items into adjacent chests or machine inventories by themselves; an inserter is required for belt↔chest / belt↔machine (see also `belt-lanes-and-splitters` / `machine-to-machine-feed`).

## Workflow

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, reach (long-handed reaches farther than standard). Read **`orientation.inserter.pickup`** / **`drop`** (relative to center for `reference_direction=north`) and rotate both vectors with the chosen **`place.direction`** (+x east, +y south) before stamp — do **not** invent tile offsets from facing prose alone. Re-`get_research` if locked. Never invent unlocks.
2. **`get_inventory`** — ensure ≥1 of `name` (and fuel for `burner-inserter`: `wood` / `coal`). Craft/gather first; never invent.
3. **Footprint** — **`observe`** clear 1×1 place tiles beside source and target. **Preview the handoff before you stamp (#733):** **`place_preview`** `name=<name>`, `directions="cardinals"`, `radius=2`, **`drop_at=<target tile>`** → `valid[]` inserter sites whose projected drop tile matches; each charted row adds `snapped_position`, `bounding_box`, `pickup_position`/`drop_position`, **`would_pickup_from`** / **`would_drop_on`** (the #732 `entity_link_ref` `{name, position,…}` of whatever sits on that port tile, or `"ground"` — verify the port actually faces the intended entity before placing). Pass a row's `{x,y,direction}` (snapped centres) straight to `move`/`place`. **`move`** within build distance; poll **`get_state.agent.position`** / `moving` until settled.
4. **`place`** `name=<name>` with **`direction`** set to a Factorio 2.1 name (`north`, `east`, `south`, `west`, … — MCP enum; default `north`) chosen from catalog **`orientation.inserter`** so pickup/drop land on the source/target tiles. Confirm with **`observe`**: read live **`pickup_position` → `drop_position`**, plus `direction` / `mirroring`. The **`place`** / **`rotate`** / **`flip`** responses (and live **`observe`** rows) also carry engine-confirmed **`pickup_target`** / **`drop_target`** links (`{name, position}` naming the actual source/destination entities; #732) — check them before troubleshooting power/inventory: a missing `pickup_target`/`drop_target` means the arm is not wired to that entity (wrong tile/facing), not a broken inserter. **Script-path honesty (#732 live re-run):** place the source/destination entities **before** the inserter (target-first); link wiring is **lazy** — `drop_target` typically appears within ~1 s, `pickup_target` can lag minutes — a short-window absence is not broken wiring; re-`observe` before re-placing. Never call `update_connections()` to force links. Wrong facing after place → MCP **`rotate`** (absolute `direction` or relative step) / **`flip`** then re-`observe` pickup/drop — prefer over mine+replace when the engine allows; mirrored layouts need live observe (catalog is unmirrored reference only). Wrong tile / rearrange → **`mine`** then re-`place` (expected pickup — **`pickup-placed-entities`**). For aligned inserter rows prefer **`place_line`** (`step=2` along 2-wide furnace rows or the entity default width — one axis-aligned call; verify pickup/drop with `observe`, #910).
5. **Burner fuel (mandatory for `burner-inserter` — #951)** — a freshly placed `burner-inserter` starts with **0 fuel** and will **never swing** (silently stalling downstream assemblers/labs!) until fueled. Immediately after placing a `burner-inserter`, call **`insert`** (`inventory`: `fuel`, `item`: `coal` or `wood`) — it can **only** self-refuel when pulling burnable fuel (`coal`/`wood`) from its source; when moving non-fuel items (science packs, plates, gears, ore), it will **never** self-fuel and will stop dead once its fuel slot empties. Once electric power is online, prefer electric **`inserter`** for non-fuel handoffs so arms never run out of fuel. When choosing among held fuels, **`get_item`** each candidate and compare **`fuel.value_mj`** (verify live — do not hardcode wiki MJ); still weigh live inventory scarcity. More wood → **`chop-tree`**.
6. **Verify** — **`get_entity`** (or deprecated `get_entity_inventory`) on burner fuel; for belts read observe **`belt_contents`** (lanes/total). Belts have **no** MCP `fuel`/`input`/`output` — do **not** `take` / `get_entity_inventory` belts (same rule as `setup-mining-drill`). Inserter `status` alone is a weak proxy when lanes are invisible without `belt_contents`. Read chests with `output`; machines with their real keys. Reverse check (#829): **`get_entity`** on the **target machine** reports `connections.feeders` (`role` in/out + `held` stack) — use it when an inserter looks wired but the machine starves.
7. **Insertion limits (live stop)** — inserters do **not** always fill the whole destination. Fuel targets (furnaces, boilers, burner machines, …) typically stop around a small fuel buffer; recipe machines and labs stop after a short craft/research buffer. **Poll** destination inventories; if flow stalls with items still on the belt, check whether the destination already holds its automatic limit (or is full / wrong item) before re-placing.
8. **Chest stop** — inserters stop when the destination cannot accept more (full inventory or blocked slots). There is **no** MCP chest-slot-limit control yet — treat fullness as a live **`get_entity`** / observe fact, not a GUI action.

Cross-link fuel **`insert`** patterns from `setup-mining-drill` / `smelting-and-furnaces` without duplicating plate loops. Do **not** mint `burner-inserter-*` or per-tier tip skill IDs.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather the named inserter or fuel; never invent |
| `cannot place` | Clear tile / pick another spot; re-`observe` |
| `no inventory` / `cannot insert` (fuel) | Wrong entity, full fuel, or non-burner — re-`observe`; only burner inserters take `fuel` |
| `no inventory` / `no entity` on a **belt** | Expected — not an inventory machine; read observe **`belt_contents`** instead |
| `burner-inserter` placed, 0 items moving (#951) | Freshly placed burner inserters have **0 fuel** and only self-fuel on fuel items; check `fuel` via **`get_entity`** and **`insert`** `coal`/`wood`, or swap to electric **`inserter`** when powered |
| placed but no handoff | Wrong `direction`/`mirroring`, pickup/drop tiles miss the handoff (check observe `pickup_position`/`drop_position`), out of reach (use long-handed or closer tile), destination at insertion limit / full, or no power on electric inserters — re-`observe` and adjust (mine/re-place via **`pickup-placed-entities`** when the arm must move) |
| belt abutting chest, no inserter, items parked | Expected — belts never dump into chests; place this skill’s inserter for the belt→chest (or chest→belt) handoff |

No Lua, shell, or raw RCON. Module slots OOS (#163). Lab-to-lab pack shuttles deferred (tip `move-between-labs`).

## Memory

Optional: note a failed facing/tile in player ai-memory (`player` / `session1`). Always re-`observe` live before place/insert — never trust stored coords or counts. Never write into delivery `factogent`.

## Out of scope

Belt how (`belt-lanes-and-splitters`). Goals / next milestones. Per-tier tip skill IDs.
