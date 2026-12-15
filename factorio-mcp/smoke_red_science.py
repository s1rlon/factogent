#!/usr/bin/env python3
"""No-LLM red science vertical (#13/#227): 2.1 unlock → automation-science-pack via MCP."""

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

from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402
from predicates import evaluate_milestone  # noqa: E402
import smoke_burner_plates as burner  # noqa: E402
import smoke_mine_iron as iron  # noqa: E402

GEAR, PACK = "iron-gear-wheel", "automation-science-pack"
CABLE, CIRCUIT, BELT, LAB = "copper-cable", "electronic-circuit", "transport-belt", "lab"
IP, CP, CO, FU = "iron-plate", "copper-plate", "copper-ore", "stone-furnace"
# #794: stand outside the furnace footprint (mirrors #792 stand-clear in
# smoke_assembler_place) so the furnace loop never walks onto an occupied tile.
FURNACE_STAND_CLEAR = 3.0
# Lab = 10 circuit + 10 gear + 4 belt; pack uses gear+copper (engine may autocraft gear).
MIN_IRON, MIN_COPPER = 50, 25
POLL, PMAX, MINE, CMAX = burner.POLL_S, burner.POLL_MAX, burner.MINE_FALLBACK, 180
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


def craft_result(session: Any, recipe: str, count: int = 1) -> tuple[bool, str]:
    result = tool_call(session, "craft", {"recipe": recipe, "count": count})
    text = tool_text(result) or "craft refused"
    if result.get("isError"):
        return False, text
    return True, text


def craft_and_wait(
    session: Any, recipe: str, product: str, *, count: int = 1, sleep_fn, need: int | None = None
) -> list[dict[str, Any]]:
    target = need if need is not None else count
    before = item_count(inventory(session), product)
    ok, detail = craft_result(session, recipe, count)
    if not ok:
        raise RuntimeError(detail)
    ok_json(session, "get_craft_queue")
    for _ in range(CMAX):
        sleep_fn(POLL)
        items = inventory(session)
        if item_count(items, product) >= before + target:
            return items
        if queue_size(ok_json(session, "get_craft_queue")) == 0:
            items = inventory(session)
            if item_count(items, product) >= before + target:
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


def stand_clear_of_furnace(fx: float, fy: float) -> tuple[float, float]:
    """Point ``FURNACE_STAND_CLEAR`` from the furnace center (#794).

    Keeps the character off the furnace footprint so ``move`` never targets an
    occupied tile (same family as #792's assembler stand-clear). Insert/take
    use entity coordinates, so the stand offset does not affect them.
    """
    return fx - FURNACE_STAND_CLEAR, fy


def smelt_copper(session: Any, patch: Any, *, sleep_fn, want: int = 1) -> list[dict[str, Any]]:
    items = inventory(session)
    while item_count(items, CO) < max(1, want - item_count(items, CP)):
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
        if item_count(items, CO) <= before:
            break
    if item_count(items, CO) < 1 and item_count(items, CP) < want:
        raise RuntimeError("missing items")
    # #837: the copper loop burns one fuel per batch — heal from the world
    # (chop trees) when solid fuel runs out, same as the iron-phase checks.
    fuel, _chopped = burner.ensure_fuel(session, sleep_fn=sleep_fn, items=items)
    if fuel is None:
        raise RuntimeError("missing items")
    fx, fy = furnace_xy(session, (patch.position.x, patch.position.y), sleep_fn=sleep_fn)
    sx, sy = stand_clear_of_furnace(fx, fy)
    burner.move_to(session, sx, sy, sleep_fn=sleep_fn)
    burner.do_insert(session, fx, fy, FU, fuel, "fuel")
    items = inventory(session)
    n = item_count(items, CO)
    if n < 1:
        raise RuntimeError("missing items")
    take_n = min(n, max(want - item_count(items, CP), 1), 5)
    burner.do_insert(session, fx, fy, FU, CO, "input", take_n)
    last: dict[str, Any] = {}
    for _ in range(PMAX):
        sleep_fn(POLL)
        last = ok_json(session, "get_entity_inventory", {"x": fx, "y": fy, "name": FU})
        if burner.slot_count(last, "output", CP) > 0:
            break
    out_n = burner.slot_count(last, "output", CP)
    if out_n < 1:
        raise RuntimeError("missing items")
    take = tool_call(
        session,
        "take",
        {"x": fx, "y": fy, "name": FU, "item": CP, "inventory": "output", "count": min(out_n, want)},
    )
    if take.get("isError"):
        raise RuntimeError(tool_text(take) or "missing items")
    return inventory(session)


