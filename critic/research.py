"""Research helpers over MCP get_research / get_state JSON."""

from __future__ import annotations

from typing import Any

from inventory import item_count


def tech_researched(research: Any, name: str) -> bool:
    """True when ``get_research`` shows ``name`` with ``researched=true``."""
    if not isinstance(research, dict):
        return False
    for row in research.get("technologies") or []:
        if isinstance(row, dict) and row.get("name") == name and row.get("researched") is True:
            return True
    return False


def current_research_name(*, research: Any = None, state: Any = None) -> str | None:
    """Current tech id from ``get_research`` or ``get_state.forces[player]``."""
    if isinstance(research, dict):
        cur = research.get("current_research")
        if isinstance(cur, str) and cur:
            return cur
    if isinstance(state, dict):
        for force in state.get("forces") or []:
            if isinstance(force, dict) and force.get("name") in (None, "player"):
                cur = force.get("current_research")
                if isinstance(cur, str) and cur:
                    return cur
    return None


def research_progress_value(*, research: Any = None, state: Any = None) -> float:
    """Progress float from ``get_research`` or player force on ``get_state``."""
    if isinstance(research, dict):
        raw = research.get("research_progress")
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            return float(raw)
    if isinstance(state, dict):
        for force in state.get("forces") or []:
            if isinstance(force, dict) and force.get("name") in (None, "player"):
                raw = force.get("research_progress")
                if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                    return float(raw)
    return 0.0


def lab_input_pack_count(entity_inventories: dict[str, Any] | None, pack: str) -> int:
    """Count ``pack`` in a lab ``get_entity_inventory`` snapshot keyed as ``lab``."""
    if not isinstance(entity_inventories, dict):
        return 0
    lab = entity_inventories.get("lab")
    if not isinstance(lab, dict):
        return 0
    items = ((lab.get("inventories") or {}).get("input") or {}).get("items")
    return item_count(items, pack)
