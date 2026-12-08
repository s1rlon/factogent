"""Pure selection helpers over a typed Observation (reads only; never invents)."""

from __future__ import annotations

import math

from models import Observation, Position, ResourcePatch


def resources_by_name(obs: Observation, name: str) -> tuple[ResourcePatch, ...]:
    """Return observed patches whose name matches exactly."""
    return tuple(r for r in obs.resources if r.name == name)


def _distance(a: Position, b: Position) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def nearest_resource(
    obs: Observation,
    name: str | None = None,
    origin: Position | None = None,
) -> ResourcePatch | None:
    """Return the closest observed patch (optionally filtered by name).

    Origin defaults to ``obs.center``. Returns None when no matching patches.
    """
    candidates = resources_by_name(obs, name) if name is not None else obs.resources
    if not candidates:
        return None
    origin_pos = origin if origin is not None else obs.center
    return min(candidates, key=lambda r: _distance(r.position, origin_pos))


def richest_resource(obs: Observation, name: str | None = None) -> ResourcePatch | None:
    """Return the highest-amount observed patch (optionally filtered by name)."""
    candidates = resources_by_name(obs, name) if name is not None else obs.resources
    if not candidates:
        return None
    return max(candidates, key=lambda r: r.amount)
