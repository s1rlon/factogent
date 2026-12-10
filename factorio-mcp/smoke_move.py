#!/usr/bin/env python3
"""No-LLM standalone move smoke (#89): MCP move → poll get_state.agent.position.

Walks without calling mine. Game actions go through factorio-mcp JSON-RPC tools/call only.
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
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402

GOAL = {"x": 4.0, "y": 0.0}
POLL_INTERVAL_S = 0.5
POLL_MAX = 40
POSITION_EPS = 1.5

EXIT_OK = 0
EXIT_MCP_FAILED = 2
EXIT_MOVE_REFUSED = 3
EXIT_NO_PROGRESS = 4

REASON = {
    EXIT_MCP_FAILED: "mcp failed",
    EXIT_MOVE_REFUSED: "move refused",
    EXIT_NO_PROGRESS: "no move progress",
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


def fail(code: int) -> int:
    print(REASON[code], file=sys.stderr)
    return code


def dist(a: dict[str, float], b: dict[str, float]) -> float:
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


def run(session: Session) -> int:
    ping = tool_call(session, "ping")
    if not ping_ok(ping):
        return fail(EXIT_MCP_FAILED)

    move_result = tool_call(session, "move", dict(GOAL))
    if move_result.get("isError"):
        print(tool_text(move_result), file=sys.stderr)
        return fail(EXIT_MOVE_REFUSED)
    moved = json.loads(tool_text(move_result))
    if not moved.get("ok") or moved.get("status") != "moving":
        return fail(EXIT_MOVE_REFUSED)
    if "teleport" in moved:
        return fail(EXIT_MOVE_REFUSED)

    start_pos: dict[str, float] | None = None
    best_dist: float | None = None
    settled = False
    last_error = None

    for _ in range(POLL_MAX):
        time.sleep(POLL_INTERVAL_S)
        state = tool_call(session, "get_state")
        if state.get("isError"):
            return fail(EXIT_MCP_FAILED)
        agent = json.loads(tool_text(state)).get("agent") or {}
        pos = agent.get("position")
        if not isinstance(pos, dict):
            continue
        if start_pos is None:
            start_pos = {"x": float(pos["x"]), "y": float(pos["y"])}
            best_dist = dist(start_pos, GOAL)
        cur = {"x": float(pos["x"]), "y": float(pos["y"])}
        d = dist(cur, GOAL)
        if best_dist is None or d < best_dist:
            best_dist = d
        last_error = agent.get("last_error")
        if not agent.get("moving"):
            settled = True
            start_pos = start_pos or cur
            if d <= POSITION_EPS or (best_dist is not None and best_dist < dist(start_pos, GOAL)):
                print(
                    f"ok settled pos=({cur['x']:.2f},{cur['y']:.2f}) "
                    f"goal_dist={d:.2f}",
                    flush=True,
                )
                return EXIT_OK
            break

    if start_pos is None:
        return fail(EXIT_NO_PROGRESS)
    # Progress toward goal (or reached) without mining.
    if best_dist is not None and best_dist < dist(start_pos, GOAL) - 0.05:
        print(
            f"ok progress start=({start_pos['x']:.2f},{start_pos['y']:.2f}) "
            f"best_dist={best_dist:.2f} settled={settled}",
            flush=True,
        )
        return EXIT_OK
    if last_error:
        print(str(last_error), file=sys.stderr)
    return fail(EXIT_NO_PROGRESS)


def main() -> int:
    session = McpSession()
    try:
        session.initialize()
        return run(session)
    except Exception as exc:  # noqa: BLE001 — map to fixed exit reasons
        print(f"mcp failed: {exc}", file=sys.stderr)
        return fail(EXIT_MCP_FAILED)
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
