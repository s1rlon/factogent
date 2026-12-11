---
name: cargo-landing-pad
description: How to place and observe a cargo-landing-pad via Factorio MCP — surface-agnostic building for rocket logistics; logistic-request GUI deferred (MCP gap); no per-planet skill twin.
---

# Cargo landing pad

Place and verify a **`cargo-landing-pad`** — the surface hub that receives cargo from orbiting space platforms (Space Age). One surface-agnostic how-skill ([#182](https://github.com/s1rlon/factogent/issues/182) / [#412](https://github.com/s1rlon/factogent/issues/412)): **do not** mint `nauvis-cargo-landing-pad` / planet-prefixed twins. Act only through existing Factorio MCP (`factorio_*`).

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Fixed placeable id **`cargo-landing-pad`** — confirm live via **`get_item`** (unlock, craft cost, `place_result`, **`tile_width`×`tile_height`**). Never invent footprint. |
| surface | Live surface from **`get_state`** / place args — same procedure on any planet surface. |

## When

Need a cargo landing pad entity on the current surface so rocket / platform logistics have a placeable hub. Rocket silo craft/launch is a **separate** skill (`rocket-silo-and-launch`); this skill stops at pad place + observe.

## Workflow

1. **`get_item`** `name=cargo-landing-pad` — unlock path, ingredients, `place_result`, live **`tile_width`/`tile_height`**. Re-`get_research` if locked. Never invent unlocks or sizes.
2. **`get_inventory`** — ensure ≥1 `cargo-landing-pad` (or craft ingredients then **`craft`** `recipe=cargo-landing-pad` → poll **`get_craft_queue`** / **`get_inventory`**). Never invent.
3. **One pad per surface** — **`observe`** / **`observe_counts`** / **`find_nearest`** for an existing player-force `cargo-landing-pad` on this surface. If one already exists, **do not** place a second (engine rejects extras); use the live pad.
4. **Clear footprint** — **`observe`** / **`inspect_terrain`** / **`place_preview`** for a charted clear area matching the item’s live tile size. **`move`** within build distance; poll **`get_state.agent.position`** / `moving` until settled. Avoid water, cliffs, and machines inside the footprint.
5. **`place`** `name=cargo-landing-pad` at the chosen tile (compose **`place_preview`** → **`move`** → **`place`**). Confirm player-force entity via **`observe`** / **`observe_counts`** (ghosts / wrong force do not count); read `tile_*` / position from the observe row.
6. **Unload how (MCP-honest)** — inserters can **pull items out** of the pad toward belts/chests; they **cannot insert into** the pad. Place inserters with skill **`inserter-mechanics`** and verify flow with **`observe`**. Do **not** invent pad → character inventory dumps.

### Logistic requests (MCP gap — deferred)

Space Age pads request items from platforms in orbit via the **logistic-request GUI**. There is **no** Factorio MCP tool today to set / clear landing-pad logistic requests (no `set_logistic_request` / equivalent on the allowlisted `factorio_*` surface). **Do not invent** request writes, GUI clicks, or fake MCP verbs. Document the gap and stop: place + observe (+ inserter unload) only until a real MCP verb ships. Optional later: `logistic-chest-roles` / follow-up Issues — not this skill.

### Inventory reads (MCP honesty)

Machine inventory helpers gate chest-like types (`container` / `logistic-container` / …). Entity type **`cargo-landing-pad`** is **not** in that gate today, so **`get_entity_inventory`** / **`take`** / **`insert`** aimed at the pad may return **`no inventory`**. Treat that as an MCP gap — verify presence with **`observe`**; unload with inserters; do **not** invent inventory keys (`cargo_landing_pad_main`, …) or bypass tools.

## Errors

| MCP / mod text | What to do |
|---|---|
| `recipe locked` / locked item | Re-`get_item` / `get_research`; finish required tech; never invent unlocks |
| `missing ingredients` / `missing items` | Gather/craft named ingredients or the pad item; never invent |
| `cannot place` | Clear footprint, pick another charted tile, or an existing pad already occupies this surface — re-`observe` / `place_preview` |
| `out of range` | **`move`** closer; retry place |
| `no inventory` on the pad | Expected until MCP gates cargo-landing-pad inventories — use **`observe`** + inserter unload |
| second pad rejected | Keep the live one-per-surface pad; do not place again |

No Lua, shell, raw RCON, or invented MCP. No strategy / “what to research next.” Cargo-bay / unloading-bay extensions and rocket-silo launch stay other skills/Issues.

## Memory

Optional: note a failed place tile or “pad already present on this surface” in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store inventory/map as truth. Never write into delivery `factogent`.

## Out of scope

Logistic-request GUI writes (MCP gap). Rocket silo launch (`rocket-silo-and-launch`). Goals / next milestones. Per-planet pad twins.
