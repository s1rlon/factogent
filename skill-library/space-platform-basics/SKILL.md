---
name: space-platform-basics
description: How to use space-platform surfaces via Factorio MCP — starter pack → hub/foundation, asteroids, collectors/crushers, thrusters, space-science craft; remote-view/ghost/tile gaps deferred; one leave-Nauvis platform skill ID.
---

# Space platform basics

**Surface-unique** how for **space platforms** (Space Age): leave-Nauvis platform creation **and** the space surface’s unique properties — **one** skill ID (`space-platform-basics`; [#422](https://github.com/s1rlon/factogent/issues/422) / [#375](https://github.com/s1rlon/factogent/issues/375)). Do **not** mint `nauvis-space-platform` twins or clone shared belt/inserter/assembler/furnace skills here (#182). Act only through existing Factorio MCP (`factorio_*`).

Shared mechanics (belts, inserters, assemblers, electric furnaces, pipes) stay in surface-agnostic skills — reuse them **on the platform surface** once place/build is possible. Rocket silo feed/parts = `rocket-silo-and-launch` (#413). Planet cargo pad = `cargo-landing-pad` (#412). Multi-surface agent topology = [#193](https://github.com/s1rlon/factogent/issues/193).

**Parameters** (caller / SI supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Platform-unique entity/item id — confirm live via **`get_item`** (`space-platform-starter-pack`, `space-platform-foundation`, `asteroid-collector`, `crusher`, `thruster`, `cargo-bay`, `space-science-pack`, …). |
| `surface` | Live platform surface name from **`get_state`** / observe (not assumed `nauvis`). Pass through MCP `surface` args; never invent surface ids. |

## When

Need space-platform **how** (create/expand/process asteroids / craft space science / thruster plumbing) and must stay MCP-honest about remote-view gaps. Caller already chose this surface — this skill does not decide when to leave Nauvis.

## Workflow

### Surface facts

- A platform starts as a small **foundation** square with a central **`space-platform-hub`**. The hub is **not** a normal placeable the character builds; destroying it loses the platform.
- **Nothing builds on empty space** — expand with **`space-platform-foundation`** first. Foundation must stay one connected area (no islands / holes); engine rejects violating tiles.
- Whole platform is one **electric network** — poles are **not** required for power (poles may still carry circuit wires).
- **No** burner machines, **no** chests, **no** roboports/rails on platforms (surface conditions). Storage is the **hub** (+ optional **`cargo-bay`**). Confirm forbids via live **`place_preview`** / place errors — never invent a bypass.
- **`asteroid-collector`**: edge-only; collection face toward empty space (live **`place_preview`** + `direction`).
- **`thruster`**: southern edge only; leave clear plume space south of thrusters (live place rules — do not hardcode tile counts from memory).
- Stationary Nauvis orbit sees **chunks** only (safe build). Travel speed raises larger damaging asteroids — defense compose is out of this skill’s MCP reach when GUI-only.

### A. Starter pack → hub (create)

1. **`get_item`** `name=space-platform-starter-pack` — unlock / craft cost. Re-`get_research` if locked. Never invent.
2. **`get_inventory`** / **`craft`** the starter pack (ingredients are Nauvis-side intermediates — compose other skills). Never invent items.
3. **Launch / “new platform”** — Factorio creates the platform by loading the starter pack into a **rocket** (silo menu) or remote-view “Add space platform” request. MCP has **no** create-platform / remote-view / rocket-cargo write tool (same gap as `rocket-silo-and-launch`). Silo `insert` only hits machine `fuel`/`input`/`output` — **not** rocket cargo. **Do not invent** launches, Lua, or fake cargo keys. Stop at craft + silo feed how; file `file-player-feedback` if the missing launch tool blocks play.

### B. Foundation / remote build (MCP gaps — deferred)

4. **Foundation tiles** — `space-platform-foundation` is a **tile** item. MCP **`place`** only `create_entity`s named **entities** (`unknown entity` for tiles). There is **no** tile-place / ghost-place / remote-view tool today. Vanilla platforms are edited in **remote view** via **ghosts** auto-built from the hub — also **not** MCP. Document the gap; **do not invent** `place` of foundation or ghost verbs.
5. **Hub inventory / logistic requests / schedule / travel mode** — hub GUI only. No MCP `set_logistic_request`, schedule, or thruster-throttle tools. Do not invent them.
6. **Reads that still help** — if a platform surface is already known/charted: **`observe`** / **`observe_counts`** / **`find_nearest`** / **`inspect_terrain`** / **`place_preview`** with `surface=<platform>` to learn hub position, foundation extent, ghosts (`ghost`/`ghost_name`), and edge placeability. Remote **`get_entity_inventory`** works on a charted platform/planet even when Clanker is **not** on that surface (a same-surface character gate would always block ships); **`insert`/`take`** still need presence + reach on the entity’s surface. Empty/uncharted → explore or defer (#193), not invent map.

### C. Collectors, crushers, space science (when entity place is possible)

Only when the character (or a future topology) can actually **`place`** / **`insert`** on that `surface` — still never invent remote-view builds.

7. **`get_item`** each of `asteroid-collector`, `crusher`, and later `thruster` / `cargo-bay` — unlock, cost, `tile_width`×`tile_height`. Never invent footprints.
8. **Collector** — **`place_preview`** on an **edge** with `direction` so the collection face is empty space; **`place`** `name=asteroid-collector`. Verify with **`observe`**. Unload chunks with **`inserter-mechanics`** / belts (`belt-lanes-and-splitters`); prefer live **`get_entity_inventory`** / observe — if a key returns `no inventory`, treat as MCP gap (do not invent keys).
9. **Chunks** — three ids (confirm live): `metallic-asteroid-chunk`, `carbonic-asteroid-chunk`, `oxide-asteroid-chunk`. Route types separately when possible so crushers are not mixed blind.
10. **Crusher** — **`place`** `name=crusher` on foundation (not void). Crushers are **assembling-machines** with crushing recipes — configure with **`set_recipe`** using live recipe ids from **`get_item`** / research (examples to confirm, never invent unlocks): `metallic-asteroid-crushing`, `carbonic-asteroid-crushing`, `oxide-asteroid-crushing`. **`insert`** `inventory=input` the matching chunk; **`take`** / inserter **`output`**. Basic crush returns a useful product **plus** a chance of the same chunk — clear **`output`** or the machine stalls (`full_output`). Advanced crushing / reprocessing stay parameterized by live `get_item` — no per-recipe skill IDs.
11. **Products → science** — metallic crush → iron ore → smelt plates (electric furnace how via furnace skills; **no** burners on platforms). Carbonic → `carbon`. Oxide → `ice`. **`space-science-pack`** crafts **only** with platform gravity (surface condition) from live recipe ingredients (confirm via **`get_item`** `name=space-science-pack` — typically iron plate + carbon + ice). Place an assembling-machine (`craft-place-crafting-machine`), **`set_recipe`** `space-science-pack`, feed **`insert`** `input`, take packs from **`output`**. Delivering packs to Nauvis labs uses hub drop / landing-pad requests — **GUI / MCP gaps**; do not invent drop-slot writes. Lab feed on a planet stays `lab-research-automation`.

### D. Thrusters (travel plumbing how)

12. **`get_item`** `name=thruster` — unlock/cost/footprint. **`place_preview`** on the **southern** edge only; respect live plume/foundation restrictions.
13. Thrusters consume fluids **`thruster-fuel`** and **`thruster-oxidizer`** (confirm live `fluidboxes` / recipes). Produce those fluids with assembling-machines + **`set_recipe`** from asteroid products (live recipe names via **`get_item`**); pipe with **`fluid-pipe-networks`**. Verify fill with observe **`fluidboxes[]`** — never invent fluid `insert`/`take`. Schedule / “go to planet” remains hub GUI (deferred).

## Errors

| MCP / mod text | What to do |
|---|---|
| `unknown entity` placing foundation | Expected — foundation is a **tile**; no MCP tile place — defer remote-view/ghost |
| `cannot place` on void / inland edge / wrong thruster edge | Expand foundation (when possible) or pick a real edge/south tile; re-`place_preview` |
| `missing items` / `recipe locked` | Craft/gather or research; never invent |
| `out of range` | **`move`** on that surface (if character is there); else topology/#193 / remote-view gap |
| `not assembling-machine` | Wrong entity for **`set_recipe`** — crushers/assemblers only; collectors/thrusters/hub are not recipe machines |
| `no inventory` on hub / collector / bay | MCP inventory gate gap — use **`observe`**; do not invent keys |
| need new platform / ghost build / hub requests / schedule | **GUI / remote-view gap** — do not invent; file `file-player-feedback` if blocking |

No Lua, shell, or raw RCON. No strategy / “what planet next.” No per-chunk or per-tier tip skill IDs.

## Memory

Optional: note a failed edge facing or deferred GUI gap in player ai-memory (`player` / `session1`). Always re-`observe` / re-`get_item` live — never trust stored surface names, chunk counts, or fluid amounts. Never write into delivery `factogent`.

## Out of scope

Shared belt/inserter/assembler how (other skills). Rocket silo launch (`rocket-silo-and-launch`). Cargo pad (`cargo-landing-pad`). Goals / which planet next. Invented remote-view / tile-place / hub-GUI MCP tools.
