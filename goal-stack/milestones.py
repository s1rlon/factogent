"""v0 curriculum milestones (through burner iron plates)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    summary: str
    mcp_reads: tuple[str, ...]
    burner_skills: tuple[str, ...]


# Ordered early path only — red science deferred to #13.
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
)

MILESTONE_IDS: tuple[str, ...] = tuple(m.id for m in MILESTONES)
