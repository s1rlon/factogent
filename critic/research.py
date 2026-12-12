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


def _tech_requires_pack(row: dict[str, Any], pack: str) -> bool:
    cost = row.get("science_cost")
    ingredients = cost.get("ingredients") if isinstance(cost, dict) else None
    if not isinstance(ingredients, list):
        return False
    return any(isinstance(ing, dict) and ing.get("name") == pack for ing in ingredients)


def pack_tech_current(
    *,
    research: Any = None,
    state: Any = None,
    pack: str,
) -> bool:
    """True when the CURRENT research requires ``pack`` with non-empty cost.

    ``current_research`` must be non-nil and the current technology's
    ``science_cost.ingredients`` must be non-empty and include ``pack``.
    2.1 trigger techs (empty ingredients → rate 0 by design) and the
    pack's own red-cost unlock tech both fail by construction (#687).
    """
    cur = current_research_name(research=research, state=state)
    if not cur or not isinstance(research, dict):
        return False
    for row in research.get("technologies") or []:
        if not isinstance(row, dict) or row.get("name") != cur:
            continue
        cost = row.get("science_cost")
        ingredients = (
            cost.get("ingredients") if isinstance(cost, dict) else None
        )
        if not isinstance(ingredients, list) or not ingredients:
            return False
        return any(
            isinstance(ing, dict) and ing.get("name") == pack
            for ing in ingredients
        )
    return False


def pack_research_active_or_done(
    *,
    research: Any = None,
    state: Any = None,
    pack: str,
) -> bool:
    """True when a technology requiring ``pack`` is researched or actively progressing."""
    if not isinstance(research, dict):
        return False
    cur = current_research_name(research=research, state=state)
    progress = research_progress_value(research=research, state=state)
    for row in research.get("technologies") or []:
        if not isinstance(row, dict) or not _tech_requires_pack(row, pack):
            continue
        if row.get("researched") is True:
            return True
        is_current = row.get("current") is True or (cur is not None and row.get("name") == cur)
        if is_current and progress > 0:
            return True
    return False
