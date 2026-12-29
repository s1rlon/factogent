#!/usr/bin/env python3
"""Local-only Factorio MCP server (stdio, stdlib).

Tools: ping, get_state, get_inventory, get_entity, get_entity_inventory,
observe_counts, observe, observe_map, observe_schematic, inspect_terrain,
find_nearest, find_patches, get_factory_overview, ore_patch_details,
trace_network, place_preview, place, insert, take, mine, craft,
get_research, get_item, get_production_stats, get_milestones, set_research,
set_recipe, rotate, flip, move, map_tag, get_craft_queue, chat, wait.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

# Sibling modules (mcp_*.py) resolve when this file is run or loaded by path.
_PKG = Path(__file__).resolve().parent
if str(_PKG) not in sys.path:
    sys.path.insert(0, str(_PKG))

from mcp_actions import (  # noqa: E402
    ACTION_TOOLS,
    call_action_tool,
    call_chat_tool,
    call_craft_queue_tool,
    call_entity_inventory_tool,
    call_inventory_tool,
    call_milestones_tool,
    call_schematic_tool,
    call_tool,
    decode_action_result,
    decode_craft_queue_result,
    decode_entity_inventory_result,
    decode_inventory_result,
    decode_ping_result,
    ping_ok,
    ping_success_payload,
    tool_result,
)
from mcp_constants import (  # noqa: E402
    ARG_MAX_BYTES,
    DEFAULT_PROTOCOL_VERSION,
    ERR_ACTION,
    ERR_ACTION_NOT_JSON,
    ERR_ARGS,
    ERR_AUTH,
    ERR_EMPTY,
    ERR_INVENTORY_INCOMPLETE,
    ERR_NOT_JSON,
    ERR_PASSWORD,
    ERR_QUEUE_INCOMPLETE,
    ERR_RCON,
    ERR_UNREACHABLE,
    PLACE_DIRECTION_NAMES,
    SERVER_INFO,
    SERVER_INSTRUCTIONS,
    SUPPORTED_PROTOCOL_VERSIONS,
    TOOLS,
)
from mcp_rcon import (  # noqa: E402
    LOG,
    RconError,
    map_exception,
    remote_call,
    remote_call_with_args,
    validate_args_json,
)
from mcp_trace import record_tool_call  # noqa: E402
from mcp_wait import call_wait_tool  # noqa: E402

# Underscore aliases keep offline unit tests that load this module stable.
_ACTION_TOOLS = ACTION_TOOLS
_ARG_MAX_BYTES = ARG_MAX_BYTES
_map_exception = map_exception
_remote_call = remote_call
_remote_call_with_args = remote_call_with_args
_validate_args_json = validate_args_json
_decode_action_result = decode_action_result
_decode_craft_queue_result = decode_craft_queue_result
_decode_inventory_result = decode_inventory_result
_decode_entity_inventory_result = decode_entity_inventory_result
_decode_ping_result = decode_ping_result
_ping_ok = ping_ok
_ping_success_payload = ping_success_payload
_tool_result = tool_result
_call_tool = call_tool
_call_action_tool = call_action_tool
_call_craft_queue_tool = call_craft_queue_tool
_call_inventory_tool = call_inventory_tool
_call_entity_inventory_tool = call_entity_inventory_tool
_call_milestones_tool = call_milestones_tool
_call_schematic_tool = call_schematic_tool


def _configure_logging() -> None:
    level_name = os.environ.get("FACTOGENT_LOG_LEVEL", "WARNING").upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )


def _rpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _rpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _dispatch_tool_call(name: Any, arguments: Any) -> dict[str, Any]:
    if name in ("ping", "get_state"):
        return call_tool(name)
    if name == "get_inventory":
        return call_inventory_tool()
    if name == "get_entity_inventory":
        return call_entity_inventory_tool(arguments)
    if name == "get_craft_queue":
        return call_craft_queue_tool()
    if name == "get_milestones":
        return call_milestones_tool(arguments)
    if name == "wait":
        return call_wait_tool(arguments)
    if name == "chat":
        return call_chat_tool(arguments)
    if name == "observe_schematic":
        return call_schematic_tool(arguments)
    if name in ACTION_TOOLS:
        return call_action_tool(name, arguments)
    return tool_result(f"unknown tool: {name}", is_error=True)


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
        params = msg.get("params")
        if not isinstance(params, dict):
            params = {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        start = time.monotonic()
        result = _dispatch_tool_call(name, arguments)
        duration_ms = max(0, int((time.monotonic() - start) * 1000))
        record_tool_call(name, arguments, result, duration_ms)
        return _rpc_result(req_id, result)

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
