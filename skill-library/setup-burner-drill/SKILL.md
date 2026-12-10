---
name: setup-burner-drill
description: Place and fuel a burner mining drill on a real ore patch using Factorio MCP tools (observe, move, place, insert, get_entity_inventory).
---

# Setup burner drill

Place one `burner-mining-drill` on a **real** ore patch and fuel it. Act only through Factorio MCP tools (`factorio_*` in OpenCode).

## When

Need machine mining on an ore patch (iron-ore, coal, stone, copper-ore). Freeplay starters already grant one drill.

## Workflow

1. **`get_inventory`** — confirm a `burner-mining-drill` and fuel (`wood` and/or `coal`) in character main. If fuel is missing, **`mine`** coal after finding it with **`observe`** (`resource_name: "coal"`). Do not invent items.
2. **Find the patch** — **`observe`** with `resource_name` for the target ore; page until `has_more` / `resource_has_more` are false (or use world-state helpers over observe JSON). Prefer **`observe_counts`** only for tallies. Never invent ore.
3. **`move`** near the patch (stand just short of the tile). Poll **`get_state.agent.position`** / `moving` until settled.
4. **`place`** `burner-mining-drill` at the patch coordinates (item-cost). Orient so `drop_position` hits a planned cover (**belt**, **chest**, or **furnace** input face) when you can (exact facing may need [#197](https://github.com/s1rlon/factogent/issues/197)). On `missing items`, gather/craft — do not free-place.
5. **`insert`** fuel into the drill (`item`: `wood` or `coal`, `inventory`: `fuel`). Prefer coal when wood is scarce.
6. **`get_entity_inventory`** at the drill — confirm `fuel` has items. Burner drills have **no** `input`/`output` inventories. Mined ore **dumps onto the ground** at the output port (`drop_position`). The drill **stalls after ~1 item** on that tile until the pile is cleared. Cover the drop (vanilla accepts a machine on that tile). Post-drop MCP verbs differ by cover:
   - **Belt** — clears/moves ore off the tile. Belts have **no** MCP `fuel`/`input`/`output`; do **not** `take` / `get_entity_inventory` the belt.
   - **Chest** — ore enters chest inventory; `take` / `get_entity_inventory` with `output` on the chest.
   - **Furnace** (input face on the drop) — ore auto-loads into furnace `input` (smelt via `smelt-in-stone-furnace`; not a belt-style take of the dump).
   Without a cover, hand-`mine` the patch (or ground piles via `mine` when reachable).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry insert/place/take |
| `missing items` | Mine/craft/gather the named item; never invent |
| `no inventory` on drill `input`/`output` | Expected — cover `drop_position` (belt / chest / furnace) or hand-`mine` |
| `no inventory` on a **belt** | Expected — belts are not MCP inventory machines; use chest `output` / furnace `input` to read or take |
| drill fuel OK but only ~1 ore / no flow | Drop tile blocked — clear the ground pile or cover `drop_position` with belt / chest / furnace |
| `no inventory` / `cannot insert` (fuel) | Wrong entity or full fuel slot — re-`observe`, pick another tile, or free fuel first |
| `no entity` | Re-find with **`observe`**; do not assume coords |

No Lua, shell, or raw RCON. Module slots are out of scope (#163).

## Memory

Optional: persist a short lesson / failed approach in player ai-memory (`player` / `session1`) when useful. Always **re-observe live** before place/mine/insert/take — never treat stored inventory counts or coords as truth. Never write into delivery `factogent`.
