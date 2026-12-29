#!/usr/bin/env python3
"""Read-only local HTTP server and CLI for the Factorio run-monitor dashboard."""

from __future__ import annotations

import argparse
import json
import math
import sys
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlsplit

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from collector import (  # noqa: E402
    PollResult,
    collect_entity_inventory,
    collect_snapshot,
    validate_target,
)
from history import DEFAULT_STORE_PATH, RunHistoryStore  # noqa: E402
from state import RunState  # noqa: E402
from trace_tail import TraceTailer  # noqa: E402

ROOT = _HERE.parent
DEFAULT_TRACE_PATH = ROOT / ".cache" / "mcp-events.jsonl"
INDEX_HTML_PATH = _HERE / "index.html"


class MonitorPoller:
    """Background daemon loop that polls Factorio state and tails the MCP trace."""

    def __init__(
        self,
        *,
        state: RunState,
        tailer: TraceTailer,
        poll_fn: Callable[[], PollResult],
        interval: float = 3.0,
    ) -> None:
        self._state = state
        self._tailer = tailer
        self._poll_fn = poll_fn
        self._interval = max(0.2, float(interval))
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def poll_once(self) -> dict[str, Any]:
        """Run one synchronous poll + trace tail update."""
        try:
            poll = self._poll_fn()
        except Exception:
            poll = PollResult(connected=False, error="poll failed")
        trace = self._tailer.poll()
        return self._state.update(poll, trace)

    def _run_loop(self) -> None:
        while not self._stop_event.wait(self._interval):
            self.poll_once()

    def start(self) -> None:
        """Start background polling (idempotent)."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="run-monitor-poller",
            daemon=True,
        )
        self._thread.start()

    def stop(self, *, timeout: float = 2.0) -> None:
        """Stop background polling cleanly."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None


