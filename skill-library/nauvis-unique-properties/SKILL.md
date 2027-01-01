---
name: nauvis-unique-properties
description: How Nauvis-only planet facts work via Factorio MCP — water/coast for offshore pumps, crude-oil patches, trees and cliffs; cross-link chop-tree, power-poles-and-steam, fluid-pipe-networks, setup-mining-drill / oil-processing-basics.
---

# Nauvis unique properties

**Surface-unique** how-skill for **Nauvis** planetary facts that other surfaces do not share the same way (#375 / #417). Act only through Factorio MCP (`factorio_*`). Confirm surface with live **`get_state`** / tool `surface` args (default `nauvis`) — do not invent which planet you are on.

**Not in this skill:** shared belts, inserters, assemblers, pipes-as-graph, steam-island build order, ore-drill loops, tree-chop procedure, or oil/chem recipes. Those stay surface-agnostic — compose `belt-lanes-and-splitters`, `inserter-mechanics`, `craft-place-crafting-machine`, `fluid-pipe-networks` (#405), `power-poles-and-steam` (#403), `setup-mining-drill`, `chop-tree`, `oil-processing-basics` (#407). Do **not** mint `nauvis-belt` / per-tree-id tip skills (#182).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `surface` | Live surface id — confirm Nauvis before treating these facts as local. |
| resource / entity ids | Confirm live (`crude-oil`, `offshore-pump`, tree prototypes from **`observe`**). |

## When

Need Nauvis coast water for an offshore pump, a `crude-oil` patch, wood from trees, or cliff/water walkability facts — as **planet properties**, not as a full factory tutorial.

## Workflow

### Water / coast (offshore pumps)

Nauvis has **standing water** and **coast edges**. An `offshore-pump` places on the **water–land edge** (intake facing water), **not** “anywhere on open water” and **not** on dry inland tiles. Do **not** invent intake offset tables — use the engine preview via **`place_preview`**.

**Find water how:** from live position, **`find_nearest`** with **`water=true`** (charted-only; omit `hit` → explore/chart more, retry). Do **not** invent water coords and do **not** use entity **`type=water`**. Local refine + pump greens stay in the place procedure below.

**Place procedure SoT:** full `find_nearest(water)` → `inspect_terrain` → `place_preview` cardinals → `move`/`place` offshore-pump + steam island lives in **`power-poles-and-steam`**. This skill only states the Nauvis water/coast **fact** and cross-links — do not restate the place workflow here. Pipe runs → **`fluid-pipe-networks`**.

### Oil patches

Nauvis has **`crude-oil`** resource patches (fluid resource — not a solid ore dump under a burner drill).

1. **Find** — from live position, **`find_nearest`** with `resource_name: "crude-oil"` (charted-only; omit `hit` means none in explored radius — walk/explore and retry). Local refine with **`observe`** / **`observe_counts`** `resource_name: "crude-oil"`; page until `has_more` / `resource_has_more` are false. Never invent a patch.
2. **Read** — observe resource rows for live `amount` / position. Empty or missing → re-find; do not invent yield.
3. **Extract** — pumpjack / pipe / refinery how lives in **`oil-processing-basics`** (#407) and pipe graph in **`fluid-pipe-networks`**. Solid ore drills stay in **`setup-mining-drill`** (`iron-ore` / `copper-ore` / `coal` / `stone`) — do **not** treat `crude-oil` as a burner-drill ore.

### Trees and cliffs

Nauvis forests and cliff bands are ordinary map entities/tiles.

#### Trees (wood)

**Chop procedure SoT:** surface-agnostic **`chop-tree`** (few-second fell → optional stump corpse that is **buildable** / does not block **`place`** → verify wood via **`get_inventory`**; default 10s is a one-call **gate**, not a ritual). This skill only states Nauvis forests as a planet fact — do not restate the full chop workflow here.

1. **Find trees** with **`type=tree`** on **`observe`** / **`observe_counts`** / **`find_nearest`** — not **`name=tree`** (no such entity; many prototypes like `tree-01`, `dry-hairy-tree`). After a hit, pass that concrete **`name`** to **`mine`**. Do **not** filter **`mine`** with type id `tree` (sync `unknown entity`). Full chop SoT: **`chop-tree`**.
2. Compose **`chop-tree`** (or inline its MCP sequence) for wood — omit `duration` (gate/floor **10**s); fell stops quietly; verify wood via **`get_inventory`**. Stumps / empty tiles after a fell are **not** remine targets.
3. Trees are **not** cliffs and **not** water — clearing wood does not remove cliff collision. Living trees still **block character stands**: do not `move` onto tree centers (sync `invalid destination`); stand beside — full how: **`chop-tree`** / **`coordinates-and-terrain`**.

#### Cliffs / walkability

Nauvis has cliff bands as map entities. Shared cliff-entity mechanics (filters, `inspect_terrain` sample, compose-before-`move`) live in **`coordinates-and-terrain`** — this section only states the planet fact + Nauvis how pointers.

1. **Find / see cliffs** with **`type=cliff`** on **`observe` / `observe_counts` / `find_nearest`**, or **`inspect_terrain`** **`flags.cliff` + capped `cliffs` sample** — not **`name=cliff`**, and do **not** filter **`force=player`** (cliffs are usually **neutral**). Full how: **`coordinates-and-terrain`**.
2. Prefer **`inspect_terrain`** / observe over blind **`move`** probes before long hops near cliff bands. **`walkable`/`blocked`** stay **tile** collision — grass under a cliff can still look walkable while `flags.cliff` is true.
3. **`move`** to water/cliff/void → sync **`invalid destination`** (no path job). Already pocketed → **`wait(until="move")`** and read **`agent.last_error`** for **`unreachable (cliffs)`** + optional one walk escape (shared how in **`coordinates-and-terrain`**); do not invent cliff-destruct / explosives MCP. Empty `cliffs` / `flags.cliff=false` is not an escape oracle.

## Errors

| MCP / mod text | What to do |
|---|---|
| empty `inspect_terrain` charted tallies | Uncharted — explore/`move` to chart; retry |
| `find_nearest` `water=true` omits `hit` | No charted water in radius — explore farther; never invent coords; do not use `type=water` |
| `place_preview` empty / not placeable | Wrong coast/facing/fog — re-`inspect_terrain`, widen cardinals scan, or explore (full place SoT: **`power-poles-and-steam`**) |
| `cannot place` on `offshore-pump` | Not a valid water-edge tile/facing — re-preview; never “place on open water” by guess |
| `find_nearest` / observe no `crude-oil` | Chart farther; never invent patches |
| `invalid destination` | Water/cliff/void **or** tree/rock center — re-`inspect_terrain` + `observe`; stand beside trees (`chop-tree`); new goal |
| empty find/observe with `name=cliff` or `force=player` | Use **`type=cliff`** and omit force — see **`coordinates-and-terrain`** |
| `unreachable (cliffs)` | Enclosure — shared escape/re-aim how in **`coordinates-and-terrain`**; no cliff-destruct MCP |
| empty find/observe with `name=tree` | Use **`type=tree`** (or a live prototype `name`) — full chop SoT: **`chop-tree`** |
| `unknown entity (use prototype…)` on `mine` | Pass live tree prototype from observe/`find_nearest`, not type id `tree` (full chop SoT: **`chop-tree`**) |
| `no resource` after tree fell / on stump | Expected — check wood inventory; pick another living tree; see **`chop-tree`** |
| `out of range` / `missing items` | **`move`** closer; craft/gather real items — never invent |

No Lua, shell, or raw RCON. No goals / next steps / strategy. No shared-mechanic clones.

## Memory

Optional: note a failed coast facing or false oil coord in player ai-memory (`player` / `session1`). Always re-`inspect_terrain` / `observe` / `find_nearest` live — never trust stored water edges or patch amounts. Never write into delivery `factogent`.

## Out of scope

Offshore-pump / steam-island **place procedure** (`power-poles-and-steam`). Shared belts/assemblers/pipes/oil recipes. Other planets’ unique skills. Strategy / curriculum.
