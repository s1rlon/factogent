#!/usr/bin/env python3
"""Offline (+ optional live) tests for the #12 goal/critic smoke."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any
from unittest.mock import MagicMock

import smoke_goal_critic as smoke
from mcp_test_support import McpSession


def _pong() -> dict[str, Any]:
    from mcp_actions import ping_success_payload

    text = json.dumps(ping_success_payload(), separators=(",", ":"))
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _ok(obj: Any) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": json.dumps(obj)}], "isError": False}}


def _inventory(**counts: int) -> dict[str, Any]:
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


def _observe(*, entities: list | None = None, resources: list | None = None) -> dict[str, Any]:
    ents, res = entities or [], resources or []
    return {
        "ok": True,
        "center": {"x": 0, "y": 0},
        "radius": smoke.OBSERVE_RADIUS,
        "matched": len(ents),
        "offset": 0,
        "returned": len(ents),
        "has_more": False,
        "entities": ents,
        "resource_matched": len(res),
        "resource_offset": 0,
        "resource_returned": len(res),
        "resource_has_more": False,
        "resources": res,
    }


def _machines() -> list[dict[str, Any]]:
    return [
        {"name": "burner-mining-drill", "force": "player", "ghost": False},
        {"name": "stone-furnace", "force": "player", "ghost": False},
    ]


def _lab_entities() -> list[dict[str, Any]]:
    return _machines() + [{"name": "lab", "force": "player", "ghost": False, "status": "working"}]


def _automated_red_science_entities() -> list[dict[str, Any]]:
    return _lab_entities() + [
        {"name": "assembling-machine-1", "force": "player", "ghost": False, "status": "working"},
        {"name": "offshore-pump", "force": "player", "ghost": False},
        {
            "name": "boiler",
            "force": "player",
            "ghost": False,
            "status": "working",
            "fluidboxes": [{"name": "steam", "amount": 100.0}],
        },
        {"name": "steam-engine", "force": "player", "ghost": False, "status": "working"},
        {"name": "small-electric-pole", "force": "player", "ghost": False},
        {"name": "inserter", "force": "player", "ghost": False},
        {"name": "transport-belt", "force": "player", "ghost": False},
    ]


def _research_done() -> dict[str, Any]:
    return {
        "ok": True,
        "current_research": None,
        "research_progress": 0,
        "matched": 1,
        "technologies": [{"name": "automation", "researched": True}],
    }


def _green_window() -> list[dict[str, Any]]:
    """Synthetic ≥60 s window that passes logistic-science-automated (#687)."""
    tech = {
        "ok": True,
        "current_research": "steel-processing",
        "research_progress": 0.2,
        "technologies": [
            {
                "name": "steel-processing",
                "researched": False,
                "current": True,
                "science_cost": {
                    "ingredients": [
                        {"name": "automation-science-pack", "amount": 1},
                        {"name": "logistic-science-pack", "amount": 1},
                    ]
                },
            }
        ],
    }
    samples: list[dict[str, Any]] = []
    for i, t in enumerate((1000.0, 1020.0, 1040.0, 1060.0)):
        samples.append(
            {
                "t": t,
                "observe": _observe(
                    entities=[
                        {
                            "name": "lab",
                            "force": "player",
                            "ghost": False,
                            "status": "working",
                            "position": {"x": 0.5, "y": 0.5},
                        }
                    ]
                ),
                "entity_inventories": {
                    "lab": {
                        "position": {"x": 0.5, "y": 0.5},
                        "unit_number": 7,
                        "inventories": {
                            "output": {
                                "items": [
                                    {
                                        "name": "logistic-science-pack",
                                        "count": 2,
                                    }
                                ]
                            }
                        },
                    }
                },
                "research": tech,
                "flow_output": {"logistic-science-pack": 5 + i},
            }
        )
    return samples


class TestSmokeGoalCriticOffline(unittest.TestCase):
    def test_evaluate_ordered_pass(self) -> None:
        rows = smoke.evaluate_ordered(
            {
                "state": {"agent": {"position": {"x": 0, "y": 0}}},
                "inventory": _inventory(
                    **{
                        "iron-ore": 1,
                        "iron-plate": 2,
                        "copper-ore": 1,
                        "copper-plate": 1,
                        "automation-science-pack": 1,
                        "assembling-machine-1": 1,
                    }
                ),
                "observe": _observe(
                    entities=_automated_red_science_entities()
                    + [
                        {"name": "pumpjack", "force": "player", "status": "working"},
                        {
                            "name": "oil-refinery",
                            "force": "player",
                            "status": "working",
                            "fluidboxes": [{"name": "petroleum-gas", "amount": 50.0}],
                        },
                        {"name": "chemical-plant", "force": "player", "status": "working"},
                        {"name": "stone-wall", "force": "player"},
                        {"name": "gun-turret", "force": "player"},
                        {"name": "roboport", "force": "player", "status": "normal"},
                        {"name": "construction-robot", "force": "player"},
                        {"name": "rocket-silo", "force": "player", "status": "working"},
                        {"name": "space-platform-hub", "force": "player"},
                    ],
                    resources=[
                        {"name": "iron-ore", "amount": 10},
                        {"name": "copper-ore", "amount": 10},
                    ],
                ),
                "entity_inventories": {
                    "lab": {
                        "inventories": {
                            "input": {
                                "items": [
                                    {"name": "logistic-science-pack", "count": 2},
                                    {"name": "chemical-science-pack", "count": 2},
                                    {"name": "space-science-pack", "count": 2},
                                ]
                            }
                        }
                    },
                    "stone-furnace": {
                        "inventories": {"output": {"items": [{"name": "steel-plate", "count": 4}]}}
                    },
                },
                "research": _research_done(),
                "samples": _green_window(),
            }
        )
        self.assertEqual(len(rows), 21)
        self.assertTrue(all(r["ok"] for r in rows))
        self.assertEqual(rows[-1]["check"], "space-science-online")

    def test_evaluate_stops_on_first_fail(self) -> None:
        rows = smoke.evaluate_ordered({"state": {"tick": 1}, "inventory": _inventory(), "observe": _observe()})
        self.assertEqual(rows, [{"ok": False, "check": "agent-alive", "detail": {"has_agent": False}}])

    def test_run_vertical_ok_and_no_plates(self) -> None:
        session = MagicMock()
        ok_script = [
            _pong(),
            _ok({"tick": 1, "agent": {"position": {"x": 0, "y": 0}}}),
            _ok(
                _inventory(
                    **{
                        "iron-ore": 2,
                        "iron-plate": 1,
                        "copper-ore": 1,
                        "copper-plate": 1,
                        "automation-science-pack": 1,
                        "assembling-machine-1": 1,
                    }
                )
            ),
            _ok(_research_done()),
            _ok(
                _observe(
                    entities=_automated_red_science_entities(),
                    resources=[
                        {"name": "iron-ore", "amount": 100},
                        {"name": "copper-ore", "amount": 50},
                    ],
                )
            ),
            _ok(
                {
                    "ok": True,
                    "counts": {
                        "burner-mining-drill": 1,
                        "stone-furnace": 1,
                        "lab": 1,
                        "assembling-machine-1": 1,
                        "offshore-pump": 1,
                        "boiler": 1,
                        "steam-engine": 1,
                        "small-electric-pole": 1,
                        "inserter": 1,
                        "transport-belt": 1,
                    },
                }
            ),
        ]
        fail_script = [
            _pong(),
            _ok({"tick": 1, "agent": {"position": {"x": 0, "y": 0}}}),
            _ok(_inventory(**{"iron-ore": 5})),
            _ok(_research_done()),
            _ok(_observe(entities=_machines(), resources=[{"name": "iron-ore", "amount": 1}])),
            _ok({"ok": True, "counts": {"burner-mining-drill": 1, "stone-furnace": 1}}),
        ]

        def play(script: list) -> None:
            session.request.side_effect = lambda method, params=None: script.pop(0)

        play(ok_script)
        code, summary = smoke.run_vertical(session)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertEqual(len(summary["checks"]), 14)
        self.assertEqual(summary["checks"][-1]["check"], "red-science-automated")

        play(fail_script)
        code, summary = smoke.run_vertical(session)
        self.assertEqual(code, smoke.EXIT_MILESTONE_FAILED)
        self.assertEqual(summary["failed"]["check"], "iron-plates-held")


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "FACTOGENT_LIVE!=1")
class TestSmokeGoalCriticLive(unittest.TestCase):
    def test_live_smoke(self) -> None:
        session = McpSession()
        try:
            session.initialize()
            session.notify("notifications/initialized")
            code, summary = smoke.run_vertical(session)
        finally:
            session.close()
        self.assertIn(code, (smoke.EXIT_OK, smoke.EXIT_MILESTONE_FAILED), msg=summary)
        self.assertIn("checks", summary)


if __name__ == "__main__":
    unittest.main()
