#!/usr/bin/env python3
"""Local-only Factorio MCP server (stdio, stdlib). Tools: ping, get_state, observe, place, mine, craft."""

from __future__ import annotations

import json
import logging
import os
import socket
import sys
from pathlib import Path
from typing import Any

_API_DIR = Path(__file__).resolve().parent.parent / "factorio-api"
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))
from rcon_client import RconClient, RconError, load_password  # noqa: E402

LOG = logging.getLogger("factogent.mcp")

SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_PROTOCOL_VERSION = "2025-11-25"
SERVER_INFO = {"name": "factorio-mcp", "version": "0.3.0"}
SERVER_INSTRUCTIONS = (
    "Factorio tools over local RCON: read (ping, get_state, observe) and "
    "write (place, mine, craft) on the visible mod-managed agent character. "
    "Mine is time-gated (poll get_state); optional move walks then mines if in range; never teleport."
)

ERR_UNREACHABLE = "rcon unreachable"
ERR_AUTH = "rcon auth failed"
ERR_PASSWORD = "rcon password file missing"
ERR_EMPTY = "empty reply (is factogent-api loaded?)"
ERR_NOT_JSON = "get_state reply was not JSON"
ERR_RCON = "rcon error"
ERR_ARGS = "invalid arguments"
ERR_ACTION = "action error"
ERR_ACTION_NOT_JSON = "action reply was not JSON"

# Max byte size for a JSON argument; keeps the console command manageable.
_ARG_MAX_BYTES = 4096

_ACTION_TOOLS = frozenset({"observe", "place", "mine", "craft"})


