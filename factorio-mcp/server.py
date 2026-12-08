#!/usr/bin/env python3
"""Local-only Factorio MCP server (stdio, stdlib). Read-only ping / get_state over RCON."""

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
SERVER_INFO = {"name": "factorio-mcp", "version": "0.1.0"}
SERVER_INSTRUCTIONS = "Read-only Factorio tools over local RCON; trust live state."

ERR_UNREACHABLE = "rcon unreachable"
ERR_AUTH = "rcon auth failed"
ERR_PASSWORD = "rcon password file missing"
ERR_EMPTY = "empty reply (is factogent-api loaded?)"
ERR_NOT_JSON = "get_state reply was not JSON"
ERR_RCON = "rcon error"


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


TOOLS: list[dict[str, Any]] = [
    {
        "name": "ping",
        "description": "Call factogent.ping over RCON; returns pong when the mod is loaded.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_state",
        "description": "Call factogent.get_state over RCON; returns compact JSON game state.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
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
        name = (msg.get("params") or {}).get("name")
        if name in ("ping", "get_state"):
            return _rpc_result(req_id, _call_tool(name))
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
