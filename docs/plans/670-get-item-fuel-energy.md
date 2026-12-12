# Plan: `get_item` fuel energy (MJ / fuel_value)

**GitHub issue:** [#670](https://github.com/s1rlon/factogent/issues/670)
**After merge tip at plan author:** tip `main` @ `63d3ee1` (post [#665](https://github.com/s1rlon/factogent/pull/665) chat Lua-escape). Consultant ask: expose fuel energy so the player can compare **wood vs coal** (and fuels generally).

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#627](https://github.com/s1rlon/factogent/issues/627) | Current sole **`active-plan`** (long fog-corridor `move` unreachable). **Do not steal `active-plan`.** |
| **#670 (this plan)** | Catalog fuel energy on `get_item`. Label **`parallel`**. May audit / implement after `SIGNOFF` without occupying `active-plan`. |
| Burner insert/skills | Already teach `insert` `fuel` + “prefer coal when wood is scarce” — **consumers** of this slice; do not redesign insert/take. |

## Goal

Extend read-only **`get_item`** so every **fuel** item row carries sparse prototype fuel energy (and category / burnt result when present), enough for agents to **compare wood vs coal (and other fuels) in MJ** without hardcoding wiki numbers. Done means: mod row fields + optional `fuel` filter + MCP/docs/skills + offline CI (+ optional live) gates; version bumps. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`63d3ee1`) — verification

| Surface | Fuel energy today? |
|---|---|
| [`item.lua` `build_item_row`](../../factorio-api/mod/factogent-api/item.lua) | **Missing.** Rows: `name`, `stack_size`, place/recipe/unlock, optional `orientation` / `move_speed`. No `fuel_value` / categories / burnt_result. |
| `get_inventory` / `get_entity_inventory` ([`util.inventory_contents`](../../factorio-api/mod/factogent-api/util.lua)) | **Missing.** `{name, count}` (+ optional `quality`); slot completeness only. |
| `get_state.agent.inventory` ([`agent.inventory_summary`](../../factorio-api/mod/factogent-api/agent.lua)) | **Missing.** Capped `{name, count}` only. |
| `observe` / `observe_counts` | **Missing.** May show entity `status: "no_fuel"`; item-on-ground `stack.{name,count}`; no prototype MJ. |
| MCP `get_item` description ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | Lists place/recipe/`move_speed`/`orientation` — **no** fuel. Filters: `unlocked` / `locked` / `placeable` / `hand-craftable` only. |
| Skills | Qualitative (“prefer coal when wood is scarce”) in `setup-mining-drill`, `smelt-in-stone-furnace`, `inserter-mechanics`, `power-poles-and-steam`, `steel-and-furnaces`, `burner-iron-plates`. **No** MJ numbers; **no** “compare via `get_item`”. |

**Root cause:** catalog never remotes `LuaItemPrototype.fuel_value` / `fuel_categories` / `burnt_result`. Live inventories correctly stay count-only; energy belongs on the prototype browser.

Vanilla 2.1 reference (not to hardcode in skills as SoT): wood `"2MJ"`, coal `"4MJ"`, both `fuel_categories = {"chemical"}`.

## Contract (binding for implementor)

### 1. Sparse `fuel` object on `get_item` item rows

When `iproto.fuel_value` is a number **> 0**, set top-level **`fuel`** on the item row. **Omit** the whole object for non-fuels (iron-plate, belts, …).

| Key | Rule |
|---|---|
| `value_j` | Engine `LuaItemPrototype.fuel_value` as a JSON number (Joules). SoT for math. |
| `value_mj` | `value_j / 1e6` as a JSON number (wood → `2`, coal → `4`). Agent-facing compare key — **required** whenever `fuel` is present. |
| `categories` | `iproto.fuel_categories` as a string array when non-empty; **omit** when nil/empty. Factorio 2.1 uses **`fuel_categories`** (array), not 1.1 `fuel_category`. |
| `burnt_result` | Item id string from `iproto.burnt_result.name` when present (e.g. uranium cell → depleted); **omit** when nil. |

Do **not** add vehicle-only multipliers (`fuel_acceleration_multiplier`, …) in this slice.

Example (shape only; live values from engine):

```json
{
  "name": "coal",
  "stack_size": 50,
  "fuel": {
    "value_j": 4000000,
    "value_mj": 4,
    "categories": ["chemical"]
  }
}
```

### 2. Optional list filter `fuel`

Extend `_ITEM_FILTER_ENUM` / mod filter tokens with **`fuel`**:

| Filter | Include when |
|---|---|
| `fuel` | Item would emit a non-nil `fuel` object (`fuel_value > 0`) |

OR with existing filters; AND with `prefix` / `name`. Unknown tokens still → `bad arguments`. Bump filter `maxItems` if the schema caps at 4 today (today max 4 enum values — raise to **5**).

### 3. Errors / character / force

Unchanged: force `player`; **never spawn**; `bad arguments` / `unknown item` only for real arg/unknown cases. Do not invent fuels.

### 4. Versions / docs

- Mod [`info.json`](../../factorio-api/mod/factogent-api/info.json): **0.3.62 → 0.3.63**
- MCP `SERVER_INFO`: **0.3.61 → 0.3.62**
- Update [`docs/factorio-api.md`](../factorio-api.md) `get_item` paragraph + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) / tool description to name `fuel.value_mj` / `fuel.value_j` / `categories` / `burnt_result` + filter `fuel`.
- Offline version asserts: use shared pin pattern (do not scatter new hardcoded version strings).

## In scope

- [`item.lua`](../../factorio-api/mod/factogent-api/item.lua) `build_item_row` + filter plumbing (small helper OK; **do not** grow `control.lua` / `server.py` megafiles).
- MCP schema enum + tool description; offline static guards + fixture/assert wood/coal shape if fixtures exist.
- Live (`FACTOGENT_LIVE=1`): cheap asserts `get_item name=wood` and `name=coal` both return `fuel.value_mj` with coal ≥ wood (expect 4 vs 2 on vanilla); non-fuel (e.g. `iron-plate`) omits `fuel`; `filter=fuel` returns rows that all have `fuel`.
- Docs + **Player skills** (below).
- One reviewable PR (target ≪ 300 lines net).

## Out of scope

- Putting MJ on `get_inventory` / `get_state` / `observe` / `get_entity_inventory` item stacks (callers compose `get_item` when they need energy).
- Remaining burn time / burner entity consumption rates / heat UI.
- Machine “accepted fuel categories” on entity prototypes (boiler vs nuclear) — defer; chemical fuels still comparable for early burner path.
- Hardcoding wiki MJ tables in skills as SoT.
- Stealing **`active-plan`** from [#627](https://github.com/s1rlon/factogent/issues/627).
- Strategy / how much fuel to stockpile.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic):

| Skill | Update |
|---|---|
| `setup-mining-drill` | Teach: when choosing among held fuels, **`get_item`** each candidate and compare **`fuel.value_mj`** (coal usually beats wood on vanilla — verify live, do not hardcode). Keep insert/`fuel` key mechanics. |
| `smelt-in-stone-furnace` | Same compare note for furnace fuel choice. |
| `inserter-mechanics` | Replace bare “prefer coal when wood is scarce” with compare-via-`get_item` (still allow scarcity/availability as a live inventory check). |
| `power-poles-and-steam` | Boiler fuel: same `get_item` compare before `insert` `fuel`. |
| `steel-and-furnaces` | Same one-liner for burner furnace fuel. |
| `burner-iron-plates` | Cross-link: fuel pick uses `get_item` energy, not invented ratios. |

Do **not** invent a new `fuel-energy` skill ID. Allowlist/README: only touch if a skill ID changes (it should not). N/A for observe/move skills.

## Steps

1. Add `fuel` payload builder in `item.lua` (Joules + MJ + categories + burnt_result); omit when `fuel_value <= 0`.
2. Add filter token `fuel`; wire MCP enum + `maxItems`; update tool description.
3. Offline CI: static guards (`fuel_value`, `value_mj`, filter `fuel`, no 1.1 `fuel_category` sole key); bump versions.
4. Live test asserts wood/coal/`iron-plate`/`filter=fuel` as above (map-tolerant only if Factorio unavailable — not when values wrong).
5. Docs + skill how-only edits.
6. Open feature PR after **`Plan signoff: SIGNOFF`** (this plan PR is docs-only).

## Done when

- [ ] `get_item` wood and coal expose comparable **`fuel.value_mj`** (and `value_j`); non-fuels omit `fuel`.
- [ ] List `filter=fuel` works; unknown filter still `bad arguments`.
- [ ] Offline CI green for touched Python/Lua guards; live optional gate documented.
- [ ] Docs + listed skills teach compare-via-`get_item` (no hardcoded MJ SoT).
- [ ] Mod **0.3.63** / MCP **0.3.62**; different-agent review; consultant merges.
- [ ] No implement before auditor **`Plan signoff: SIGNOFF`** on this plan.

## Risks / open questions

- **Units:** Runtime `fuel_value` is Joules (Energy); MJ = `/1e6`. If live ever returns already-scaled units, fix against wood/coal golden pair (2 vs 4 MJ) rather than inventing a second converter.
- **`fuel_categories` empty + nonzero value:** omit `categories` but still emit `value_*` (engine may still burn in some packs); do not drop the whole `fuel` object.
- **Nuclear / Gleba nutrients:** still fuels under this contract; skills stay early-burner focused; planet-unique skills may cross-link later without expanding this PR.
- **Active-plan:** keep #627 as sole `active-plan` unless PM retargets.

### Decision staging (cloud → PM backport)

**Decision:** Fuel energy is a **`get_item` catalog** concern (sparse `fuel` object + optional `fuel` filter), not an inventory/observe enrichment.

**Why:** Inventories are polled often and are count/completeness SoT; prototype MJ is stable and belongs with other catalog fields (`move_speed`, `orientation`). Matches consultant ask to compare wood vs coal without wiki hardcoding.

**Consequences:** Players compose `get_item` when choosing fuel; skills teach that compose; later “accepted categories on burner entities” would be a separate slice.
