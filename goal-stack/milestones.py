"""Curriculum milestones through Tier 4 Nauvis exit (#459/#461/#462/#464)."""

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
        burner_skills=("setup-mining-drill",),
    ),
    Milestone(
        id="burner-machines-placed",
        title="Burner drill and furnace placed",
        summary="Player-force burner-mining-drill and stone-furnace visible.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("setup-mining-drill", "smelting-and-furnaces"),
    ),
    Milestone(
        id="iron-plates-held",
        title="Iron plates in hand",
        summary="Character holds ≥1 iron-plate via get_inventory.",
        mcp_reads=("get_inventory",),
        burner_skills=("smelting-and-furnaces",),
    ),
    Milestone(
        id="copper-ore-in-hand-or-sight",
        title="Copper ore available",
        summary="Holds copper-ore or observe finds it (never invent).",
        mcp_reads=("get_inventory", "observe", "observe_counts"),
        burner_skills=("setup-mining-drill", "smelting-and-furnaces"),
    ),
    Milestone(
        id="copper-plates-held",
        title="Copper plates in hand",
        summary="Character holds ≥1 copper-plate via get_inventory.",
        mcp_reads=("get_inventory",),
        burner_skills=("smelting-and-furnaces",),
    ),
    Milestone(
        id="automation-science-held",
        title="Red science packs held",
        summary="Character holds ≥1 automation-science-pack via get_inventory.",
        mcp_reads=("get_inventory",),
        burner_skills=("make-red-science", "smelting-and-furnaces"),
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
    Milestone(
        id="steam-power-online",
        title="Steam power online",
        summary="Player-force offshore-pump, boiler, steam-engine, and electric pole placed with live steam or working status.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("power-poles-and-steam", "fluid-pipe-networks"),
    ),
    Milestone(
        id="assembler-producing",
        title="Assembling machine producing",
        summary="Player-force powered, configured assembling machine with inserter and live production evidence.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("craft-place-crafting-machine", "inserter-mechanics", "machine-to-machine-feed"),
    ),
    Milestone(
        id="red-science-automated",
        title="Automated red science",
        summary="Player-force configured assembling machine + belt + inserter + powered lab with live red-science flow or research progress.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory", "get_research"),
        burner_skills=(
            "science-pack-crafting",
            "belt-lanes-and-splitters",
            "machine-to-machine-feed",
            "lab-research-automation",
        ),
    ),
    Milestone(
        id="logistic-science-automated",
        title="Automated green science",
        summary=(
            "Player-force configured assembler + belt + inserter + same "
            "bound lab-family entity (lab/biolab) powered across a 2-sample "
            "≥60 s window + target pack in that lab's input inventory + "
            "get_production_stats 1m consumed_per_sec > 0 + active tech "
            "requiring the pack (#687)."
        ),
        mcp_reads=("observe", "observe_counts", "get_entity_inventory", "get_research"),
        burner_skills=(
            "science-pack-crafting",
            "belt-lanes-and-splitters",
            "inserter-mechanics",
            "machine-to-machine-feed",
            "lab-research-automation",
        ),
    ),
    Milestone(
        id="steel-smelting-online",
        title="Steel smelting online",
        summary="Player-force auto-fueled boiler + active furnace producing steel-plate output with inserter automation.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("smelting-and-furnaces", "power-poles-and-steam", "inserter-mechanics"),
    ),
    Milestone(
        id="chemical-science-automated",
        title="Automated blue science",
        summary="Player-force pumpjack, oil-refinery, chemical-plant (live fluid/working) + configured assembler + powered lab with chemical-science-pack flow or blue-tech research.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory", "get_research"),
        burner_skills=(
            "oil-processing-basics",
            "fluid-pipe-networks",
            "concrete-and-engines",
            "advanced-crafting-intermediates",
            "science-pack-crafting",
            "lab-research-automation",
        ),
    ),
    Milestone(
        id="defense-automated",
        title="Automated perimeter defense",
        summary="Player-force walls/gates paired with automated turrets (inserter-fed gun turret, powered laser turret, or fueled flamethrower turret).",
        mcp_reads=("observe", "observe_counts"),
        burner_skills=("turrets-and-walls", "inserter-mechanics", "fluid-pipe-networks"),
    ),
    Milestone(
        id="robotics-online",
        title="Construction robotics and mall online",
        summary="Player-force powered roboport + construction-robot in world/machine/chest inventory + configured mall assembler with inserter or logistic chest.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("logistic-chest-roles", "craft-place-crafting-machine", "inserter-mechanics"),
    ),
    Milestone(
        id="rocket-silo-active",
        title="Rocket silo powered and producing parts",
        summary="Player-force powered rocket-silo working or fed with processing-unit, low-density-structure, or rocket-fuel.",
        mcp_reads=("observe", "observe_counts", "get_entity_inventory"),
        burner_skills=("rocket-silo-and-launch", "advanced-crafting-intermediates", "concrete-and-engines"),
    ),
    Milestone(
        id="space-science-online",
        title="Space platform and space science online",
        summary="Live space-platform-hub or multi-surface state with space-science-pack in lab/container inventory or white-science tech active/researched.",
        mcp_reads=("get_state", "observe", "observe_counts", "get_entity_inventory", "get_research"),
        burner_skills=("space-platform-basics", "cargo-landing-pad", "rocket-silo-and-launch", "lab-research-automation"),
    ),
)

MILESTONE_IDS: tuple[str, ...] = tuple(m.id for m in MILESTONES)
