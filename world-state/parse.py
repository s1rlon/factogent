"""Parse Factorio observe {ok,...} JSON into typed Observation objects."""

from __future__ import annotations

import json
from typing import Any

from models import EntityRef, Observation, Position, ResourcePatch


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


def _parse_position(obj: Any, what: str) -> Position:
    data = _require_dict(obj, what)
    return Position(x=_require_number(data, "x"), y=_require_number(data, "y"))


def _parse_entity(obj: Any) -> EntityRef:
    data = _require_dict(obj, "entity")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        raise WorldStateError("missing or invalid field: name")
    return EntityRef(name=name, position=_parse_position(data.get("position"), "position"))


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


def observation_from_result(obj: dict[str, Any]) -> Observation:
    """Validate an observe result dict and return a typed Observation."""
    data = _require_dict(obj, "observe result")
    ok = data.get("ok")
    if ok is False:
        err = data.get("error")
        msg = err if isinstance(err, str) and err else "ok=false"
        raise WorldStateError(msg)
    if ok is not True:
        raise WorldStateError("missing or invalid field: ok")

    center = _parse_position(data.get("center"), "center")
    radius = _require_number(data, "radius")
    entity_count_raw = data.get("entity_count")
    if not isinstance(entity_count_raw, (int, float)) or isinstance(entity_count_raw, bool):
        raise WorldStateError("missing or invalid field: entity_count")
    entity_count = int(entity_count_raw)

    counts_raw = data.get("counts")
    if not isinstance(counts_raw, dict):
        raise WorldStateError("missing or invalid field: counts")
    counts: dict[str, int] = {}
    for key, val in counts_raw.items():
        if not isinstance(key, str):
            raise WorldStateError("missing or invalid field: counts")
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            raise WorldStateError("missing or invalid field: counts")
        counts[key] = int(val)

    entities_raw = data.get("entities")
    if not isinstance(entities_raw, list):
        raise WorldStateError("missing or invalid field: entities")
    entities = tuple(_parse_entity(item) for item in entities_raw)

    resources_raw = data.get("resources")
    if resources_raw is None:
        resources: tuple[ResourcePatch, ...] = ()
    elif not isinstance(resources_raw, list):
        raise WorldStateError("missing or invalid field: resources")
    else:
        resources = tuple(_parse_resource(item) for item in resources_raw)

    return Observation(
        center=center,
        radius=radius,
        entity_count=entity_count,
        counts=counts,
        entities=entities,
        resources=resources,
    )


def observation_from_text(text: str) -> Observation:
    """Parse JSON text into a typed Observation."""
    if not isinstance(text, str) or not text.strip():
        raise WorldStateError("observe text must be non-empty JSON")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise WorldStateError("observe text was not JSON") from exc
    if not isinstance(obj, dict):
        raise WorldStateError("observe result must be a dict")
    return observation_from_result(obj)
