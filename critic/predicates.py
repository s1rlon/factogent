"""Live-state milestone predicates over MCP JSON snapshots (no achievements)."""

from __future__ import annotations

from typing import Any

from automation import (
    check_assembler_producing,
    check_logistic_science_automated,
    check_red_science_automated,
    check_steam_power_online,
    check_steel_smelting_online,
)
from entities import counts_name, entity_present, resource_counts_name, resource_present
from inventory import capped_agent_item_count, main_item_count
from midgame import (
    check_chemical_science_automated,
    check_defense_automated,
    check_robotics_online,
)
from nauvis_exit import (
    check_rocket_silo_active,
    check_space_science_online,
)
from research import (
    current_research_name,
    lab_input_pack_count,
    research_progress_value,
    tech_researched,
)
from result import CheckResult

DRILL, FURNACE = "burner-mining-drill", "stone-furnace"
IRON, PLATE = "iron-ore", "iron-plate"
COPPER, COPPER_PLATE = "copper-ore", "copper-plate"
RED_PACK = "automation-science-pack"
LAB, AUTOMATION = "lab", "automation"
ASSEMBLER = "assembling-machine-1"


def check_agent_alive(state: Any) -> CheckResult:
    agent = state.get("agent") if isinstance(state, dict) else None
    ok = isinstance(agent, dict) and bool(agent)
    return CheckResult(ok=ok, check="agent-alive", detail={"has_agent": ok})


def check_iron_ore_in_hand_or_sight(
    *,
    inventory: Any = None,
    state: Any = None,
    observe: Any = None,
    observe_counts: Any = None,
) -> CheckResult:
    held = main_item_count(inventory, IRON) or capped_agent_item_count(state, IRON)
    sight = resource_present(observe, IRON) or resource_counts_name(observe_counts, IRON)
    return CheckResult(
        ok=held > 0 or sight,
        check="iron-ore-in-hand-or-sight",
        detail={"held": held, "in_sight": sight},
    )


def check_burner_machines_placed(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
) -> CheckResult:
    drill = entity_present(observe, DRILL) or counts_name(observe_counts, DRILL)
    furnace = entity_present(observe, FURNACE) or counts_name(observe_counts, FURNACE)
    fuel_hint: dict[str, Any] = {}
    if isinstance(entity_inventories, dict):
        for key in (DRILL, FURNACE):
            inv = entity_inventories.get(key)
            if isinstance(inv, dict):
                fuel = ((inv.get("inventories") or {}).get("fuel") or {}).get("items")
                fuel_hint[key] = bool(fuel)
    return CheckResult(
        ok=bool(drill and furnace),
        check="burner-machines-placed",
        detail={"drill": drill, "furnace": furnace, "fuel_hint": fuel_hint or None},
    )


def check_iron_plates_held(*, inventory: Any = None, state: Any = None) -> CheckResult:
    held = main_item_count(inventory, PLATE)
    source = "get_inventory"
    if held <= 0:
        held = capped_agent_item_count(state, PLATE)
        source = "get_state.agent.inventory"
    return CheckResult(
        ok=held >= 1,
        check="iron-plates-held",
        detail={"held": held, "source": source},
    )


def check_copper_ore_in_hand_or_sight(
    *,
    inventory: Any = None,
    state: Any = None,
    observe: Any = None,
    observe_counts: Any = None,
) -> CheckResult:
    held = main_item_count(inventory, COPPER) or capped_agent_item_count(state, COPPER)
    sight = resource_present(observe, COPPER) or resource_counts_name(observe_counts, COPPER)
    return CheckResult(
        ok=held > 0 or sight,
        check="copper-ore-in-hand-or-sight",
        detail={"held": held, "in_sight": sight},
    )


def check_copper_plates_held(*, inventory: Any = None, state: Any = None) -> CheckResult:
    held = main_item_count(inventory, COPPER_PLATE)
    source = "get_inventory"
    if held <= 0:
        held = capped_agent_item_count(state, COPPER_PLATE)
        source = "get_state.agent.inventory"
    return CheckResult(
        ok=held >= 1,
        check="copper-plates-held",
        detail={"held": held, "source": source},
    )


def check_automation_science_held(*, inventory: Any = None, state: Any = None) -> CheckResult:
    held = main_item_count(inventory, RED_PACK)
    source = "get_inventory"
    if held <= 0:
        held = capped_agent_item_count(state, RED_PACK)
        source = "get_state.agent.inventory"
    return CheckResult(
        ok=held >= 1,
        check="automation-science-held",
        detail={"held": held, "source": source},
    )


def check_lab_placed(*, observe: Any = None, observe_counts: Any = None) -> CheckResult:
    placed = entity_present(observe, LAB) or counts_name(observe_counts, LAB)
    return CheckResult(
        ok=bool(placed),
        check="lab-placed",
        detail={"lab": bool(placed)},
    )


def check_automation_researched(*, research: Any = None) -> CheckResult:
    ok = tech_researched(research, AUTOMATION)
    return CheckResult(
        ok=ok,
        check="automation-researched",
        detail={"technology": AUTOMATION, "researched": ok},
    )


