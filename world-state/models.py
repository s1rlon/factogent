"""Frozen observation types for Factorio observe / observe_counts envelopes."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Position:
    x: float
    y: float


@dataclass(frozen=True)
class EntityLinkRef:
    """Compact live entity link reference (#732): name + position +
    optional unit_number. Used by drop_target / pickup_target /
    belt_neighbours / fluidbox connection targets."""

    name: str
    position: Position
    unit_number: int | None = None


@dataclass(frozen=True)
class BeltNeighboursRef:
    """Live belt-family neighbour links (#732); empty sides omitted."""

    inputs: tuple[EntityLinkRef, ...] = ()
    outputs: tuple[EntityLinkRef, ...] = ()


@dataclass(frozen=True)
class FluidBoxConnectionRef:
    """One pipe connection on a nested fluid box (#500; keeps #491 abut tile)."""

    position: Position | None = None
    target_position: Position | None = None
    flow_direction: str | None = None
    # Connected fluidbox entity link (#732); omitted when unconnected.
    target: EntityLinkRef | None = None


@dataclass(frozen=True)
class FluidBoxRef:
    """Nested observe fluid-box summary (#363 / #491 / #500)."""

    index: int
    production_type: str | None = None
    filter: str | None = None
    name: str | None = None
    amount: float | None = None
    connections: tuple[FluidBoxConnectionRef, ...] | None = None


@dataclass(frozen=True)
class BoundingBoxRef:
    """Prototype-style collision_box / selection_box (#550)."""

    left_top: Position
    right_bottom: Position


@dataclass(frozen=True)
class ItemStackRef:
    """Ground pile stack from observe item-entity rows (#575)."""

    name: str
    count: int
    quality: str | None = None


@dataclass(frozen=True)
class BeltLaneItemRef:
    """Aggregated item count on one transport-line lane (#583)."""

    name: str
    count: int


@dataclass(frozen=True)
class BeltLaneRef:
    """One transport-line lane summary (#583 Option A)."""

    index: int
    side: str
    items: tuple[BeltLaneItemRef, ...]


@dataclass(frozen=True)
class BeltContentsRef:
    """Live belt-family observe belt_contents (#583)."""

    lanes: tuple[BeltLaneRef, ...]
    total: tuple[BeltLaneItemRef, ...]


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
    direction: str | None = None
    mirroring: bool | None = None
    drop_position: Position | None = None
    pickup_position: Position | None = None
    # Live engine link targets (#732); sparse — omitted when N/A / ghosts.
    drop_target: EntityLinkRef | None = None
    drop_target_kind: str | None = None  # "entity" | "ground" (#732)
    pickup_target: EntityLinkRef | None = None
    belt_neighbours: BeltNeighboursRef | None = None
    fluidboxes: tuple[FluidBoxRef, ...] | None = None
    tile_width: int | None = None
    tile_height: int | None = None
    collision_box: BoundingBoxRef | None = None
    selection_box: BoundingBoxRef | None = None
    # Catalog orientation blob from placeable_orientation (#546/#550); opaque dict.
    orientation: dict | None = None
    # Sparse tile/equipment walk-speed modifiers (FAC-301); opaque dict.
    move_speed: dict | None = None
    # item-on-ground stack {name,count[,quality]} (#575).
    stack: ItemStackRef | None = None
    # Belt-family transport-line contents (#583).
    belt_contents: BeltContentsRef | None = None
    # Sparse FoW visibility tier ("charted" under map fog; omitted when visible) (#66).
    visibility: str | None = None
    # Entity identity (#505); cross-references link targets / place / map legend.
    # Omitted when nil (trees/rocks/resources).
    unit_number: int | None = None
    # Configured recipe name on crafting machines (#505); omitted when unset.
    # Charted fog: player-force crafters/ghosts only.
    recipe: str | None = None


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
