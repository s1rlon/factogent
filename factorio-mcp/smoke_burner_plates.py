#!/usr/bin/env python3
"""No-LLM burner plates vertical (#10): MCP place/fuel/load/take → iron-plate."""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MCP_DIR = ROOT / "factorio-mcp"
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402
import smoke_mine_iron as iron  # noqa: E402

DRILL, FURNACE, IRON, PLATE = "burner-mining-drill", "stone-furnace", "iron-ore", "iron-plate"
FUEL_PREF = ("coal", "wood")
FURNACE_OFFSETS = ((3.0, 0.0), (-3.0, 0.0), (0.0, 3.0), (0.0, -3.0), (4.0, 2.0))
POLL_S, POLL_MAX, MOVE_MAX, MINE_FALLBACK = 0.5, 90, 40, 12.0
# Stand-clear offsets (#309/#311 family): a character standing on a place
# footprint makes MCP `place` return `cannot place: character on footprint`.
# The drill is 3×3 (half-extent 1.5) and the stone furnace 2×2 (half-extent
# ~1.0), so stand this far from the place centre — outside the footprint,
# well inside the character build_distance (10).
STAND_CLEAR_DRILL = 2.5
STAND_CLEAR_FURNACE = 2.0

EXIT_OK, EXIT_MCP_FAILED, EXIT_NO_IRON_NEARBY = 0, 2, 3
EXIT_PLACE_REFUSED, EXIT_INSERT_REFUSED, EXIT_NO_PLATES, EXIT_MISSING_ITEMS = 4, 5, 6, 7
REASON = {
    EXIT_MCP_FAILED: "mcp failed",
    EXIT_NO_IRON_NEARBY: "no iron nearby",
    EXIT_PLACE_REFUSED: "place refused",
    EXIT_INSERT_REFUSED: "insert refused",
    EXIT_NO_PLATES: "no plates",
    EXIT_MISSING_ITEMS: "missing items",
}


def tool_call(session: Any, name: str, arguments: dict | None = None) -> dict[str, Any]:
    return iron.tool_call(session, name, arguments)


def tool_text(result: dict[str, Any]) -> str:
    return iron.tool_text(result)


def item_count(items: Any, name: str) -> int:
    if not isinstance(items, list):
        return 0
    total = 0
    for row in items:
        if isinstance(row, dict) and row.get("name") == name:
            c = row.get("count")
            if isinstance(c, (int, float)) and not isinstance(c, bool):
                total += int(c)
    return total


def main_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    items = ((payload.get("inventories") or {}).get("main") or {}).get("items")
    return items if isinstance(items, list) else []


def pick_fuel(items: list[dict[str, Any]]) -> str | None:
    return next((n for n in FUEL_PREF if item_count(items, n) > 0), None)


def slot_count(entity: dict[str, Any], slot: str, item: str) -> int:
    return item_count(((entity.get("inventories") or {}).get(slot) or {}).get("items"), item)


def ok_json(session: Any, name: str, args: dict | None = None) -> dict[str, Any]:
    result = tool_call(session, name, args or {})
    if result.get("isError"):
        raise RuntimeError(tool_text(result) or "mcp failed")
    return json.loads(tool_text(result))


def inventory(session: Any) -> list[dict[str, Any]]:
    return main_items(ok_json(session, "get_inventory"))


def move_to(session: Any, x: float, y: float, *, sleep_fn=time.sleep) -> None:
    tool_call(session, "move", {"x": x, "y": y})
    for _ in range(MOVE_MAX):
        sleep_fn(POLL_S)
        if not (ok_json(session, "get_state").get("agent") or {}).get("moving"):
            return


