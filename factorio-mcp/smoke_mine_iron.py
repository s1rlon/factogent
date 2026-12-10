#!/usr/bin/env python3
"""No-LLM mine-iron vertical (#8): MCP observe → world-state iron → mine → get_state.

Game actions go through factorio-mcp JSON-RPC ``tools/call`` only. ``world-state`` is
an in-process library over observe JSON — never a raw ``rcon_client.py`` bypass.
"""

from __future__ import annotations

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

from collect import collect_observe  # type: ignore  # noqa: E402
from find import nearest_resource  # type: ignore  # noqa: E402
from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402

IRON = "iron-ore"
OBSERVE_RADIUS = 64
# Spawn-neighborhood search: 9 centers with |x|,|y| ≤ 128 (radius still ≤ 64 each).
OBSERVE_CENTERS: tuple[tuple[float, float], ...] = (
    (0.0, 0.0),
    (96.0, 0.0),
    (-96.0, 0.0),
    (0.0, 96.0),
    (0.0, -96.0),
    (96.0, 96.0),
    (96.0, -96.0),
    (-96.0, 96.0),
    (-96.0, -96.0),
)
MINE_DURATION = 12.0
APPROACH_STANDOFF = 1.2
POLL_INTERVAL_S = 0.5
POLL_MAX = 60

EXIT_OK = 0
EXIT_MCP_FAILED = 2
EXIT_NO_IRON_NEARBY = 3
EXIT_MINE_REFUSED = 4
EXIT_NO_IRON_GAINED = 5

REASON = {
    EXIT_MCP_FAILED: "mcp failed",
    EXIT_NO_IRON_NEARBY: "no iron nearby",
    EXIT_MINE_REFUSED: "mine refused",
    EXIT_NO_IRON_GAINED: "no iron gained",
}


class Session(Protocol):
    def request(self, method: str, params: dict | None = None) -> dict: ...


def tool_call(session: Session, name: str, arguments: dict | None = None) -> dict[str, Any]:
    reply = session.request("tools/call", {"name": name, "arguments": arguments or {}})
    result = reply.get("result")
    if not isinstance(result, dict):
        raise RuntimeError("mcp failed")
    return result


def tool_text(result: dict[str, Any]) -> str:
    content = result.get("content") or []
    if not content:
        return ""
    text = content[0].get("text")
    return text if isinstance(text, str) else ""


def iron_count(inventory: Any) -> int:
    if not isinstance(inventory, list):
        return 0
    total = 0
    for row in inventory:
        if isinstance(row, dict) and row.get("name") == IRON:
            count = row.get("count")
            if isinstance(count, (int, float)) and not isinstance(count, bool):
                total += int(count)
    return total


def approach_move(origin: tuple[float, float], patch: Any) -> dict[str, float]:
    """Walk near the patch (not onto the resource tile) so pathfinding can finish in range."""
    dx = patch.position.x - origin[0]
    dy = patch.position.y - origin[1]
    dist = math.hypot(dx, dy)
    if dist <= APPROACH_STANDOFF:
        return {"x": patch.position.x, "y": patch.position.y}
    return {
        "x": patch.position.x - (dx / dist) * APPROACH_STANDOFF,
        "y": patch.position.y - (dy / dist) * APPROACH_STANDOFF,
    }


def find_resource(session: Session, name: str) -> Any | None:
    """Observe a fixed spawn-neighborhood grid; return nearest named resource or None.

    Uses ``resource_name`` + ``collect_observe`` so other entities cannot hide the
    target behind a page window (#100).
    """

    def fetch_page(args: dict[str, Any]) -> dict[str, Any]:
        result = tool_call(session, "observe", dict(args))
        if result.get("isError"):
            raise RuntimeError("mcp failed")
        return json.loads(tool_text(result))

    for x, y in OBSERVE_CENTERS:
        obs = collect_observe(
            fetch_page,
            x=x,
            y=y,
            radius=OBSERVE_RADIUS,
            resource_name=name,
            limit=100,
        )
        patch = nearest_resource(obs, name=name)
        if patch is not None:
            return patch
    return None


