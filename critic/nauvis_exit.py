"""Live-MCP Tier 4 Nauvis-exit predicates (#464; never achievements)."""

from __future__ import annotations

from typing import Any

from automation import _any_present, _player_entities, _slot_items
from inventory import item_count
from midgame import LOGISTIC_CHESTS
from research import lab_input_pack_count, pack_research_active_or_done
from result import CheckResult

ROCKET_PART_INGREDIENTS = (
    "processing-unit",
    "low-density-structure",
    "rocket-fuel",
)
SPACE_PACK = "space-science-pack"
CHEST_KEYS = ("wooden-chest", "iron-chest", "steel-chest", *LOGISTIC_CHESTS)
SPACE_PACK_CONTAINER_KEYS = (*CHEST_KEYS, "cargo-landing-pad", "space-platform-hub")


def _multi_surface(state: Any) -> bool:
    if not isinstance(state, dict):
        return False
    raw = state.get("surface_count")
    return isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw >= 2


def check_rocket_silo_active(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
) -> CheckResult:
    del observe_counts  # Status/power check requires observe detail rows.
    silos = _player_entities(observe, ("rocket-silo",))
    powered_silo = any(row.get("status") != "no_power" for row in silos)
    silo_working = any(row.get("status") == "working" for row in silos)

    silo_input = _slot_items(entity_inventories, ("rocket-silo",), "input")
    fed_ingredients = sum(
        1 for name in ROCKET_PART_INGREDIENTS if item_count(silo_input, name) >= 1
    )
    active_feed = silo_working or fed_ingredients >= 1

    ok = bool(powered_silo and active_feed)
    return CheckResult(
        ok=ok,
        check="rocket-silo-active",
        detail={
            "powered_silo": powered_silo,
            "silo_working": silo_working,
            "fed_ingredients": fed_ingredients,
        },
    )


def check_space_science_online(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
    research: Any = None,
    state: Any = None,
) -> CheckResult:
    hub_present = _any_present(observe, observe_counts, ("space-platform-hub",))
    multi_surface = _multi_surface(state)
    platform_present = hub_present or multi_surface

    lab_packs = lab_input_pack_count(entity_inventories, SPACE_PACK)
    container_items = _slot_items(entity_inventories, SPACE_PACK_CONTAINER_KEYS, "output")
    container_packs = item_count(container_items, SPACE_PACK)
    space_research = pack_research_active_or_done(
        research=research, state=state, pack=SPACE_PACK
    )
    live_space_science = lab_packs >= 1 or container_packs >= 1 or space_research

    ok = bool(platform_present and live_space_science)
    return CheckResult(
        ok=ok,
        check="space-science-online",
        detail={
            "hub_present": hub_present,
            "multi_surface": multi_surface,
            "lab_packs": lab_packs,
            "container_packs": container_packs,
            "space_research": space_research,
        },
    )