def _configure_logging() -> None:
    level_name = os.environ.get("FACTOGENT_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )


def _host_port() -> tuple[str, int]:
    return os.environ.get("FACTOGENT_RCON_HOST", "127.0.0.1"), int(
        os.environ.get("FACTOGENT_RCON_PORT", "27015")
    )


def _map_exception(exc: BaseException) -> str:
    """Fixed isError texts (#45): auth by message substring; else see README table."""
    if isinstance(exc, SystemExit):
        return ERR_PASSWORD
    if isinstance(exc, RconError):
        if "authentication" in str(exc).lower():
            return ERR_AUTH
        return ERR_RCON
    # OSError, socket.timeout, ConnectionError, TimeoutError, …
    return ERR_UNREACHABLE


def _remote_call(fn: str) -> str:
    """One RCON connection; retry once on empty body (mirrors rcon_client CLI)."""
    password = load_password(None)  # may SystemExit → callers map to isError
    host, port = _host_port()
    cmd = f'/silent-command rcon.print(remote.call("factogent", "{fn}"))'
    with RconClient(host, port, password) as client:
        out = client.command(cmd)
        if not out.strip():
            LOG.warning("empty RCON body; retrying once")
            out = client.command(cmd)
    return out


def _remote_call_with_args(fn: str, args_json: str) -> str:
    """One RCON connection for argument-carrying calls; retry once on empty body.

    The JSON arg is single-quoted in the console command (JSON only uses double
    quotes), so this is safe as long as the arg contains no single quote.
    Callers must validate that before calling here.
    """
    password = load_password(None)  # may SystemExit → callers map to isError
    host, port = _host_port()
    cmd = (
        f"/silent-command rcon.print(remote.call("
        f'"factogent", "{fn}", helpers.json_to_table(\'{args_json}\')))'
    )
    with RconClient(host, port, password) as client:
        out = client.command(cmd)
        if not out.strip():
            LOG.warning("empty RCON body; retrying once")
            out = client.command(cmd)
    return out


def _validate_args_json(args_json: str) -> str | None:
    """Return ERR_ARGS if the encoded args are unsafe or too large, else None."""
    if "'" in args_json:
        return ERR_ARGS
    if len(args_json.encode()) > _ARG_MAX_BYTES:
        return ERR_ARGS
    return None


def _decode_action_result(raw: str) -> dict[str, Any]:
    """Decode a {ok,...} JSON result from the mod into a tool result dict."""
    raw = raw.strip()
    if not raw:
        return _tool_result(ERR_EMPTY, is_error=True)
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return _tool_result(ERR_ACTION_NOT_JSON, is_error=True)
    if not isinstance(obj, dict) or "ok" not in obj:
        return _tool_result(ERR_ACTION_NOT_JSON, is_error=True)
    if not obj["ok"]:
        # Surface the mod's short error string; clamp to 120 chars.
        error_text = str(obj.get("error", ERR_ACTION))[:120]
        return _tool_result(error_text, is_error=True)
    return _tool_result(json.dumps(obj, separators=(",", ":")))


def _tool_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _call_tool(fn: str) -> dict[str, Any]:
    try:
        out = _remote_call(fn)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return _tool_result(_map_exception(exc), is_error=True)
    if not out.strip():
        return _tool_result(ERR_EMPTY, is_error=True)
    if fn == "get_state":
        try:
            return _tool_result(json.dumps(json.loads(out), separators=(",", ":")))
        except json.JSONDecodeError:
            return _tool_result(ERR_NOT_JSON, is_error=True)
    return _tool_result(out.strip())


def _call_action_tool(fn: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call an argument-carrying action tool (observe / place / mine / craft)."""
    try:
        args_json = json.dumps(arguments, separators=(",", ":"))
    except (TypeError, ValueError):
        return _tool_result(ERR_ARGS, is_error=True)
    err = _validate_args_json(args_json)
    if err:
        return _tool_result(err, is_error=True)
    try:
        out = _remote_call_with_args(fn, args_json)
    except (SystemExit, OSError, socket.timeout, RconError, ConnectionError, TimeoutError) as exc:
        return _tool_result(_map_exception(exc), is_error=True)
    return _decode_action_result(out)


TOOLS: list[dict[str, Any]] = [
    {
        "name": "ping",
        "description": "Call factogent.ping over RCON; returns pong when the mod is loaded.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_state",
        "description": (
            "Call factogent.get_state over RCON; compact JSON game state, "
            "plus optional capped agent inventory/crafting_queue/mining when the character exists."
        ),
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "observe",
        "description": (
            "Bounded area scan: entity counts, top-25 entities, and optional resource "
            "richness within radius around (x, y). Find ore here (then world-state) before mine."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Center x coordinate."},
                "y": {"type": "number", "description": "Center y coordinate."},
                "radius": {
                    "type": "number",
                    "description": "Scan radius in tiles (default 16, max 64).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "place",
        "description": (
            "Place one entity by spending the matching item from the mod-managed "
            "agent character inventory (fails with missing items if empty)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Entity prototype name."},
                "x": {"type": "number", "description": "Position x."},
                "y": {"type": "number", "description": "Position y."},
                "direction": {
                    "type": "number",
                    "description": "Direction: 0, 2, 4, or 6 (default 0).",
                    "enum": [0, 2, 4, 6],
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "force": {
                    "type": "string",
                    "description": "Force name (default player).",
                },
            },
            "required": ["name", "x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mine",
        "description": (
            "Time-gated progressive mining_state of one real entity at (x, y). "
            "duration is seconds (default 1, max 30); poll get_state for progress. "
            "Optional move {x,y} walks via pathfinder then mines if in range. "
            "No teleport; no amount/loot count. Find coords with observe → world-state first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "number", "description": "Mine target x coordinate."},
                "y": {"type": "number", "description": "Mine target y coordinate."},
                "name": {
                    "type": "string",
                    "description": "Optional entity/resource prototype filter.",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
                "duration": {
                    "type": "number",
                    "description": "Mine duration in seconds (default 1, max 30).",
                },
                "move": {
                    "type": "object",
                    "description": "Optional walk-to point before mining (path/walk; no teleport).",
                    "properties": {
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["x", "y"],
                    "additionalProperties": False,
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "craft",
        "description": (
            "Queue crafting on the agent character via begin_crafting "
            "(real craft time, ingredients, queue). count is queue depth (default 1, max 50)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "recipe": {"type": "string", "description": "Recipe prototype name."},
                "count": {
                    "type": "number",
                    "description": "Crafts to queue (default 1, max 50).",
                },
                "surface": {
                    "type": "string",
                    "description": "Surface name (default nauvis).",
                },
            },
            "required": ["recipe"],
            "additionalProperties": False,
        },
    },
]


def _rpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _rpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def handle_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id", None)
    is_notification = "id" not in msg

    if is_notification or (isinstance(method, str) and method.startswith("notifications/")):
        return None

    if method == "initialize":
        params = msg.get("params") or {}
        client_version = params.get("protocolVersion")
        negotiated = (
            client_version
            if client_version in SUPPORTED_PROTOCOL_VERSIONS
            else DEFAULT_PROTOCOL_VERSION
        )
        return _rpc_result(
            req_id,
            {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
                "instructions": SERVER_INSTRUCTIONS,
            },
        )

    if method == "ping":
        return _rpc_result(req_id, {})

    if method == "tools/list":
        return _rpc_result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name in ("ping", "get_state"):
            return _rpc_result(req_id, _call_tool(name))
        if name in _ACTION_TOOLS:
            return _rpc_result(req_id, _call_action_tool(name, arguments))
        return _rpc_result(req_id, _tool_result(f"unknown tool: {name}", is_error=True))

    return _rpc_error(req_id, -32601, f"Method not found: {method}")


def _write(response: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(response, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main() -> int:
    _configure_logging()
    LOG.info("factorio-mcp listening on stdio")
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            _write(_rpc_error(None, -32700, "Parse error"))
            continue
        if not isinstance(msg, dict):
            _write(_rpc_error(None, -32600, "Invalid Request"))
            continue
        try:
            reply = handle_request(msg)
        except Exception:  # noqa: BLE001 — never crash the stdio server
            LOG.exception("unhandled error in request")
            if msg.get("id") is not None:
                _write(_rpc_error(msg.get("id"), -32603, "Internal error"))
            continue
        if reply is not None:
            _write(reply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
