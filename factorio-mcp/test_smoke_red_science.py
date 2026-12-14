#!/usr/bin/env python3
"""Offline (+ optional live) tests for the #13/#227 red-science smoke."""

from __future__ import annotations

import json
import os
import unittest
from typing import Any

import smoke_mine_iron as iron
import smoke_red_science as smoke
from mcp_test_support import McpSession


def _pong() -> dict[str, Any]:
    from mcp_actions import ping_success_payload

    text = json.dumps(ping_success_payload(), separators=(",", ":"))
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _ok(obj: Any) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": obj if isinstance(obj, str) else json.dumps(obj)}], "isError": False}}


def _err(msg: str) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": msg}], "isError": True}}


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


def _plates(**extra: int) -> dict[str, Any]:
    base = {"iron-plate": smoke.MIN_IRON, "copper-plate": smoke.MIN_COPPER}
    base.update(extra)
    return _main(**base)


def _ensure_craft(before: dict[str, Any], recipe: str, after: dict[str, Any], count: int) -> list[dict[str, Any]]:
    """inventory (ensure) + inventory (craft_and_wait before) + craft + queue + after."""
    return [
        _ok(before),
        _ok(before),
        _ok({"ok": True, "recipe": recipe, "queued": count}),
        _ok(_queue(1)),
        _ok(after),
    ]


class TestSmokeRedScienceOffline(unittest.TestCase):
    def test_unlock_lab_then_pack(self) -> None:
        """2.1 path: pack locked → craft lab unlock chain → pack succeeds."""
        plates = _plates()
        after_cable = _plates(**{"copper-cable": 30})
        after_circuit = _plates(**{"electronic-circuit": 10})
        after_gear = _plates(**{"electronic-circuit": 10, "iron-gear-wheel": 14})
        after_belt = _plates(
            **{"electronic-circuit": 10, "iron-gear-wheel": 14, "transport-belt": 4}
        )
        after_lab = _plates(**{"lab": 1})
        after_pack = _main(**{"automation-science-pack": 1, "lab": 1})
        script: list[dict[str, Any]] = [
            _pong(),
            _ok(plates),
            _ok(plates),
            # craft_pack: before inventory + locked
            _ok(plates),
            _err("recipe locked"),
        ]
        script.extend(_ensure_craft(plates, "copper-cable", after_cable, 30))
        script.extend(_ensure_craft(after_cable, "electronic-circuit", after_circuit, 10))
        script.extend(_ensure_craft(after_circuit, "iron-gear-wheel", after_gear, 14))
        script.extend(_ensure_craft(after_gear, "transport-belt", after_belt, 4))
        # lab: craft_and_wait only (ensure_at_least skipped; items already from belt)
        script.extend(
            [
                _ok(after_belt),
                _ok({"ok": True, "recipe": "lab", "queued": 1}),
                _ok(_queue(1)),
                _ok(after_lab),
                # pack retry via craft_and_wait
                _ok(after_lab),
                _ok({"ok": True, "recipe": "automation-science-pack", "queued": 1}),
                _ok(_queue(1)),
                _ok(after_pack),
                _ok(after_pack),
            ]
        )
        session = FakeSession(script)
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK, summary)
        self.assertGreaterEqual(summary.get("packs", 0), 1)
        self.assertEqual(summary.get("pack_path"), "unlock-lab")
        self.assertTrue(summary.get("critic", {}).get("ok"))
        crafts = [c[1]["recipe"] for c in session.calls if c[0] == "craft"]
        self.assertEqual(crafts[0], "automation-science-pack")
        self.assertIn("lab", crafts)
        self.assertEqual(crafts[-1], "automation-science-pack")
        self.assertEqual(session.script, [])

    def test_direct_pack_when_unlocked(self) -> None:
        plates = _plates()
        after_pack = _main(**{"automation-science-pack": 1})
        session = FakeSession(
            [
                _pong(),
                _ok(plates),
                _ok(plates),
                _ok(plates),
                _ok({"ok": True, "recipe": "automation-science-pack", "queued": 1}),
                _ok(_queue(1)),
                _ok(after_pack),
                _ok(after_pack),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK, summary)
        self.assertEqual(summary.get("pack_path"), "direct")
        self.assertEqual(
            [c[1]["recipe"] for c in session.calls if c[0] == "craft"],
            ["automation-science-pack"],
        )
        self.assertEqual(session.script, [])

    def test_recipe_locked_without_unlock_materials_fails(self) -> None:
        plates = _plates()
        session = FakeSession(
            [
                _pong(),
                _ok(plates),
                _ok(plates),
                _ok(plates),
                _err("recipe locked"),
                _ok(plates),
                _ok(plates),
                _err("recipe locked"),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_CRAFT)
        self.assertEqual(summary.get("reason"), "recipe locked")

    def test_no_copper_nearby(self) -> None:
        starters = _main(**{"iron-plate": smoke.MIN_IRON, "wood": 1})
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
        held = _main(
            **{
                "iron-plate": smoke.MIN_IRON,
                "copper-plate": smoke.MIN_COPPER,
                "automation-science-pack": 1,
            }
        )
        session = FakeSession([_pong(), _ok(held), _ok(held), _ok(held)])
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertEqual(summary["packs"], 1)
        self.assertFalse(any(c[0] == "craft" for c in session.calls))

    def test_stand_clear_outside_furnace_footprint(self) -> None:
        """#794 geometry mirror of #792's stand-clear test: the furnace-loop
        stand point stays FURNACE_STAND_CLEAR from the furnace center, off the
        1×1 footprint (live copper phase is unreachable offline — the
        pre-existing iron-phase fuel step exits 7 first)."""
        sx, sy = smoke.stand_clear_of_furnace(10.0, 20.0)
        self.assertEqual((sx, sy), (10.0 - smoke.FURNACE_STAND_CLEAR, 20.0))
        self.assertGreaterEqual(abs(sx - 10.0), smoke.FURNACE_STAND_CLEAR)


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "FACTOGENT_LIVE!=1")
class TestSmokeRedScienceLive(unittest.TestCase):
    def test_live_smoke(self) -> None:
        session = McpSession()
        summary: dict = {}
        try:
            session.initialize()
            session.notify("notifications/initialized")
            code, summary = smoke.run_vertical(session)
            print(f"\n[live-red-science] exit={code} summary={json.dumps(summary, sort_keys=True)}")
        finally:
            # #791 cleanup: the plates step delegates to the burner smoke,
            # which stamps drill+furnace on the shared iron patch and never
            # recovers them — the debris blocks the next run's burner smoke
            # (`occupied`) and #575-rejects mining under it. Recover, drop
            # plates (next run's #225 asserts iron-plate==0), restore wood.
            try:
                from test_smoke_burner_plates import _recover_placed
                from live_tests.support import _drop_main_items, _restore_baseline_starters

                for sub in summary.get("iron_plates") or []:
                    if isinstance(sub, dict):
                        _recover_placed(session, sub)
                _drop_main_items({"iron-plate": 999})
                _restore_baseline_starters()
            except Exception as exc:  # noqa: BLE001 — best-effort cleanup
                print(f"[live-red-science] cleanup warn: {exc}")
            session.close()
        self.assertIn(
            code,
            (smoke.EXIT_OK, smoke.EXIT_NO_COPPER_NEARBY, smoke.EXIT_MISSING_ITEMS),
            msg=summary,
        )


if __name__ == "__main__":
    unittest.main()