def check_assembling_machine_held(*, inventory: Any = None, state: Any = None) -> CheckResult:
    held = main_item_count(inventory, ASSEMBLER)
    source = "get_inventory"
    if held <= 0:
        held = capped_agent_item_count(state, ASSEMBLER)
        source = "get_state.agent.inventory"
    return CheckResult(
        ok=held >= 1,
        check="assembling-machine-held",
        detail={"held": held, "source": source},
    )


def check_assembling_machine_placed(*, observe: Any = None, observe_counts: Any = None) -> CheckResult:
    placed = entity_present(observe, ASSEMBLER) or counts_name(observe_counts, ASSEMBLER)
    return CheckResult(
        ok=bool(placed),
        check="assembling-machine-placed",
        detail={"assembling_machine": bool(placed)},
    )


def check_lab_research_running(
    *,
    research: Any = None,
    state: Any = None,
    entity_inventories: dict[str, Any] | None = None,
) -> CheckResult:
    """Diagnostic helper (not a curriculum milestone): research queued + progress or packs."""
    current = current_research_name(research=research, state=state)
    progress = research_progress_value(research=research, state=state)
    packs = lab_input_pack_count(entity_inventories, RED_PACK)
    ok = bool(current) and (progress > 0 or packs >= 1)
    return CheckResult(
        ok=ok,
        check="lab-research-running",
        detail={
            "current_research": current,
            "research_progress": progress,
            "lab_packs": packs,
        },
    )


PREDICATES = {
    "agent-alive": check_agent_alive,
    "iron-ore-in-hand-or-sight": check_iron_ore_in_hand_or_sight,
    "burner-machines-placed": check_burner_machines_placed,
    "iron-plates-held": check_iron_plates_held,
    "copper-ore-in-hand-or-sight": check_copper_ore_in_hand_or_sight,
    "copper-plates-held": check_copper_plates_held,
    "automation-science-held": check_automation_science_held,
    "lab-placed": check_lab_placed,
    "automation-researched": check_automation_researched,
    "assembling-machine-held": check_assembling_machine_held,
    "assembling-machine-placed": check_assembling_machine_placed,
    "steam-power-online": check_steam_power_online,
    "assembler-producing": check_assembler_producing,
    "red-science-automated": check_red_science_automated,
    "logistic-science-automated": check_logistic_science_automated,
    "steel-smelting-online": check_steel_smelting_online,
    "chemical-science-automated": check_chemical_science_automated,
    "defense-automated": check_defense_automated,
    "robotics-online": check_robotics_online,
    "rocket-silo-active": check_rocket_silo_active,
    "space-science-online": check_space_science_online,
}


def evaluate_milestone(
    milestone_id: str,
    *,
    state: Any = None,
    inventory: Any = None,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
    research: Any = None,
    samples: Any = None,
    production_stats: Any = None,
) -> CheckResult:
    if milestone_id == "agent-alive":
        return check_agent_alive(state)
    if milestone_id == "iron-ore-in-hand-or-sight":
        return check_iron_ore_in_hand_or_sight(
            inventory=inventory, state=state, observe=observe, observe_counts=observe_counts
        )
    if milestone_id == "burner-machines-placed":
        return check_burner_machines_placed(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
        )
    if milestone_id == "iron-plates-held":
        return check_iron_plates_held(inventory=inventory, state=state)
    if milestone_id == "copper-ore-in-hand-or-sight":
        return check_copper_ore_in_hand_or_sight(
            inventory=inventory, state=state, observe=observe, observe_counts=observe_counts
        )
    if milestone_id == "copper-plates-held":
        return check_copper_plates_held(inventory=inventory, state=state)
    if milestone_id == "automation-science-held":
        return check_automation_science_held(inventory=inventory, state=state)
    if milestone_id == "lab-placed":
        return check_lab_placed(observe=observe, observe_counts=observe_counts)
    if milestone_id == "automation-researched":
        return check_automation_researched(research=research)
    if milestone_id == "assembling-machine-held":
        return check_assembling_machine_held(inventory=inventory, state=state)
    if milestone_id == "assembling-machine-placed":
        return check_assembling_machine_placed(observe=observe, observe_counts=observe_counts)
    if milestone_id == "steam-power-online":
        return check_steam_power_online(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
        )
    if milestone_id == "assembler-producing":
        return check_assembler_producing(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
        )
    if milestone_id == "red-science-automated":
        return check_red_science_automated(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
            research=research,
            state=state,
        )
    if milestone_id == "logistic-science-automated":
        return check_logistic_science_automated(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
            research=research,
            state=state,
            samples=samples,
            production_stats=production_stats,
        )
    if milestone_id == "steel-smelting-online":
        return check_steel_smelting_online(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
        )
    if milestone_id == "chemical-science-automated":
        return check_chemical_science_automated(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
            research=research,
            state=state,
        )
    if milestone_id == "defense-automated":
        return check_defense_automated(
            observe=observe,
            observe_counts=observe_counts,
        )
    if milestone_id == "robotics-online":
        return check_robotics_online(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
        )
    if milestone_id == "rocket-silo-active":
        return check_rocket_silo_active(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
        )
    if milestone_id == "space-science-online":
        return check_space_science_online(
            observe=observe,
            observe_counts=observe_counts,
            entity_inventories=entity_inventories,
            research=research,
            state=state,
        )
    return CheckResult(ok=False, check=milestone_id, detail={"error": "unknown milestone"})
