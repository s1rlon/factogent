"""Tool call helpers: decode mod replies and invoke RCON-backed tools."""

from __future__ import annotations

import json
import socket
from typing import Any

from mcp_constants import (
    ACTION_TOOLS,
    ERR_ACTION,
    ERR_ACTION_NOT_JSON,
    ERR_ARGS,
    ERR_EMPTY,
    ERR_NOT_JSON,
)
from mcp_rcon import (
    RconError,
    map_exception,
    remote_call,
    remote_call_with_args,
    validate_args_json,
)

__all__ = [
    "ACTION_TOOLS",
    "tool_result",
    "decode_action_result",
    "call_tool",
    "call_action_tool",
]


def tool_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def decode_action_result(raw: str) -> dict[str, Any]:
    """Decode a {ok,...} JSON result from the mod into a tool result dict."""
    raw = raw.strip()
    if not raw:
        return tool_result(ERR_EMPTY, is_error=True)
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return tool_result(ERR_ACTION_NOT_JSON, is_error=True)
    if not isinstance(obj, dict) or "ok" not in obj:
        return tool_result(ERR_ACTION_NOT_JSON, is_error=True)
    if not obj["ok"]:
        # Surface the mod's short error string; clamp to 120 chars.
        error_text = str(obj.get("error", ERR_ACTION))[:120]
        return tool_result(error_text, is_error=True)
    return tool_result(json.dumps(obj, separators=(",", ":")))


def call_tool(fn: str) -> dict[str, Any]:
    try:
        out = remote_call(fn)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    if not out.strip():
        return tool_result(ERR_EMPTY, is_error=True)
    if fn == "get_state":
        try:
            return tool_result(json.dumps(json.loads(out), separators=(",", ":")))
        except json.JSONDecodeError:
            return tool_result(ERR_NOT_JSON, is_error=True)
    return tool_result(out.strip())


def call_action_tool(fn: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call an argument-carrying action tool (observe / place / mine / craft / move)."""
    try:
        args_json = json.dumps(arguments, separators=(",", ":"))
    except (TypeError, ValueError):
        return tool_result(ERR_ARGS, is_error=True)
    err = validate_args_json(args_json)
    if err:
        return tool_result(err, is_error=True)
    try:
        out = remote_call_with_args(fn, args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return tool_result(map_exception(exc), is_error=True)
    return decode_action_result(out)
