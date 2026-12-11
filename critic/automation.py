"""Live-MCP post-assembler automation predicates (#459; never achievements)."""

from __future__ import annotations

from typing import Any

from entities import _force_ok, counts_name, entity_present
from inventory import item_count
from research import lab_input_pack_count, research_progress_value
from result import CheckResult

ELECTRIC_POLES = (
    "small-electric-pole",
    "medium-electric-pole",
    "big-electric-pole",
    "substation",
)
ASSEMBLERS = (
    "assembling-machine-1",
    "assembling-machine-2",
    "assembling-machine-3",
)
INSERTERS = (
    "burner-inserter",
    "inserter",
    "long-handed-inserter",
    "fast-inserter",
    "bulk-inserter",
    "stack-inserter",
)
BELTS = (
    "transport-belt",
    "fast-transport-belt",
    "express-transport-belt",
    "turbo-transport-belt",
)
RED_PACK = "automation-science-pack"
UNREADY_ASSEMBLER_STATUSES = ("no_recipe", "no_power")
PRODUCING_STATUSES = ("working", "full_output")


def _player_entities(observe: Any, names: tuple[str, ...]) -> list[dict[str, Any]]:
    if not isinstance(observe, dict):
        return []
    entities = observe.get("entities")
    if not isinstance(entities, list):
        return []
    rows: list[dict[str, Any]] = []
    for row in entities:
        if not isinstance(row, dict):
            continue
        if row.get("name") not in names:
            continue
        if row.get("ghost") is True:
            continue
        if not _force_ok(row.get("force")):
            continue
        rows.append(row)
    return rows


def _any_present(observe: Any, observe_counts: Any, names: tuple[str, ...]) -> bool:
    return any(
        entity_present(observe, name) or counts_name(observe_counts, name)
        for name in names
    )


def _has_steam_fluid(row: dict[str, Any]) -> bool:
    fluidboxes = row.get("fluidboxes")
    if not isinstance(fluidboxes, list):
        return False
    for box in fluidboxes:
        if not isinstance(box, dict) or box.get("name") != "steam":
            continue
        amount = box.get("amount")
        if isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount > 0:
            return True
    return False


def _slot_items(
    entity_inventories: dict[str, Any] | None,
    keys: tuple[str, ...],
    slot: str,
) -> list[dict[str, Any]]:
    if not isinstance(entity_inventories, dict):
        return []
    out: list[dict[str, Any]] = []
    for key in keys:
        inv = entity_inventories.get(key)
        if not isinstance(inv, dict):
            continue
        items = ((inv.get("inventories") or {}).get(slot) or {}).get("items")
        if isinstance(items, list):
            out.extend(row for row in items if isinstance(row, dict))
    return out


def _has_any_items(items: list[dict[str, Any]]) -> bool:
    for row in items:
        count = row.get("count")
        if isinstance(count, (int, float)) and not isinstance(count, bool) and count > 0:
            return True
    return False


def check_steam_power_online(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
) -> CheckResult:
    pump = _any_present(observe, observe_counts, ("offshore-pump",))
    boiler = _any_present(observe, observe_counts, ("boiler",))
    engine = _any_present(observe, observe_counts, ("steam-engine",))
    pole = _any_present(observe, observe_counts, ELECTRIC_POLES)

    steam_rows = _player_entities(observe, ("boiler", "steam-engine"))
    live_steam = any(
        row.get("status") == "working" or _has_steam_fluid(row)
        for row in steam_rows
    )

    fuel_hint: bool | None = None
    if isinstance(entity_inventories, dict) and isinstance(entity_inventories.get("boiler"), dict):
        fuel_hint = _has_any_items(_slot_items(entity_inventories, ("boiler",), "fuel"))

    ok = bool(pump and boiler and engine and pole and live_steam)
    return CheckResult(
        ok=ok,
        check="steam-power-online",
        detail={
            "offshore_pump": pump,
            "boiler": boiler,
            "steam_engine": engine,
            "electric_pole": pole,
            "live_steam": live_steam,
            "fuel_hint": fuel_hint,
        },
    )


def check_assembler_producing(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
) -> CheckResult:
    assemblers = _player_entities(observe, ASSEMBLERS)
    configured = [
        row for row in assemblers if row.get("status") not in UNREADY_ASSEMBLER_STATUSES
    ]
    inserter = _any_present(observe, observe_counts, INSERTERS)
    active_status = any(row.get("status") in PRODUCING_STATUSES for row in configured)
    output_items = _slot_items(entity_inventories, (*ASSEMBLERS, "assembling-machine"), "output")
    has_output = _has_any_items(output_items)
    producing = bool(configured) and (active_status or has_output)
    ok = bool(configured and inserter and producing)
    return CheckResult(
        ok=ok,
        check="assembler-producing",
        detail={
            "configured_assembler": bool(configured),
            "inserter": inserter,
            "active_status": active_status,
            "has_output": has_output,
        },
    )


def check_red_science_automated(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
    research: Any = None,
    state: Any = None,
) -> CheckResult:
    assemblers = _player_entities(observe, ASSEMBLERS)
    configured = [
        row for row in assemblers if row.get("status") not in UNREADY_ASSEMBLER_STATUSES
    ]
    belt = _any_present(observe, observe_counts, BELTS)
    inserter = _any_present(observe, observe_counts, INSERTERS)

    labs = _player_entities(observe, ("lab",))
    if labs:
        powered_labs = [row for row in labs if row.get("status") != "no_power"]
        lab_ok = bool(powered_labs)
    else:
        powered_labs = []
        lab_ok = counts_name(observe_counts, "lab")

    lab_working = any(row.get("status") == "working" for row in powered_labs)
    lab_packs = lab_input_pack_count(entity_inventories, RED_PACK)
    asm_output_items = _slot_items(
        entity_inventories, (*ASSEMBLERS, "assembling-machine"), "output"
    )
    asm_packs = item_count(asm_output_items, RED_PACK)
    progress = research_progress_value(research=research, state=state)
    live_flow = lab_working or lab_packs >= 1 or asm_packs >= 1 or progress > 0

    ok = bool(configured and belt and inserter and lab_ok and live_flow)
    return CheckResult(
        ok=ok,
        check="red-science-automated",
        detail={
            "configured_assembler": bool(configured),
            "belt": belt,
            "inserter": inserter,
            "powered_lab": lab_ok,
            "lab_working": lab_working,
            "lab_packs": lab_packs,
            "assembler_packs": asm_packs,
            "research_progress": progress,
        },
    )
