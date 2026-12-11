---
name: gleba-unique-properties
description: How Gleba-only spoilables/nutrients, biochamber, agricultural towers, and heating-tower heat power work via Factorio MCP — surface-unique; no shared-mechanic clones.
---

# Gleba unique properties

Gleba-only mechanics: **spoilable items / nutrients**, **biochamber**, **agricultural tower**, and **heating-tower** heat-power notes. Surface-unique (#375 / #419) — do **not** clone belts, inserters, assemblers, pipes, poles, or other shared how-skills. Act only through Factorio MCP (`factorio_*`). Pin Factorio **2.1.25** Space Age facts; never invent unlocks, recipes, or MCP tools.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| spoilable / nutrient `name` | Item id — confirm live via **`get_item`** (`nutrients`, `yumako`, `jellynut`, `spoilage`, …). |
| machine `name` | Entity id — `biochamber`, `agricultural-tower`, `heating-tower` (confirm via **`get_item`**). |
| recipe | Biochamber recipe id when configuring — confirm live via **`get_item`** / research; never invent. |

Shared place/feed/pipe/power compose stays in surface-agnostic skills (`craft-place-crafting-machine`, `inserter-mechanics`, `belt-lanes-and-splitters`, `fluid-pipe-networks`, `power-poles-and-steam`, …).

## When

On Gleba (or using Gleba-unlocked entities) and need how for spoil/nutrient fuel, biochamber operation, tower planting/harvest, or heating-tower → heat → power — not Nauvis steam clones.

## Workflow

### Spoilables and nutrients

1. **Confirm items** — **`get_item`** for each spoilable / `nutrients` / `spoilage`. Re-`get_research` if locked. Never invent spoil times or unlock paths.
2. **Spoilage is real time** — spoilable stacks transform into their spoil product (often `spoilage`; some eggs/bacteria differ) while sitting in inventory, belts, chests, machine slots, or inserter hands. Belts have **no** MCP inventory — watch flow with **`observe`** / **`observe_counts`** only.
3. **Freshness is not MCP-readable today** — `get_inventory` / `get_entity_inventory` rows expose `name` / `count` / optional `quality` only. There is **no** spoil-% / remaining-time field — do **not** invent one. Treat spoil risk as a live process: poll item identity; when a stack becomes `spoilage` (or another spoil product), handle that item.
4. **Nutrients** — short-lived spoilable fuel for biochambers; also an ingredient in some recipes. Fuel value is **not** reduced by freshness in-engine, but nutrients can still spoil into `spoilage` before use — keep them moving; verify with live inventory reads, not assumed timers.
5. **`spoilage` as feedstock** — assemblers (tier that unlocks the recipe) can make nutrients from spoilage without a biochamber — confirm recipe live via **`get_item`**. Burning or voiding spoilage is optional disposal (see heating tower).

Do **not** mint per-fruit or per-spoilable tip skill IDs.

### Biochamber

Nutrient-powered crafting machine with built-in productivity; does **not** use the electric network for crafting energy.

1. **`get_item`** `name=biochamber` — unlock / craft / `tile_width`×`tile_height`. Never invent footprint.
2. **Place** — clear tiles via **`observe`** / **`place_preview`**; **`move`** in range; **`place`** `name=biochamber`. Confirm with **`observe`**. Compose generic craft+place patterns; do not fork a second assembler skill.
3. **`set_recipe`** after place — omit/empty clears. Confirm recipe id live; never invent. Biochamber recipes that need nutrients as **ingredients** are separate from fuel.
4. **Fuel = nutrients** — **`insert`** `inventory=fuel` `item=nutrients` (count from live need). Biochamber is burner-class for MCP: use **`get_entity_inventory`** `inventory=fuel` to verify. Electric poles do **not** power it.
5. **Ingredients / products** — when the entity exposes crafter inventories, use **`insert`** / **`take`** with `inventory=input` / `output` (same keys as other crafters). If a key returns `no inventory`, re-`observe` type and do **not** invent alternate inventory names.
6. **Verify** — **`observe`** / **`observe_counts`** for `status`; poll fuel + input/output. Inactive chambers use no fuel energy but nutrients in the fuel slot **keep spoiling** — avoid parking large nutrient buffers in idle fuel.
7. **Trash / spoiled slots** — when inputs/outputs spoil, machines may hold spoil products in trash-like slots that block crafting if full. Unfiltered output inserters can pull them; **inserter filters / fuel-slot quality filters are GUI-only** — do **not** invent MCP filter tools. Clear blockage with **`take`** / inserter handoff when inventories resolve.

### Agricultural tower

Auto-plants and harvests in-range sectors when given suitable **seeds** and soil.

1. **`get_item`** `name=agricultural-tower` (and seed items such as `yumako-seed` / `jellynut-seed` — confirm live names). Never invent seed ids.
2. **Place** — **`observe`** / **`place_preview`** / **`place`**. Tower is large; read live `tile_width`/`tile_height`. Confirm entity with **`observe`**.
3. **Soil / range** — suitability of yumako vs jellynut soils and sector highlighting are **GUI / hover facts**. MCP has **no** soil-suitability tool — scout with **`inspect_terrain`** / **`observe`** for entities and tiles you can see; if planting never starts, relocate or change seed after live checks. Do **not** invent a soil-map API.
4. **Seeds in** — try **`insert`** into whichever inventory key **`get_entity_inventory`** actually resolves for the tower (`fuel` / `input` / `output` are the only MCP keys). If no key accepts seeds, stop and treat seed-load as an **MCP gap** (do not invent `seed` inventory or Lua). Prefer inserter feed from a chest when machine insert fails the same way other machines do.
5. **Harvest out** — when fruit / wood / spoilage appears, **`take`** from a resolving `output` (or pull with inserters into a chest and read chest `output`). Belts still have no inventory API.
6. **Verify** — **`observe`** tower `status` and nearby plant entities; **`observe_counts`**. Towers wait while plants grow (no invent grow timers — poll live). Circuit enable/disable is **not** an MCP write — do not invent wire tools.
7. **Spores / wildlife** — harvesting and tower work can create Gleba threat pressure; that is a planet fact, not a shared turret skill. Defense compose stays in optional `turrets-and-walls` (#416) when present — this skill does not teach wall layouts.

Seed return rates and productivity math stay live prototype/recipe facts via **`get_item`** / biochamber processing — do **not** hardcode tip-tier percentages as strategy.

### Heating tower (power notes)

Burns burnable items (including biological leftovers) into **heat** at high efficiency; unlocked on Gleba. Not a boiler clone.

1. **`get_item`** `name=heating-tower` — unlock / craft / footprint. Never invent.
2. **Place** — **`place_preview`** / **`place`**; confirm with **`observe`**.
3. **Fuel** — **`insert`** `inventory=fuel` with a live burnable (`spoilage`, fruit products, coal, rocket fuel, … — confirm via **`get_item`** / fuel acceptance). Poll **`get_entity_inventory`** `fuel`. Towers keep consuming fuel even when heat is saturated — useful for destroying excess organics; verify by fuel drain + `status`, not assumed heat UI.
4. **Heat → power path** — heating tower → **heat pipes** → **heat exchangers** → steam → **steam turbines** (and electric poles to the load). Compose pipe/fluid and pole skills for the steam/electric legs; this skill only notes the **heat source** role. There is **no** MCP heat-temperature field on observe rows today — do **not** invent °C reads; infer operation from fuel consumption, neighbor entities, and consumer `status` / power-using machines running.
5. **Aquilo / other surfaces** — same entity may reappear for heat needs elsewhere; still one skill id (no `aquilo-heating-tower` twin). Planet-unique cold mechanics stay in `aquilo-unique-properties` (#421).

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/take |
| `missing items` | Craft/gather the named machine, seed, or nutrients; never invent |
| `cannot place` | Clear footprint / pick another tile; re-`observe`; optional **`place_preview`** |
| `recipe locked` / bad `set_recipe` | Re-`get_item` / `get_research`; never invent recipe ids |
| `no inventory` / `cannot insert` (fuel) | Wrong entity or non-burner key — biochamber/heating-tower use `fuel` for nutrients/burnables; re-`observe` |
| `no inventory` on agricultural tower seed attempt | MCP key gap or wrong key — try resolving keys only; do not invent `seed`; use chest+inserter if that works live |
| nutrients become `spoilage` in fuel/input | Expected spoil — clear spoilage, insert fresh nutrients, keep throughput moving |
| tower placed but no plants | Unsuitable soil/seed, blocked sectors, or empty seed inventory — re-scout terrain/observe; no soil MCP |
| heating tower fueled but no power | Missing heat-pipe / exchanger / turbine / water-steam / poles — compose those skills; no MCP °C |

No Lua, shell, or raw RCON. Module slots OOS (#163). No strategy / “what next” text. No per-entity sprawl (#182): one Gleba-unique skill, not `setup-biochamber` + `setup-agricultural-tower` twins.

## Memory

Optional: note a failed soil patch or fuel-spoil stall in player ai-memory (`player` / `session1`). Always re-`observe` / re-read inventories live — never trust stored spoil timers or heat. Never write into delivery `factogent`.

## Out of scope

Shared belts/inserters/pipes/poles (other skills). Per-fruit tip skill IDs. Goals / next steps / strategy. Invented spoil-% or soil-map MCP tools.