class _MonitorHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _make_handler(
    state: RunState,
    index_path: Path,
    *,
    quiet: bool,
    entity_inventory_fn: Callable[..., dict[str, Any]] = collect_entity_inventory,
) -> type[BaseHTTPRequestHandler]:
    class MonitorHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if not quiet:
                super().log_message(format, *args)

        def _send_bytes(
            self,
            status: HTTPStatus,
            body: bytes,
            *,
            content_type: str,
            head_only: bool = False,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(int(status))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for key, value in extra_headers.items():
                    self.send_header(key, value)
            self.end_headers()
            if not head_only and body:
                self.wfile.write(body)

        def _send_json(
            self,
            status: HTTPStatus,
            payload: dict[str, Any],
            *,
            head_only: bool = False,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self._send_bytes(
                status,
                body,
                content_type="application/json; charset=utf-8",
                head_only=head_only,
                extra_headers=extra_headers,
            )

        def _handle_read(self, *, head_only: bool) -> None:
            parsed = urlsplit(self.path)
            route = parsed.path
            if route in ("/", "/index.html"):
                try:
                    html = index_path.read_bytes()
                except OSError:
                    self._send_json(
                        HTTPStatus.INTERNAL_SERVER_ERROR,
                        {"error": "dashboard asset missing"},
                        head_only=head_only,
                    )
                    return
                self._send_bytes(
                    HTTPStatus.OK,
                    html,
                    content_type="text/html; charset=utf-8",
                    head_only=head_only,
                )
                return

            if route == "/api/snapshot":
                self._send_json(HTTPStatus.OK, state.snapshot(), head_only=head_only)
                return

            if route == "/api/history":
                self._send_json(HTTPStatus.OK, state.history_snapshot(), head_only=head_only)
                return

            if route == "/api/entity":
                qs = parse_qs(parsed.query)
                raw_x = (qs.get("x") or [None])[0]
                raw_y = (qs.get("y") or [None])[0]
                try:
                    ex = float(raw_x) if raw_x is not None else float("nan")
                    ey = float(raw_y) if raw_y is not None else float("nan")
                except (TypeError, ValueError):
                    ex, ey = float("nan"), float("nan")
                if not (math.isfinite(ex) and math.isfinite(ey)):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": "bad arguments"},
                        head_only=head_only,
                    )
                    return
                raw_name = (qs.get("name") or [None])[0]
                raw_surface = (qs.get("surface") or [None])[0]
                payload = entity_inventory_fn(
                    x=ex,
                    y=ey,
                    name=raw_name,
                    surface=raw_surface,
                )
                self._send_json(HTTPStatus.OK, payload, head_only=head_only)
                return

            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": "not found"},
                head_only=head_only,
            )

        def _method_not_allowed(self) -> None:
            self.close_connection = True
            self._send_json(
                HTTPStatus.METHOD_NOT_ALLOWED,
                {"error": "method not allowed"},
                extra_headers={"Allow": "GET, HEAD", "Connection": "close"},
            )

        def do_GET(self) -> None:  # noqa: N802
            self._handle_read(head_only=False)

        def do_HEAD(self) -> None:  # noqa: N802
            self._handle_read(head_only=True)

        def do_POST(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_PUT(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_DELETE(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_PATCH(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_TRACE(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_CONNECT(self) -> None:  # noqa: N802
            self._method_not_allowed()

    return MonitorHandler


def create_server(
    host: str,
    port: int,
    state: RunState,
    *,
    index_path: Path = INDEX_HTML_PATH,
    quiet: bool = True,
    entity_inventory_fn: Callable[..., dict[str, Any]] = collect_entity_inventory,
) -> ThreadingHTTPServer:
    """Create a read-only ThreadingHTTPServer serving /, /api/snapshot, /api/history, and /api/entity."""
    handler_cls = _make_handler(
        state,
        index_path,
        quiet=quiet,
        entity_inventory_fn=entity_inventory_fn,
    )
    return _MonitorHTTPServer((host, port), handler_cls)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run-monitor",
        description="Read-only local web dashboard for Factorio milestone and player runs.",
    )
    parser.add_argument(
        "--target",
        default=None,
        help="Optional target milestone id from factorio-mcp/mcp_milestones.py (default: full ladder).",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "victory", "milestone"),
        default="auto",
        help="Run type tag: auto (milestone if --target set, else victory), victory, or milestone.",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host address (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8765,
        help="Bind TCP port (default: 8765).",
    )
    parser.add_argument(
        "--trace",
        default=str(DEFAULT_TRACE_PATH),
        help="Path to #482 MCP JSONL trace file (default: <repo>/.cache/mcp-events.jsonl).",
    )
    parser.add_argument(
        "--store",
        default=str(DEFAULT_STORE_PATH),
        help="Path to persistent run history JSON store (default: <repo>/.cache/run-monitor-history.json).",
    )
    parser.add_argument(
        "--no-store",
        action="store_true",
        help="Disable reading and writing the persistent run history JSON store.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=3.0,
        help="World/milestone poll interval in seconds (default: 3.0).",
    )
    parser.add_argument(
        "--stall-seconds",
        type=float,
        default=300.0,
        help="Seconds with no world/milestone change before STALLED (default: 300).",
    )
    parser.add_argument(
        "--thinking-seconds",
        type=float,
        default=30.0,
        help="Seconds since last MCP trace event before THINKING (default: 30).",
    )
    parser.add_argument(
        "--thrash-streak",
        type=int,
        default=3,
        help="Consecutive error events on same tool before THRASHING (default: 3).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        target = validate_target(args.target)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.port < 0 or args.port > 65535:
        print("error: --port must be between 0 and 65535", file=sys.stderr)
        return 2
    if args.interval <= 0:
        print("error: --interval must be > 0", file=sys.stderr)
        return 2
    if args.stall_seconds <= 0:
        print("error: --stall-seconds must be > 0", file=sys.stderr)
        return 2
    if args.thinking_seconds <= 0:
        print("error: --thinking-seconds must be > 0", file=sys.stderr)
        return 2
    if args.thrash_streak < 1:
        print("error: --thrash-streak must be >= 1", file=sys.stderr)
        return 2

    history_store = RunHistoryStore(None if args.no_store else args.store)
    state = RunState(
        target=target,
        mode=args.mode,
        stall_seconds=args.stall_seconds,
        thinking_seconds=args.thinking_seconds,
        thrash_streak=args.thrash_streak,
        history=history_store,
    )
    tailer = TraceTailer(args.trace)
    poller = MonitorPoller(
        state=state,
        tailer=tailer,
        poll_fn=lambda: collect_snapshot(target=target),
        interval=args.interval,
    )
    poller.poll_once()
    poller.start()

    server = create_server(args.host, args.port, state)
    bound_host, bound_port = server.server_address[:2]
    target_label = target or "auto"
    store_label = "off" if args.no_store else "on"
    print(
        f"run-monitor listening on http://{bound_host}:{bound_port} "
        f"(mode={state.run_type}, target={target_label}, interval={args.interval:g}s, store={store_label})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        poller.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
