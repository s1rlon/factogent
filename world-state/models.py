"""Frozen observation types for Factorio observe / observe_counts envelopes."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Position:
    x: float
    y: float


@dataclass(frozen=True)
class EntityRef:
    name: str
    position: Position
    type: str | None = None
    ghost: bool | None = None
    ghost_name: str | None = None
    force: str | None = None
    health_ratio: float | None = None
    status: str | None = None


@dataclass(frozen=True)
class ResourcePatch:
    name: str
    position: Position
    amount: int


@dataclass(frozen=True)
class Observation:
    """One observe detail page, or a fully collected multi-page observation."""

    center: Position
    radius: float
    matched: int
    entities: tuple[EntityRef, ...]
    resources: tuple[ResourcePatch, ...]
    offset: int = 0
    returned: int = 0
    has_more: bool = False
    next_offset: int | None = None
    resource_matched: int = 0
    resource_offset: int = 0
    resource_returned: int = 0
    resource_has_more: bool = False
    resource_next_offset: int | None = None


@dataclass(frozen=True)
class ObservationCounts:
    """Aggregates from observe_counts (no entity/resource row arrays)."""

    center: Position
    radius: float
    matched: int
    counts: dict[str, int]
    status_counts: dict[str, int]
    ghost_counts: dict[str, int] | None = None
    resource_matched: int | None = None
    resource_counts: dict[str, int] | None = None
    resource_amounts: dict[str, int] | None = None
