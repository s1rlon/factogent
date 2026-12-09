"""Entity / resource presence helpers over observe / observe_counts JSON."""

from __future__ import annotations

from typing import Any


def _force_ok(force: Any) -> bool:
    """Treat missing force as player (observe often omits for player entities)."""
    if force is None or force == "":
        return True
    return force == "player"


def entity_present(
    observe: Any,
    name: str,
    *,
    require_player_force: bool = True,
) -> bool:
    """True if an ``entities`` row matches ``name`` (and player force when required)."""
    if not isinstance(observe, dict):
        return False
    entities = observe.get("entities")
    if not isinstance(entities, list):
        return False
    for row in entities:
        if not isinstance(row, dict):
            continue
        if row.get("name") != name:
            continue
        if row.get("ghost") is True:
            continue
        if require_player_force and not _force_ok(row.get("force")):
            continue
        return True
    return False


def resource_present(observe: Any, name: str) -> bool:
    """True if a ``resources`` row matches ``name`` (never invent)."""
    if not isinstance(observe, dict):
        return False
    resources = observe.get("resources")
    if not isinstance(resources, list):
        return False
    for row in resources:
        if isinstance(row, dict) and row.get("name") == name:
            amount = row.get("amount")
            if amount is None:
                return True
            if isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount > 0:
                return True
    return False


def counts_name(observe_counts: Any, name: str, *, min_count: int = 1) -> bool:
    """True when ``observe_counts.counts[name]`` is at least ``min_count``."""
    if not isinstance(observe_counts, dict):
        return False
    counts = observe_counts.get("counts")
    if not isinstance(counts, dict):
        return False
    raw = counts.get(name)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return int(raw) >= min_count
    return False


def resource_counts_name(observe_counts: Any, name: str, *, min_count: int = 1) -> bool:
    """True when ``observe_counts.resource_counts[name]`` is at least ``min_count``."""
    if not isinstance(observe_counts, dict):
        return False
    counts = observe_counts.get("resource_counts")
    if not isinstance(counts, dict):
        return False
    raw = counts.get(name)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return int(raw) >= min_count
    return False
