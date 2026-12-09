"""Live-state success checks over Factorio MCP snapshots (never achievements)."""

from inventory import capped_agent_item_count, item_count, main_item_count, main_items_from_inventory
from predicates import (
    PREDICATES,
    check_agent_alive,
    check_burner_machines_placed,
    check_iron_ore_in_hand_or_sight,
    check_iron_plates_held,
    evaluate_milestone,
)
from result import CheckResult

__all__ = [
    "CheckResult",
    "PREDICATES",
    "capped_agent_item_count",
    "check_agent_alive",
    "check_burner_machines_placed",
    "check_iron_ore_in_hand_or_sight",
    "check_iron_plates_held",
    "evaluate_milestone",
    "item_count",
    "main_item_count",
    "main_items_from_inventory",
]
