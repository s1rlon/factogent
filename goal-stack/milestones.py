"""v0 curriculum milestones (through local phase-0 red science)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    summary: str
    mcp_reads: tuple[str, ...]
    burner_skills: tuple[str, ...]


# Ordered early path — append after iron plates; do not renumber shipped ids.
MILESTONES: tuple[Milestone, ...] = (
    Milestone(
        id="agent-alive",
        title="Agent character present",
        summary="get_state returns an agent character.",
        mcp_reads=("get_state",),
        burner_skills=(),
    ),
    Milestone(
        id="iron-ore-in-hand-or-sight",
        title="Iron ore available",
        summary="Holds iron-ore or observe finds it (never invent).",
        mcp_reads=("get_inventory", "observe", "observe_counts"),
        burner_skills=("setup-burner-drill",),
    ),
    Milestone(
        id="burner-machines-placed",
        title="Burner drill and furnace placed",
        summary="Player-force burner-mining-drill and stone-furnace visible.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("setup-burner-drill", "smelt-in-stone-furnace"),
    ),
    Milestone(
        id="iron-plates-held",
        title="Iron plates in hand",
        summary="Character holds ≥1 iron-plate via get_inventory.",
        mcp_reads=("get_inventory",),
        burner_skills=("burner-iron-plates", "smelt-in-stone-furnace"),
    ),
    Milestone(
        id="copper-ore-in-hand-or-sight",
        title="Copper ore available",
        summary="Holds copper-ore or observe finds it (never invent).",
        mcp_reads=("get_inventory", "observe", "observe_counts"),
        burner_skills=("setup-burner-drill", "burner-copper-plates"),
    ),
    Milestone(
        id="copper-plates-held",
        title="Copper plates in hand",
        summary="Character holds ≥1 copper-plate via get_inventory.",
        mcp_reads=("get_inventory",),
        burner_skills=("burner-copper-plates", "smelt-in-stone-furnace"),
    ),
    Milestone(
        id="automation-science-held",
        title="Red science packs held",
        summary="Character holds ≥1 automation-science-pack via get_inventory.",
        mcp_reads=("get_inventory",),
        burner_skills=("make-red-science", "burner-copper-plates", "burner-iron-plates"),
    ),
)

MILESTONE_IDS: tuple[str, ...] = tuple(m.id for m in MILESTONES)
