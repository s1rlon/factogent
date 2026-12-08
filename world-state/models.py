"""Frozen observation types for the Factorio observe envelope (stdlib only)."""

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


@dataclass(frozen=True)
class ResourcePatch:
    name: str
    position: Position
    amount: int


@dataclass(frozen=True)
class Observation:
    center: Position
    radius: float
    entity_count: int
    counts: dict[str, int]
    entities: tuple[EntityRef, ...]
    resources: tuple[ResourcePatch, ...]
