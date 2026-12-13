#!/usr/bin/env python3
"""Offline tests for the #290 assembler craft+place smoke."""

from __future__ import annotations

import json
import unittest
from typing import Any

import smoke_assembler_place as smoke


def _pong() -> dict[str, Any]:
    from mcp_actions import ping_success_payload

    return {
        "result": {
            "content": [{"type": "text", "text": json.dumps(ping_success_payload())}],
            "isError": False,
        }
    }


def _ok(obj: Any) -> dict[str, Any]:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _err(msg: str) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": msg}], "isError": True}}


def _state(x: float = 0.0, y: float = 0.0) -> dict[str, Any]:
    return {"tick": 1, "agent": {"position": {"x": x, "y": y}}}


def _inv(**counts: int) -> dict[str, Any]:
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


def _asm_obs(x: float = 4.0, y: float = 0.0) -> dict[str, Any]:
    return {
        "ok": True,
        "entities": [
            {
                "name": "assembling-machine-1",
                "force": "player",
                "ghost": False,
                "position": {"x": x, "y": y},
            }
        ],
        "resources": [],
        "matched": 1,
        "has_more": False,
    }


def _happy_script() -> list[dict[str, Any]]:
    # place @ (4,0); stand clear @ (1,0) — never on the 3×3 tile (#309)
    stand_x, stand_y = smoke.stand_clear_of_place(4.0, 0.0)
    return [
        _pong(),
        _ok({"ok": True, "name": "assembling-machine-1", "unlocked": True, "matched": 1}),
        _ok(_inv()),
        _ok({"ok": True}),
        _ok(_inv(**{"assembling-machine-1": 2})),
        _ok(_inv(**{"assembling-machine-1": 2})),
        _ok(_state()),
        _ok({"ok": True, "entities": [], "matched": 0, "has_more": False, "resources": []}),
        _ok(_state()),
        _ok({"ok": True}),
        _ok(_state(stand_x, stand_y)),
        _ok({"ok": True, "name": "assembling-machine-1", "position": {"x": 4, "y": 0}}),
        _ok(_asm_obs()),
        _ok({"ok": True, "counts": {"assembling-machine-1": 1}}),
    ]


class FakeSession:
    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.script, self.calls = list(script), []

    def request(self, method: str, params: dict | None = None) -> dict:
        assert method == "tools/call" and params is not None
        self.calls.append((params["name"], params.get("arguments") or {}))
        if not self.script:
            raise AssertionError(f"unexpected {params}")
        return self.script.pop(0)


class TestSmokeAssemblerPlaceOffline(unittest.TestCase):
    def test_craft_place_verify(self) -> None:
        session = FakeSession(_happy_script())
        unlocked: list[bool] = []
        code, summary = smoke.run_vertical(
            session,
            sleep_fn=lambda _s: None,
            ensure_automation=lambda _s: unlocked.append(True),
            craft_count=2,
        )
        self.assertEqual(code, smoke.EXIT_OK, summary)
        self.assertEqual(unlocked, [True])
        self.assertEqual(summary["bootstrap"], "test-only-tech-unlock")
        self.assertEqual(summary["map_gen_seed"], 1111111111)
        self.assertTrue(summary["assembling_machine_held"]["ok"])
        self.assertTrue(summary["assembling_machine_placed"]["ok"])
        names = {c[0] for c in session.calls}
        self.assertTrue({"craft", "place", "get_item"} <= names)
        self.assertNotIn("set_recipe", names)
        move_args = [args for name, args in session.calls if name == "move"]
        place_args = [args for name, args in session.calls if name == "place"]
        self.assertEqual(len(place_args), 1)
        self.assertEqual(place_args[0].get("x"), 4)
        self.assertEqual(place_args[0].get("y"), 0)
        self.assertEqual(len(move_args), 1)
        self.assertEqual(
            (move_args[0].get("x"), move_args[0].get("y")),
            smoke.stand_clear_of_place(4.0, 0.0),
        )
        self.assertNotEqual(
            (move_args[0].get("x"), move_args[0].get("y")),
            (place_args[0].get("x"), place_args[0].get("y")),
        )

    def test_stand_clear_outside_footprint(self) -> None:
        sx, sy = smoke.stand_clear_of_place(24.0, 20.0)
        self.assertEqual((sx, sy), (21.0, 20.0))
        self.assertGreaterEqual(abs(sx - 24.0), smoke.PLACE_STAND_CLEAR)

    def test_craft_refused(self) -> None:
        script = [
            _pong(),
            _ok({"ok": True, "name": "assembling-machine-1", "unlocked": False, "matched": 1}),
            _ok(_inv()),
            _err("recipe locked"),
        ]
        code, summary = smoke.run_vertical(FakeSession(script), sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_CRAFT, summary)

    def test_place_refused(self) -> None:
        script: list[dict[str, Any]] = [
            _pong(),
            _ok({"ok": True, "name": "assembling-machine-1", "unlocked": True, "matched": 1}),
            _ok(_inv()),
            _ok({"ok": True}),
            _ok(_inv(**{"assembling-machine-1": 1})),
            _ok(_inv(**{"assembling-machine-1": 1})),
            _ok(_state()),
            _ok({"ok": True, "entities": [], "matched": 0, "has_more": False, "resources": []}),
            _ok(_state()),
        ]
        for _ in smoke.PLACE_OFFSETS:
            script.extend([_ok({"ok": True}), _ok(_state()), _err("cannot place")])
        code, summary = smoke.run_vertical(
            FakeSession(script), sleep_fn=lambda _s: None, craft_count=1
        )
        self.assertEqual(code, smoke.EXIT_PLACE, summary)


if __name__ == "__main__":
    unittest.main()
