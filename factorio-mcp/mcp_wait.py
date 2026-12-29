"""Bounded, read-only `wait` tool (#981).

Polls get_state inside the MCP process so callers can settle an async
move, mine, or craft in one tool call. Never spawns the agent character.
"""

from __future__ import annotations

import json
import math
import time
from typing import Any, Callable

import mcp_actions
from mcp_actions import tool_result
from mcp_rcon import RconError, map_exception

WAIT_UNTIL_MODES = ("move", "mine", "craft", "idle", "seconds")
DEFAULT_UNTIL = "idle"
DEFAULT_TIMEOUT_S = 30.0
# Leaves 15 s under Codex CLI's 60 s default tool_timeout_sec.
MAX_WAIT_S = 45.0
MIN_TIMEOUT_S = 1.0
POLL_INTERVAL_S = 0.25

ERR_WAIT_ARGS = "bad arguments"
ERR_WAIT_STATE = "malformed get_state reply"

_ARG_KEYS = frozenset(("until", "seconds", "timeout_s"))


class _StateError(Exception):
    def __init__(self, result: dict[str, Any]) -> None:
        super().__init__("get_state failed")
        self.result = result


def _finite(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(ERR_WAIT_ARGS)
    try:
        num = float(value)
    except OverflowError:
        raise ValueError(ERR_WAIT_ARGS) from None
    if not math.isfinite(num):
        raise ValueError(ERR_WAIT_ARGS)
    return num


def validate_wait_args(arguments: Any) -> tuple[str, float]:
    """Return (until, budget_s) or raise ValueError.

    budget_s is `seconds` in timer mode and `timeout_s` otherwise. A
    present null for any key is rejected.
    """
    if not isinstance(arguments, dict) or not _ARG_KEYS.issuperset(arguments):
        raise ValueError(ERR_WAIT_ARGS)
    until = arguments.get("until", DEFAULT_UNTIL)
    if not isinstance(until, str) or until not in WAIT_UNTIL_MODES:
        raise ValueError(ERR_WAIT_ARGS)
    if until == "seconds":
        if "seconds" not in arguments or "timeout_s" in arguments:
            raise ValueError(ERR_WAIT_ARGS)
        seconds = _finite(arguments["seconds"])
        if not 0 < seconds <= MAX_WAIT_S:
            raise ValueError(ERR_WAIT_ARGS)
        return until, seconds
    if "seconds" in arguments:
        raise ValueError(ERR_WAIT_ARGS)
    timeout_s = _finite(arguments.get("timeout_s", DEFAULT_TIMEOUT_S))
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_WAIT_S:
        raise ValueError(ERR_WAIT_ARGS)
    return until, timeout_s


def moving_active(agent: dict[str, Any]) -> bool:
    return isinstance(agent.get("moving"), dict)


def mining_active(agent: dict[str, Any]) -> bool:
    return isinstance(agent.get("mining"), dict)


def crafting_active(agent: dict[str, Any]) -> bool:
    # Lua encodes an empty items table as {}.
    cq = agent.get("crafting_queue")
    if not isinstance(cq, dict):
        return False
    items = cq.get("items")
    return isinstance(items, list) and len(items) > 0


def _busy(until: str, agent: dict[str, Any]) -> bool:
    if until == "move":
        return moving_active(agent)
    if until == "craft":
        return crafting_active(agent)
    # mine.move walks first, then mines in the same tick handler.
    if moving_active(agent) or mining_active(agent):
        return True
    return until == "idle" and crafting_active(agent)


def _read_state(state_fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        result = state_fn()
    except (SystemExit, OSError, RconError) as exc:
        raise _StateError(
            tool_result(map_exception(exc), is_error=True)
        ) from None
    if isinstance(result, dict) and result.get("isError"):
        raise _StateError(result)
    try:
        state = json.loads(result["content"][0]["text"])
    except (KeyError, IndexError, TypeError, ValueError):
        state = None
    if not isinstance(state, dict):
        raise _StateError(tool_result(ERR_WAIT_STATE, is_error=True))
    try:
        _finite(state.get("tick"))
    except ValueError:
        raise _StateError(
            tool_result(ERR_WAIT_STATE, is_error=True)
        ) from None
    agent = state.get("agent")
    if agent is not None and not isinstance(agent, dict):
        raise _StateError(tool_result(ERR_WAIT_STATE, is_error=True))
    return state


def _get_state() -> dict[str, Any]:
    return mcp_actions.call_tool("get_state")


def call_wait_tool(
    arguments: Any,
    *,
    state_fn: Callable[[], dict[str, Any]] | None = None,
    sleep_fn: Callable[[float], Any] = time.sleep,
    monotonic_fn: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    try:
        until, budget_s = validate_wait_args(arguments)
    except ValueError:
        return tool_result(ERR_WAIT_ARGS, is_error=True)
    read = state_fn or _get_state

    start = monotonic_fn()
    try:
        state = _read_state(read)
        polls = 1
        start_tick = state["tick"]
        saw_agent = state.get("agent") is not None
        if until == "seconds":
            sleep_fn(budget_s)
            state = _read_state(read)
            polls += 1
            lost = saw_agent and state.get("agent") is None
            reason = "error" if lost else "completed"
        else:
            while True:
                agent = state.get("agent")
                if agent is None:
                    reason = "error" if saw_agent else "completed"
                    break
                # Condition before deadline: a finish on the last poll wins.
                if not _busy(until, agent):
                    failed = until != "craft" and agent.get("last_error")
                    reason = "error" if failed else "completed"
                    break
                remaining = budget_s - (monotonic_fn() - start)
                # Sub-millisecond remainder: avoid a spin on clock rounding.
                if remaining < 0.001:
                    reason = "timeout"
                    break
                sleep_fn(min(POLL_INTERVAL_S, remaining))
                state = _read_state(read)
                polls += 1
    except _StateError as exc:
        return exc.result

    end_tick = state["tick"]
    payload = {
        "ok": True,
        "tick": end_tick,
        "until": until,
        "reason": reason,
        "waited_s": round(monotonic_fn() - start, 2),
        "ticks_elapsed": max(0, end_tick - start_tick),
        "polls": polls,
        "agent": state.get("agent"),
    }
    return tool_result(json.dumps(payload, separators=(",", ":")))
