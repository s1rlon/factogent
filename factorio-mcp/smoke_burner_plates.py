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

# world-state lands on sys.path via smoke_mine_iron's import; collect_observe
# pages the observe envelope in-process (same helper iron.find_resource uses).
from collect import collect_observe  # noqa: E402

DRILL, FURNACE, IRON, PLATE = "burner-mining-drill", "stone-furnace", "iron-ore", "iron-plate"
WOOD, COAL = "wood", "coal"
FUEL_PREF = (COAL, WOOD)
FURNACE_OFFSETS = ((3.0, 0.0), (-3.0, 0.0), (0.0, 3.0), (0.0, -3.0), (4.0, 2.0))
POLL_S, POLL_MAX, MOVE_MAX, MINE_FALLBACK = 0.5, 90, 40, 12.0
# #837 fuel self-heal: the smoke sources its own solid fuel from the world
# (chop trees → wood) instead of leaning on baseline grants (#338 keeps the
# QA baseline honest). FUEL_TARGET mirrors #792's wood_target=2 — the smoke
# picks fuel twice from main (drill + furnace). TREE_STAND_CLEAR keeps the
# character off the trunk collision (≥1 from centre, well inside the ~2.7
# resource reach) per the chop-tree skill. CHOP_MAX_TREES bounds one heal.
FUEL_TARGET = 2
TREE_STAND_CLEAR = 1.5
CHOP_MAX_TREES = 4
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


def find_tree(
    session: Any, origin: tuple[float, float], *, skip: set
) -> Any | None:
    """Nearest living tree to ``origin`` over the spawn observe grid (#837).

    chop-tree skill: ``type=tree`` (there is no entity named ``tree``);
    ``*-stump`` corpses and already-tried trees are skipped. Returns the
    observe ``EntityRef`` (live prototype ``name`` + ``position``) or None.
    """

    def fetch_page(args: dict[str, Any]) -> dict[str, Any]:
        result = tool_call(session, "observe", dict(args))
        if result.get("isError"):
            raise RuntimeError(tool_text(result) or "mcp failed")
        return json.loads(tool_text(result))

    best, best_d = None, math.inf
    for cx, cy in iron.OBSERVE_CENTERS:
        obs = collect_observe(
            fetch_page,
            x=cx,
            y=cy,
            radius=iron.OBSERVE_RADIUS,
            type="tree",
            limit=100,
        )
        for ent in obs.entities:
            name = ent.name or ""
            if name.endswith("-stump"):
                continue
            if (round(ent.position.x, 1), round(ent.position.y, 1)) in skip:
                continue
            d = math.hypot(ent.position.x - origin[0], ent.position.y - origin[1])
            if d < best_d:
                best, best_d = ent, d
    return best


def _poll_wood(session: Any, before: int, *, sleep_fn) -> bool:
    """Poll get_state until wood gains or mining/moving settles (#837).

    A depleted tree clears the mine job quietly (#474) — the wood delta in
    ``get_inventory`` is the success SoT, not ``last_error``.
    """
    gained = before
    for _ in range(POLL_MAX):
        sleep_fn(POLL_S)
        agent = ok_json(session, "get_state").get("agent") or {}
        gained = item_count(agent.get("inventory"), WOOD)
        if gained > before:
            return True
        if not agent.get("mining") and not agent.get("moving"):
            return gained > before
    return gained > before


def ensure_fuel(
    session: Any,
    *,
    sleep_fn,
    need: int = FUEL_TARGET,
    items: list[dict[str, Any]] | None = None,
) -> tuple[str | None, int]:
    """#837 fuel self-heal: top up solid fuel from the world (chop trees).

    Same family as #792's baseline self-heal — the smoke sources its own
    consumable instead of a starter grant — via the chop-tree skill:
    ``type=tree`` observe, stand clear of the trunk, ``mine`` the live
    prototype name (no explicit duration; the 10s gate is tree-safe), poll
    the wood delta. Pass ``items`` when the caller already read the main
    inventory (fuel-sufficient path costs no extra MCP calls). Returns
    ``(fuel, chopped)``; ``fuel`` is None only when the world gave no solid
    fuel, so callers keep their missing-items semantics and exit codes.
    """
    if items is None:
        items = inventory(session)
    fuel = pick_fuel(items)
    have = item_count(items, COAL) + item_count(items, WOOD)
    chopped = 0
    if fuel is not None and have >= need:
        return fuel, 0
    pos = ((ok_json(session, "get_state").get("agent") or {}).get("position") or {})
    origin = (float(pos.get("x") or 0.0), float(pos.get("y") or 0.0))
    tried: set[tuple[float, float]] = set()
    for _ in range(CHOP_MAX_TREES):
        if fuel is not None and have >= need:
            break
        tree = find_tree(session, origin, skip=tried)
        if tree is None:
            break
        tried.add((round(tree.position.x, 1), round(tree.position.y, 1)))
        before = item_count(items, WOOD)
        stand = stand_off(
            (tree.position.x, tree.position.y),
            (origin[0] - tree.position.x, origin[1] - tree.position.y),
            TREE_STAND_CLEAR,
        )
        mine = tool_call(
            session,
            "mine",
            {
                "x": tree.position.x,
                "y": tree.position.y,
                "name": tree.name,
                "move": stand,
            },
        )
        if mine.get("isError"):
            continue
        _poll_wood(session, before, sleep_fn=sleep_fn)
        items = inventory(session)
        fuel = pick_fuel(items)
        have = item_count(items, COAL) + item_count(items, WOOD)
        chopped += 1
    return fuel, chopped


def run_vertical(session: Any, *, sleep_fn=time.sleep) -> tuple[int, dict[str, Any]]:
    summary: dict[str, Any] = {"status": "started"}
    try:
        ping = tool_call(session, "ping", {})
        if not ping_ok(ping):
            return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "step": "ping"}

        items = inventory(session)
        summary["main_before"] = {
            k: item_count(items, k) for k in (DRILL, FURNACE, IRON, PLATE, COAL, WOOD)
        }
        if item_count(items, DRILL) < 1 or item_count(items, FURNACE) < 1:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "starters"}
        # #837: self-heal solid fuel from the world (chop trees) before the
        # iron phase burns it; step/exit semantics are unchanged when the
        # world gives no fuel.
        fuel, chopped = ensure_fuel(session, sleep_fn=sleep_fn, items=items)
        if fuel is None:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "fuel"}
        if chopped:
            summary["fuel_chopped"] = chopped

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

        # #837: the drill may have burned the topped-up fuel while it mined;
        # heal again so the furnace insert never blocks on an empty main.
        fuel, chopped = ensure_fuel(session, sleep_fn=sleep_fn)
        if fuel is None:
            return EXIT_MISSING_ITEMS, {**summary, "status": "missing items", "step": "fuel"}
        if chopped:
            summary["fuel_chopped"] = summary.get("fuel_chopped", 0) + chopped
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
