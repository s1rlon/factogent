"""Live-state success checks over Factorio MCP snapshots (never achievements)."""

from inventory import capped_agent_item_count, item_count, main_item_count, main_items_from_inventory
from predicates import (
    PREDICATES,
    check_agent_alive,
    check_automation_researched,
    check_automation_science_held,
    check_burner_machines_placed,
    check_copper_ore_in_hand_or_sight,
    check_copper_plates_held,
    check_iron_ore_in_hand_or_sight,
    check_iron_plates_held,
    check_lab_placed,
    evaluate_milestone,
)
from result import CheckResult

__all__ = [
    "CheckResult",
    "PREDICATES",
    "capped_agent_item_count",
    "check_agent_alive",
    "check_automation_researched",
    "check_automation_science_held",
    "check_burner_machines_placed",
    "check_copper_ore_in_hand_or_sight",
    "check_copper_plates_held",
    "check_iron_ore_in_hand_or_sight",
    "check_iron_plates_held",
    "check_lab_placed",
    "evaluate_milestone",
    "item_count",
    "main_item_count",
    "main_items_from_inventory",
]
