---
name: lab-research-automation
description: How to place a powered lab, feed science packs, set_research by tech name for pack/lab research, plan multi-step tech chains with get_research path_to, and verify via live get_research — trigger techs complete instantly without set_research; Factorio MCP; Automation is the pack-lab worked example.
---

# Lab research automation

Research a **pack / lab** technology by consuming science packs in a powered **`lab`**. Parameterized by tech **`name`** and pack item(s) from live MCP. How-only: do not pick the next milestone here — compose MCP tools when you already need this loop.

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Technology id for **`get_research`** / pack-lab **`set_research`** — confirm live (worked example: `automation`). |
| packs | Science-pack item id(s) required by that tech’s `science_cost` from live **`get_research`** (worked example: `automation-science-pack`). Never invent pack lists. |
| lab | Entity to place/feed — usually `lab` (confirm via **`get_item`**). |

## When

You hold (or can craft) the required pack item(s) and can craft/place a `lab`, and SI/caller already chose a **pack/lab** tech `name` (no `research_trigger`, or you already know packs are required). Worked example path: after `make-red-science` (or `science-pack-crafting`) hold red packs and research `automation`. On Factorio **2.1**, technology **`automation` stays locked** until technology **`automation-science-pack`** is researched — that unlock is a **trigger tech** (crafting a `lab` item; `craft-item: lab`), not a lab/`set_research` loop; use `make-red-science` if the pack recipe is still locked.

## Workflow

### Trigger techs vs pack/lab research

1. **`get_research`** `name=<tech>` (and/or filters) — read `prerequisites`, optional **`research_trigger`**, `science_cost`, and lock/`researched` flags; when choosing technologies also read the sparse **`unlocks_recipes`** (recipes the tech unlocks), **`other_effects`** (non-recipe bonuses), and **`successors`** (techs that depend on it — forward chain; all omitted when empty). Never invent.
2. **Trigger path:** when the row has a **`research_trigger`** (craft-item / mine-entity / build-entity / …), that tech is researched **instantly** when the trigger is met. Meet the live trigger (compose **`craft`** / **`mine`** / **`place`** / … as the field says); poll **`get_research`** until `researched=true`. Do **not** **`set_research`** trigger techs — packs, labs, and `set_research` are the wrong tools for them. Worked example: craft a **`lab` item** → tech `automation-science-pack` completes without `set_research` (details → **`make-red-science`** / **`hand-craft`**).
3. **Pack/lab path:** when there is **no** `research_trigger` (or you already confirmed live `science_cost` packs), use the lab feed + **`set_research`** loop below.

### Tech-tree planning queries

1. **Plan a multi-step chain** — **`get_research`** `path_to=<target-tech>` returns, in one call, the topologically ordered `missing_prerequisites` (each `{name, available, science_cost}`; immediately-available leaves first), the summed `total_science_cost` across the chain, and `blocking_triggers` (unresearched trigger techs along the path — meet their trigger instead of lab-researching them). Walk the order: queue each concrete **available** tech via the pack/lab loop (or trigger path) below; the planner is read-side only — it does not queue anything.
2. **Find what unlocks an item / recipe / space location** — **`get_research`** `unlocks=<recipe-or-space-location-name>` (exact match; searches all states when `filter` is omitted). Fuzzy keyword lookup: `search=<fragment>` (case-insensitive substring on tech names, unlocked recipes, space locations).
3. **Filter to your current science production** — **`get_research`** `available_packs=[...]` keeps only techs whose `science_cost` ingredients are all in the listed packs (pack-cost-free trigger techs pass). Cap big lists with `limit` (omitted + `filter=locked` defaults to 50 rows + `truncated`).

### Reorder / cancel the research queue (#780)

1. **`set_research` `action="prioritize"`** `name=<tech>` — move a tech to the **front** of the research queue (the front entry is the active research). `name` must be available (not researched, prereqs met, no `research_trigger`) — otherwise `already researched` / `cannot queue`.
2. **`set_research` `action="cancel"`** — omit `name` to cancel the current research (ok no-op when nothing is researching); pass `name` to cancel it when active or remove it from the queue (`not queued` when it was never queued).
3. **`set_research` `action="clear"`** — empty the whole queue (current research is cancelled too); do **not** pass `name` (rejected with `bad arguments`).

