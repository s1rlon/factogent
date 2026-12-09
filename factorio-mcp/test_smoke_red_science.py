#!/usr/bin/env python3
"""Offline (+ optional live) tests for the #13 red-science smoke."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any

import smoke_mine_iron as iron
import smoke_red_science as smoke
from mcp_test_support import McpSession


def _pong() -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": "pong"}], "isError": False}}


def _ok(obj: Any) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": obj if isinstance(obj, str) else json.dumps(obj)}], "isError": False}}


def _main(**counts: int) -> dict[str, Any]:
    items = [{"name": n, "count": c} for n, c in counts.items() if c]
    empty = {"items": [], "distinct": 0, "count": 0}
    return {
        "ok": True,
        "inventories": {
            "main": {"items": items, "distinct": len(items), "count": sum(counts.values())},
            "guns": empty,
            "ammo": empty,
            "armor": empty,
            "trash": empty,
        },
    }


def _queue(size: int = 0) -> dict[str, Any]:
    return {"ok": True, "entries": size, "size": size, "progress": 0, "total_count": size, "items": []}


class FakeSession:
    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script, self.calls = list(script), []

    def request(self, method: str, params: dict | None = None) -> dict:
        assert method == "tools/call" and params is not None
        self.calls.append((params["name"], params.get("arguments") or {}))
        if not self.script:
            raise AssertionError(f"unexpected {params}")
        return self.script.pop(0)


class TestSmokeRedScienceOffline(unittest.TestCase):
    def test_plates_to_pack_craft_sequence(self) -> None:
        before = _main(**{"iron-plate": 2, "copper-plate": 1})
        after_gear = _main(**{"copper-plate": 1, "iron-gear-wheel": 1})
        after_pack = _main(**{"automation-science-pack": 1})
        session = FakeSession(
            [
                _pong(),
                _ok(before),
                _ok(before),
                _ok(before),
                _ok({"ok": True, "recipe": "iron-gear-wheel", "queued": 1}),
                _ok(_queue(1)),
                _ok(after_gear),
                _ok(after_gear),
                _ok({"ok": True, "recipe": "automation-science-pack", "queued": 1}),
                _ok(_queue(1)),
                _ok(after_pack),
                _ok(after_pack),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertGreaterEqual(summary.get("packs", 0), 1)
        self.assertTrue(summary.get("critic", {}).get("ok"))
        self.assertEqual(
            [c[1]["recipe"] for c in session.calls if c[0] == "craft"],
            ["iron-gear-wheel", "automation-science-pack"],
        )
        self.assertTrue(any(c[0] == "get_craft_queue" for c in session.calls))

    def test_no_copper_nearby(self) -> None:
        starters = _main(**{"iron-plate": 2, "wood": 1})
        script: list[dict[str, Any]] = [_pong(), _ok(starters), _ok(starters)]
        empty_obs = {
            "ok": True,
            "center": {"x": 0, "y": 0},
            "radius": iron.OBSERVE_RADIUS,
            "matched": 0,
            "offset": 0,
            "returned": 0,
            "has_more": False,
            "entities": [],
            "resource_matched": 0,
            "resource_offset": 0,
            "resource_returned": 0,
            "resource_has_more": False,
            "resources": [],
        }
        script.extend(_ok(empty_obs) for _ in iron.OBSERVE_CENTERS)
        session = FakeSession(script)
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_NO_COPPER_NEARBY)
        self.assertFalse(any(c[0] == "craft" for c in session.calls))

    def test_already_has_pack(self) -> None:
        held = _main(**{"iron-plate": 2, "copper-plate": 1, "automation-science-pack": 1})
        session = FakeSession([_pong(), _ok(held), _ok(held), _ok(held)])
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertEqual(summary["packs"], 1)
        self.assertFalse(any(c[0] == "craft" for c in session.calls))


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "FACTOGENT_LIVE!=1")
class TestSmokeRedScienceLive(unittest.TestCase):
    def test_live_smoke(self) -> None:
        session = McpSession()
        try:
            session.initialize()
            session.notify("notifications/initialized")
            code, summary = smoke.run_vertical(session)
            print(f"\n[live-red-science] exit={code} summary={json.dumps(summary, sort_keys=True)}")
        finally:
            session.close()
        self.assertIn(code, (smoke.EXIT_OK, smoke.EXIT_NO_COPPER_NEARBY, smoke.EXIT_MISSING_ITEMS), msg=summary)


if __name__ == "__main__":
    unittest.main()
