---
name: logistic-chest-roles
description: How to place and verify logistic chest roles (passive provider, storage, requester, buffer, active provider) via Factorio MCP place+observe — parameterized by chest name; robot network and personal logistics deferred.
---

# Logistic chest roles

Place **logistic chests** and verify which role each entity name implements. One parameterized how-skill for all five vanilla logistic-container roles (#182 / #415 / #375). Act only through Factorio MCP (`factorio_*`). Surface-agnostic: same procedure on any planet/platform.

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Logistic chest item / entity id — confirm live via **`get_item`** (`passive-provider-chest`, `storage-chest`, `requester-chest`, `buffer-chest`, `active-provider-chest`). |
| tile | Clear place tile from live **`observe`**. |

Ordinary `wooden-chest` / `iron-chest` / `steel-chest` are **not** logistic roles — use them as plain containers; do **not** treat them as providers/requesters.

## When

Need a logistic-container that participates in a robot logistics network by **role** (provide / store / request / buffer / active-empty), and must place + verify the correct entity via live MCP.

## Workflow

### Roles (by entity `name`)

Role is the **placed entity name**, not a post-place GUI mode. Confirm with **`observe`** `name` (+ `type` when present, typically `logistic-container`).

| `name` | Role (how) |
|---|---|
| `passive-provider-chest` | **Passive provider** — holds items for the network; robots may take when something requests. Does not push items out on its own. |
| `storage-chest` | **Storage** — network dump / overflow sink; robots may put leftover items here and pull them later. |
| `requester-chest` | **Requester** — asks the network for items (filters are **GUI-only** today — see Gaps). |
| `buffer-chest` | **Buffer** — requests into itself **and** provides those items locally to the network (construction / nearby demand). Filters GUI-only. |
| `active-provider-chest` | **Active provider** — empties into the network (robots remove contents toward storage / requesters). Prefer when a machine output must leave the chest, not sit as passive stock. |

Do **not** mint per-chest tip skill IDs (`passive-provider-chest-*`, planet-prefixed twins, …).

### Place and verify

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, `tile_width`/`tile_height`. Re-`get_research` if locked. Never invent unlocks or footprints.
2. **`get_inventory`** — ensure ≥1 of `name`. Craft/gather first; never invent items.
3. **Clear tile** — **`observe`** a free footprint; **`move`** within build distance. Optional **`place_preview`** when unsure (charted-only preview; green ≠ inventory/reach).
4. **`place`** `name=<name>` (direction usually irrelevant for chests — use MCP default if required). Confirm with **`observe`**: live **`name`** must match the intended role. Wrong name → re-place the correct entity (no “change role” MCP verb).
5. **Inventory** — logistic chests use MCP key **`output`** like other chests: **`insert`** / **`take`** / **`get_entity_inventory`**. Verify contents with those tools + **`observe`** / **`observe_counts`**. Do **not** invent slot filters or request counts.
6. **Role check** — treat behavior as a consequence of the entity `name` above. Without robots / network coverage, chests still hold items via inserters/`insert` — do **not** invent robot deliveries. Network membership is visible via `get_entity` `connections.logistic_network` (`cells` + available/all robots; omitted outside a network, #829); robot-network **placement** stays deferred per this skill's scope.

### Gaps (defer until MCP verbs)

Document only — do **not** invent tools or GUI clicks:

| Need | Status |
|---|---|
| Requester / buffer **item filters** and request counts | **GUI-only** — no MCP set-filter / set-request |
| Storage **filters** | **GUI-only** |
| **Roboport** / robot network membership, bot counts, charging | No dedicated MCP network verbs — defer |
| **Construction robots** / ghost build-by-bots | Defer (tip `construction-robots`; [#304](https://github.com/s1rlon/factogent/issues/304)) |
| **Personal logistics** (character trash / requests) | Defer (tip `personal-logistics`; [#304](https://github.com/s1rlon/factogent/issues/304)) |
| Circuit wire / logistic wire control | Out of scope (GUI / no MCP) |

Until those exist: place the correct role chest, move items with inserters / `insert`/`take`, and verify with live observe + inventories. Robot-driven transfer is not something this skill can script.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place/insert/take |
| `missing items` | Craft/gather the named logistic chest; never invent |
| `cannot place` | Clear footprint / pick another tile; re-`observe`; optional **`place_preview`** |
| `no inventory` / `cannot insert` | Wrong entity or full chest — re-`observe`; chests use `output` only |
| placed wrong role | Entity `name` is the role — **`mine`**/re-place the intended logistic chest (expected pickup — **`pickup-placed-entities`**); do not invent a role-change tool |
| no robot deliveries | Expected without network MCP — use inserters/`insert`/`take`; do not invent bot dispatch |

No Lua, shell, or raw RCON. No strategy / “what to build next” text. Inserter handoffs stay in `inserter-mechanics`; belts in `belt-lanes-and-splitters`.

## Memory

Optional: note a wrong-role place in player ai-memory (`player` / `session1`). Always re-`observe` live `name` before trusting a stored role. Never write into delivery `factogent`.

## Out of scope

Robot network / personal logistics (deferred). Goals / next milestones. Per-chest tip skill IDs.
