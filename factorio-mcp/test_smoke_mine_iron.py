#!/usr/bin/env python3
"""Offline (+ optional live) tests for the #8 mine-iron vertical smoke."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any

import smoke_mine_iron as smoke
from mcp_test_support import McpSession


def _pong() -> dict[str, Any]:
    from mcp_actions import ping_success_payload

    text = json.dumps(ping_success_payload(), separators=(",", ":"))
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _ok_json(obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "result": {
            "content": [{"type": "text", "text": json.dumps(obj)}],
            "isError": False,
        }
    }


def _err(text: str) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": text}], "isError": True}}


def _ok_observe(x: float, y: float, resources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    res = resources or []
    body: dict[str, Any] = {
        "ok": True,
        "center": {"x": x, "y": y},
        "radius": smoke.OBSERVE_RADIUS,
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


def _patch(x: float, y: float) -> Any:
    return type("Patch", (), {"position": type("Pos", (), {"x": x, "y": y})()})()


def _slot_inv(distinct: int = 0) -> dict[str, Any]:
    """New-shape get_state.agent.inventory slot summary (#810)."""
    return {"slots": 80, "free_slots": 80 - distinct, "distinct": distinct}


def _iron_inv(count: int) -> dict[str, Any]:
    # #810: get_state.agent.inventory is a compact slot summary (no item rows).
    return {
        "tick": 50,
        "agent": {
            "mining": None,
            "moving": None,
            "inventory": _slot_inv(1 if count else 0),
        },
    }


def _inv_ok(count: int) -> dict[str, Any]:
    """get_inventory envelope: character main holds ``count`` iron-ore."""
    items = [{"name": "iron-ore", "count": count}] if count else []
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


class FakeSession:
    """Records tools/call names+args and returns scripted envelopes."""

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script = list(script)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def request(self, method: str, params: dict | None = None) -> dict:
        assert method == "tools/call" and params is not None
        name, arguments = params["name"], params.get("arguments") or {}
        self.calls.append((name, arguments))
        if not self.script:
            raise AssertionError(f"unexpected call {name} {arguments}")
        return self.script.pop(0)


class TestSmokeMineIronOffline(unittest.TestCase):
    def test_sequence_filters_iron_and_mines_with_name(self) -> None:
        """observe → nearest iron-ore → mine(name=iron-ore, move, duration) → get_state."""
        resources = [
            {"name": "stone", "position": {"x": 1.0, "y": 0.0}, "amount": 999},
            {"name": "iron-ore", "position": {"x": 10.0, "y": 2.0}, "amount": 50},
        ]
        session = FakeSession(
            [
                _pong(),
                _ok_json({"tick": 100, "agent": {"inventory": _slot_inv()}}),
                _inv_ok(0),
                _ok_observe(0, 0, resources),
                _ok_json({"ok": True, "status": "moving"}),
                _ok_json(_iron_inv(1)),
                _inv_ok(1),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertEqual(summary["iron"], 1)
        names = [c[0] for c in session.calls]
        self.assertEqual(
            names,
            ["ping", "get_state", "get_inventory", "observe", "mine",
             "get_state", "get_inventory"],
        )
        self.assertEqual(names.count("observe"), 1)
        mine_args = session.calls[4][1]
        self.assertEqual(mine_args["name"], "iron-ore")
        self.assertEqual(mine_args["x"], 10.0)
        self.assertEqual(mine_args["duration"], smoke.MINE_DURATION)
        self.assertEqual(mine_args["move"], smoke.approach_move((0.0, 0.0), _patch(10.0, 2.0)))
        self.assertNotIn("amount", mine_args)
        self.assertNotIn("teleport", mine_args)

    def test_no_iron_nearby_after_grid(self) -> None:
        script: list[dict[str, Any]] = [
            _pong(),
            _ok_json({"tick": 1, "agent": {"inventory": _slot_inv()}}),
            _inv_ok(0),
        ]
        for x, y in smoke.OBSERVE_CENTERS:
            script.append(
                _ok_observe(
                    x,
                    y,
                    [{"name": "coal", "position": {"x": x + 1, "y": y}, "amount": 10}],
                )
            )
        session = FakeSession(script)
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_NO_IRON_NEARBY)
        self.assertEqual(summary["status"], "no iron nearby")
        self.assertEqual(len([c for c in session.calls if c[0] == "observe"]), len(smoke.OBSERVE_CENTERS))
        self.assertEqual([c for c in session.calls if c[0] == "mine"], [])

    def test_mine_refused(self) -> None:
        iron = {"name": "iron-ore", "position": {"x": 5.0, "y": 5.0}, "amount": 20}
        session = FakeSession(
            [
                _pong(),
                _ok_json({"tick": 2, "agent": {"inventory": _slot_inv()}}),
                _inv_ok(0),
                _ok_observe(0, 0, [iron]),
                _err("out of range"),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_MINE_REFUSED)
        self.assertEqual(summary["reason"], "out of range")
        self.assertEqual(session.calls[-1][1]["name"], "iron-ore")

    def test_does_not_select_non_iron(self) -> None:
        """Coal-only observe continues; mine uses iron-ore from a later center."""
        session = FakeSession(
            [
                _pong(),
                _ok_json({"tick": 3, "agent": {"inventory": _slot_inv()}}),
                _inv_ok(0),
                _ok_observe(0, 0, [{"name": "coal", "position": {"x": 1.0, "y": 0.0}, "amount": 99}]),
                _ok_observe(
                    96,
                    0,
                    [{"name": "iron-ore", "position": {"x": 100.0, "y": 0.0}, "amount": 40}],
                ),
                _ok_json({"ok": True, "status": "mining"}),
                _ok_json(_iron_inv(2)),
                _inv_ok(2),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertEqual(len([c for c in session.calls if c[0] == "observe"]), 2)
        mine_args = next(c[1] for c in session.calls if c[0] == "mine")
        self.assertEqual(mine_args["name"], "iron-ore")
        self.assertEqual(mine_args["move"], smoke.approach_move((0.0, 0.0), _patch(100.0, 0.0)))
        self.assertEqual(summary["patch"]["name"], "iron-ore")

    def test_approach_move_standoff(self) -> None:
        move = smoke.approach_move((0.0, 0.0), _patch(30.0, -40.0))
        dist = (move["x"] ** 2 + move["y"] ** 2) ** 0.5
        self.assertAlmostEqual((30.0**2 + 40.0**2) ** 0.5 - dist, smoke.APPROACH_STANDOFF, places=5)

    def test_no_iron_gained_surfaces_last_error(self) -> None:
        """#319 regression shape: mine ok then last_error=no resource, inventory flat."""
        iron = {"name": "iron-ore", "position": {"x": 5.0, "y": 5.0}, "amount": 20}
        session = FakeSession(
            [
                _pong(),
                _ok_json({"tick": 2, "agent": {"inventory": _slot_inv()}}),
                _inv_ok(0),
                _ok_observe(0, 0, [iron]),
                _ok_json({"ok": True, "status": "mining"}),
                _ok_json(
                    {
                        "tick": 50,
                        "agent": {
                            "mining": None,
                            "moving": None,
                            "inventory": _slot_inv(),
                            "last_error": "no resource",
                        },
                    }
                ),
                _inv_ok(0),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_NO_IRON_GAINED)
        self.assertEqual(summary["last_error"], "no resource")
        self.assertEqual(summary["reason"], "no resource")


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestSmokeMineIronLive(unittest.TestCase):
    def test_mines_iron_via_mcp(self) -> None:
        """Live vertical: require iron-ore in inventory after MCP sequence (not any-resource)."""
        session = McpSession()
        try:
            session.initialize()
            session.notify("notifications/initialized")
            code, summary = smoke.run_vertical(session)
            print(f"\n[live-iron] exit={code} summary={json.dumps(summary, sort_keys=True)}")
            self.assertEqual(code, smoke.EXIT_OK, f"expected iron gained via MCP; got {code} {summary}")
            self.assertGreaterEqual(summary.get("iron", 0), 1)
            self.assertEqual(summary.get("patch", {}).get("name"), "iron-ore")
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
