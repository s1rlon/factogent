---
name: make-red-science
description: Phase-0 red science on Factorio 2.1 — plates, electronics→craft lab unlock, then automation-science-pack via Factorio MCP craft/get_craft_queue/get_inventory.
---

# Make red science

Hold ≥1 **`automation-science-pack`**. Hand-craft is OK once the recipe is **force-enabled** (assemblers need Automation research). On Factorio **2.1**, the pack recipe starts **locked**.

## Workflow

1. **`get_inventory`** — need enough `iron-plate` + `copper-plate` for unlock crafts and the pack (prefer full inventory). Never invent.
2. Missing iron → `burner-iron-plates`; missing copper → `burner-copper-plates`. Smelting enough plates also advances early `research_trigger` techs (`steam-power`, `electronics`).
3. **`craft`** `automation-science-pack`. Prefer **plates-only** once unlocked — the engine autocrafts `iron-gear-wheel` intermediates (`allow_intermediates`). Do **not** treat `iron-stick` as an early probe (it stays locked mid-game).
4. If craft returns **`recipe locked`**: after `electronics`, craft `copper-cable` → `electronic-circuit` → gears / `transport-belt` as needed → craft a **`lab` item** (holding the item fires the pack tech trigger). Then retry pack craft. Poll **`get_craft_queue`** / **`get_inventory`**.
5. Confirm pack in main. Optional: `critic-check` → `automation-science-held`.

Vanilla ids: `copper-cable`, `electronic-circuit`, `iron-gear-wheel`, `transport-belt`, `lab`, `automation-science-pack`.

## Errors

| Error | Meaning |
|---|---|
| `recipe locked` | Force recipe disabled — unlock via 2.1 trigger path (craft `lab` after `electronics`), not by gathering more of the same ingredients |
| `not hand-craftable` | Furnace/smelting (or other non-hand) recipe name — use burner/smelt skills |
| `missing ingredients` | Recipe enabled + hand-craftable but inventory short — gather via plate skills |
| `unknown recipe` / `bad arguments` | Wrong id / args |

No same-tick assumptions.

## Memory

Optional: note failed craft sequences in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` before craft — never store plate/pack counts as truth. Never write into delivery `factogent`.

## Out of scope

Lab **place/feed** / research — use **`lab-research-automation`** after packs are held. Crafting-machine craft+place (e.g. assembler after Automation) — **`craft-place-crafting-machine`**. Windows validation, belt/inserter factory lines. `iron-stick` is not an early sanity craft.
