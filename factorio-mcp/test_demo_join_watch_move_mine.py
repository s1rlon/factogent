#!/usr/bin/env python3
"""Offline sequence tests for the #93 join-and-watch move+mine demo."""

from __future__ import annotations

import json
import unittest
from typing import Any
from unittest import mock

import demo_join_watch_move_mine as demo
import smoke_mine_iron as mine_smoke
from mcp_actions import ping_success_payload


def _ok(text: str) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _ok_json(obj: dict[str, Any]) -> dict[str, Any]:
    return _ok(json.dumps(obj))


def _pong() -> dict[str, Any]:
    return _ok(json.dumps(ping_success_payload(), separators=(",", ":")))


def _agent(x: float, y: float, *, moving: Any = None) -> dict[str, Any]:
    # #810: demo held-item reads go through get_inventory (_inv_ok), not
    # get_state.agent.inventory (compact slot summary).
    return {
        "tick": 10,
        "agent": {
            "position": {"x": x, "y": y},
            "moving": moving,
            "mining": None,
        },
    }


def _inv_ok(count: int, ore: str = "iron-ore") -> dict[str, Any]:
    """get_inventory envelope: character main holds ``count`` of ``ore``."""
    items = [{"name": ore, "count": count}] if count else []
    return _ok_json(
        {
            "ok": True,
            "inventories": {
                "main": {
                    "slots": 80,
                    "free_slots": 80 - len(items),
                    "distinct": len(items),
                    "count": count,
                    "items": items,
                }
            },
        }
    )


def _observe(resources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    res = resources or []
    body: dict[str, Any] = {
        "ok": True,
        "center": {"x": 0, "y": 0},
        "radius": mine_smoke.OBSERVE_RADIUS,
        "matched": 0,
        "offset": 0,
        "returned": 0,
        "has_more": False,
        "entities": [],
        "resource_matched": len(res),
        "resource_offset": 0,
        "resource_returned": len(res),
        "resource_has_more": False,
        "resources": res,
    }
    return _ok_json(body)


class FakeSession:
    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = list(script)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def request(self, method: str, params: dict | None = None) -> dict:
        assert method == "tools/call" and params is not None
        self.calls.append((params["name"], params.get("arguments") or {}))
        if not self.script:
            raise AssertionError(f"unexpected {params}")
        return self.script.pop(0)


def _explore_ok() -> list[dict[str, Any]]:
    dx, dy = demo.EXPLORE_OFFSET
    return [
        _ok_json(_agent(0.0, 0.0)),
        _ok_json({"ok": True, "status": "moving", "move": {"x": dx, "y": dy}}),
        _ok_json(_agent(dx / 2, dy / 2, moving={"moving": True})),
        _ok_json(_agent(dx, dy, moving=None)),
    ]


class TestDemoJoinWatchOffline(unittest.TestCase):
    def test_sequence_move_then_mine_iron(self) -> None:
        iron = {"name": "iron-ore", "position": {"x": 10.0, "y": 2.0}, "amount": 40}
        script = [_pong(), *_explore_ok()]
        script.append(_ok_json(_agent(4.0, 0.0)))
        script.append(_observe([iron]))
        script.append(_inv_ok(0))
        script.append(_ok_json({"ok": True, "status": "moving"}))
        script.append(_ok_json(_agent(10.0, 2.0)))
        script.append(_inv_ok(1))
        script.append(_inv_ok(1))
        session = FakeSession(script)
        with mock.patch.object(demo.time, "sleep", return_value=None):
            code, summary = demo.run_loop(session, loops=1, sleep_fn=lambda _s: None)
        self.assertEqual(code, demo.EXIT_OK)
        self.assertEqual(summary["status"], "ok")
        names = [c[0] for c in session.calls]
        self.assertEqual(names[0], "ping")
        self.assertIn("move", names)
        self.assertIn("mine", names)
        mine_args = next(c[1] for c in session.calls if c[0] == "mine")
        self.assertEqual(mine_args["name"], "iron-ore")
        self.assertEqual(mine_args["duration"], demo.MINE_DURATION)

    def test_barren_map_fallback_after_watchable_move(self) -> None:
        script = [_pong(), *_explore_ok(), _ok_json(_agent(4.0, 0.0))]
        for _ore in demo.ORE_PREF:
            for _x, _y in mine_smoke.OBSERVE_CENTERS:
                script.append(_observe([]))
        session = FakeSession(script)
        with mock.patch.object(demo.time, "sleep", return_value=None):
            code, summary = demo.run_loop(session, loops=1, sleep_fn=lambda _s: None)
        self.assertEqual(code, demo.EXIT_BARREN_FALLBACK)
        self.assertEqual(summary["status"], "barren-map fallback")
        self.assertTrue(summary["loops"][0]["move"]["ok"])
        self.assertEqual(summary["loops"][0]["mine"]["status"], "no_ore_nearby")
        self.assertEqual([c for c in session.calls if c[0] == "mine"], [])

    def test_move_failure_short_circuits(self) -> None:
        session = FakeSession(
            [
                _pong(),
                _ok_json(_agent(0.0, 0.0)),
                {"result": {"content": [{"type": "text", "text": "bad arguments"}], "isError": True}},
            ]
        )
        code, summary = demo.run_loop(session, loops=1, sleep_fn=lambda _s: None)
        self.assertEqual(code, demo.EXIT_MOVE_FAILED)
        self.assertEqual(summary["status"], "move failed")
        self.assertEqual([c[0] for c in session.calls if c[0] == "mine"], [])


if __name__ == "__main__":
    unittest.main()
