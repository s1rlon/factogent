#!/usr/bin/env python3
"""No-LLM goal-stack + critic smoke (#12/#13): MCP reads → ordered milestone checks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT / "factorio-mcp", ROOT / "goal-stack", ROOT / "critic"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from api import list_milestones  # noqa: E402
from mcp_actions import ping_ok  # noqa: E402
from mcp_test_support import McpSession  # noqa: E402
from predicates import evaluate_milestone  # noqa: E402

OBSERVE_RADIUS = 64
EXIT_OK, EXIT_MCP_FAILED, EXIT_MILESTONE_FAILED = 0, 2, 3
REASON = {EXIT_MCP_FAILED: "mcp failed", EXIT_MILESTONE_FAILED: "milestone failed"}


def tool_call(session: Any, name: str, arguments: dict | None = None) -> dict[str, Any]:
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


def ok_json(session: Any, name: str, args: dict | None = None) -> dict[str, Any]:
    result = tool_call(session, name, args or {})
    if result.get("isError"):
        raise RuntimeError(tool_text(result) or "mcp failed")
    return json.loads(tool_text(result))


def fetch_snapshots(session: Any) -> dict[str, Any]:
    state = ok_json(session, "get_state")
    inventory = ok_json(session, "get_inventory")
    research = ok_json(session, "get_research", {"filter": ["researched", "current"], "name": "automation"})
    pos = ((state.get("agent") or {}).get("position") or {})
    x, y = float(pos.get("x") or 0.0), float(pos.get("y") or 0.0)
    args = {"x": x, "y": y, "radius": OBSERVE_RADIUS}
    return {
        "state": state,
        "inventory": inventory,
        "research": research,
        "observe": ok_json(session, "observe", {**args, "offset": 0, "limit": 100}),
        "observe_counts": ok_json(session, "observe_counts", args),
    }


DEFAULT_VERTICAL_TARGET = "red-science-automated"


def evaluate_ordered(
    snapshots: dict[str, Any],
    *,
    stop_at: str | None = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for milestone in list_milestones():
        check = evaluate_milestone(
            milestone.id,
            state=snapshots.get("state"),
            inventory=snapshots.get("inventory"),
            observe=snapshots.get("observe"),
            observe_counts=snapshots.get("observe_counts"),
            entity_inventories=snapshots.get("entity_inventories"),
            research=snapshots.get("research"),
            samples=snapshots.get("samples"),
            production_stats=snapshots.get("production_stats"),
        )
        results.append(check.as_dict())
        if not check.ok or (stop_at is not None and milestone.id == stop_at):
            break
    return results


def run_vertical(
    session: Any,
    *,
    target: str = DEFAULT_VERTICAL_TARGET,
) -> tuple[int, dict[str, Any]]:
    summary: dict[str, Any] = {"status": "started"}
    try:
        ping = tool_call(session, "ping", {})
        if not ping_ok(ping):
            return EXIT_MCP_FAILED, {**summary, "status": "mcp failed", "step": "ping"}
        snapshots = fetch_snapshots(session)
        results = evaluate_ordered(snapshots, stop_at=target)
        milestones = [m.id for m in list_milestones()]
        summary["checks"] = results
        summary["milestones"] = milestones
        if (
            results
            and results[-1].get("check") == target
            and results[-1].get("ok")
        ):
            summary["status"] = "ok"
            return EXIT_OK, summary
        summary["status"] = "milestone failed"
        summary["failed"] = next((r for r in results if not r.get("ok")), None)
        return EXIT_MILESTONE_FAILED, summary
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
