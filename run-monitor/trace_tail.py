"""Resilient incremental JSONL tailer for MCP tool trace events (#482)."""

from __future__ import annotations

import json
import os
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_REMAINDER_BYTES = 64 * 1024
MAX_ERROR_HINT_CHARS = 240
MAX_ARG_STR_CHARS = 120
MAX_ARG_KEYS = 12


@dataclass(frozen=True)
class TraceSnapshot:
    """Point-in-time read of the bounded trace ring buffer."""

    available: bool
    events: list[dict[str, Any]]
    total_seen: int
    skipped_lines: int
    last_event_ts: str | None
    last_event_epoch: float | None


def parse_iso_timestamp(ts: str | None) -> float | None:
    """Parse an ISO-8601 UTC timestamp string into epoch seconds."""
    if not isinstance(ts, str) or not ts.strip():
        return None
    raw = ts.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _sanitize_value(value: Any, *, depth: int = 0) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= MAX_ARG_STR_CHARS else value[:MAX_ARG_STR_CHARS] + "…"
    if depth >= 2:
        return "…"
    if isinstance(value, list):
        return [_sanitize_value(item, depth=depth + 1) for item in value[:8]]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= MAX_ARG_KEYS:
                break
            out[str(k)] = _sanitize_value(v, depth=depth + 1)
        return out
    return str(value)[:MAX_ARG_STR_CHARS]


def normalize_trace_event(raw: Any) -> dict[str, Any] | None:
    """Validate and normalize one decoded #482 JSONL event object."""
    if not isinstance(raw, dict):
        return None
    tool = raw.get("tool")
    if not isinstance(tool, str) or not tool.strip():
        return None

    ts = raw.get("ts")
    ts_str = ts if isinstance(ts, str) else ""

    raw_args = raw.get("args")
    args = _sanitize_value(raw_args) if isinstance(raw_args, dict) else {}

    has_ok = isinstance(raw.get("ok"), bool)
    has_err = isinstance(raw.get("is_error"), bool)
    if has_ok and has_err:
        ok = bool(raw["ok"])
        is_error = bool(raw["is_error"])
    elif has_ok:
        ok = bool(raw["ok"])
        is_error = not ok
    elif has_err:
        is_error = bool(raw["is_error"])
        ok = not is_error
    else:
        ok = True
        is_error = False

    raw_dur = raw.get("duration_ms")
    if isinstance(raw_dur, (int, float)) and not isinstance(raw_dur, bool):
        duration_ms = max(0, int(raw_dur))
    else:
        duration_ms = 0

    event: dict[str, Any] = {
        "ts": ts_str,
        "tool": tool.strip(),
        "args": args,
        "ok": ok,
        "is_error": is_error,
        "duration_ms": duration_ms,
    }

    hint = raw.get("error_hint")
    if isinstance(hint, str) and hint.strip():
        text = hint.strip()
        event["error_hint"] = (
            text if len(text) <= MAX_ERROR_HINT_CHARS else text[:MAX_ERROR_HINT_CHARS] + "…"
        )

    return event


class TraceTailer:
    """Incrementally tails a JSONL trace file into a bounded ring buffer.

    Handles missing files, empty files, truncation/inode rotation between runs,
    partial trailing writes, and malformed JSON lines without raising.
    """

    def __init__(self, path: str | os.PathLike[str], *, max_events: int = 100) -> None:
        self._path = Path(path)
        self._max_events = max(1, int(max_events))
        self._events: deque[dict[str, Any]] = deque(maxlen=self._max_events)
        self._inode: tuple[int, int] | None = None
        self._offset = 0
        self._remainder = b""
        self._available = False
        self._total_seen = 0
        self._skipped_lines = 0
        self._last_event_ts: str | None = None
        self._last_event_epoch: float | None = None

    def _reset(self, *, available: bool) -> None:
        self._events.clear()
        self._inode = None
        self._offset = 0
        self._remainder = b""
        self._available = available
        self._total_seen = 0
        self._skipped_lines = 0
        self._last_event_ts = None
        self._last_event_epoch = None

    def _consume_line(self, raw_line: bytes, now: float) -> bool:
        stripped = raw_line.strip()
        if not stripped:
            return True
        try:
            decoded = stripped.decode("utf-8", errors="replace")
            obj = json.loads(decoded)
        except json.JSONDecodeError:
            self._skipped_lines += 1
            return False
        event = normalize_trace_event(obj)
        if event is None:
            self._skipped_lines += 1
            return False
        self._events.append(event)
        self._total_seen += 1
        self._last_event_ts = event["ts"] or self._last_event_ts
        parsed = parse_iso_timestamp(event["ts"])
        self._last_event_epoch = parsed if parsed is not None else now
        return True

    def poll(self, now: float | None = None) -> TraceSnapshot:
        """Read any newly appended complete JSONL records and return a snapshot."""
        ts_now = time.time() if now is None else float(now)
        try:
            st = self._path.stat()
        except OSError:
            if self._available or self._inode is not None:
                self._reset(available=False)
            return self.snapshot()

        if not self._path.is_file():
            if self._available or self._inode is not None:
                self._reset(available=False)
            return self.snapshot()

        file_id = (st.st_dev, st.st_ino)
        if self._inode is None or file_id != self._inode or st.st_size < self._offset:
            self._reset(available=True)
            self._inode = file_id

        self._available = True
        if st.st_size > self._offset:
            try:
                with self._path.open("rb") as fh:
                    fh.seek(self._offset)
                    chunk = fh.read()
            except OSError:
                self._reset(available=False)
                return self.snapshot()

            self._offset += len(chunk)
            data = self._remainder + chunk
            parts = data.split(b"\n")
            complete_lines, trailing = parts[:-1], parts[-1]
            for line in complete_lines:
                self._consume_line(line, ts_now)

            if trailing:
                # If a writer flushed a complete JSON object without a trailing newline,
                # consume it now; otherwise buffer the partial fragment until completed.
                stripped = trailing.strip()
                consumed = False
                if stripped.startswith(b"{") and stripped.endswith(b"}"):
                    try:
                        obj = json.loads(stripped.decode("utf-8", errors="replace"))
                        event = normalize_trace_event(obj)
                    except json.JSONDecodeError:
                        event = None
                    if event is not None:
                        self._events.append(event)
                        self._total_seen += 1
                        self._last_event_ts = event["ts"] or self._last_event_ts
                        parsed = parse_iso_timestamp(event["ts"])
                        self._last_event_epoch = parsed if parsed is not None else ts_now
                        consumed = True
                if consumed:
                    self._remainder = b""
                elif len(trailing) > MAX_REMAINDER_BYTES:
                    self._skipped_lines += 1
                    self._remainder = b""
                else:
                    self._remainder = trailing
            else:
                self._remainder = b""

        return self.snapshot()

    def snapshot(self) -> TraceSnapshot:
        """Return a copy of the current tailer state."""
        return TraceSnapshot(
            available=self._available,
            events=list(self._events),
            total_seen=self._total_seen,
            skipped_lines=self._skipped_lines,
            last_event_ts=self._last_event_ts,
            last_event_epoch=self._last_event_epoch,
        )