def find_iron(session: Session) -> Any | None:
    """Nearest iron-ore in the spawn-neighborhood observe grid."""
    return find_resource(session, IRON)


def poll_until_iron(
    session: Session,
    before: int,
    *,
    sleep_fn=time.sleep,
) -> tuple[bool, dict[str, Any]]:
    """Poll get_state until iron increases or mining/moving settles."""
    last: dict[str, Any] = {}
    for _ in range(POLL_MAX):
        sleep_fn(POLL_INTERVAL_S)
        result = tool_call(session, "get_state", {})
        if result.get("isError"):
            raise RuntimeError("mcp failed")
        last = json.loads(tool_text(result))
        agent = last.get("agent") or {}
        if iron_count(agent.get("inventory")) > before:
            return True, last
        if agent and not agent.get("mining") and not agent.get("moving"):
            return iron_count(agent.get("inventory")) > before, last
    return iron_count((last.get("agent") or {}).get("inventory")) > before, last


def run_vertical(session: Session, *, sleep_fn=time.sleep) -> tuple[int, dict[str, Any]]:
    """Execute the MCP mine-iron sequence. Returns (exit_code, summary)."""
    summary: dict[str, Any] = {"status": "started"}
    try:
        ping = tool_call(session, "ping", {})
        if not ping_ok(ping):
            return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "step": "ping"}

        state = tool_call(session, "get_state", {})
        if state.get("isError"):
            return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "step": "get_state"}
        state_obj = json.loads(tool_text(state))
        summary["tick"] = state_obj.get("tick")
        agent0 = state_obj.get("agent") or {}
        before = iron_count(agent0.get("inventory"))
        origin_pos = agent0.get("position") or {}
        origin = (
            float(origin_pos.get("x") or 0.0),
            float(origin_pos.get("y") or 0.0),
        )

        patch = find_iron(session)
        if patch is None:
            return EXIT_NO_IRON_NEARBY, {**summary, "status": "no iron nearby"}

        summary["patch"] = {
            "name": patch.name,
            "x": patch.position.x,
            "y": patch.position.y,
            "amount": patch.amount,
        }
        move = approach_move(origin, patch)
        summary["move"] = move

        mine = tool_call(
            session,
            "mine",
            {
                "x": patch.position.x,
                "y": patch.position.y,
                "name": patch.name,
                "duration": MINE_DURATION,
                "move": move,
            },
        )
        if mine.get("isError"):
            return EXIT_MINE_REFUSED, {
                **summary,
                "status": "mine refused",
                "reason": tool_text(mine),
            }

        mined = json.loads(tool_text(mine))
        summary["mine_status"] = mined.get("status")
        gained, final = poll_until_iron(session, before, sleep_fn=sleep_fn)
        agent = final.get("agent") or {}
        summary["tick"] = final.get("tick", summary.get("tick"))
        summary["inventory"] = agent.get("inventory")
        summary["mining"] = agent.get("mining")
        summary["moving"] = agent.get("moving")
        summary["last_error"] = agent.get("last_error")
        if gained:
            summary["status"] = "ok"
            summary["iron"] = iron_count(agent.get("inventory"))
            return EXIT_OK, summary
        # #319: nil unit_number mid-job cancel surfaces as last_error=no resource.
        return EXIT_NO_IRON_GAINED, {
            **summary,
            "status": "no iron gained",
            "reason": agent.get("last_error") or "inventory unchanged",
        }
    except (RuntimeError, json.JSONDecodeError, ValueError, KeyError, TypeError):
        return EXIT_MCP_FAILED, {**summary, "status": "mcp failed"}


def _print_summary(summary: dict[str, Any]) -> None:
    # Redacted: coords/tick/status/inventory only — never password or host paths.
    print(json.dumps(summary, sort_keys=True), flush=True)


def main(argv: list[str] | None = None) -> int:
    del argv  # CLI takes no args; RCON comes from env / .cache like the server.
    session = McpSession()
    try:
        session.initialize()
        session.notify("notifications/initialized")
        code, summary = run_vertical(session)
        _print_summary(summary)
        if code != EXIT_OK:
            print(REASON[code], file=sys.stderr, flush=True)
        return code
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