def ensure_plates(session: Any, *, sleep_fn) -> tuple[int, dict[str, Any], list[dict[str, Any]]]:
    summary: dict[str, Any] = {}
    items = inventory(session)
    iron_rounds = 0
    while item_count(items, IP) < MIN_IRON and iron_rounds < 40:
        iron_rounds += 1
        code, detail = burner.run_vertical(session, sleep_fn=sleep_fn)
        summary.setdefault("iron_plates", []).append(detail)
        if code != burner.EXIT_OK:
            mapped = _IRON_FAIL.get(code, EXIT_MCP)
            return mapped, {**summary, "status": REASON[mapped], "step": "iron-plates"}, items
        items = inventory(session)
        if item_count(items, IP) < MIN_IRON and item_count(items, burner.DRILL) < 1:
            return EXIT_MISS, {**summary, "status": "missing items", "step": "iron-plates"}, items
    if item_count(items, IP) < MIN_IRON:
        return EXIT_MISS, {**summary, "status": "missing items", "step": "iron-plates"}, items
    copper_rounds = 0
    while item_count(items, CP) < MIN_COPPER and copper_rounds < 40:
        copper_rounds += 1
        patch = iron.find_resource(session, CO)
        if patch is None:
            return EXIT_NO_CU, {**summary, "status": "no copper nearby"}, items
        summary["copper_patch"] = {
            "name": patch.name,
            "x": patch.position.x,
            "y": patch.position.y,
            "amount": patch.amount,
        }
        try:
            need = MIN_COPPER - item_count(items, CP)
            items = smelt_copper(session, patch, sleep_fn=sleep_fn, want=max(need, 1))
        except RuntimeError as exc:
            text = str(exc)
            code = EXIT_MCP if "mcp failed" in text else EXIT_MISS
            return code, {**summary, "status": REASON[code], "reason": text}, items
    if item_count(items, CP) < MIN_COPPER:
        return EXIT_MISS, {**summary, "status": "missing items", "step": "copper-plates"}, items
    return EXIT_OK, summary, items


def ensure_at_least(
    session: Any, recipe: str, product: str, need: int, *, sleep_fn
) -> list[dict[str, Any]]:
    items = inventory(session)
    have = item_count(items, product)
    if have >= need:
        return items
    return craft_and_wait(session, recipe, product, count=need - have, need=need - have, sleep_fn=sleep_fn)


def unlock_pack_recipe(session: Any, *, sleep_fn) -> list[dict[str, Any]]:
    """Honest 2.1 path: electronics unlocks lab; crafting a lab item enables the pack recipe."""
    items = ensure_at_least(session, CABLE, CABLE, 30, sleep_fn=sleep_fn)
    items = ensure_at_least(session, CIRCUIT, CIRCUIT, 10, sleep_fn=sleep_fn)
    items = ensure_at_least(session, GEAR, GEAR, 14, sleep_fn=sleep_fn)
    items = ensure_at_least(session, BELT, BELT, 4, sleep_fn=sleep_fn)
    if item_count(items, LAB) < 1:
        items = craft_and_wait(session, LAB, LAB, sleep_fn=sleep_fn)
    return items


def _wait_for_product(
    session: Any, product: str, before: int, *, sleep_fn
) -> list[dict[str, Any]]:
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


def craft_pack(session: Any, *, sleep_fn) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Craft pack; on recipe locked walk lab unlock then retry (plates-only when unlocked)."""
    meta: dict[str, Any] = {}
    before = item_count(inventory(session), PACK)
    ok, detail = craft_result(session, PACK, 1)
    if ok:
        meta["pack_path"] = "direct"
        return _wait_for_product(session, PACK, before, sleep_fn=sleep_fn), meta
    if detail == "recipe locked":
        meta["pack_path"] = "unlock-lab"
        unlock_pack_recipe(session, sleep_fn=sleep_fn)
        items = craft_and_wait(session, PACK, PACK, sleep_fn=sleep_fn)
        return items, meta
    if detail == "missing ingredients":
        meta["pack_path"] = "missing-then-retry"
        # Enabled but short — try gear then pack (or plates-only retry after gather).
        if item_count(inventory(session), GEAR) < 1 and item_count(inventory(session), IP) >= 2:
            craft_and_wait(session, GEAR, GEAR, sleep_fn=sleep_fn)
        items = craft_and_wait(session, PACK, PACK, sleep_fn=sleep_fn)
        return items, meta
    raise RuntimeError(detail)


def run_vertical(session: Any, *, sleep_fn=time.sleep) -> tuple[int, dict[str, Any]]:
    summary: dict[str, Any] = {"status": "started"}
    try:
        ping = tool_call(session, "ping", {})
        if not ping_ok(ping):
            return EXIT_MCP, {**summary, "status": "mcp failed", "step": "ping"}
        items = inventory(session)
        summary["main_before"] = {
            k: item_count(items, k) for k in (IP, CP, GEAR, PACK, CO, LAB, "wood", "coal")
        }
        code, plate_summary, items = ensure_plates(session, sleep_fn=sleep_fn)
        summary.update(plate_summary)
        if code != EXIT_OK:
            return code, summary
        if item_count(items, PACK) < 1:
            try:
                items, pack_meta = craft_pack(session, sleep_fn=sleep_fn)
                summary.update(pack_meta)
            except RuntimeError as exc:
                return EXIT_CRAFT, {**summary, "status": "craft refused", "step": PACK, "reason": str(exc)}
        packs = item_count(items, PACK)
        summary["packs"] = packs
        summary["gears"] = item_count(items, GEAR)
        summary["labs"] = item_count(items, LAB)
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
