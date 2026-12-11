---
name: lab-research-automation
description: How to place a powered lab, feed science packs, set_research by tech name, and verify via live get_research — Factorio MCP; Automation is the worked example.
---

# Lab research automation

Research a technology by consuming science packs in a powered **`lab`**. Parameterized by tech **`name`** and pack item(s) from live MCP. How-only: do not pick the next milestone here — compose MCP tools when you already need this loop.

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Technology id for **`set_research`** / **`get_research`** — confirm live (worked example: `automation`). |
| packs | Science-pack item id(s) required by that tech’s `science_cost` from live **`get_research`** (worked example: `automation-science-pack`). Never invent pack lists. |
| lab | Entity to place/feed — usually `lab` (confirm via **`get_item`**). |

## When

You hold (or can craft) the required pack item(s) and can craft/place a `lab`, and SI/caller already chose a tech `name`. Worked example path: after `make-red-science` (or `science-pack-crafting`) hold red packs and research `automation`. On Factorio **2.1**, technology **`automation` stays locked** until technology **`automation-science-pack`** is researched — that unlock fires from **crafting a `lab` item** (`craft-item: lab` trigger), not from holding/giving packs; use `make-red-science` if the pack recipe is still locked.

## Workflow

1. **`get_research`** — with `name=<tech>` (and/or `filter=available`) read prereqs, `science_cost` pack ids/counts, and lock state. Never invent pack requirements. Worked example: `name=automation` → ~10× `automation-science-pack` when available.
2. **`get_inventory`** — confirm `lab` item (or materials to craft one) plus enough of each required pack. Prefer full inventory over capped `get_state` snippets. Never invent. Missing packs → compose **`make-red-science`** / **`science-pack-crafting`** (`name=<pack>`).
3. **Place lab** — **`observe`** / **`move`** to a clear tile near planned power; **`place`** `lab`. Confirm player-force lab via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count).
4. **Power** — labs need electricity. Compose skill **`power-poles-and-steam`** for the steam island + poles (coast pump place SoT lives there). Do **not** duplicate steam/coast how here. Reuse an existing powered network when **`observe`** already shows one.
5. **Feed packs** — **`move`** next to the lab; for each required pack item, **`insert`** `item=<pack>`, `inventory=input`, `name=lab`. Confirm with **`get_entity_inventory`** (labs expose **`input` only**).
6. **Queue research** — **`set_research`** `name=<tech>` (worked example: `automation`).
7. **Verify** — poll **`get_research`** (`name=<tech>` and/or `filter=researched`) and/or **`get_state.forces[]`** until `researched=true`. Prefer **`get_inventory`** / **`get_entity_inventory`** while refilling packs. Optional SI verify: **`critic-check`** when the active milestone matches (e.g. `automation-researched`).

The same MCP loop applies to later techs: re-read live `science_cost`, feed those packs, `set_research` the chosen `name`. Do **not** mint per-tech sibling skills.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather the named item/pack; never invent |
| `no inventory` | Wrong entity or inventory key — labs use `input` only |
| `cannot research` | Tech unavailable / already researched / research disabled — re-`get_research` (`filter=locked`); if prereq is `automation-science-pack`, craft a **`lab` item** first (not RCON-give packs) |
| `unknown technology` | Wrong tech id — re-`get_research` |
| Progress stuck at 0 / unpowered | Lab has no electricity — compose **`power-poles-and-steam`** (or extend poles); `observe` lab `status` when present. Do not set `researched=true` |
| Wrong / missing pack in `input` | Re-read tech `science_cost`; insert the live pack ids |

No same-tick assumptions. Refill lab `input` if packs run out before the tech completes.

## Memory

Optional: note failed power/reach approaches in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store research progress as truth. Never write into delivery `factogent`.

## Out of scope

Which tech to research next (SI / `goal-stack`). Assembler **`set_recipe`** after place (MCP directly / craft-place skill). Science-pack production how (`science-pack-crafting` / `make-red-science`). Cancel/reorder research queue. Craft+place of crafting machines → **`craft-place-crafting-machine`**.
