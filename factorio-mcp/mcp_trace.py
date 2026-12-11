"""Opt-in redacted JSONL trace log for MCP tools/call (#482).

When FACTOGENT_TRACE_LOG is set (non-empty and not "0"), each JSON-RPC
tools/call handled by factorio-mcp/server.py appends one compact UTF-8 JSON
line to the configured path ("1" -> <repo-root>/.cache/mcp-events.jsonl).
Default off so Offline CI and bare scripts stay quiet. Best-effort only:
trace write errors log a warning and never fail or alter MCP tool calls.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

from mcp_announce import redact_args, scrub_message_secrets
from mcp_rcon import LOG

ENV_TRACE_LOG = "FACTOGENT_TRACE_LOG"
ARGS_MAX_BYTES = 512
ARGS_PREVIEW_MAX_CHARS = 240
ERROR_HINT_MAX = 160
DEFAULT_TRACE_PATH = Path(__file__).resolve().parent.parent / ".cache" / "mcp-events.jsonl"
_NEWLINES_RE = re.compile(r"[\r\n]+")


def trace_path() -> Path | None:
    """Resolve FACTOGENT_TRACE_LOG to a filesystem path, or None when disabled."""
    raw = os.environ.get(ENV_TRACE_LOG, "").strip()
    if not raw or raw == "0":
        return None
    if raw == "1":
        return DEFAULT_TRACE_PATH
    path = Path(raw)
    if path.is_absolute():
        return path
    return Path.cwd() / path


def _bounded_args(arguments: Any) -> dict[str, Any]:
    """Return a redacted args dict, truncating if compact UTF-8 JSON > ARGS_MAX_BYTES."""
    safe = redact_args(arguments)
    try:
        encoded = json.dumps(safe, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        raw_json = json.dumps(
            safe, separators=(",", ":"), sort_keys=True, ensure_ascii=False, default=str
        )
        safe = redact_args(json.loads(raw_json))
        encoded = json.dumps(safe, separators=(",", ":"), sort_keys=True, ensure_ascii=False)

    if len(encoded.encode("utf-8")) <= ARGS_MAX_BYTES:
        return safe

    prefix = scrub_message_secrets(encoded[:ARGS_PREVIEW_MAX_CHARS])
    while prefix:
        candidate = {"_truncated": True, "preview": f"{prefix}…"}
        serialized = json.dumps(candidate, separators=(",", ":"), ensure_ascii=False)
        if len(serialized.encode("utf-8")) <= ARGS_MAX_BYTES:
            return candidate
        prefix = prefix[:-1]
    return {"_truncated": True, "preview": "…"}


def _first_text_and_payload(result: Any) -> tuple[str | None, dict[str, Any] | None]:
    """Extract first text content item and parse it if it is a JSON object."""
    if not isinstance(result, dict):
        return None, None
    content = result.get("content")
    if not isinstance(content, list) or not content:
        return None, None
    first = content[0]
    if not isinstance(first, dict):
        return None, None
    text = first.get("text")
    if not isinstance(text, str):
        return None, None
    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return text, None
    return text, obj if isinstance(obj, dict) else None


def _format_error_hint(
    text: str | None,
    parsed: dict[str, Any] | None,
    is_error: bool,
) -> str | None:
    """Build a redacted, single-line error_hint <= ERROR_HINT_MAX chars."""
    raw: str | None = None
    if parsed is not None and parsed.get("error") is not None:
        raw = str(parsed["error"])
    elif is_error and text is not None:
        raw = text
    if not raw:
        return None
    hint = _NEWLINES_RE.sub(" ", raw).strip()
    hint = scrub_message_secrets(hint)
    if not hint:
        return None
    if len(hint) > ERROR_HINT_MAX:
        hint = hint[: ERROR_HINT_MAX - 1] + "…"
    return hint


def build_trace_event(
    tool: Any,
    arguments: Any,
    result: Any,
    duration_ms: int,
) -> dict[str, Any]:
    """Build a redacted trace record matching the pinned #482/#483 JSONL schema."""
    ts = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
    tool_name = tool if isinstance(tool, str) and tool else "<unknown>"
    is_error = bool(result.get("isError", False)) if isinstance(result, dict) else False
    text, parsed = _first_text_and_payload(result)
    payload_ok_false = parsed is not None and parsed.get("ok") is False
    ok = (not is_error) and (not payload_ok_false)
    try:
        dur = max(0, int(duration_ms))
    except (TypeError, ValueError):
        dur = 0

    event: dict[str, Any] = {
        "ts": ts,
        "tool": tool_name,
        "args": _bounded_args(arguments),
        "ok": ok,
        "is_error": is_error,
        "duration_ms": dur,
    }
    if not ok or is_error:
        hint = _format_error_hint(text, parsed, is_error)
        if hint:
            event["error_hint"] = hint
    return event


def record_tool_call(
    tool: Any,
    arguments: Any,
    result: Any,
    duration_ms: int,
) -> None:
    """Best-effort append of one redacted JSONL trace line. Never raises."""
    try:
        path = trace_path()
        if path is None:
            return
        event = build_trace_event(tool, arguments, result, duration_ms)
        line = json.dumps(event, separators=(",", ":"), ensure_ascii=False) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
    except Exception as exc:  # noqa: BLE001 — trace must never break tool calls
        LOG.warning("trace write failed for tool=%s: %s", tool, type(exc).__name__)


__all__ = [
    "ENV_TRACE_LOG",
    "ARGS_MAX_BYTES",
    "ARGS_PREVIEW_MAX_CHARS",
    "ERROR_HINT_MAX",
    "DEFAULT_TRACE_PATH",
    "trace_path",
    "build_trace_event",
    "record_tool_call",
]
