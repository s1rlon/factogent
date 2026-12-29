---
name: make-red-science
description: How to unlock and hand-craft automation-science-pack on Factorio 2.1 via Factorio MCP — electronics→craft lab research_trigger (instant; no set_research), then craft/wait/get_inventory.
---

# Make red science

Hold ≥1 **`automation-science-pack`**. Hand-craft is OK once the recipe is **force-enabled** (assemblers need Automation research). On Factorio **2.1**, the pack recipe starts **locked** until the craft-`lab` **`research_trigger`** fires — that trigger tech researches **instantly** when met; do **not** **`set_research`** it (pack/lab **`set_research`** → **`lab-research-automation`**).

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| plates | Need enough `iron-plate` + `copper-plate` (compose **`smelting-and-furnaces`** when short). |
| pack | Target item — `automation-science-pack` (confirm live via **`get_item`**). |

## When

Need red science packs in character inventory and the pack recipe may still be locked on 2.1. For assembler-fed packs of any color → prefer **`science-pack-crafting`**. Lab place/feed/research → **`lab-research-automation`**.

## Workflow

1. **`get_inventory`** — need enough `iron-plate` + `copper-plate` for unlock crafts and the pack (prefer full inventory). Never invent.
2. Missing plates → **`smelting-and-furnaces`** (`input=iron-ore`/`product=iron-plate` or `input=copper-ore`/`product=copper-plate`; `name=stone-furnace`). Smelting enough plates also advances early **`research_trigger`** techs (`steam-power`, `electronics`) — those complete **instantly** when their trigger is met; no **`set_research`**.
3. **`craft`** `automation-science-pack`. Prefer **plates-only** once unlocked — the engine autocrafts `iron-gear-wheel` intermediates (`allow_intermediates`; general hand-craft how → **`hand-craft`**). Do **not** treat `iron-stick` as an early probe (it stays locked mid-game).
4. If craft returns **`recipe locked`**: after `electronics`, craft `copper-cable` → `electronic-circuit` → gears / `transport-belt` as needed → craft a **`lab` item** (holding/completing the item meets tech `automation-science-pack`’s **`research_trigger`** and researches it instantly — confirm with **`get_research`**; never `set_research` that tech). Then retry pack craft. Settle each craft with **`wait(until="craft")`**, then check **`get_inventory`**.
5. Confirm pack in main via **`get_inventory`**.

Vanilla ids: `copper-cable`, `electronic-circuit`, `iron-gear-wheel`, `transport-belt`, `lab`, `automation-science-pack`.

## Errors

| MCP / mod text | What to do |
|---|---|
| `recipe locked` | Force recipe disabled — unlock via 2.1 trigger path (craft `lab` after `electronics`), not by gathering more of the same ingredients |
| `not hand-craftable` | Furnace/smelting (or other non-hand) recipe name — use **`smelting-and-furnaces`** |
| `missing ingredients` | Recipe enabled + hand-craftable but inventory short — gather via **`smelting-and-furnaces`** |
| `unknown recipe` / `bad arguments` | Wrong id / args |

No same-tick assumptions.

## Memory

Optional: note failed craft sequences in player ai-memory (`player` / `session1`) when useful. Always re-`get_inventory` before craft — never store plate/pack counts as truth. Never write into delivery `factogent`.

## Out of scope

Lab **place/feed** / research — use **`lab-research-automation`** after packs are held. Assembler science-pack lines — **`science-pack-crafting`**. Crafting-machine craft+place — **`craft-place-crafting-machine`**. Curriculum / milestone checks (SI / `goal-stack` / `critic-check`). Windows validation, belt/inserter factory lines. `iron-stick` is not an early sanity craft.
