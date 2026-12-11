# Staging: get_item placeable orientation

Cloud-staged Decision/Why/Consequences for PM backport into ai-memory `decisions/` after the feature lands. Plan: [`plans/546-get-item-placeable-orientation.md`](plans/546-get-item-placeable-orientation.md). Issue: [#546](https://github.com/s1rlon/factogent/issues/546).

## Decision

1. Extend **`get_item`** placeable rows with one optional **`orientation`** object (prototype-derived; not live world coords).
2. Cover **fluids** (relative `fluidboxes` + **`fluid_ports_by_direction`** for N/E/S/W), **inserters** (`pickup`/`drop` relative vectors), **belts** (`items_move: "place_direction"`), and **electric poles** (`supply_area_distance` / `supply_area_span` / `maximum_wire_distance` + `wire_connects_within`; no invented `wire_reach` key) in that single object.
3. Reference frame is always **`north` / unmirrored**; agents pick `place.direction` from the by-direction fluid map or by rotating inserter vectors. Post-place **`observe`** remains SoT for live ports / abut tiles.

## Why

Rotate/flip (#501/#543) cannot reorient **steam-engine** (#545 vanilla no-op). Catalog footprint alone does not tell which way steam ports face. Inserter/belt skills still invent facing. Pole skills must not hardcode wire reach / supply squares per tier. One coherent pre-place block beats three ad-hoc fields and beats hardcoding vanilla offsets.

## Consequences

- Skills must read `get_item.orientation` before placing engines / inserters / belts / poles; steam-engine facing is stamp-time only.
- Observe / rotate / flip contracts stay unchanged.
- Mod + MCP `SERVER_INFO` bump when the feature ships; list-mode payloads grow for fluid machines and poles (sparse omit when N/A).
