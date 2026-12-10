---
name: lab-research-automation
description: Place a powered lab, feed automation-science-pack, set_research automation, and verify via live get_research — Factorio MCP compose only.
---

# Lab research (automation)

Research **`automation`** by consuming red packs in a powered **`lab`**. How-only: do not pick the next milestone here — compose MCP tools when you already need this loop.

## When

You hold ≥1 `automation-science-pack` (or can craft more) and can craft/place a `lab`. Prefer after `make-red-science`. On Factorio **2.1**, technology **`automation` stays locked** until technology **`automation-science-pack`** is researched — that unlock fires from **crafting a `lab` item** (`craft-item: lab` trigger), not from holding/giving packs; use `make-red-science` if the pack recipe is still locked.

## Workflow

1. **`get_inventory`** — confirm `lab` item (or plates/circuits to craft one) plus enough `automation-science-pack` (~10 for `automation`) and fuel for a boiler (`coal` / `wood`). Prefer full inventory over capped `get_state` snippets. Never invent.
2. **Place lab** — **`observe`** / **`move`** to a clear tile near planned power; **`place`** `lab`. Confirm player-force lab via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count).
3. **Minimal steam power** (no free-energy cheat):
   - Find **water** with **`observe`** (`resource_name` / tile awareness); fail clearly if none in reach — do not invent fluid.
   - Craft/place **`offshore-pump`** on water → **`pipe`** / **`pipe-to-ground`** to a **`boiler`** → steam to a **`steam-engine`**.
   - **`insert`** fuel into the boiler (`inventory=fuel`).
   - Place **`small-electric-pole`** / **`medium-electric-pole`** so the steam engine and lab share one electric network.
4. **Feed packs** — **`move`** next to the lab; **`insert`** `item=automation-science-pack`, `inventory=input`, `name=lab`. Confirm with **`get_entity_inventory`** (labs expose **`input` only**).
5. **Queue research** — **`get_research`** (`filter=available`, `name=automation`) for prereqs / `science_cost`. Then **`set_research`** `name=automation`.
6. **Verify** — poll **`get_research`** (`name=automation` and/or `filter=researched`) and/or **`get_state.forces[]`** until `researched=true`. Optional: skill **`critic-check`** → `automation-researched`. Prefer **`get_inventory`** / **`get_entity_inventory`** while refilling packs.

Vanilla ids: `lab`, `automation-science-pack`, `offshore-pump`, `boiler`, `steam-engine`, `pipe`, `pipe-to-ground`, `small-electric-pole`, `medium-electric-pole`, `coal`, `wood`, technology `automation`.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather the named item; never invent |
| `no inventory` | Wrong entity or inventory key — labs use `input` only |
| `cannot research` | Tech unavailable / already researched / research disabled — re-`get_research` (`filter=locked`); if prereq is `automation-science-pack`, craft a **`lab` item** first (not RCON-give packs) |
| `unknown technology` | Wrong tech id |
| Progress stuck at 0 / unpowered | Lab has no electricity — fix steam island + poles; `observe` lab `status` when present. Do **not** set `researched=true` |

No same-tick assumptions. Refill lab `input` if packs run out before `automation` completes.

## Memory

Optional: note failed power/reach approaches in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store research progress as truth. Never write into delivery `factogent`.

## Out of scope

Assembler **`set_recipe`** (after place — use MCP directly), rotate, ground pickup, belt/inserter factory lines for packs, cancel/reorder research queue, techs beyond first `automation`. Craft+place of crafting machines (e.g. `assembling-machine-1` after Automation) → parameterized skill **`craft-place-crafting-machine`**.
