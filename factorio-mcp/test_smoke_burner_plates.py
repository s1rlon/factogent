#!/usr/bin/env python3
"""Offline (+ optional live) tests for the #10 burner-plates smoke."""

from __future__ import annotations

import json
import os
import time
import unittest
from typing import Any

import smoke_burner_plates as smoke
import smoke_mine_iron as iron
from mcp_test_support import McpSession


def _pong() -> dict[str, Any]:
    from mcp_actions import ping_success_payload

    text = json.dumps(ping_success_payload(), separators=(",", ":"))
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _ok(obj: Any) -> dict[str, Any]:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return {"result": {"content": [{"type": "text", "text": text}], "isError": False}}


def _err(text: str) -> dict[str, Any]:
    return {"result": {"content": [{"type": "text", "text": text}], "isError": True}}


def _observe(x: float, y: float, resources: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    res = resources or []
    return _ok(
        {
            "ok": True,
            "center": {"x": x, "y": y},
            "radius": iron.OBSERVE_RADIUS,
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
    )


def _main(**counts: int) -> dict[str, Any]:
    items = [{"name": n, "count": c} for n, c in counts.items() if c]
    empty = {"items": [], "distinct": 0, "count": 0}
    return {
        "ok": True,
        "unit_number": 1,
        "tick": 10,
        "inventories": {
            "main": {
                "items": items,
                "distinct": len(items),
                "count": sum(counts.values()),
            },
            "guns": empty,
            "ammo": empty,
            "armor": empty,
            "trash": empty,
        },
    }


def _entity(
    name: str,
    x: float,
    y: float,
    *,
    fuel: list[dict[str, Any]] | None = None,
    input_items: list[dict[str, Any]] | None = None,
    output: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    inv: dict[str, Any] = {}
    for key, rows in (("fuel", fuel), ("input", input_items), ("output", output)):
        if rows is not None:
            inv[key] = {
                "items": rows,
                "distinct": len(rows),
                "count": sum(r.get("count", 0) for r in rows),
            }
    return {
        "ok": True,
        "name": name,
        "position": {"x": x, "y": y},
        "unit_number": 9,
        "tick": 20,
        "inventories": inv,
    }


def _agent(x: float, y: float, moving: Any = None) -> dict[str, Any]:
    return {"tick": 11, "agent": {"position": {"x": x, "y": y}, "moving": moving, "inventory": []}}


def _move_pair(x: float, y: float) -> list[dict[str, Any]]:
    return [_ok({"ok": True, "status": "moving"}), _ok(_agent(x, y))]


class FakeSession:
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


class TestSmokeBurnerPlatesOffline(unittest.TestCase):
    def test_sequence_place_fuel_load_take_plates(self) -> None:
        iron_res = {"name": "iron-ore", "position": {"x": 10.0, "y": 2.0}, "amount": 80}
        starters = _main(**{"burner-mining-drill": 1, "stone-furnace": 1, "wood": 2, "iron-ore": 5})
        after_place = _main(**{"wood": 1, "iron-ore": 5})
        session = FakeSession(
            [
                _pong(),
                _ok(starters),
                _observe(0, 0, [iron_res]),
                _ok(_agent(0.0, 0.0)),
                *_move_pair(8.8, 2.0),
                _ok({"ok": True, "name": "burner-mining-drill", "position": {"x": 10.0, "y": 2.0}}),
                _ok({"ok": True, "inventory": "fuel", "item": "wood", "count": 1}),
                _ok(_entity("burner-mining-drill", 10.0, 2.0, fuel=[{"name": "wood", "count": 1}])),
                *_move_pair(15.0, 2.0),
                _ok({"ok": True, "name": "stone-furnace", "position": {"x": 13.0, "y": 2.0}}),
                _ok(after_place),
                *_move_pair(13.0, 2.0),
                _ok({"ok": True, "inventory": "fuel", "item": "wood", "count": 1}),
                _ok({"ok": True, "inventory": "input", "item": "iron-ore", "count": 5}),
                _ok(
                    _entity(
                        "stone-furnace",
                        13.0,
                        2.0,
                        fuel=[{"name": "wood", "count": 1}],
                        input_items=[{"name": "iron-ore", "count": 4}],
                        output=[{"name": "iron-plate", "count": 1}],
                    )
                ),
                _ok({"ok": True, "inventory": "output", "item": "iron-plate", "count": 1}),
                _ok(_main(**{"iron-plate": 1})),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_OK)
        self.assertEqual(summary["taken"]["item"], "iron-plate")
        self.assertGreaterEqual(summary.get("plates", 0), 1)

        names = [c[0] for c in session.calls]
        self.assertEqual(names[:2], ["ping", "get_inventory"])
        self.assertIn("observe", names)
        self.assertEqual(next(c[1] for c in session.calls if c[0] == "observe")["resource_name"], "iron-ore")
        places = [c[1]["name"] for c in session.calls if c[0] == "place"]
        self.assertEqual(places[0], "burner-mining-drill")
        self.assertIn("stone-furnace", places)
        inserts = [(c[1]["inventory"], c[1]["item"]) for c in session.calls if c[0] == "insert"]
        self.assertIn(("fuel", "wood"), inserts)
        self.assertIn(("input", "iron-ore"), inserts)
        take = next(c[1] for c in session.calls if c[0] == "take")
        self.assertEqual((take["item"], take["inventory"]), ("iron-plate", "output"))
        self.assertTrue(any(c[0] == "get_entity_inventory" for c in session.calls))

    def test_no_iron_nearby(self) -> None:
        script: list[dict[str, Any]] = [
            _pong(),
            _ok(_main(**{"burner-mining-drill": 1, "stone-furnace": 1, "coal": 5})),
        ]
        for x, y in iron.OBSERVE_CENTERS:
            script.append(
                _observe(x, y, [{"name": "coal", "position": {"x": x + 1, "y": y}, "amount": 10}])
            )
        session = FakeSession(script)
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_NO_IRON_NEARBY)
        self.assertEqual([c for c in session.calls if c[0] == "place"], [])

    def test_missing_starters(self) -> None:
        session = FakeSession([_pong(), _ok(_main(**{"wood": 1}))])
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_MISSING_ITEMS)
        self.assertEqual(summary["step"], "starters")

    def test_place_drill_refused(self) -> None:
        iron_res = {"name": "iron-ore", "position": {"x": 5.0, "y": 5.0}, "amount": 20}
        session = FakeSession(
            [
                _pong(),
                _ok(_main(**{"burner-mining-drill": 1, "stone-furnace": 1, "coal": 2, "iron-ore": 3})),
                _observe(0, 0, [iron_res]),
                _ok(_agent(0.0, 0.0)),
                *_move_pair(4.0, 4.0),
                _err("missing items"),
            ]
        )
        code, summary = smoke.run_vertical(session, sleep_fn=lambda _s: None)
        self.assertEqual(code, smoke.EXIT_PLACE_REFUSED)
        self.assertEqual(summary["step"], "drill")


def _recover_placed(session: Any, summary: dict[str, Any]) -> None:
    """#791: pick the smoke's placed drill/furnace back up (best-effort).

    The burner vertical stamps its drill+furnace on the nearest iron patch
    and leaves them there. A drill on the patch blocks
    ``test_mines_iron_via_mcp`` (#575 cover-reject on the shared patch) and
    the next run's drill placement (occupied). ``mine`` on a building picks
    it up (time-gated); walk beside each before mining. Never fails the
    caller — a warning is enough; the post-restore below still runs.
    """
    for key, name in (("drill", smoke.DRILL), ("furnace", smoke.FURNACE)):
        pos = summary.get(key) or {}
        try:
            x, y = float(pos.get("x")), float(pos.get("y"))
        except (TypeError, ValueError):
            continue
        clear = smoke.STAND_CLEAR_DRILL if key == "drill" else smoke.STAND_CLEAR_FURNACE
        try:
            # Stand clear of the footprint: a point ON the boundary (old
            # x+1.5 for the 3×3 drill) is unreachable for the character, so
            # `mine` was refused out-of-reach and the debris survived
            # (observed live under #791 run A).
            smoke.tool_call(session, "move", {"x": x + clear, "y": y})
            for _ in range(40):
                time.sleep(0.5)
                st = json.loads(smoke.tool_text(smoke.tool_call(session, "get_state", {})))
                if not (st.get("agent") or {}).get("moving"):
                    break
            result = smoke.tool_call(session, "mine", {"x": x, "y": y, "name": name})
            if result.get("isError"):
                print(f"[live-burner] recover {key} warn: {smoke.tool_text(result)}")
            for _ in range(40):
                time.sleep(1.0)
                st = json.loads(smoke.tool_text(smoke.tool_call(session, "get_state", {})))
                if not (st.get("agent") or {}).get("mining"):
                    break
        except Exception as exc:  # noqa: BLE001 — best-effort cleanup
            print(f"[live-burner] recover {key} warn: {exc}")


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestSmokeBurnerPlatesLive(unittest.TestCase):
    def test_burner_plates_via_mcp(self) -> None:
        # #791 self-heal (pre): the once-per-save grant (#225 flag) cannot
        # re-fire, and suite tests between a body recreate and the next
        # restore consume the baseline — this smoke itself consumes
        # drill+furnace+2 fuel on success, so every reused-save run starts
        # depleted. Top the baseline up idempotently first; ``wood_target=2``
        # covers the drill **and** furnace fuel (the smoke picks fuel twice
        # from main).
        #
        # #791 self-heal (post, finally): recover the placed drill/furnace
        # off the shared patch (mine returns the furnace's smelted contents
        # to main, so recover first), drop plates (the next run's #225
        # asserts iron-plate==0 exactly), then restore the exact #338
        # baseline — the smoke spends 2 wood, more than the baseline grants,
        # and the next run's #225 asserts wood==1 exactly.
        from live_tests.support import _drop_main_items, _restore_baseline_starters

        _restore_baseline_starters(wood_target=2)
        session = McpSession()
        summary: dict[str, Any] = {}
        try:
            session.initialize()
            session.notify("notifications/initialized")
            code, summary = smoke.run_vertical(session)
            print(f"\n[live-burner] exit={code} summary={json.dumps(summary, sort_keys=True)}")
            self.assertEqual(code, smoke.EXIT_OK, f"expected plates via MCP; got {code} {summary}")
            self.assertGreaterEqual(summary.get("plates", 0), 1)
        finally:
            # Recover BEFORE dropping plates: ``mine`` on the furnace returns
            # its inventory contents to main, and the furnace keeps smelting
            # between take and pickup — dropping first left a plate behind
            # (observed live under #791).
            _recover_placed(session, summary)
            _drop_main_items({"iron-plate": 999})
            _restore_baseline_starters()
            session.close()


if __name__ == "__main__":
    unittest.main()
