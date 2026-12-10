"""v0 curriculum milestones (through assembler craft+place)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Milestone:
    id: str
    title: str
    summary: str
    mcp_reads: tuple[str, ...]
    burner_skills: tuple[str, ...]


# Ordered early path — append after automation-researched; do not renumber shipped ids.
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
    Milestone(
        id="lab-placed",
        title="Lab placed",
        summary="Player-force lab entity visible via observe / observe_counts.",
        mcp_reads=("observe", "observe_counts"),
        burner_skills=("lab-research-automation",),
    ),
    Milestone(
        id="automation-researched",
        title="Automation researched",
        summary="Force player has technology automation researched via get_research.",
        mcp_reads=("get_research", "get_state"),
        burner_skills=("lab-research-automation",),
    ),
    Milestone(
        id="assembling-machine-held",
        title="Assembling machine crafted",
        summary="Character holds ≥1 assembling-machine-1 via get_inventory.",
        mcp_reads=("get_inventory", "get_item", "get_craft_queue"),
        burner_skills=("craft-place-crafting-machine",),
    ),
    Milestone(
        id="assembling-machine-placed",
        title="Assembling machine placed",
        summary="Player-force assembling-machine-1 visible via observe / observe_counts.",
        mcp_reads=("observe", "observe_counts"),
        burner_skills=("craft-place-crafting-machine",),
    ),
)

MILESTONE_IDS: tuple[str, ...] = tuple(m.id for m in MILESTONES)
