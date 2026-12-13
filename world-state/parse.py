"""Parse Factorio observe / observe_counts {ok,...} JSON into typed objects."""

from __future__ import annotations

import json
from typing import Any

from models import (
    BeltContentsRef,
    BeltLaneItemRef,
    BeltLaneRef,
    BeltNeighboursRef,
    BoundingBoxRef,
    EntityLinkRef,
    EntityRef,
    FluidBoxConnectionRef,
    FluidBoxRef,
    ItemStackRef,
    Observation,
    ObservationCounts,
    Position,
    ResourcePatch,
)


class WorldStateError(ValueError):
    """Raised when an observe envelope is missing, malformed, or ok=false."""


def _require_dict(obj: Any, what: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise WorldStateError(f"{what} must be a dict")
    return obj


def _require_number(obj: dict[str, Any], key: str) -> float:
    val = obj.get(key)
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        raise WorldStateError(f"missing or invalid field: {key}")
    return float(val)


def _require_nonneg_int(obj: dict[str, Any], key: str) -> int:
    val = obj.get(key)
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        raise WorldStateError(f"missing or invalid field: {key}")
    if int(val) != val or val < 0:
        raise WorldStateError(f"missing or invalid field: {key}")
    return int(val)


def _optional_nonneg_int(obj: dict[str, Any], key: str) -> int | None:
    if key not in obj or obj.get(key) is None:
        return None
    return _require_nonneg_int(obj, key)


def _require_bool(obj: dict[str, Any], key: str) -> bool:
    val = obj.get(key)
    if not isinstance(val, bool):
        raise WorldStateError(f"missing or invalid field: {key}")
    return val


def _parse_position(obj: Any, what: str) -> Position:
    data = _require_dict(obj, what)
    return Position(x=_require_number(data, "x"), y=_require_number(data, "y"))


def _parse_str_int_map(obj: Any, what: str) -> dict[str, int]:
    if not isinstance(obj, dict):
        raise WorldStateError(f"missing or invalid field: {what}")
    out: dict[str, int] = {}
    for key, val in obj.items():
        if not isinstance(key, str):
            raise WorldStateError(f"missing or invalid field: {what}")
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            raise WorldStateError(f"missing or invalid field: {what}")
        if int(val) != val:
            raise WorldStateError(f"missing or invalid field: {what}")
        out[key] = int(val)
    return out


def _normalize_list(raw: Any, what: str) -> list[Any]:
    # Lua empty array may arrive as {}.
    if isinstance(raw, dict) and len(raw) == 0:
        return []
    if not isinstance(raw, list):
        raise WorldStateError(f"missing or invalid field: {what}")
    return raw


def _optional_position(data: dict[str, Any], key: str) -> Position | None:
    if key not in data or data.get(key) is None:
        return None
    return _parse_position(data.get(key), key)


def _optional_nonneg_int_field(data: dict[str, Any], key: str) -> int | None:
    if key not in data or data.get(key) is None:
        return None
    return _require_nonneg_int(data, key)


def _optional_bounding_box(data: dict[str, Any], key: str) -> BoundingBoxRef | None:
    if key not in data or data.get(key) is None:
        return None
    raw = _require_dict(data.get(key), key)
    return BoundingBoxRef(
        left_top=_parse_position(raw.get("left_top"), f"{key}.left_top"),
        right_bottom=_parse_position(raw.get("right_bottom"), f"{key}.right_bottom"),
    )


def _parse_entity_link(obj: Any, path: str) -> EntityLinkRef:
    """Compact EntityLinkRef (#732): {name, position, unit_number?}."""
    data = _require_dict(obj, path)
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise WorldStateError(f"missing or invalid field: {path}.name")
    position = _parse_position(data.get("position"), f"{path}.position")
    unit_number = _optional_nonneg_int_field(data, "unit_number")
    return EntityLinkRef(name=name, position=position, unit_number=unit_number)


def _optional_entity_link(
    data: dict[str, Any], key: str
) -> EntityLinkRef | None:
    if key not in data or data.get(key) is None:
        return None
    return _parse_entity_link(data.get(key), key)


def _parse_belt_neighbours(obj: Any) -> BeltNeighboursRef:
    """Live belt-family neighbours (#732); empty sides omitted by the mod."""
    data = _require_dict(obj, "belt_neighbours")

    def _refs(key: str) -> tuple[EntityLinkRef, ...]:
        raw = data.get(key)
        if raw is None:
            return ()
        path = f"belt_neighbours.{key}"
        return tuple(
            _parse_entity_link(item, f"{path}[]")
            for item in _normalize_list(raw, path)
        )

    return BeltNeighboursRef(inputs=_refs("inputs"), outputs=_refs("outputs"))


def _parse_fluidbox_connection(obj: Any) -> FluidBoxConnectionRef:
    data = _require_dict(obj, "fluidbox connection")
    position = _optional_position(data, "position")
    target_position = _optional_position(data, "target_position")
    flow_direction = data.get("flow_direction")
    if flow_direction is not None and not isinstance(flow_direction, str):
        raise WorldStateError("missing or invalid field: flow_direction")
    target = _optional_entity_link(data, "target")
    return FluidBoxConnectionRef(
        position=position,
        target_position=target_position,
        flow_direction=flow_direction,
        target=target,
    )


def _parse_fluidbox(obj: Any) -> FluidBoxRef:
    data = _require_dict(obj, "fluidbox")
    index = _require_nonneg_int(data, "index")
    if index < 1:
        raise WorldStateError("missing or invalid field: index")

    production_type = data.get("production_type")
    if production_type is not None and not isinstance(production_type, str):
        raise WorldStateError("missing or invalid field: production_type")

    filter_name = data.get("filter")
    if filter_name is not None and not isinstance(filter_name, str):
        raise WorldStateError("missing or invalid field: filter")

    fname = data.get("name")
    if fname is not None and not isinstance(fname, str):
        raise WorldStateError("missing or invalid field: name")

    amount = data.get("amount")
    if amount is not None:
        if not isinstance(amount, (int, float)) or isinstance(amount, bool):
            raise WorldStateError("missing or invalid field: amount")
        amount = float(amount)

    connections = None
    if "connections" in data and data.get("connections") is not None:
        raw_conns = _normalize_list(data.get("connections"), "connections")
        connections = tuple(_parse_fluidbox_connection(item) for item in raw_conns)

    return FluidBoxRef(
        index=index,
        production_type=production_type,
        filter=filter_name,
        name=fname,
        amount=amount,
        connections=connections,
    )


def _parse_entity(obj: Any) -> EntityRef:
    data = _require_dict(obj, "entity")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise WorldStateError("missing or invalid field: name")

    ent_type = data.get("type")
    if ent_type is not None and not isinstance(ent_type, str):
        raise WorldStateError("missing or invalid field: type")

    ghost = data.get("ghost")
    if ghost is not None and not isinstance(ghost, bool):
        raise WorldStateError("missing or invalid field: ghost")

    ghost_name = data.get("ghost_name")
    if ghost_name is not None and not isinstance(ghost_name, str):
        raise WorldStateError("missing or invalid field: ghost_name")

    force = data.get("force")
    if force is not None and not isinstance(force, str):
        raise WorldStateError("missing or invalid field: force")

    health_ratio = data.get("health_ratio")
    if health_ratio is not None:
        if not isinstance(health_ratio, (int, float)) or isinstance(health_ratio, bool):
            raise WorldStateError("missing or invalid field: health_ratio")
        health_ratio = float(health_ratio)

    status = data.get("status")
    if status is not None and not isinstance(status, str):
        raise WorldStateError("missing or invalid field: status")

    direction = data.get("direction")
    if direction is not None and not isinstance(direction, str):
        raise WorldStateError("missing or invalid field: direction")

    mirroring = data.get("mirroring")
    if mirroring is not None and not isinstance(mirroring, bool):
        raise WorldStateError("missing or invalid field: mirroring")

    drop_position = _optional_position(data, "drop_position")
    pickup_position = _optional_position(data, "pickup_position")

    # Live engine link targets (#732) — sparse; omit when N/A / ghosts.
    drop_target = _optional_entity_link(data, "drop_target")
    drop_target_kind = data.get("drop_target_kind")
    if drop_target_kind is not None and not isinstance(drop_target_kind, str):
        raise WorldStateError("missing or invalid field: drop_target_kind")
    pickup_target = _optional_entity_link(data, "pickup_target")

    belt_neighbours = None
    if "belt_neighbours" in data and data.get("belt_neighbours") is not None:
        belt_neighbours = _parse_belt_neighbours(data.get("belt_neighbours"))

    fluidboxes = None
    if "fluidboxes" in data and data.get("fluidboxes") is not None:
        raw_boxes = _normalize_list(data.get("fluidboxes"), "fluidboxes")
        fluidboxes = tuple(_parse_fluidbox(item) for item in raw_boxes)

    tile_width = _optional_nonneg_int_field(data, "tile_width")
    tile_height = _optional_nonneg_int_field(data, "tile_height")

    collision_box = _optional_bounding_box(data, "collision_box")
    selection_box = _optional_bounding_box(data, "selection_box")

    orientation = None
    if "orientation" in data and data.get("orientation") is not None:
        raw_ori = data.get("orientation")
        if not isinstance(raw_ori, dict):
            raise WorldStateError("missing or invalid field: orientation")
        orientation = raw_ori

    move_speed = None
    if "move_speed" in data and data.get("move_speed") is not None:
        raw_ms = data.get("move_speed")
        if not isinstance(raw_ms, dict):
            raise WorldStateError("missing or invalid field: move_speed")
        move_speed = raw_ms

    stack = None
    if "stack" in data and data.get("stack") is not None:
        stack = _parse_item_stack(data.get("stack"))

    belt_contents = None
    if "belt_contents" in data and data.get("belt_contents") is not None:
        belt_contents = _parse_belt_contents(data.get("belt_contents"))

    visibility = data.get("visibility")
    if visibility is not None and not isinstance(visibility, str):
        raise WorldStateError("missing or invalid field: visibility")

    # Entity identity + configured recipe (#505) — sparse; omitted when nil /
    # unset / fog-suppressed on non-player forces.
    unit_number = _optional_nonneg_int_field(data, "unit_number")
    recipe = data.get("recipe")
    if recipe is not None and not isinstance(recipe, str):
        raise WorldStateError("missing or invalid field: recipe")

    return EntityRef(
        name=name,
        position=_parse_position(data.get("position"), "position"),
        type=ent_type,
        ghost=ghost,
        ghost_name=ghost_name,
        force=force,
        health_ratio=health_ratio,
        status=status,
        direction=direction,
        mirroring=mirroring,
        drop_position=drop_position,
        pickup_position=pickup_position,
        drop_target=drop_target,
        drop_target_kind=drop_target_kind,
        pickup_target=pickup_target,
        belt_neighbours=belt_neighbours,
        fluidboxes=fluidboxes,
        tile_width=tile_width,
        tile_height=tile_height,
        collision_box=collision_box,
        selection_box=selection_box,
        orientation=orientation,
        move_speed=move_speed,
        stack=stack,
        belt_contents=belt_contents,
        visibility=visibility,
        unit_number=unit_number,
        recipe=recipe,
    )


def _parse_belt_lane_item(obj: Any, path: str) -> BeltLaneItemRef:
    data = _require_dict(obj, path)
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise WorldStateError(f"missing or invalid field: {path}.name")
    count = data.get("count")
    if not isinstance(count, (int, float)) or isinstance(count, bool):
        raise WorldStateError(f"missing or invalid field: {path}.count")
    count_i = int(count)
    if count_i != count or count_i < 0:
        raise WorldStateError(f"missing or invalid field: {path}.count")
    return BeltLaneItemRef(name=name, count=count_i)


def _parse_belt_lane(obj: Any) -> BeltLaneRef:
    data = _require_dict(obj, "belt_contents.lanes[]")
    index = data.get("index")
    if not isinstance(index, (int, float)) or isinstance(index, bool):
        raise WorldStateError("missing or invalid field: belt_contents.lanes[].index")
    index_i = int(index)
    if index_i != index or index_i < 1:
        raise WorldStateError("missing or invalid field: belt_contents.lanes[].index")
    side = data.get("side")
    if not isinstance(side, str) or not side:
        raise WorldStateError("missing or invalid field: belt_contents.lanes[].side")
    raw_items = data.get("items")
    if raw_items is None:
        raise WorldStateError("missing or invalid field: belt_contents.lanes[].items")
    items_list = _normalize_list(raw_items, "belt_contents.lanes[].items")
    items = tuple(
        _parse_belt_lane_item(item, "belt_contents.lanes[].items[]")
        for item in items_list
    )
    return BeltLaneRef(index=index_i, side=side, items=items)


def _parse_belt_contents(obj: Any) -> BeltContentsRef:
    data = _require_dict(obj, "belt_contents")
    raw_lanes = data.get("lanes")
    if raw_lanes is None:
        raise WorldStateError("missing or invalid field: belt_contents.lanes")
    lanes = tuple(
        _parse_belt_lane(item)
        for item in _normalize_list(raw_lanes, "belt_contents.lanes")
    )
    raw_total = data.get("total")
    if raw_total is None:
        raise WorldStateError("missing or invalid field: belt_contents.total")
    total = tuple(
        _parse_belt_lane_item(item, "belt_contents.total[]")
        for item in _normalize_list(raw_total, "belt_contents.total")
    )
    return BeltContentsRef(lanes=lanes, total=total)


def _parse_item_stack(obj: Any) -> ItemStackRef:
    data = _require_dict(obj, "stack")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise WorldStateError("missing or invalid field: stack.name")
    count = data.get("count")
    if not isinstance(count, (int, float)) or isinstance(count, bool):
        raise WorldStateError("missing or invalid field: stack.count")
    count_i = int(count)
    if count_i != count or count_i < 0:
        raise WorldStateError("missing or invalid field: stack.count")
    quality = data.get("quality")
    if quality is not None and not isinstance(quality, str):
        raise WorldStateError("missing or invalid field: stack.quality")
    return ItemStackRef(name=name, count=count_i, quality=quality)


def _parse_resource(obj: Any) -> ResourcePatch:
    data = _require_dict(obj, "resource")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise WorldStateError("missing or invalid field: name")
    amount = data.get("amount")
    if not isinstance(amount, (int, float)) or isinstance(amount, bool):
        raise WorldStateError("missing or invalid field: amount")
    if int(amount) != amount or amount < 0:
        raise WorldStateError("missing or invalid field: amount")
    return ResourcePatch(
        name=name,
        position=_parse_position(data.get("position"), "position"),
        amount=int(amount),
    )


def _require_ok(data: dict[str, Any]) -> None:
    ok = data.get("ok")
    if ok is False:
        err = data.get("error")
        msg = err if isinstance(err, str) and err else "ok=false"
        raise WorldStateError(msg)
    if ok is not True:
        raise WorldStateError("missing or invalid field: ok")


def observation_from_result(obj: dict[str, Any]) -> Observation:
    """Validate an observe *detail* result dict and return a typed Observation."""
    data = _require_dict(obj, "observe result")
    _require_ok(data)

    center = _parse_position(data.get("center"), "center")
    radius = _require_number(data, "radius")
    matched = _require_nonneg_int(data, "matched")
    offset = _require_nonneg_int(data, "offset") if "offset" in data else 0
    returned = _require_nonneg_int(data, "returned") if "returned" in data else matched
    has_more = _require_bool(data, "has_more") if "has_more" in data else False
    next_offset = _optional_nonneg_int(data, "next_offset")

    entities_raw = _normalize_list(data.get("entities"), "entities")
    entities = tuple(_parse_entity(item) for item in entities_raw)

    resource_matched = _optional_nonneg_int(data, "resource_matched")
    resources_raw = data.get("resources")
    if resources_raw is None:
        resources: tuple[ResourcePatch, ...] = ()
        if resource_matched is None:
            resource_matched = 0
    else:
        resources = tuple(_parse_resource(item) for item in _normalize_list(resources_raw, "resources"))
        if resource_matched is None:
            resource_matched = len(resources)

    resource_offset = _optional_nonneg_int(data, "resource_offset")
    if resource_offset is None:
        resource_offset = offset
    resource_returned = _optional_nonneg_int(data, "resource_returned")
    if resource_returned is None:
        resource_returned = len(resources)
    if "resource_has_more" in data:
        resource_has_more = _require_bool(data, "resource_has_more")
    else:
        resource_has_more = False
    resource_next_offset = _optional_nonneg_int(data, "resource_next_offset")

    # Aggregates belong on observe_counts — reject if smuggled onto detail.
    for forbidden in ("counts", "status_counts", "ghost_counts", "entity_count"):
        if forbidden in data:
            raise WorldStateError(f"unexpected field on observe detail: {forbidden}")

    return Observation(
        center=center,
        radius=radius,
        matched=matched,
        entities=entities,
        resources=resources,
        offset=offset,
        returned=returned,
        has_more=has_more,
        next_offset=next_offset,
        resource_matched=resource_matched,
        resource_offset=resource_offset,
        resource_returned=resource_returned,
        resource_has_more=resource_has_more,
        resource_next_offset=resource_next_offset,
    )


def observation_counts_from_result(obj: dict[str, Any]) -> ObservationCounts:
    """Validate an observe_counts result dict (aggregates only)."""
    data = _require_dict(obj, "observe_counts result")
    _require_ok(data)

    for forbidden in ("entities", "resources"):
        if forbidden in data:
            raise WorldStateError(f"unexpected row dump on observe_counts: {forbidden}")

    center = _parse_position(data.get("center"), "center")
    radius = _require_number(data, "radius")
    matched = _require_nonneg_int(data, "matched")
    counts = _parse_str_int_map(data.get("counts"), "counts")
    status_counts = _parse_str_int_map(data.get("status_counts"), "status_counts")

    ghost_counts = None
    if "ghost_counts" in data and data.get("ghost_counts") is not None:
        ghost_counts = _parse_str_int_map(data.get("ghost_counts"), "ghost_counts")

    resource_matched = _optional_nonneg_int(data, "resource_matched")
    resource_counts = None
    resource_amounts = None
    if "resource_counts" in data and data.get("resource_counts") is not None:
        resource_counts = _parse_str_int_map(data.get("resource_counts"), "resource_counts")
    if "resource_amounts" in data and data.get("resource_amounts") is not None:
        resource_amounts = _parse_str_int_map(data.get("resource_amounts"), "resource_amounts")

    return ObservationCounts(
        center=center,
        radius=radius,
        matched=matched,
        counts=counts,
        status_counts=status_counts,
        ghost_counts=ghost_counts,
        resource_matched=resource_matched,
        resource_counts=resource_counts,
        resource_amounts=resource_amounts,
    )


def observation_from_text(text: str) -> Observation:
    """Parse JSON text into a typed Observation (detail)."""
    if not isinstance(text, str) or not text.strip():
        raise WorldStateError("observe text must be non-empty JSON")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise WorldStateError("observe text was not JSON") from exc
    if not isinstance(obj, dict):
        raise WorldStateError("observe result must be a dict")
    return observation_from_result(obj)


def observation_counts_from_text(text: str) -> ObservationCounts:
    """Parse JSON text into typed ObservationCounts."""
    if not isinstance(text, str) or not text.strip():
        raise WorldStateError("observe_counts text must be non-empty JSON")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise WorldStateError("observe_counts text was not JSON") from exc
    if not isinstance(obj, dict):
        raise WorldStateError("observe_counts result must be a dict")
    return observation_counts_from_result(obj)
