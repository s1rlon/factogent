#!/usr/bin/env python3
"""Offline + optional live tests for standalone move smoke (#89)."""

from __future__ import annotations

import json
import os
import unittest
from unittest import mock

import smoke_move
from mcp_actions import ping_success_payload
from mcp_test_support import McpSession


class FakeSession:
    def __init__(self, replies: list[dict]) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[str, dict | None]] = []

    def request(self, method: str, params: dict | None = None) -> dict:
        self.calls.append((method, params))
        if not self._replies:
            raise AssertionError(f"unexpected request {method} {params}")
        return self._replies.pop(0)


def _tool_ok(text: str) -> dict:
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _pong() -> dict:
    return _tool_ok(json.dumps(ping_success_payload(), separators=(",", ":")))


class TestSmokeMoveOffline(unittest.TestCase):
    def test_run_ok_when_position_approaches_goal(self) -> None:
        replies = [
            _pong(),
            _tool_ok(json.dumps({"ok": True, "status": "moving", "move": {"x": 4, "y": 0}})),
            _tool_ok(
                json.dumps(
                    {
                        "tick": 1,
                        "agent": {
                            "position": {"x": 0.0, "y": 0.0},
                            "moving": {"moving": True, "goal": {"x": 4, "y": 0}},
                        },
                    }
                )
            ),
            _tool_ok(
                json.dumps(
                    {
                        "tick": 2,
                        "agent": {
                            "position": {"x": 3.5, "y": 0.0},
                            "moving": None,
                        },
                    }
                )
            ),
        ]
        session = FakeSession(replies)
        with mock.patch.object(smoke_move.time, "sleep", return_value=None):
            code = smoke_move.run(session)
        self.assertEqual(code, smoke_move.EXIT_OK)
        names = [
            (params or {}).get("name")
            for method, params in session.calls
            if method == "tools/call"
        ]
        self.assertEqual(names[0], "ping")
        self.assertEqual(names[1], "move")
        self.assertNotIn("mine", names)

    def test_run_refuses_error_move(self) -> None:
        session = FakeSession(
            [
                _pong(),
                {
                    "result": {
                        "content": [{"type": "text", "text": "bad arguments"}],
                        "isError": True,
                    }
                },
            ]
        )
        self.assertEqual(smoke_move.run(session), smoke_move.EXIT_MOVE_REFUSED)


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestSmokeMoveLive(unittest.TestCase):
    def test_smoke_move_entrypoint(self) -> None:
        session = McpSession()
        try:
            session.initialize()
            code = smoke_move.run(session)
        finally:
            session.close()
        self.assertEqual(code, smoke_move.EXIT_OK, smoke_move.REASON.get(code, code))


if __name__ == "__main__":
    unittest.main()
