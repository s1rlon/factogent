#!/usr/bin/env python3
"""Join-and-watch demo (#93): no-LLM move + mine for a human observer.

Drives the mod-managed AI character via Factorio MCP stdio only. Consultant joins
on their own character and watches — tools never hijack the observer. Distinct from
Cloud FACTOGENT_LIVE e2e and from player/OpenCode. Requires a peaceful-biters save
(start-server map-gen; see docs/operations.md) until combat (#97).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).resolve().parent.parent
MCP_DIR = ROOT / "factorio-mcp"
WS_DIR = ROOT / "world-state"
for path in (MCP_DIR, WS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from find import nearest_resource  # type: ignore  # noqa: E402
from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402
import smoke_mine_iron as mine_smoke  # noqa: E402

ORE_PREF = ("iron-ore", "coal")
EXPLORE_OFFSET = (4.0, 0.0)
MINE_DURATION = 10.0
POLL_INTERVAL_S = 0.5
MOVE_POLL_MAX = 40
MINE_POLL_MAX = 50
POSITION_EPS = 1.5

EXIT_OK = 0
EXIT_MCP_FAILED = 2
EXIT_MOVE_FAILED = 3
EXIT_BARREN_FALLBACK = 4
EXIT_MINE_FAILED = 5

REASON = {
    EXIT_MCP_FAILED: "mcp failed",
    EXIT_MOVE_FAILED: "move failed",
    EXIT_BARREN_FALLBACK: "move ok; mine no ore nearby (barren-map fallback)",
    EXIT_MINE_FAILED: "move ok; mine failed",
}


class Session(Protocol):
    def request(self, method: str, params: dict | None = None) -> dict: ...


def tool_call(session: Session, name: str, arguments: dict | None = None) -> dict[str, Any]:
    return mine_smoke.tool_call(session, name, arguments)


def tool_text(result: dict[str, Any]) -> str:
    return mine_smoke.tool_text(result)


def _pos(agent: dict[str, Any]) -> dict[str, float] | None:
    pos = agent.get("position")
    if not isinstance(pos, dict):
        return None
    return {"x": float(pos["x"]), "y": float(pos["y"])}


def _get_state(session: Session) -> dict[str, Any]:
    result = tool_call(session, "get_state", {})
    if result.get("isError"):
        raise RuntimeError("mcp failed")
    return json.loads(tool_text(result))


def _inv_count(inventory: Any, name: str) -> int:
    if not isinstance(inventory, list):
        return 0
    total = 0
    for row in inventory:
        if isinstance(row, dict) and row.get("name") == name:
            count = row.get("count")
            if isinstance(count, (int, float)) and not isinstance(count, bool):
                total += int(count)
    return total


def explore_move(session: Session, *, sleep_fn=time.sleep) -> dict[str, Any]:
    """Walk one short waypoint; return summary with ok bool."""
    body = _get_state(session)
    origin = _pos(body.get("agent") or {}) or {"x": 0.0, "y": 0.0}
    goal = {"x": origin["x"] + EXPLORE_OFFSET[0], "y": origin["y"] + EXPLORE_OFFSET[1]}
    result = tool_call(session, "move", dict(goal))
    if result.get("isError"):
        return {"ok": False, "reason": tool_text(result)}
    moved = json.loads(tool_text(result))
    if not moved.get("ok") or moved.get("status") != "moving" or "teleport" in moved:
        return {"ok": False, "reason": "move refused"}

    start = origin
    best = math.hypot(start["x"] - goal["x"], start["y"] - goal["y"])
    settled_pos = start
    for _ in range(MOVE_POLL_MAX):
        sleep_fn(POLL_INTERVAL_S)
        agent = (_get_state(session).get("agent") or {})
        cur = _pos(agent)
        if cur is None:
            continue
        d = math.hypot(cur["x"] - goal["x"], cur["y"] - goal["y"])
        if d < best:
            best = d
        settled_pos = cur
        if not agent.get("moving"):
            ok = d <= POSITION_EPS or best < math.hypot(start["x"] - goal["x"], start["y"] - goal["y"])
            return {
                "ok": ok,
                "origin": {"x": round(start["x"], 2), "y": round(start["y"], 2)},
                "goal": goal,
                "pos": {"x": round(cur["x"], 2), "y": round(cur["y"], 2)},
                "reason": None if ok else "no move progress",
            }
    ok = best < math.hypot(start["x"] - goal["x"], start["y"] - goal["y"]) - 0.05
    return {
        "ok": ok,
        "origin": {"x": round(start["x"], 2), "y": round(start["y"], 2)},
        "goal": goal,
        "pos": {"x": round(settled_pos["x"], 2), "y": round(settled_pos["y"], 2)},
        "reason": None if ok else "no move progress",
    }


def find_ore(session: Session) -> Any | None:
    from collect import collect_observe  # type: ignore

    def fetch_page(args: dict[str, Any]) -> dict[str, Any]:
        result = tool_call(session, "observe", dict(args))
        if result.get("isError"):
            raise RuntimeError("mcp failed")
        return json.loads(tool_text(result))

    for ore_name in ORE_PREF:
        for x, y in mine_smoke.OBSERVE_CENTERS:
            obs = collect_observe(
                fetch_page,
                x=x,
                y=y,
                radius=mine_smoke.OBSERVE_RADIUS,
                resource_name=ore_name,
                limit=100,
            )
            patch = nearest_resource(obs, name=ore_name)
            if patch is not None:
                return patch
    return None


def mine_cycle(session: Session, *, sleep_fn=time.sleep) -> dict[str, Any]:
    body = _get_state(session)
    agent0 = body.get("agent") or {}
    origin_pos = agent0.get("position") or {}
    origin = (float(origin_pos.get("x") or 0.0), float(origin_pos.get("y") or 0.0))
    tick = body.get("tick")
    patch = find_ore(session)
    if patch is None:
        return {"ok": False, "status": "no_ore_nearby", "tick": tick}

    ore_name = patch.name
    before = _inv_count(agent0.get("inventory"), ore_name)
    mine = tool_call(
        session,
        "mine",
        {
            "x": patch.position.x,
            "y": patch.position.y,
            "name": ore_name,
            "duration": MINE_DURATION,
            "move": mine_smoke.approach_move(origin, patch),
        },
    )
    if mine.get("isError"):
        return {"ok": False, "status": "mine_refused", "reason": tool_text(mine), "ore": ore_name, "tick": tick}

    last_inv = agent0.get("inventory")
    for _ in range(MINE_POLL_MAX):
        sleep_fn(POLL_INTERVAL_S)
        final = _get_state(session)
        tick = final.get("tick", tick)
        agent = final.get("agent") or {}
        last_inv = agent.get("inventory")
        if _inv_count(last_inv, ore_name) > before:
            break
        if agent and not agent.get("mining") and not agent.get("moving"):
            break
    gained = _inv_count(last_inv, ore_name) > before
    return {
        "ok": gained,
        "status": "ok" if gained else "no_ore_gained",
        "ore": ore_name,
        "tick": tick,
        "patch": {"name": ore_name, "x": patch.position.x, "y": patch.position.y, "amount": patch.amount},
        "inventory_count": _inv_count(last_inv, ore_name),
    }


def run_loop(session: Session, *, loops: int = 1, sleep_fn=time.sleep) -> tuple[int, dict[str, Any]]:
    summary: dict[str, Any] = {"demo": "join-watch-move-mine", "loops": []}
    try:
        ping = tool_call(session, "ping", {})
        if not ping_ok(ping):
            return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "step": "ping"}

        any_mine_ok = False
        any_move_ok = False
        barren = False
        for i in range(max(1, loops)):
            cycle: dict[str, Any] = {"n": i + 1}
            move = explore_move(session, sleep_fn=sleep_fn)
            cycle["move"] = move
            if not move.get("ok"):
                summary["loops"].append(cycle)
                summary["status"] = "move failed"
                return EXIT_MOVE_FAILED, summary
            any_move_ok = True
            mined = mine_cycle(session, sleep_fn=sleep_fn)
            cycle["mine"] = mined
            summary["loops"].append(cycle)
            if mined.get("ok"):
                any_mine_ok = True
            elif mined.get("status") == "no_ore_nearby":
                barren = True

        if any_move_ok and any_mine_ok:
            summary["status"] = "ok"
            return EXIT_OK, summary
        if any_move_ok and barren and not any_mine_ok:
            summary["status"] = "barren-map fallback"
            print(REASON[EXIT_BARREN_FALLBACK], file=sys.stderr, flush=True)
            return EXIT_BARREN_FALLBACK, summary
        if any_move_ok:
            summary["status"] = "mine failed"
            return EXIT_MINE_FAILED, summary
        summary["status"] = "move failed"
        return EXIT_MOVE_FAILED, summary
    except (RuntimeError, json.JSONDecodeError, ValueError, KeyError, TypeError):
        return EXIT_MCP_FAILED, {**summary, "status": "mcp failed"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Join-and-watch move+mine demo (#93)")
    parser.add_argument("--loops", type=int, default=1, help="move→mine cycles (default 1)")
    args = parser.parse_args(argv)
    session = McpSession()
    try:
        session.initialize()
        session.notify("notifications/initialized")
        code, summary = run_loop(session, loops=args.loops)
        print(json.dumps(summary, sort_keys=True), flush=True)
        if code not in (EXIT_OK, EXIT_BARREN_FALLBACK):
            print(REASON.get(code, "failed"), file=sys.stderr, flush=True)
        return code
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
