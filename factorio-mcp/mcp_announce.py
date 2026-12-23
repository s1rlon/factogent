"""Optional in-game chat announce of MCP tool calls (#262).

When FACTOGENT_ANNOUNCE=1, announce-class write tools print a short
`[factogent] <tool> <args>` line via factogent.announce before the real RCON
call. Default off so Offline CI / headless smokes stay quiet. Announce must
never fail the primary tool.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from mcp_rcon import LOG, remote_call_with_args, validate_args_json

# Write / rare action tools only. High-frequency and heavy reads stay silent.
# capture_blueprint is read-only → stays silent (#96).
ANNOUNCE_TOOLS = frozenset(
    {
        "move",
        "mine",
        "pickup_items",
        "place",
        "place_line",
        "place_tiles",
        "place_blueprint",
        "build_ghosts",
        "craft",
        "insert",
        "take",
        "set_research",
        "set_recipe",
        "rotate",
        "flip",
    }
)

MESSAGE_MAX = 120
_PREFIX = "[factogent]"
_SECRET_KEY_RE = re.compile(r"(password|token|secret|FACTOGENT_RCON)", re.IGNORECASE)
_ABS_PATH_RE = re.compile(r"(^|[\s\"'=])(/[^\s\"']+|[A-Za-z]:\\[^\s\"']+)")


def announce_enabled() -> bool:
    """True only when FACTOGENT_ANNOUNCE is exactly \"1\"."""
    return os.environ.get("FACTOGENT_ANNOUNCE", "").strip() == "1"


def should_announce(tool: str) -> bool:
    return announce_enabled() and tool in ANNOUNCE_TOOLS


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact_args(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        # Drop absolute paths; scrub env secret values and embedded paths.
        if value.startswith("/") or (len(value) >= 3 and value[1:3] == ":\\"):
            return "<redacted>"
        return scrub_message_secrets(value)
    return value


def redact_args(arguments: Any) -> dict[str, Any]:
    """Return a redacted copy of a tool arguments dict (non-dict -> {})."""
    if not isinstance(arguments, dict):
        return {}
    out: dict[str, Any] = {}
    for key, value in arguments.items():
        if _SECRET_KEY_RE.search(str(key)):
            out[str(key)] = "<redacted>"
            continue
        out[str(key)] = _redact_value(value)
    return out


_redact_args = redact_args


def scrub_message_secrets(message: str) -> str:
    """Strip known env secret values and absolute-path-looking substrings."""
    for env_key in (
        "FACTOGENT_RCON_PASSWORD",
        "FACTOGENT_RCON_HOST",
        "FACTOGENT_RCON_PORT",
    ):
        secret = os.environ.get(env_key)
        if secret and len(secret) >= 3 and secret in message:
            message = message.replace(secret, "<redacted>")
    return _ABS_PATH_RE.sub(lambda m: f"{m.group(1)}<redacted>", message)


def format_announce_message(tool: str, arguments: dict[str, Any] | None = None) -> str:
    """Build `[factogent] <tool> <compact-args>` truncated to MESSAGE_MAX."""
    safe_args = redact_args(arguments or {})
    # place_blueprint carries a long 0eNr... string (#96): abbreviate so
    # x / y / direction stay visible within MESSAGE_MAX.
    bp = safe_args.get("blueprint_string")
    if isinstance(bp, str):
        safe_args["blueprint_string"] = f"<bp:{len(bp)} chars>"
    if safe_args:
        try:
            args_text = json.dumps(safe_args, separators=(",", ":"), sort_keys=True)
        except (TypeError, ValueError):
            args_text = "{}"
        body = f"{_PREFIX} {tool} {args_text}"
    else:
        body = f"{_PREFIX} {tool}"
    body = scrub_message_secrets(body)
    if len(body) <= MESSAGE_MAX:
        return body
    # Ellipsis is one character; keep total length ≤ MESSAGE_MAX.
    return body[: MESSAGE_MAX - 1] + "…"


def maybe_announce(tool: str, arguments: dict[str, Any] | None = None) -> None:
    """Best-effort announce before the primary remote. Never raises."""
    if not should_announce(tool):
        return
    try:
        message = format_announce_message(tool, arguments)
        args_json = json.dumps({"message": message}, separators=(",", ":"))
        if validate_args_json(args_json) is not None:
            LOG.warning("announce skipped: unsafe message encoding for tool=%s", tool)
            return
        remote_call_with_args("announce", args_json)
    except Exception as exc:  # noqa: BLE001 — announce must never break tools
        LOG.warning("announce failed for tool=%s: %s", tool, type(exc).__name__)


__all__ = [
    "ANNOUNCE_TOOLS",
    "MESSAGE_MAX",
    "announce_enabled",
    "should_announce",
    "redact_args",
    "scrub_message_secrets",
    "format_announce_message",
    "maybe_announce",
]
