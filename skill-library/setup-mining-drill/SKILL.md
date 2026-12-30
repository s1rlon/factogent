---
name: setup-mining-drill
description: How to place a mining drill on a real ore patch (burner or electric) via Factorio MCP — observe/move/place/insert/get_entity_inventory; parameters entity, resource_name; fuel when burner.
---

# Setup mining drill

Place one mining drill on a **real** ore patch and power it (fuel or electricity). Act only through Factorio MCP tools (`factorio_*` in OpenCode).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `entity` | Drill item/entity to `place` — at least `burner-mining-drill` or `electric-mining-drill`. Unknown later types: same place/power pattern; do not invent items |
| `resource_name` | Ore/patch filter for `observe` — e.g. `iron-ore`, `copper-ore`, `coal`, `stone` |
| Fuel (burner only) | `insert` into `fuel` — `wood` / `coal`; mine coal when missing; more wood → **`chop-tree`** |
| Power (electric only) | Drill needs electricity to run. This skill does **not** place a power grid — state the dependency; compose existing `place` / `observe` if poles/network already exist; do not fake power |

## When

Need machine mining on an ore patch. Freeplay starters already grant one `burner-mining-drill`.

## Workflow

1. **`get_inventory`** — confirm the chosen `entity` in character main. For **`burner-mining-drill`**, also need fuel (`wood` and/or `coal`); if fuel is missing, **`mine`** coal after finding it with **`observe`** (`resource_name: "coal"`). For **`electric-mining-drill`**, confirm a powered network reaches the tile (or note that the drill will sit dark until powered). Do not invent items.
2. **Find the patch** — **`observe`** with `resource_name` for the target ore; page until `has_more` / `resource_has_more` are false (or use world-state helpers over observe JSON). Prefer **`observe_counts`** only for tallies. Never invent ore. Before laying out drills, deep-read ONE patch with **`ore_patch_details`** (`x`/`y` on a found ore tile → exact `total_amount`/`tile_count`/`bbox`/`centroid` + richness; charted seeds also carry **`mining_time`** (seconds at speed 1) and, when the resource needs mining fluid, **`required_fluid`**/**`fluid_amount`**; `include_coords=true` adds `row_runs`; `touches_fog`/`truncated` disclose FoW/cap honesty; `found:false charted:false` = seed in fog — move to a charted tile). **Throughput before stamping:** `get_item` the drill (`machine_stats.mining_speed`) and the ore item (`mining.mining_time`, seconds at speed 1) → items/sec ≈ `mining_speed / mining_time`; if `mining.required_fluid` is set (e.g. `uranium-ore` → `sulfuric-acid`), the drill needs that fluid supplied — plan the feed or choose another patch; never assume every ore mines dry.
3. **`move`** near the patch (stand just short of the tile). Hand-`mine` on the **resource** needs **resource reach ≈2.7** (shorter than place/interact **≈10** — **`coordinates-and-terrain`**). Settle with **`wait(until="move")`**.
4. **`place`** the chosen `entity` at the patch with **`x,y` = entity-center aim** (compose **`coordinates-and-terrain`**; burner drill is **even 2×2** — prefer integer center, **not** NW corner / **not** assembler 3×3) and a Factorio 2.1 **`direction`**. **Preview before you stamp (#733):** **`place_preview`** `name=<drill>` at the aim returns charted-only `snapped_position`, world `bounding_box`, projected **`drop_position`**, **`would_cover_resources`** (charted ore `[{name,tiles,amount}]` under the mining area — confirms the patch is really under the drill), and **`would_drop_on`** (what sits on the output tile — `"ground"` = needs a cover). Then find the catch site without footprint math: **`place_preview`** `name=stone-furnace` (or `wooden-chest` / `transport-belt`), `radius=2..3`, **`cover_tile=<drill drop_position>`** → `valid[]` sites whose bounding box covers the output tile; pass a row's `{x,y,direction}` (snapped centres) straight to `move`/`place`. Confirm footprint via **`get_item`** `tile_width`/`tile_height` and after place read live **`observe`** snapped `position` / `direction` / `mirroring` / **`drop_position`** — or call **`observe_map`** to visually confirm the 2D drill footprint (`M1`) on ore, whether the output tile is an uncovered **`oo`** ground drop or covered by a collector (`F1`/`C1`/`B>`), and open nearby space — aim that **output port** at a planned collector (**belt**, **chest**, or **furnace** input face). The **`place`** / **`rotate`** response itself now carries `drop_position`, `drop_target`, and `drop_target_kind` (#732) — read them directly instead of re-observing for connection checks. On `missing items`, gather/craft — do not free-place. Do **not** invent dump offsets from facing alone.
5. **Power the drill:**
   - **Burner** — **`insert`** fuel (`item`: `wood` or `coal`, `inventory`: `fuel`) — still requires **`move`** into interact ≈10 on that surface. Omit `count` fills the drill to capacity (excess stays in hand); pass explicit `count` when sharing across drills/furnaces. When choosing among held fuels, **`get_item`** each candidate and compare **`fuel.value_mj`** (verify live — do not hardcode wiki MJ). Then poll **`get_entity_inventory`** at the drill when charted (remote FoW-only read; no need to stand next to it) — confirm `fuel` has items. Burner drills have **no** `input`/`output` inventories (`no inventory` on those slots is expected).
   - **Electric** — ensure electricity reaches the drill (existing poles/network). No fuel `insert`. Without power the drill does not mine.
6. Mining drills have **no** MCP `output` inventory — never `take` / `insert` drill `output`. The engine drops each mined item at live **`drop_position`** (the output tile; Lua `LuaEntity.drop_position`). Read that point from **`place_preview`**, **`place`** / **`rotate`**, or live **`observe`**. Do **not** invent the tile from facing alone.
   - **Receiver on the drop tile** — a covering **belt**, **chest**, **furnace**, assembling machine, or another drill whose footprint covers that tile. The drill inserts into that entity. **`drop_target`** `{name, position}` names the receiver once mining has started (#732).
   - **No receiver** — the item lands on the ground at `drop_position`. A ground tile holds **one** item. The next mined item has nowhere to go, so the drill stops with engine status **`waiting_for_space_in_destination`**. That status is vanilla Factorio, including when the drop tile is a **resource tile**: ore under the drop does not make the tile a receiver. A pile already on that tile, or a non-receiver whose footprint covers it (pole, inserter, construction ghost, neighbouring machine), blocks the same way.
   - **`would_drop_on`** from **`place_preview`**: `"ground"` means no catchable receiver on that tile. Resources, ground piles, and `entity-ghost` rows are skipped, so `"ground"` can still be an ore tile, a pile, or a ghost. Check the drop tile with **`observe`** / **`observe_map`** (`oo` uncovered drop) before treating `"ground"` as empty.
   - Connection is engine-confirmed: **`drop_target_kind="ground"`** means the drill is spilling to ground; **`drop_target`** naming the collector confirms capture — read both from **`place`** / **`rotate`** or live **`observe`** (#732). **Script-path honesty (#732 live re-run):** place the cover **before** the drill (target-first) and expect `drop_target` to stay absent (kind `"ground"`) while the drill is **idle** — an unfueled / not-yet-mining script-placed drill never reports the cover; the link appears only once the drill **actually starts mining** (fuel + ore; ~10 s after mining starts). Never call `update_connections()` to force links (removed from the mod; it corrupted the server). Without a cover, ore **dumps onto the ground**; the drill **stalls after ~1 item** until the pile is cleared. Post-drop MCP verbs differ by cover:
   - **Belt** — clears/moves ore off the tile. Belts have **no** MCP `fuel`/`input`/`output`; do **not** `take` / `get_entity_inventory` the belt.
   - **Chest** — ore enters chest inventory; `take` / `get_entity_inventory` with `output` on the chest. Cover check from the other side (#829): `get_entity` on the chest/furnace shows the drill under `connections.feeders` (`role = "in"`) once mining actually starts (#732 link honesty unchanged — lazy wiring).
   - **Furnace** — ore enters furnace **`input`**; furnace put/take uses **`fuel` / `input` / `output`** (compose **`smelting-and-furnaces`**). Never `insert` into furnace `output`.
   - **Self-feeding coal loop (burner drills on `coal` — #973/#974)** — place 2 `burner-mining-drill` entities **directly adjacent (2 tiles center-to-center, no ground gap)** on coal facing each other — e.g. `(x, y)` facing `east` and `(x+2, y)` facing `west`, or `(x, y)` `south` and `(x, y+2)` `north` (or a 4-drill closed ring) — so each drill’s `drop_position` lands **inside the partner drill’s 2×2 footprint** (`would_drop_on` = partner drill, not `"ground"`). Each drill inserts mined coal directly into the partner’s **`fuel`** inventory (up to 50 coal each = 100+ coal buffer; **never** drops to ground, so underlying ore tiles cannot stall it). Seed 1 drill with 1 coal/wood via `insert` (`inventory: "fuel"`) to start the loop, then collect coal via `take` (`inventory: "fuel"`) from either drill (leaving ≥1 coal so the loop keeps running). **Never** leave a ground gap between face-to-face drills — ground drops stall after 1 item.
   Without a cover, hand-`mine` **adjacent uncovered ore**, or **`move`** next to **`drop_position` piles** and call **`pickup_items`** — **never** the tiles under the drill footprint (`tile_width`×`tile_height`). Piles → **`pickup_items`** (not `mine` / not `take`), unless you are **`place`**ing a cover **on** that drop pile (successful place vacuums the covered pad). Sync **`blocked by entity`** means a pile/resource sits under a covering building (not only drills) — re-`observe`; **`move`** into ≈1 tile and **`pickup_items`** (do not invent mining under cover). Furnace aimed at **`drop_position` with the drill still present** often **`cannot place`** from **footprint overlap**, not from the ore pile. Drill/furnace place **on the ore patch** is expected; a false **`occupied by *-ore`** is a tool bug (not “clear the ore first”).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer (ore **`mine` ≈2.7**; place/insert ≈10); retry |
| `missing items` | Mine/craft/gather the named item; never invent |
| `no inventory` on drill `input`/`output` | Expected (esp. burner) — cover `drop_position` with belt/chest/furnace (or an adjacent partner coal drill’s `fuel` slot), or `mine` adjacent ore / **`pickup_items`** at `drop_position` piles (not under the drill) |
| `no entity` on `take` at a ground pile | Expected — piles are not machine inventories; use **`pickup_items`** (the error may name `item-on-ground`) |
| `blocked by entity (…)` | Pile/resource under a covering building — re-`observe`; **`move`** + **`pickup_items`**, or intentional machine pickup via **`pickup-placed-entities`** |
| `cannot place: occupied by *-ore` | Tool bug / mislabel — ore under the pad is **not** a real occupied blocker; re-check character / machines / trees, do **not** mine the patch to “clear” place |
| `no inventory` on a **belt** | Expected — belts are not MCP inventory machines; use chest `output` or furnace `input`/`output` to read or take |
| drill fueled/powered but only ~1 ore / `waiting_for_space_in_destination` (#973) | Vanilla blocked drop: `drop_position` has no receiver, or a pile / ore tile / pole / ghost / other footprint occupies it. Read live `drop_position`, then `observe` that tile. Cover it with a belt/chest/furnace, clear a pile with **`pickup_items`** after **`move`** into ≈1, or for a coal loop place the 2×2 burner drills **directly adjacent (2 tiles center-to-center)** facing each other so each drops into the partner’s `fuel` slot |
| electric drill placed but idle | No electricity — connect power (do not invent power tools in this skill) |
| `no inventory` / `cannot insert` (fuel) | Wrong entity, electric drill, or full fuel slot — re-`observe`, pick another tile, or free fuel first |
| `no entity` | Re-find with **`observe`**; do not assume coords. On `no entity (nearest: X)`, retry with `name` set to the machine you want, not X. If X is what you were aiming at, it has no fuel/input/output inventory, so a retry cannot help. |

No Lua, shell, or raw RCON.

## Memory

Optional: persist a short lesson / failed approach in player ai-memory (`player` / `session1`) when useful. Always **re-observe live** before place/mine/insert/take — never treat stored inventory counts or coords as truth. Never write into delivery `factogent`.

## Out of scope

Power-pole / steam grid tutorial (`power-poles-and-steam`). Module slots (#163). Goals / next milestones.
