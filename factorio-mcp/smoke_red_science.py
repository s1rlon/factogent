#!/usr/bin/env python3
"""No-LLM red science vertical (#13): plates → gear → automation-science-pack via MCP."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT / "factorio-mcp", ROOT / "critic"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from mcp_test_support import McpSession  # noqa: E402
from predicates import evaluate_milestone  # noqa: E402
import smoke_burner_plates as burner  # noqa: E402
import smoke_mine_iron as iron  # noqa: E402

GEAR, PACK = "iron-gear-wheel", "automation-science-pack"
IP, CP, CO, FU = "iron-plate", "copper-plate", "copper-ore", "stone-furnace"
POLL, PMAX, MINE, CMAX = burner.POLL_S, burner.POLL_MAX, burner.MINE_FALLBACK, 120
EXIT_OK, EXIT_MCP, EXIT_NO_CU, EXIT_MISS, EXIT_CRAFT, EXIT_NOPACK = 0, 2, 3, 7, 8, 9
EXIT_MCP_FAILED, EXIT_NO_COPPER_NEARBY, EXIT_MISSING_ITEMS = EXIT_MCP, EXIT_NO_CU, EXIT_MISS
EXIT_CRAFT_REFUSED, EXIT_NO_PACKS = EXIT_CRAFT, EXIT_NOPACK
REASON = {
    EXIT_MCP: "mcp failed",
    EXIT_NO_CU: "no copper nearby",
    EXIT_MISS: "missing items",
    EXIT_CRAFT: "craft refused",
    EXIT_NOPACK: "no packs",
}
_IRON_FAIL = {
    burner.EXIT_MCP_FAILED: EXIT_MCP,
    burner.EXIT_NO_IRON_NEARBY: EXIT_MISS,
    burner.EXIT_MISSING_ITEMS: EXIT_MISS,
    burner.EXIT_PLACE_REFUSED: EXIT_MISS,
    burner.EXIT_INSERT_REFUSED: EXIT_MISS,
    burner.EXIT_NO_PLATES: EXIT_MISS,
}


def tool_call(session: Any, name: str, arguments: dict | None = None) -> dict[str, Any]:
    return iron.tool_call(session, name, arguments)


def tool_text(result: dict[str, Any]) -> str:
    return iron.tool_text(result)


def item_count(items: Any, name: str) -> int:
    return burner.item_count(items, name)


def inventory(session: Any) -> list[dict[str, Any]]:
    return burner.inventory(session)


def ok_json(session: Any, name: str, args: dict | None = None) -> dict[str, Any]:
    return burner.ok_json(session, name, args)


def queue_size(payload: dict[str, Any]) -> int:
    for key in ("size", "entries"):
        val = payload.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return int(val)
    items = payload.get("items")
    return len(items) if isinstance(items, list) else 0


def craft_and_wait(session: Any, recipe: str, product: str, *, sleep_fn) -> list[dict[str, Any]]:
    before = item_count(inventory(session), product)
    result = tool_call(session, "craft", {"recipe": recipe, "count": 1})
    if result.get("isError"):
        raise RuntimeError(tool_text(result) or "craft refused")
    ok_json(session, "get_craft_queue")
    for _ in range(CMAX):
        sleep_fn(POLL)
        items = inventory(session)
        if item_count(items, product) >= before + 1:
            return items
        if queue_size(ok_json(session, "get_craft_queue")) == 0:
            items = inventory(session)
            if item_count(items, product) >= before + 1:
                return items
            break
    raise RuntimeError("craft refused")


def furnace_xy(session: Any, near: tuple[float, float], *, sleep_fn) -> tuple[float, float]:
    pos = ((ok_json(session, "get_state").get("agent") or {}).get("position") or {})
    obs = ok_json(
        session,
        "observe",
        {"x": float(pos.get("x") or 0), "y": float(pos.get("y") or 0), "radius": 64, "name": FU, "offset": 0, "limit": 20},
    )
    for ent in obs.get("entities") or []:
        if isinstance(ent, dict) and ent.get("name") == FU and not ent.get("ghost") and ent.get("force") in (None, "player"):
            e = ent.get("position") or {}
            return float(e.get("x") or 0), float(e.get("y") or 0)
    for ox, oy in burner.FURNACE_OFFSETS:
        fx, fy = near[0] + ox, near[1] + oy
        burner.move_to(session, fx, fy, sleep_fn=sleep_fn)
        place = tool_call(session, "place", {"name": FU, "x": fx, "y": fy})
        if not place.get("isError"):
            p = json.loads(tool_text(place))["position"]
            return float(p["x"]), float(p["y"])
    raise RuntimeError("missing items")


def smelt_copper(session: Any, patch: Any, *, sleep_fn) -> list[dict[str, Any]]:
    items = inventory(session)
    if item_count(items, CO) < 1:
        before = item_count(items, CO)
        pos = ((ok_json(session, "get_state").get("agent") or {}).get("position") or {})
        origin = (float(pos.get("x") or 0), float(pos.get("y") or 0))
        mine = tool_call(
            session,
            "mine",
            {
                "x": patch.position.x,
                "y": patch.position.y,
                "name": CO,
                "duration": MINE,
                "move": iron.approach_move(origin, patch),
            },
        )
        if mine.get("isError"):
            raise RuntimeError(tool_text(mine) or "mine refused")
        for _ in range(PMAX):
            sleep_fn(POLL)
            agent = ok_json(session, "get_state").get("agent") or {}
            if burner.item_count(agent.get("inventory") or [], CO) > before:
                break
            if not agent.get("mining") and not agent.get("moving"):
                break
        items = inventory(session)
        if item_count(items, CO) < 1:
            raise RuntimeError("missing items")
    fuel = burner.pick_fuel(items)
    if fuel is None:
        raise RuntimeError("missing items")
    fx, fy = furnace_xy(session, (patch.position.x, patch.position.y), sleep_fn=sleep_fn)
    burner.move_to(session, fx, fy, sleep_fn=sleep_fn)
    burner.do_insert(session, fx, fy, FU, fuel, "fuel")
    items = inventory(session)
    n = item_count(items, CO)
    if n < 1:
        raise RuntimeError("missing items")
    burner.do_insert(session, fx, fy, FU, CO, "input", min(n, 5))
    last: dict[str, Any] = {}
    for _ in range(PMAX):
        sleep_fn(POLL)
        last = ok_json(session, "get_entity_inventory", {"x": fx, "y": fy, "name": FU})
        if burner.slot_count(last, "output", CP) > 0:
            break
    if burner.slot_count(last, "output", CP) < 1:
        raise RuntimeError("missing items")
    take = tool_call(session, "take", {"x": fx, "y": fy, "name": FU, "item": CP, "inventory": "output", "count": 1})
    if take.get("isError"):
        raise RuntimeError(tool_text(take) or "missing items")
    return inventory(session)


def ensure_plates(session: Any, *, sleep_fn) -> tuple[int, dict[str, Any], list[dict[str, Any]]]:
    summary: dict[str, Any] = {}
    items = inventory(session)
    while item_count(items, IP) < 2:
        code, detail = burner.run_vertical(session, sleep_fn=sleep_fn)
        summary.setdefault("iron_plates", []).append(detail)
        if code != burner.EXIT_OK:
            mapped = _IRON_FAIL.get(code, EXIT_MCP)
            return mapped, {**summary, "status": REASON[mapped], "step": "iron-plates"}, items
        items = inventory(session)
        if item_count(items, IP) < 2 and item_count(items, burner.DRILL) < 1:
            return EXIT_MISS, {**summary, "status": "missing items", "step": "iron-plates"}, items
    if item_count(items, CP) < 1:
        patch = iron.find_resource(session, CO)
        if patch is None:
            return EXIT_NO_CU, {**summary, "status": "no copper nearby"}, items
        summary["copper_patch"] = {"name": patch.name, "x": patch.position.x, "y": patch.position.y, "amount": patch.amount}
        try:
            items = smelt_copper(session, patch, sleep_fn=sleep_fn)
        except RuntimeError as exc:
            text = str(exc)
            code = EXIT_MCP if "mcp failed" in text else EXIT_MISS
            return code, {**summary, "status": REASON[code], "reason": text}, items
    return EXIT_OK, summary, items


def run_vertical(session: Any, *, sleep_fn=time.sleep) -> tuple[int, dict[str, Any]]:
    summary: dict[str, Any] = {"status": "started"}
    try:
        ping = tool_call(session, "ping", {})
        if ping.get("isError") or tool_text(ping) != "pong":
            return EXIT_MCP, {**summary, "status": "mcp failed", "step": "ping"}
        items = inventory(session)
        summary["main_before"] = {k: item_count(items, k) for k in (IP, CP, GEAR, PACK, CO, "wood", "coal")}
        code, plate_summary, items = ensure_plates(session, sleep_fn=sleep_fn)
        summary.update(plate_summary)
        if code != EXIT_OK:
            return code, summary
        if item_count(items, PACK) < 1:
            if item_count(items, GEAR) < 1:
                try:
                    items = craft_and_wait(session, GEAR, GEAR, sleep_fn=sleep_fn)
                except RuntimeError as exc:
                    return EXIT_CRAFT, {**summary, "status": "craft refused", "step": GEAR, "reason": str(exc)}
            summary["gears"] = item_count(items, GEAR)
            try:
                items = craft_and_wait(session, PACK, PACK, sleep_fn=sleep_fn)
            except RuntimeError as exc:
                return EXIT_CRAFT, {**summary, "status": "craft refused", "step": PACK, "reason": str(exc)}
        packs = item_count(items, PACK)
        summary["packs"] = packs
        summary["gears"] = summary.get("gears", item_count(items, GEAR))
        if packs < 1:
            return EXIT_NOPACK, {**summary, "status": "no packs"}
        summary["critic"] = evaluate_milestone(
            "automation-science-held", inventory=ok_json(session, "get_inventory")
        ).as_dict()
        summary["status"] = "ok"
        return EXIT_OK, summary
    except (RuntimeError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        return EXIT_MCP, {**summary, "status": "mcp failed", "reason": str(exc)}


def main(argv: list[str] | None = None) -> int:
    del argv
    session = McpSession()
    try:
        session.initialize()
        session.notify("notifications/initialized")
        code, summary = run_vertical(session)
        print(json.dumps(summary, sort_keys=True), flush=True)
        if code != EXIT_OK:
            print(REASON.get(code, "mcp failed"), file=sys.stderr, flush=True)
        return code
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
