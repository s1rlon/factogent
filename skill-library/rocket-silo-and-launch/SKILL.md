---
name: rocket-silo-and-launch
description: How to place, power, and feed a rocket-silo and craft rocket parts via Factorio MCP; document cargo/starter-pack launch GUI gaps honestly — surface-agnostic; not a per-planet skill.
---

# Rocket silo and launch

Place, power, and feed a **`rocket-silo`** so it crafts **rocket parts** into a ready rocket. One surface-agnostic how-skill for the shared silo building (#182 / #375 / #413) — **not** a per-planet skill ID. Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| site | Clear footprint tiles from live **`observe`** / **`place_preview`** (silo is large — read `tile_width`×`tile_height` from **`get_item`**, never invent). |
| ingredients | Part inputs confirmed live via **`get_item`** / machine feed (typically `processing-unit`, `low-density-structure`, `rocket-fuel` — re-check; never invent counts). |

Cargo landing pad placement is a separate skill (`cargo-landing-pad`, #412). Platform/orbit travel and surface-unique properties stay in their own Issues — do not clone them here.

## When

Need a powered `rocket-silo` producing rocket parts (and, as far as MCP allows, preparing a launch payload). Caller already chose this mechanic — this skill does not pick when to leave a planet.

## Workflow

1. **`get_item`** `name=rocket-silo` — unlock path, craft cost, live footprint. Re-`get_research` if locked. Never invent unlocks or sizes.
2. **`get_inventory`** — ensure a `rocket-silo` item (or craftable ingredients). Silo craft costs are assembler-made intermediates — compose intermediate skills; never invent items into inventory.
3. **Clear footprint** — **`observe`** / **`inspect_terrain`** a clear pad; **`place_preview`** `name=rocket-silo` (charted-only preview; green ≠ inventory/reach). **`move`** within build distance; poll **`get_state.agent.position`** / `moving`.
4. **`place`** `name=rocket-silo`. Confirm player-force entity via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count). Read live `tile_*` / position from the observe row.
5. **Power** — silo is electric. Connect it to a live electric network (poles + generation). Compose `power-poles-and-steam` / pole placement; do **not** invent free energy. Verify with **`observe`** `status` (e.g. unpowered / working) — never assume power.
6. **Feed rocket-part ingredients** — **`move`** next to the silo; **`insert`** each ingredient with `inventory=input`, `name=rocket-silo` (optional). Confirm with **`get_entity_inventory`**. Crafter **`output` is take-only** — never `insert` into silo `output` (`cannot insert`). Prefer inserter/belt feed loops via other skills once hand-`insert` proves the recipe path.
7. **Rocket parts** — the silo crafts parts **internally** from `input` ingredients. Parts are **not** character-inventory items and are **not** exposed as MCP `input`/`output` stacks. Do **not** call **`set_recipe`** on a silo (`not assembling-machine`). Poll **`observe`** / **`observe_counts`** `status` and re-check `input` drains until a rocket is ready; never invent part counts or progress fractions.
8. **Starter-pack / cargo launch — MCP honesty** — Factorio launch UI (load rocket cargo, place `space-platform-starter-pack` into the **rocket** inventory, “New platform” / “Deliver cargo” / “Travel”, auto-request checkboxes) is **GUI-only today**. MCP exposes only machine `fuel` / `input` / `output` for silos — **not** rocket cargo / payload slots — and there is **no** `launch` / create-platform write tool. Do **not** invent RCON/Lua launches or fake cargo `insert`. If the caller needs a launch and MCP cannot do it, stop and file via `file-player-feedback` (missing tool) rather than pretending.

Do **not** mint `nauvis-rocket-silo` / per-planet twins. Surface-agnostic: same silo feed loop on any surface that can host a `rocket-silo`; unique planet/platform rules live in `*-unique-properties` / `space-platform-basics`.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather the named silo or ingredient; never invent |
| `cannot place` | Clear the full footprint; re-`observe` / **`place_preview`** |
| `not assembling-machine` on **`set_recipe`** | Expected — silo recipe is fixed; feed `input` only |
| `cannot insert` on `output` | Expected — crafter output is take-only |
| `no inventory` | Wrong aim / key — silo uses crafter `input` (and take-only `output`); rocket **cargo** is not an MCP inventory key |
| placed but idle / no part craft | No power, empty/wrong `input`, or blocked — re-`observe` `status` and `get_entity_inventory` |
| need launch / starter-pack / cargo load | **GUI gap** — no MCP launch or rocket-cargo inventory; do not invent; file feedback if blocking |

No Lua, shell, or raw RCON. Module slots OOS (#163). No strategy text.

## Memory

Optional: note a failed silo footprint or power approach in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store inventory/part progress as truth. Never write into delivery `factogent`.

## Out of scope

Cargo landing pad (`cargo-landing-pad`). Space platform create (`space-platform-basics`). Goals / which planet next. Invented rocket-cargo / launch GUI MCP tools.
