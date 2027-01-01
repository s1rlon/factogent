---
name: fluid-pipe-networks
description: How to place pipes, pipe-to-ground, and pumps and verify fluid flow via Factorio MCP trace_network / observe fluidboxes — same-fluid multi-port I/O entities pass fluid through; never invent fluid; surface-agnostic pipe graph.
---

# Fluid pipe networks

Place and connect **pipes**, **pipe-to-ground**, and **pumps** so fluids move between fluidbox machines. One parameterized how-skill for the shared pipe graph on any surface (#182 / #375). Act only through Factorio MCP (`factorio_*`).

**Parameters** (caller supplies; this skill does not pick goals):

| Param | Meaning |
|---|---|
| `name` | Pipe / underground / pump item id — confirm live via **`get_item`** (`pipe`, `pipe-to-ground`, `pump`, …). |
| path | Tile sequence and facing from live **`observe`** (nested machine `fluidboxes[].connections[]` **`target_position`** abut tiles; connection `position` is port identity only). |

Coast **`offshore-pump`** / boiler / steam-engine placement belongs to `power-poles-and-steam` (#403) — this skill is the **pipe graph** between fluid ports, not water-edge rules.

## When

Need a fluid connection between machines (or across a gap with underground pipes / a one-way pump), and must verify real fluid — not assumed water/steam/oil.

## Workflow

1. **`get_item`** `name=<name>` — unlock path, craft/place cost, `tile_width`/`tile_height`. Re-`get_research` if locked. Never invent unlocks or footprints.
2. **`get_inventory`** — ensure enough of `name`. Craft/gather first; never invent items.
3. **Ports first** — when **placing** fluid machines, read **`get_item` → `orientation.fluid_ports_by_direction[place.direction]`** (and relative `orientation.fluidboxes`) so facing is chosen before stamp; compose with this skill’s pipe path. After place, **`observe`** source and destination machines. Read nested **`fluidboxes[]`**: one object per box with `index`, optional `production_type`, optional prototype **`filter`**, optional live fluid **`name`** / **`amount`**, and optional **`connections[]`** (`position`, abut **`target_position`**, per-conn **`flow_direction`**). Same `index` = one box with many ports — not duplicate boxes. Empty boxes omit live `name`/`amount` (still may show **`filter`** when the prototype locks it) — empty live fields mean empty, not “assume water.” Do **not** invent fluid identity or amounts. Temperature may be absent (#381) — do not invent °C. Connection **`position`** identifies the port (often inside the footprint); **`target_position`** is the placeable pipe tile when present — never assume port `position` is placeable. Live observe remains abut SoT; catalog `orientation` is pre-place facing SoT.
4. **Clear path** — call **`observe_map`** first to inspect 2D obstacles (`TT`/`RR`/`##`/`~~`), existing pipes (`Pi`/`Pg`), and land clearance between abut tiles (prefer over deprecated `inspect_terrain`), then **`observe`** for exact port coords; **`move`** within build distance. Prefer adjoining **`pipe`** segments on **`target_position`** (or orthogonal adjacency from that abut) on clear land; confirm placeability with **`place_preview`** when unsure (charted-only preview; green ≠ inventory/reach). When the route crosses water, **`landfill`** via **`place_tiles`** paves former water so pipe runs can extend across it (#914); fluid identity still comes only from live **`fluidboxes`** / **`trace_network`** — never invent fluid.
5. **`place`** each segment with **`direction`** when the entity supports it (`north` / `east` / `south` / `west`, … — Factorio 2.1 MCP enum). Confirm entities with **`observe`**. Wrong pipe / rearrange graph → **`mine`** the pipe/underground/pump (expected pickup — **`pickup-placed-entities`**), then re-`place`. For straight `pipe` runs prefer **`place_line`** (one axis-aligned call, default step 1 — verify with `observe`/`trace_network`, #910).
6. **Pipe-to-ground** — place a facing pair (`pipe-to-ground`) so mouths aim at each other across the gap. Max span is a live prototype fact — re-`get_item` / observe; do **not** hardcode distances per tier. Wrong facing → MCP **`rotate`** / **`flip`** then re-`observe`; out-of-range or wrong tile → mine/re-place the pair (**`pickup-placed-entities`**).
7. **Pump** — a `pump` is **directional**: place with `direction` so flow runs from inlet toward outlet along the pipe. Use when fluid must move one way or overcome a layout that will not equalize on its own. Verify with live **`fluidboxes`** on both sides, not assumed pressure.
8. **Passthrough machines** — when a machine has **≥2 pipe ports for the same fluid** and those ports support **input and output** (live connection **`flow_direction`** `input-output`, or a same-`filter` / same-fluid box with both inlet and outlet connections), fluid **passes through** the entity. Examples: **`steam-engine`** (steam on both long-axis ends), **`storage-tank`** (multi-side same-fluid ports). Treat the machine as a pipe segment for that fluid: connect producer to one port and consumer (or the next engine/tank) to another — do **not** route a pipe loop around the footprint just to “reach the other side.” Confirm with live nested **`fluidboxes[]`** / **`connections[]`** (`filter`, `flow_direction`, abut **`target_position`**); never invent port layout from the entity name alone. Machines that only **consume** or only **produce** a fluid (or that separate different fluids on different boxes, e.g. boiler water vs steam) are **not** passthrough for that hop — keep distinct fluids on separate graphs.
9. **Verify fluid** — **`trace_network`** `x`,`y` on any pipe/tank/machine of the graph is the one-call segment readout. An unnamed seed on a building’s tiles is that building: `pipe_count`/`entity_count`/`bbox`, non-pipe `endpoints[]` (with `production_type`/`filter` + live `fluid` on visible nodes), open `unconnected_ports[]`, and the segment `fluid` summary (omitted when dry / all-charted). A connection listed under `unconnected_ports` is a **broken join** (no engine `target`) — fix it before re-tracing; `fluidbox_index` picks the seed box (boiler water=1 vs steam=2). Charted-fog traces are topology-only (`partial_visibility`) — move the agent in range for live levels. For per-port geometry, **`observe`** connected machines and pipes: filled boxes show fluid **`name`** + **`amount`**; empty omit them. Pipe/boiler/pump joins are engine-confirmed: **`fluidboxes[].connections[].target`** (compact `{name, position}` link naming the connected fluidbox entity) on **`observe`** and **`place`** / **`rotate`** rows (#732) verifies a join directly — a connection without `target` is unconnected, not a broken pipe. Inverse (#829): **`get_entity`** on a fluidbox machine reports `connections.fluid_connections` (per-port direct neighbours) — the other side of observe's `fluidboxes[].connections[]`. **`observe_counts`** / machine **`status`** help spot `no_fluid` / stalled consumers, but **identity of the fluid is only from live `fluidboxes`** / `trace_network`. Never invent fluid into a network (no MCP fluid `insert`/`take` — fluids are not `get_entity_inventory` keys).
10. **Mixing** — one connected pipe graph carries **one** fluid. If observe shows unexpected `name`, or boxes stay empty while a producer should fill them, break the graph (gap / wrong underground pair / wrong pump facing) and rebuild from live ports. Do not assume two sources share a fluid.

Do **not** mint per-entity tip skill IDs (`pipe-*`, `pump-*`, planet-prefixed pipe twins). Surface-agnostic: same procedure on any planet/platform; only unique surface properties live in `*-unique-properties` skills.

## Errors

| MCP / mod text | What to do |
|---|---|
| `out of range` | **`move`** closer; retry place |
| `missing items` | Craft/gather the named pipe/underground/pump; never invent |
| `cannot place` | Clear tile / pick another spot; if the coord was a connection **`position`**, use **`target_position`** instead; re-`observe`; optional **`place_preview`** |
| empty live fluid (no `name`/`amount`) | No fluid yet — check producer, abut adjacency, underground pair, pump `direction`; box **`filter`** may still name the expected fluid when dry; never invent fluid |
| wrong fluid `name` / unexpected `filter` | Contaminated / wrong source network — isolate and rebuild from live observe |
| placed but no flow | Gap in pipes, underground mouths not paired/facing, pump reversed, or destination full — **`trace_network`** on the segment (`unconnected_ports[]` pinpoints the broken join in one call), then re-`observe` connections/`target_position` and path |
| consumer dry while producer has fluid / next machine empty | Missing abut pipe **or** unused passthrough port — if the mid entity has ≥2 same-fluid I/O ports, connect the far port (or abut the next engine/tank) instead of wrapping pipes; re-`observe` `flow_direction` / `filter` |

No Lua, shell, or raw RCON. Do not invent MCP fluid write tools. Oil/chem recipes stay in `oil-processing-basics` (#407); steam coast rules stay in `power-poles-and-steam` (#403). No strategy text.

## Memory

Optional: note a failed underground span or pump facing in player ai-memory (`player` / `session1`). Always re-`observe` live fluidboxes before trusting stored fluid names or amounts. Never write into delivery `factogent`.

## Out of scope

Steam island / offshore-pump coast place (`power-poles-and-steam`). Oil recipes (`oil-processing-basics` / `advanced-crafting-intermediates`). Goals / next milestones.