Responses keep today's `name` / `queued` / `current_research` / `research_progress` keys and add `action` / `queue` (ordered queue after the action; `cancelled` only on cancel).

### Pack/lab MCP sequence

1. **`get_research`** — with `name=<tech>` (and/or `filter=available`) confirm **no** trigger (or you are on the pack path), then read prereqs and `science_cost` pack ids/counts. Never invent pack requirements. Worked example: `name=automation` → ~10× `automation-science-pack` when available.
2. **`get_inventory`** — confirm `lab` item (or materials to craft one) plus enough of each required pack. Prefer full inventory over capped `get_state` snippets. Never invent. Missing packs → compose **`make-red-science`** / **`science-pack-crafting`** (`name=<pack>`).
3. **Place lab** — **`observe`** / **`move`** to a clear tile near planned power; **`place`** `lab`. Confirm player-force lab via **`observe`** / **`observe_counts`** (ghosts / enemy force do not count).
4. **Power** — labs need electricity. Compose skill **`power-poles-and-steam`** for the steam island + poles (coast pump place SoT lives there). Do **not** duplicate steam/coast how here. Reuse an existing powered network when **`observe`** already shows one.
5. **Feed packs** — **`move`** next to the lab; for each required pack item, **`insert`** `item=<pack>`, `inventory=input`, `name=lab`. Confirm with **`get_entity_inventory`** (labs expose **`input` only**).
6. **Queue research** — **`set_research`** `name=<tech>` (worked example: `automation`). Skip this step for trigger techs (see above).
7. **Verify** — poll **`get_research`** (`name=<tech>` and/or `filter=researched`) and/or **`get_state.forces[]`** until `researched=true`; the top-level **`research_progress`** (0–1, force-global) comes back on every `get_research` response — read it directly for live progress monitoring. Prefer **`get_inventory`** / **`get_entity_inventory`** while refilling packs. Optional SI verify: **`critic-check`** when the active milestone matches (e.g. `red-science-start`; gate = `get_milestones(id)` → `status == "done"`, #814).

The same MCP loop applies to later **pack/lab** techs: re-read live `science_cost`, feed those packs, `set_research` the chosen `name`. Re-check **`research_trigger`** first so you do not queue lab research for a trigger tech. Do **not** mint per-tech sibling skills.

Live pack throughput: **`get_production_stats`** (`type="item"`, `window="1m"`) reports per-item `produced_per_sec` / `consumed_per_sec` and cumulative `consumed_total` for science packs — read lab burn rates directly, no RCON probes.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert |
| `missing items` | Craft/gather the named item/pack; never invent |
| `no inventory` | Wrong entity or inventory key — labs use `input` only |
| `cannot research` | Tech unavailable / already researched / research disabled — re-`get_research` (`filter=locked`); if the row has **`research_trigger`**, meet that trigger instead of `set_research`; if prereq is `automation-science-pack`, craft a **`lab` item** first (not RCON-give packs) |
| `unknown technology` | Wrong tech id — re-`get_research` |
| `already researched` / `cannot queue` | `prioritize` on a researched / locked / disabled / trigger tech — pick an available non-trigger tech (re-`get_research` `filter=available`) |
| `not queued` | `cancel name=<tech>` for a tech that is neither current nor queued — check the `queue` field from the last `set_research` / `get_research` |
| Progress stuck at 0 / unpowered | Lab has no electricity — compose **`power-poles-and-steam`** (or extend poles); `observe` lab `status` when present. Do not set `researched=true` |
| Wrong / missing pack in `input` | Re-read tech `science_cost`; insert the live pack ids |
| `set_research` on a trigger tech | Wrong path — re-`get_research`; meet **`research_trigger`** (instant research); do not feed a lab for that tech |

No same-tick assumptions. Refill lab `input` if packs run out before the tech completes.

## Memory

Optional: note failed power/reach approaches in player ai-memory (`player` / `session1`). Always re-read live MCP before acting — never store research progress as truth. Never write into delivery `factogent`.

## Out of scope

Which tech to research next (SI / `goal-stack`). Assembler **`set_recipe`** after place (MCP directly / craft-place skill). Science-pack production how (`science-pack-crafting` / `make-red-science`). Craft+place of crafting machines → **`craft-place-crafting-machine`**.
