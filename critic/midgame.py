"""Live-MCP Tier 3 mid-game Nauvis predicates (#462; never achievements)."""

from __future__ import annotations

from typing import Any

from automation import (
    ASSEMBLERS,
    INSERTERS,
    UNREADY_ASSEMBLER_STATUSES,
    _any_present,
    _player_entities,
    _slot_items,
)
from entities import counts_name
from inventory import item_count
from research import lab_input_pack_count, pack_research_active_or_done
from result import CheckResult

BLUE_PACK = "chemical-science-pack"
WALLS = ("stone-wall", "gate")
LOGISTIC_CHESTS = (
    "passive-provider-chest",
    "storage-chest",
    "requester-chest",
    "buffer-chest",
    "active-provider-chest",
)
ROBOT_ITEM = "construction-robot"
ROBOT_INVENTORY_KEYS = (*ASSEMBLERS, "assembling-machine", *LOGISTIC_CHESTS, "roboport")


def _has_any_fluid(row: dict[str, Any]) -> bool:
    fluidboxes = row.get("fluidboxes")
    if not isinstance(fluidboxes, list):
        return False
    for box in fluidboxes:
        if not isinstance(box, dict):
            continue
        amount = box.get("amount")
        if isinstance(amount, (int, float)) and not isinstance(amount, bool) and amount > 0:
            return True
    return False


def check_chemical_science_automated(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
    research: Any = None,
    state: Any = None,
) -> CheckResult:
    pumpjack = _any_present(observe, observe_counts, ("pumpjack",))
    refinery = _any_present(observe, observe_counts, ("oil-refinery",))
    chem_plant = _any_present(observe, observe_counts, ("chemical-plant",))

    oil_rows = _player_entities(observe, ("oil-refinery", "chemical-plant"))
    live_oil = any(
        row.get("status") == "working" or _has_any_fluid(row)
        for row in oil_rows
    )

    assemblers = _player_entities(observe, ASSEMBLERS)
    configured = [
        row for row in assemblers if row.get("status") not in UNREADY_ASSEMBLER_STATUSES
    ]

    labs = _player_entities(observe, ("lab",))
    if labs:
        powered_labs = [row for row in labs if row.get("status") != "no_power"]
        lab_ok = bool(powered_labs)
    else:
        lab_ok = counts_name(observe_counts, "lab")

    lab_packs = lab_input_pack_count(entity_inventories, BLUE_PACK)
    asm_output_items = _slot_items(
        entity_inventories, (*ASSEMBLERS, "assembling-machine"), "output"
    )
    asm_packs = item_count(asm_output_items, BLUE_PACK)
    blue_research = pack_research_active_or_done(
        research=research, state=state, pack=BLUE_PACK
    )
    live_blue = lab_packs >= 1 or asm_packs >= 1 or blue_research

    ok = bool(pumpjack and refinery and chem_plant and live_oil and configured and lab_ok and live_blue)
    return CheckResult(
        ok=ok,
        check="chemical-science-automated",
        detail={
            "pumpjack": pumpjack,
            "oil_refinery": refinery,
            "chemical_plant": chem_plant,
            "live_oil": live_oil,
            "configured_assembler": bool(configured),
            "powered_lab": lab_ok,
            "lab_packs": lab_packs,
            "assembler_packs": asm_packs,
            "blue_research": blue_research,
        },
    )


def check_defense_automated(
    *,
    observe: Any = None,
    observe_counts: Any = None,
) -> CheckResult:
    wall = _any_present(observe, observe_counts, WALLS)
    inserter = _any_present(observe, observe_counts, INSERTERS)

    gun_turret = _any_present(observe, observe_counts, ("gun-turret",))
    gun_ok = bool(gun_turret and inserter)

    laser_rows = _player_entities(observe, ("laser-turret",))
    laser_ok = any(row.get("status") != "no_power" for row in laser_rows)

    flame_rows = _player_entities(observe, ("flamethrower-turret",))
    flame_ok = any(
        row.get("status") == "working" or _has_any_fluid(row)
        for row in flame_rows
    )

    turret_automated = gun_ok or laser_ok or flame_ok
    ok = bool(wall and turret_automated)
    return CheckResult(
        ok=ok,
        check="defense-automated",
        detail={
            "wall": wall,
            "gun_automated": gun_ok,
            "laser_powered": laser_ok,
            "flamethrower_fueled": flame_ok,
        },
    )


def check_robotics_online(
    *,
    observe: Any = None,
    observe_counts: Any = None,
    entity_inventories: dict[str, Any] | None = None,
) -> CheckResult:
    roboports = _player_entities(observe, ("roboport",))
    powered_roboport = any(row.get("status") != "no_power" for row in roboports)

    bots_in_world = _any_present(observe, observe_counts, (ROBOT_ITEM,))
    bot_inv_items = _slot_items(entity_inventories, ROBOT_INVENTORY_KEYS, "output")
    bots_in_machines = item_count(bot_inv_items, ROBOT_ITEM)
    has_bots = bots_in_world or bots_in_machines >= 1

    assemblers = _player_entities(observe, ASSEMBLERS)
    configured = [
        row for row in assemblers if row.get("status") not in UNREADY_ASSEMBLER_STATUSES
    ]
    mall_logistics = _any_present(observe, observe_counts, (*INSERTERS, *LOGISTIC_CHESTS))
    mall_ok = bool(configured and mall_logistics)

    ok = bool(powered_roboport and has_bots and mall_ok)
    return CheckResult(
        ok=ok,
        check="robotics-online",
        detail={
            "powered_roboport": powered_roboport,
            "bots_in_world": bots_in_world,
            "bots_in_machines": bots_in_machines,
            "mall_ok": mall_ok,
        },
    )
