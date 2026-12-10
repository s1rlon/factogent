#!/usr/bin/env python3
"""Offline sequence tests for the #252/#261 lab-research smoke.

Live entrypoint is ``FACTOGENT_LIVE=1 python3 factorio-mcp/smoke_lab_research.py``
(with ``live_bootstrap_lab_research`` / ``live_ensure_power``) — this file has no
Live unittest class.
"""

from __future__ import annotations

import json
import unittest
from typing import Any

import smoke_lab_research as smoke


def _pong() -> dict[str, Any]:
    from mcp_actions import ping_success_payload

    return {"result": {"content": [{"type": "text", "text": json.dumps(ping_success_payload())}], "isError": False}}


def _ok(obj: Any) -> dict[str, Any]:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _err(msg: str) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": msg}], "isError": True}}


def _state(x: float = 0.0, y: float = 0.0) -> dict[str, Any]:
    return {"tick": 1, "agent": {"position": {"x": x, "y": y}}}


def _lab_obs(x: float = 2.0, y: float = 0.0) -> dict[str, Any]:
    return {
        "ok": True,
        "entities": [{"name": "lab", "force": "player", "ghost": False, "position": {"x": x, "y": y}}],
        "resources": [],
        "matched": 1,
        "has_more": False,
    }


def _research(*, researched: bool = False, current: str | None = None) -> dict:
    return {
        "ok": True,
        "current_research": current,
        "research_progress": 1.0 if researched else 0.0,
        "matched": 1,
        "technologies": [{"name": "automation", "researched": researched, "current": current == "automation"}],
    }


class FakeSession:
    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script, self.calls = list(script), []

    def request(self, method: str, params: dict | None = None) -> dict:
        assert method == "tools/call" and params is not None
        self.calls.append((params["name"], params.get("arguments") or {}))
        if not self.script:
            raise AssertionError(f"unexpected {params}")
        return self.script.pop(0)


class TestSmokeLabResearchOffline(unittest.TestCase):
    def test_place_feed_set_verify(self) -> None:
        script = [
            _pong(),
            _ok(_state()),
            _ok({"ok": True, "entities": [], "matched": 0, "has_more": False, "resources": []}),
            _ok(_state()),
            _ok({"ok": True}),
            _ok(_state()),
            _ok({"ok": True, "name": "lab", "position": {"x": 2, "y": 0}}),
            _ok(_lab_obs()),
            _ok({"ok": True}),
            _ok(_state(2, 0)),
            _ok({"ok": True, "item": "automation-science-pack", "count": 10, "inventory": "input"}),
            _ok(_research()),
            _ok({"ok": True, "name": "automation", "queued": True}),
            _ok(_research(researched=True)),
        ]
        session = FakeSession(script)
        fixture: list[bool] = []
        powered: list[bool] = []
        code, summary = smoke.run_vertical(
            session,
            sleep_fn=lambda _s: None,
            ensure_fixture=lambda _s: fixture.append(True),
            ensure_power=lambda _s: powered.append(True),
        )
        self.assertEqual(code, smoke.EXIT_OK, summary)
        self.assertTrue(summary["automation_researched"]["ok"])
        self.assertEqual(fixture, [True])
        self.assertEqual(powered, [True])
        self.assertEqual(summary.get("fixture"), "ensured")
        self.assertEqual(summary.get("power"), "ensured")
        names = {c[0] for c in session.calls}
        self.assertTrue({"place", "insert", "set_research"} <= names)

    def test_place_refused(self) -> None:
        script: list[dict[str, Any]] = [
            _pong(),
            _ok(_state()),
            _ok({"ok": True, "entities": [], "matched": 0, "has_more": False, "resources": []}),
            _ok(_state()),
        ]
        for _ in smoke.LAB_OFFSETS:
            script.extend([_ok({"ok": True}), _ok(_state()), _err("missing items")])
        code, summary = smoke.run_vertical(FakeSession(script), sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_PLACE, summary)

    def test_already_researched_via_set_error(self) -> None:
        script = [
            _pong(),
            _ok(_state()),
            _ok(_lab_obs()),
            _ok(_lab_obs()),
            _ok({"ok": True}),
            _ok(_state(2, 0)),
            _ok({"ok": True, "item": "automation-science-pack", "count": 10, "inventory": "input"}),
            _ok(_research(researched=True)),
            _err("cannot research"),
            _ok(_research(researched=True)),
        ]
        code, summary = smoke.run_vertical(FakeSession(script), sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK, summary)


if __name__ == "__main__":
    unittest.main()
