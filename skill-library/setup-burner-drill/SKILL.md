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
4. **`place`** `burner-mining-drill` at the patch coordinates (item-cost). On `missing items`, gather/craft — do not free-place.
5. **`insert`** fuel into the drill (`item`: `wood` or `coal`, `inventory`: `fuel`). Prefer coal when wood is scarce.
6. **`get_entity_inventory`** at the drill — confirm `fuel` has items. Drill `output` fills as it mines; use **`take`** later when unloading ore.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry insert/place/take |
| `missing items` | Mine/craft/gather the named item; never invent |
| `no inventory` / `cannot insert` | Wrong entity or full slot — re-`observe`, pick another tile, or **`take`** first |
| `no entity` | Re-find with **`observe`**; do not assume coords |

No Lua, shell, or raw RCON. Module slots are out of scope (#163).

## Memory

Optional: persist a short lesson / failed approach in player ai-memory (`player` / `session1`) when useful. Always **re-observe live** before place/mine/insert/take — never treat stored inventory counts or coords as truth. Never write into delivery `factogent`.