def stand_off(
    target: tuple[float, float], direction: tuple[float, float], clear: float
) -> dict[str, float]:
    """Point ``clear`` from ``target`` along ``direction`` (normalised).

    Keeps the character off the place footprint so MCP ``place`` is not
    blocked by ``cannot place: character on footprint`` (#309/#311 family).
    """
    dist = math.hypot(direction[0], direction[1])
    if dist < 1e-6:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = direction[0] / dist, direction[1] / dist
    return {"x": target[0] + ux * clear, "y": target[1] + uy * clear}


def do_insert(session: Any, x: float, y: float, name: str, item: str, inv: str, count: int = 1) -> None:
    result = tool_call(
        session,
        "insert",
        {"x": x, "y": y, "name": name, "item": item, "inventory": inv, "count": count},
    )
    if result.get("isError"):
        raise RuntimeError(tool_text(result) or "insert refused")


def ensure_ore(session: Any, items: list[dict[str, Any]], drill: tuple[float, float], patch: Any, *, sleep_fn) -> list[dict[str, Any]]:
    """Ensure character has iron-ore. Drills dump at drop_position — no drill output take."""
    del drill  # reserved for future collector-at-drop path (#197 facing)
    if item_count(items, IRON) > 0:
        return items
    pos = ((ok_json(session, "get_state").get("agent") or {}).get("position") or {})
    origin = (float(pos.get("x") or 0.0), float(pos.get("y") or 0.0))
    before = item_count(items, IRON)
    mine = tool_call(
        session,
        "mine",
        {
            "x": patch.position.x,
            "y": patch.position.y,
            "name": IRON,
            "duration": MINE_FALLBACK,
            "move": iron.approach_move(origin, patch),
        },
    )
    if mine.get("isError"):
        raise RuntimeError(tool_text(mine) or "mine refused")
    iron.poll_until_iron(session, before, sleep_fn=sleep_fn)
    return inventory(session)


