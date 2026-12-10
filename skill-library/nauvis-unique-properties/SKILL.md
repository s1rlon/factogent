---
name: nauvis-unique-properties
description: Nauvis-only planet facts via Factorio MCP — water/coast for offshore pumps, crude-oil patches, trees and cliffs. Not shared belts/assemblers/steam island; cross-link power-poles-and-steam, fluid-pipe-networks, setup-mining-drill / oil-processing-basics.
---

# Nauvis unique properties

**Surface-unique** how-skill for **Nauvis** planetary facts that other surfaces do not share the same way (#375 / #417). Act only through Factorio MCP (`factorio_*`). Confirm surface with live **`get_state`** / tool `surface` args (default `nauvis`) — do not invent which planet you are on.

**Not in this skill:** shared belts, inserters, assemblers, pipes-as-graph, steam-island build order, ore-drill loops, or oil/chem recipes. Those stay surface-agnostic — compose `belt-lanes-and-splitters`, `inserter-mechanics`, `craft-place-crafting-machine`, `fluid-pipe-networks` (#405), `power-poles-and-steam` (#403), `setup-mining-drill`, `oil-processing-basics` (#407). Do **not** mint `nauvis-belt` / per-tree-id tip skills (#182).

## When

Need Nauvis coast water for an offshore pump, a `crude-oil` patch, wood from trees, or cliff/water walkability facts — as **planet properties**, not as a full factory tutorial.

## Water / coast (offshore pumps)

Nauvis has **standing water** and **coast edges**. An `offshore-pump` places on the **water–land edge** (facing that makes the intake valid), **not** “anywhere on open water” and **not** on dry inland tiles. Do **not** invent intake offset tables — use the engine preview.

1. **`get_state`** — read agent position (and surface when present).
2. **`inspect_terrain`** around a candidate coast — charted-only tile/walkability summary; read `flags.water` / blocked vs walkable; prefer this over probing **`move`** for water. Uncharted queries return empty charted tallies (`ok`) — explore to chart first.
3. **`can_place`** `name=offshore-pump` with **`directions=cardinals`** (and optional small `radius` scan) — charted-only green boxes; green ≠ inventory or build reach. Compose **`inspect_terrain` → `can_place` → `move`/`place`**.
4. **`place`** only after inventory + reach are real (`get_inventory` / in range). Confirm with **`observe`** (ports / `fluidboxes` when filled).

Steam island (boiler → engine → poles → fuel) and pipe runs belong to **`power-poles-and-steam`** and **`fluid-pipe-networks`**. This section is the **coast / water-edge fact** only.

## Oil patches

Nauvis has **`crude-oil`** resource patches (fluid resource — not a solid ore dump under a burner drill).

1. **Find** — from live position, **`find_nearest`** with `resource_name: "crude-oil"` (charted-only; omit `hit` means none in explored radius — walk/explore and retry). Local refine with **`observe`** / **`observe_counts`** `resource_name: "crude-oil"`; page until `has_more` / `resource_has_more` are false. Never invent a patch.
2. **Read** — observe resource rows for live `amount` / position. Empty or missing → re-find; do not invent yield.
3. **Extract** — pumpjack / pipe / refinery how lives in **`oil-processing-basics`** (#407) and pipe graph in **`fluid-pipe-networks`**. Solid ore drills stay in **`setup-mining-drill`** (`iron-ore` / `copper-ore` / `coal` / `stone`) — do **not** treat `crude-oil` as a burner-drill ore.

## Trees and cliffs

Nauvis forests and cliff bands are ordinary map entities/tiles.

### Trees (wood)

1. **`observe`** / **`observe_counts`** — tree entity names appear as live prototypes (e.g. `tree-01` …). Prefer **`name`** from observe; do **not** filter **`mine`** with type id `tree` (sync `unknown entity` — use a concrete prototype).
2. **`move`** within reach; poll **`get_state.agent.position`** / `moving`.
3. **`mine`** at the tree — default **`duration`** is tree-safe (**10**s). Explicit short duration can mid-fell a living tree into an unminable `*-stump` **corpse** — remine the living tree (or another tree), **not** the stump name (`no resource` on stumps is expected). Poll **`get_state.agent.mining`**. Loot → character main; no separate pickup tool; never invent wood counts.
4. Trees are **not** cliffs and **not** water — clearing wood does not remove cliff collision.

### Cliffs / walkability

1. **`inspect_terrain`** — read `flags.cliff`, `walkable` / `blocked`, capped `sample` rows. Prefer this over blind **`move`** probes.
2. **`move`** to water/cliff/void → sync **`invalid destination`** (no path job). Pick another standable tile from terrain/observe; do not invent a cliff-destruct MCP (none yet — document the gap; do not fake explosives/cliff explosives how).

## Errors

| MCP / mod text | What to do |
|---|---|
| empty `inspect_terrain` charted tallies | Uncharted — explore/`move` to chart; retry |
| `can_place` empty / not placeable | Wrong coast/facing/fog — re-`inspect_terrain`, widen cardinals scan, or explore |
| `cannot place` on `offshore-pump` | Not a valid water-edge tile/facing — re-preview; never “place on open water” by guess |
| `find_nearest` / observe no `crude-oil` | Chart farther; never invent patches |
| `invalid destination` | Water/cliff/void — re-`inspect_terrain`; new goal |
| `unknown entity (use prototype…)` on `mine` | Pass live tree prototype from observe, not type `tree` |
| `no resource` after short tree `mine` | Likely stump — remine living tree; do not mine stump names |
| `out of range` / `missing items` | **`move`** closer; craft/gather real items — never invent |

No Lua, shell, or raw RCON. No goals / next steps / strategy. No shared-mechanic clones.

## Memory

Optional: note a failed coast facing or false oil coord in player ai-memory (`player` / `session1`). Always re-`inspect_terrain` / `observe` / `find_nearest` live — never trust stored water edges or patch amounts. Never write into delivery `factogent`.
