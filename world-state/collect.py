"""Page observe detail to completion in-process (smokes / skills)."""

from __future__ import annotations

from typing import Any, Callable, Mapping

from models import EntityRef, Observation, ResourcePatch
from parse import WorldStateError, observation_from_result

FetchPage = Callable[[Mapping[str, Any]], dict[str, Any]]


def collect_observe(
    fetch_page: FetchPage,
    *,
    x: float,
    y: float,
    radius: float = 16,
    limit: int = 50,
    max_pages: int = 256,
    **filters: Any,
) -> Observation:
    """Call ``fetch_page`` until both entity and resource pages are exhausted.

    ``fetch_page`` receives MCP-style observe arguments (including ``offset`` /
    ``limit``) and must return the decoded observe detail dict (``{ok: true, …}``).

    The mod applies one shared ``offset``/``limit`` independently to entities and
    resources. This helper advances ``offset`` while either ``has_more`` or
    ``resource_has_more`` is true.

    ``nearest_resource`` / ``richest_resource`` expect a fully collected
    observation from this helper (or a single page that already has both
    ``has_more`` and ``resource_has_more`` false).
    """
    if limit < 1 or limit > 100:
        raise WorldStateError("limit must be 1..100")
    if max_pages < 1:
        raise WorldStateError("max_pages must be >= 1")

    base: dict[str, Any] = {"x": x, "y": y, "radius": radius, "limit": limit}
    for key, val in filters.items():
        if val is not None:
            base[key] = val

    entities: list[EntityRef] = []
    resources: list[ResourcePatch] = []
    center = None
    matched = 0
    resource_matched = 0
    offset = 0

    for _ in range(max_pages):
        page = fetch_page({**base, "offset": offset})
        obs = observation_from_result(page)
        if center is None:
            center = obs.center
            matched = obs.matched
            resource_matched = obs.resource_matched

        entities.extend(obs.entities)
        resources.extend(obs.resources)

        if not obs.has_more and not obs.resource_has_more:
            break

        if obs.has_more:
            if obs.next_offset is None:
                raise WorldStateError("has_more without next_offset")
            offset = obs.next_offset
        elif obs.resource_has_more:
            if obs.resource_next_offset is None:
                raise WorldStateError("resource_has_more without resource_next_offset")
            offset = obs.resource_next_offset
        else:
            break
    else:
        raise WorldStateError("collect_observe exceeded max_pages")

    if center is None:
        raise WorldStateError("collect_observe got no pages")

    if len(entities) != matched:
        raise WorldStateError(
            f"collect_observe entity count mismatch: got {len(entities)} matched={matched}"
        )
    if len(resources) != resource_matched:
        raise WorldStateError(
            f"collect_observe resource count mismatch: "
            f"got {len(resources)} matched={resource_matched}"
        )

    return Observation(
        center=center,
        radius=float(base["radius"]),
        matched=matched,
        entities=tuple(entities),
        resources=tuple(resources),
        offset=0,
        returned=matched,
        has_more=False,
        next_offset=None,
        resource_matched=resource_matched,
        resource_offset=0,
        resource_returned=resource_matched,
        resource_has_more=False,
        resource_next_offset=None,
    )