def run_vertical(session: Any, *, sleep_fn=time.sleep) -> tuple[int, dict[str, Any]]:
    summary: dict[str, Any] = {"status": "started"}
    try:
        ping = tool_call(session, "ping", {})
        if not ping_ok(ping):
            return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "step": "ping"}

        items = inventory(session)
        summary["main_before"] = {k: item_count(items, k) for k in (DRILL, FURNACE, IRON, PLATE, "coal", "wood")}
        if item_count(items, DRILL) < 1 or item_count(items, FURNACE) < 1:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "starters"}
        fuel = pick_fuel(items)
        if fuel is None:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "fuel"}

        patch = iron.find_iron(session)
        if patch is None:
            return EXIT_NO_IRON_NEARBY, {**summary, "status": "no iron nearby"}
        summary["patch"] = {"name": patch.name, "x": patch.position.x, "y": patch.position.y, "amount": patch.amount}

        # Mine the ore BEFORE placing the drill: a drill on the patch centre
        # makes #575 reject mining under it, so the old order (place, then
        # ensure_ore) failed with `blocked by entity (burner-mining-drill)`
        # whenever main held no ore (observed live under #791 run A).
        items = ensure_ore(session, items, None, patch, sleep_fn=sleep_fn)
        ore = item_count(items, IRON)
        if ore < 1:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "iron-ore"}
        summary["iron_ore"] = ore

        pos = ((ok_json(session, "get_state").get("agent") or {}).get("position") or {})
        origin = (float(pos.get("x") or 0.0), float(pos.get("y") or 0.0))
        # Stand-clear place (#309/#311 family): stand outside the 3×3 drill
        # footprint on the origin side so the character cannot block place.
        stand = stand_off(
            (float(patch.position.x), float(patch.position.y)),
            (origin[0] - patch.position.x, origin[1] - patch.position.y),
            STAND_CLEAR_DRILL,
        )
        move_to(session, stand["x"], stand["y"], sleep_fn=sleep_fn)

        place_d = tool_call(session, "place", {"name": DRILL, "x": patch.position.x, "y": patch.position.y})
        if place_d.get("isError"):
            return EXIT_PLACE_REFUSED, {**summary, "status": "place refused", "step": "drill", "reason": tool_text(place_d)}
        dpos = json.loads(tool_text(place_d))["position"]
        dx, dy = float(dpos["x"]), float(dpos["y"])
        summary["drill"] = {"x": dx, "y": dy}

        try:
            do_insert(session, dx, dy, DRILL, fuel, "fuel")
        except RuntimeError as exc:
            return EXIT_INSERT_REFUSED, {**summary, "status": "insert refused", "step": "drill_fuel", "reason": str(exc)}
        summary["drill_fuel"] = slot_count(
            ok_json(session, "get_entity_inventory", {"x": dx, "y": dy, "name": DRILL}), "fuel", fuel
        )

        furnace: tuple[float, float] | None = None
        for ox, oy in FURNACE_OFFSETS:
            fx, fy = dx + ox, dy + oy
            # Stand-clear place (#309/#311 family): stand off the 2×2
            # footprint on the away-from-drill side; walking onto the place
            # tile makes `place` fail `character on footprint` at every
            # offset (observed live under #791).
            stand = stand_off((fx, fy), (ox, oy), STAND_CLEAR_FURNACE)
            move_to(session, stand["x"], stand["y"], sleep_fn=sleep_fn)
            place_f = tool_call(session, "place", {"name": FURNACE, "x": fx, "y": fy})
            if place_f.get("isError"):
                continue
            fpos = json.loads(tool_text(place_f))["position"]
            furnace = (float(fpos["x"]), float(fpos["y"]))
            break
        if furnace is None:
            return EXIT_PLACE_REFUSED, {**summary, "status": "place refused", "step": "furnace"}
        fx, fy = furnace
        summary["furnace"] = {"x": fx, "y": fy}

        items = inventory(session)
        fuel = pick_fuel(items)
        if fuel is None:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "fuel"}
        move_to(session, fx, fy, sleep_fn=sleep_fn)
        try:
            do_insert(session, fx, fy, FURNACE, fuel, "fuel")
            # Ore already ensured (and checked) before the drill went down.
            do_insert(session, fx, fy, FURNACE, IRON, "input", min(ore, 5))
        except RuntimeError as exc:
            code = EXIT_MCP_FAILED if "mcp failed" in str(exc) else EXIT_INSERT_REFUSED
            status = "mcp failed" if code == EXIT_MCP_FAILED else "insert refused"
            return code, {**summary, "status": status, "step": "furnace", "reason": str(exc)}

        last: dict[str, Any] = {}
        for _ in range(POLL_MAX):
            sleep_fn(POLL_S)
            last = ok_json(session, "get_entity_inventory", {"x": fx, "y": fy, "name": FURNACE})
            if slot_count(last, "output", PLATE) > 0:
                break
        summary["furnace_output"] = slot_count(last, "output", PLATE)
        if summary["furnace_output"] < 1:
            return EXIT_NO_PLATES, {**summary, "status": "no plates"}

        take = tool_call(
            session,
            "take",
            {"x": fx, "y": fy, "name": FURNACE, "item": PLATE, "inventory": "output", "count": 1},
        )
        if take.get("isError"):
            return EXIT_NO_PLATES, {**summary, "status": "no plates", "step": "take", "reason": tool_text(take)}
        taken = json.loads(tool_text(take))
        summary["taken"] = {"item": taken.get("item"), "count": taken.get("count")}
        summary["plates"] = item_count(inventory(session), PLATE)
        summary["status"] = "ok"
        return EXIT_OK, summary
    except (RuntimeError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "reason": str(exc)}


def main(argv: list[str] | None = None) -> int:
    del argv
    session = McpSession()
    try:
        session.initialize()
        session.notify("notifications/initialized")
        code, summary = run_vertical(session)
        print(json.dumps(summary, sort_keys=True), flush=True)
        if code != EXIT_OK:
            print(REASON[code], file=sys.stderr, flush=True)
        return code
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
