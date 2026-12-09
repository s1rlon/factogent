"""Inventory helpers over MCP get_inventory / get_state JSON."""

from __future__ import annotations

from typing import Any


def item_count(items: Any, name: str) -> int:
    """Sum ``count`` for ``name`` in an MCP item-row list."""
    if not isinstance(items, list):
        return 0
    total = 0
    for row in items:
        if isinstance(row, dict) and row.get("name") == name:
            c = row.get("count")
            if isinstance(c, (int, float)) and not isinstance(c, bool):
                total += int(c)
    return total


def main_items_from_inventory(payload: Any) -> list[dict[str, Any]]:
    """Character main items from a ``get_inventory`` JSON payload."""
    if not isinstance(payload, dict):
        return []
    items = ((payload.get("inventories") or {}).get("main") or {}).get("items")
    return items if isinstance(items, list) else []


def main_item_count(payload: Any, name: str) -> int:
    """Count one item in ``get_inventory`` main."""
    return item_count(main_items_from_inventory(payload), name)


def capped_agent_item_count(state: Any, name: str) -> int:
    """Count from capped ``get_state.agent.inventory`` (fallback only)."""
    if not isinstance(state, dict):
        return 0
    agent = state.get("agent")
    if not isinstance(agent, dict):
        return 0
    return item_count(agent.get("inventory"), name)
