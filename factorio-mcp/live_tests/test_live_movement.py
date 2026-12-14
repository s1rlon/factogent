#!/usr/bin/env python3
"""Live RCON tests: movement domain (#832 split).

move goal validation, retarget unstick, fog corridors, cliff escape. Pure move from the ``factorio-mcp/test_live.py``
monolith: assertions and fixtures unchanged; shared fixtures +
``LiveTestCase`` live in ``live_tests/support.py``. Run standalone:
``cd factorio-mcp && FACTOGENT_LIVE=1 python3 -m unittest live_tests.test_live_movement``.
"""

from __future__ import annotations

import json
import math
import os
import time
import unittest

from live_tests.support import (
    LiveTestCase, _clear_near_spawn_pad, _destroy_nearby, _discover_cliff_area,
    _discover_deep_water_tile, _insert_main_items, _main_item_count, _poll, _rcon_exec,
    _teleport_agent_to_spawn,
)


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestMovement(LiveTestCase):
    def test_standalone_move_without_mine(self) -> None:
        """move walks without mine; verify via get_state.agent.position (map-tolerant)."""
        import time

        session = self._shared
        try:
            session.initialize()
            # Ensure character exists and record start position.
            start_move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 3, "y": 0}},
            )["result"]
            self.assertFalse(start_move.get("isError", False), f"move failed: {start_move}")
            moved = json.loads(start_move["content"][0]["text"])
            self.assertTrue(moved["ok"])
            self.assertEqual(moved.get("status"), "moving")
            self.assertEqual(moved.get("move"), {"x": 3, "y": 0})
            self.assertNotIn("teleport", moved)
            print(f"\n[live] standalone move started status={moved.get('status')}")

            start_pos = None
            settled = False
            toward_goal = False
            still_moving = False
            for _ in range(24):
                time.sleep(_poll(0.5))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(state["result"].get("isError", False))
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                pos = agent.get("position")
                if not pos:
                    continue
                if start_pos is None:
                    start_pos = pos
                if pos["x"] != start_pos["x"] or pos["y"] != start_pos["y"]:
                    if abs(pos["x"] - 3) <= abs(start_pos["x"] - 3) + 0.01:
                        toward_goal = True
                print(
                    f"[live] move poll pos={pos} moving={agent.get('moving')} "
                    f"err={agent.get('last_error')}"
                )
                if agent.get("moving"):
                    still_moving = True
                if not agent.get("moving"):
                    settled = True
                    break
            self.assertIsNotNone(start_pos, "expected agent.position after move")
            # Map-tolerant: closer to goal, walk settled, or still pathing/walking.
            self.assertTrue(
                toward_goal or settled or still_moving,
                f"move made no progress: start={start_pos} toward={toward_goal} "
                f"settled={settled} moving={still_moving}",
            )
            print(
                f"[live] standalone move done toward={toward_goal} "
                f"settled={settled} moving={still_moving}"
            )
        finally:
            session.close()

    def test_move_rejects_invalid_destination_sync(self) -> None:
        """#321/#604: water/cliff sync invalid; nearby land → moving.

        Far coords are no longer a sync prison (#604 generate-with-FoW). Water/
        cliff sync reject lives in test_move_goal_validation_polish.
        Live adjacency past initial gen pad (~±224) is the #604 gate.
        """
        import time

        session = self._shared
        try:
            session.initialize()
            # Order-independent start: teleport home and clear any fixture
            # leftovers near the (4,0) goal so the land control is valid
            # regardless of what earlier tests left behind (#767).
            _teleport_agent_to_spawn()
            _clear_near_spawn_pad(8.0)
            time.sleep(_poll(0.3))
            good = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 4.0, "y": 0.0}},
            )["result"]
            self.assertFalse(good.get("isError"), good)
            payload = json.loads(good["content"][0]["text"])
            self.assertTrue(payload.get("ok"))
            self.assertEqual(payload.get("status"), "moving")
            self.assertEqual(payload.get("move"), {"x": 4.0, "y": 0.0})
            print("[live] move land goal → moving")
        finally:
            session.close()

    def test_move_goal_validation_polish(self) -> None:
        """#387/#389/#508: water/occupied → sync invalid; under-1 → already_there; land → moving.

        Seed-agnostic (#767): the deep-water sync control is discovered on the
        live world (``_discover_deep_water_tile``); land/occupied goals are
        agent-relative.
        """
        import time

        session = self._shared
        placed_occupied: tuple[str, float, float] | None = None
        try:
            session.initialize()
            # Order-independent start: a prior test may have left the agent far
            # out (fog-corridor walks); teleport home so the warm move settles
            # quickly and pos is spawn-relative (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            # Ensure orphan exists / near spawn charted.
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            for _ in range(16):
                time.sleep(_poll(0.4))
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError"), state)
            agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
            pos = agent.get("position")
            self.assertIsNotNone(pos, "expected agent.position")
            print(f"[live] polish start pos={pos}")

            # Deep water (player collision layer) — discovered, not seed-pinned.
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(
                water_tile, "no deep-water tile within ±200 of spawn (fresh world?)"
            )
            wx, wy = water_tile
            water = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": wx, "y": wy}},
            )["result"]
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            print(f"[live] water goal ({wx},{wy}) → invalid destination")

            # Under-1 goal → arrived + reason=already_there (no path / no last_error).
            short_x = float(pos["x"]) + 0.5
            short_y = float(pos["y"])
            short = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": short_x, "y": short_y}},
            )["result"]
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertTrue(short_payload.get("ok"))
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            self.assertIsNotNone(short_payload.get("distance"))
            self.assertLess(float(short_payload.get("distance")), 1.0)
            self.assertIsNone(short_payload.get("moving"))
            after_short = session.request("tools/call", {"name": "get_state", "arguments": {}})
            after_agent = json.loads(after_short["result"]["content"][0]["text"]).get("agent") or {}
            after_pos = after_agent.get("position") or {}
            self.assertAlmostEqual(float(after_pos.get("x", 0)), float(pos["x"]), delta=0.05)
            self.assertAlmostEqual(float(after_pos.get("y", 0)), float(pos["y"]), delta=0.05)
            self.assertNotEqual(after_agent.get("last_error"), "unreachable")
            print(f"[live] short goal → arrived/already_there; pos unchanged {after_pos}")

            # Nearby land beyond already-there → moving and makes progress.
            land_x = float(pos["x"]) + 4.0
            land_y = float(pos["y"])
            land = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": land_x, "y": land_y}},
            )["result"]
            self.assertFalse(land.get("isError"), land)
            land_payload = json.loads(land["content"][0]["text"])
            self.assertTrue(land_payload.get("ok"))
            self.assertEqual(land_payload.get("status"), "moving")
            progressed = False
            for _ in range(24):
                time.sleep(_poll(0.4))
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                cur = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                cpos = cur.get("position") or {}
                if abs(float(cpos.get("x", 0)) - float(pos["x"])) > 0.2:
                    progressed = True
                if not cur.get("moving"):
                    break
            self.assertTrue(progressed, "land move made no progress")
            print("[live] land goal → moving + progress")

            # Occupied furnace footprint → sync invalid destination (not async
            # unreachable). Fixture-give a furnace if the baseline was spent
            # and clean the pad after (#767: earlier runs leaked it).
            if _main_item_count("stone-furnace") < 1:
                _insert_main_items("stone-furnace", 1)
            state2 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            agent2 = json.loads(state2["result"]["content"][0]["text"]).get("agent") or {}
            pos2 = agent2.get("position") or pos
            fx = float(pos2["x"]) + 2.0
            fy = float(pos2["y"])
            place = session.request(
                "tools/call",
                {"name": "place", "arguments": {"name": "stone-furnace", "x": fx, "y": fy}},
            )["result"]
            if place.get("isError"):
                self.skipTest(f"could not place furnace for occupied goal: {place}")
            place_obj = json.loads(place["content"][0]["text"])
            self.assertTrue(place_obj.get("ok"), place_obj)
            placed_occupied = ("stone-furnace", fx, fy)
            # Aim at the snapped furnace center from the place payload so
            # ``move.validate_goal`` sees the occupied tile deterministically
            # (#768 review): the raw request point can snap onto the
            # collision-box gap beside a 2×2 entity and slip past the sync
            # gate, leaving the async-unreachable regression unverified.
            snapped = place_obj.get("position") or {}
            if snapped.get("x") is not None and snapped.get("y") is not None:
                fx, fy = float(snapped["x"]), float(snapped["y"])
            # Occupied furnace footprint: sync-validated (not async
            # unreachable).
            deadline = time.time() + 20.0
            while time.time() < deadline:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                a = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                ap = a.get("position") or {}
                d2 = (float(ap.get("x", fx)) - fx) ** 2 + (float(ap.get("y", fy)) - fy) ** 2
                if d2 > 9.0:
                    break
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": fx - 4.0, "y": fy}},
                )
                time.sleep(_poll(0.5))
            blocked = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )["result"]
            if blocked.get("isError"):
                # Occupied snapped center: sync invalid destination
                # (the #387/#508 gate), deterministic (#768 review).
                self.assertEqual(blocked["content"][0]["text"], "invalid destination")
            else:
                # Geometry differed (a standable spot inside validate_goal's
                # search radius): still verify the regression — an occupied
                # goal must never turn into async unreachable — by polling
                # until settled (#768 review).
                blocked_payload = json.loads(blocked["content"][0]["text"])
                self.assertIn(
                    blocked_payload.get("status"), ("moving", "arrived"), blocked
                )
                settled = False
                for _ in range(24):
                    time.sleep(_poll(0.4))
                    st = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    a = json.loads(st["result"]["content"][0]["text"]).get("agent") or {}
                    if not a.get("moving"):
                        settled = True
                        self.assertNotEqual(
                            a.get("last_error"),
                            "unreachable",
                            "occupied goal turned into async unreachable",
                        )
                        break
                self.assertTrue(settled, "occupied-goal move never settled")
            print(f"[live] occupied furnace ({fx},{fy}) → "
                  f"{'invalid destination' if blocked.get('isError') else 'accepted (standable gap)'}")
        finally:
            if placed_occupied:
                try:
                    _destroy_nearby(placed_occupied[0], placed_occupied[1], placed_occupied[2])
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] polish occupied-fixture teardown warn: {exc}")
            session.close()

    def test_move_mid_walk_retarget_unstick(self) -> None:
        """#626: mid-walk retarget must not permanently brick pathing.

        Seed-agnostic (#767). Start a multi-tile walk, retarget mid-path, then
        confirm a charted short hop (or retrace) can still change position —
        not only sub-1-tile sync ``arrived``. Water control is discovered.
        """
        import time

        session = self._shared
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 40) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            # Warm near spawn so chart/vision exists. Teleport home first:
            # a prior corridor test may have left the agent far out (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 8.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            start = _wait_settled()
            pos0 = start.get("position") or {}
            x0 = float(pos0.get("x", 0))
            y0 = float(pos0.get("y", 0))
            print(f"[live] mid-walk gate start pos=({x0},{y0})")

            # Multi-tile walk east, then retarget mid-walk to a different goal.
            far = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": x0 + 40.0, "y": y0}},
            )["result"]
            self.assertFalse(far.get("isError"), far)
            far_payload = json.loads(far["content"][0]["text"])
            self.assertEqual(far_payload.get("status"), "moving")

            progressed = False
            mid_pos = pos0
            for _ in range(30):
                time.sleep(_poll(0.35))
                mid = _agent()
                mid_pos = mid.get("position") or mid_pos
                if abs(float(mid_pos.get("x", 0)) - x0) > 2.0:
                    progressed = True
                    break
            self.assertTrue(progressed, "never left start before mid-walk retarget")
            print(f"[live] mid-walk retarget from ({mid_pos.get('x')},{mid_pos.get('y')})")

            retarget = session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {
                        "x": float(mid_pos.get("x", x0)) - 15.0,
                        "y": float(mid_pos.get("y", y0)),
                    },
                },
            )["result"]
            self.assertFalse(retarget.get("isError"), retarget)
            retarget_payload = json.loads(retarget["content"][0]["text"])
            self.assertIn(retarget_payload.get("status"), ("moving", "arrived"))

            after = _wait_settled(max_loops=50)
            after_pos = after.get("position") or {}
            # May arrive, fail once with unreachable, or still settle — but must not
            # leave every later pathing move dead.
            print(
                f"[live] after retarget pos=({after_pos.get('x')},{after_pos.get('y')}) "
                f"last_error={after.get('last_error')!r}"
            )

            # Charted short same-side hop: must path (position changes) — not brick.
            hop_x = float(after_pos.get("x", x0)) + 5.0
            hop_y = float(after_pos.get("y", y0))
            hop = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": hop_x, "y": hop_y}},
            )["result"]
            if hop.get("isError"):
                # Sync invalid destination (local water/cliff) — try opposite side.
                hop_x = float(after_pos.get("x", x0)) - 5.0
                hop = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": hop_x, "y": hop_y}},
                )["result"]
            self.assertFalse(hop.get("isError"), hop)
            hop_payload = json.loads(hop["content"][0]["text"])
            self.assertIn(hop_payload.get("status"), ("moving", "arrived"))

            hop_moved = hop_payload.get("status") == "arrived"
            for _ in range(30):
                time.sleep(_poll(0.4))
                cur = _agent()
                cpos = cur.get("position") or {}
                if abs(float(cpos.get("x", 0)) - float(after_pos.get("x", 0))) > 0.3:
                    hop_moved = True
                if not cur.get("moving"):
                    # Permanent brick: accept then immediate unreachable, zero motion.
                    if cur.get("last_error") == "unreachable" and not hop_moved:
                        self.fail(
                            "post-retarget pathing move bricked "
                            f"(unreachable with zero displacement from {after_pos})"
                        )
                    break
            self.assertTrue(
                hop_moved,
                "post-retarget charted hop made no progress (permanent brick)",
            )
            print("[live] mid-walk retarget → later hop progressed (not bricked)")

            # Controls: water still sync-invalid; short already-there still arrived.
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(water_tile, "no deep-water tile within ±200")
            water = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": water_tile[0], "y": water_tile[1]}},
            )["result"]
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            cur_pos = (_agent().get("position") or after_pos)
            short = session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {
                        "x": float(cur_pos.get("x", 0)) + 0.5,
                        "y": float(cur_pos.get("y", 0)),
                    },
                },
            )["result"]
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            print("[live] controls: water invalid + short arrived OK")
        finally:
            session.close()

    def test_move_long_fog_corridor(self) -> None:
        """#627: long uncharted corridor must path (motion), not accept→unreachable.

        Seed-agnostic (#767). Short hops to the charted frontier (~x≈200), then
        mission-scale east fog leg (~1080). Require displacement toward the
        goal and no immediate zero-displacement ``unreachable``. Full arrival
        optional. Controls: short charted + ~64 fog hop; discovered deep water
        sync-invalid; already_there; mid-corridor ``inspect_terrain`` stays
        fogged (generate ≠ chart).
        """
        import time

        session = self._shared
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 80) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            def _move(x: float, y: float) -> dict:
                return session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": x, "y": y}},
                )["result"]

            # Teleport home first: a prior corridor run may have left the
            # agent far out; the frontier hops are spawn-relative (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))

            # Charted hops toward the Issue frontier (~x≈200).
            for gx in (80.0, 200.0):
                hop = _move(gx, 0.0)
                self.assertFalse(hop.get("isError"), hop)
                settled = _wait_settled()
                pos = settled.get("position") or {}
                print(
                    f"[live] hop→{gx} pos=({pos.get('x')},{pos.get('y')}) "
                    f"last_error={settled.get('last_error')!r}"
                )
                self.assertGreater(float(pos.get("x", 0)), gx - 5.0)

            start = _agent()
            spos = start.get("position") or {}
            sx = float(spos.get("x", 0))
            sy = float(spos.get("y", 0))
            print(f"[live] long-fog start pos=({sx},{sy})")

            # Small fog gap control (~64 tiles) should arrive.
            small_goal = sx + 64.0
            small = _move(small_goal, sy)
            self.assertFalse(small.get("isError"), small)
            small_payload = json.loads(small["content"][0]["text"])
            self.assertEqual(small_payload.get("status"), "moving")
            small_done = _wait_settled(max_loops=60)
            small_pos = small_done.get("position") or {}
            self.assertGreater(
                float(small_pos.get("x", 0)),
                sx + 40.0,
                "small fog hop failed to progress",
            )
            print(
                f"[live] +64 fog → ({small_pos.get('x')},{small_pos.get('y')}) "
                f"last_error={small_done.get('last_error')!r}"
            )
            sx = float(small_pos.get("x", sx))
            sy = float(small_pos.get("y", sy))

            # Mission-scale fog leg: accept + displace; no immediate unreachable@0.
            far_goal = 1080.0
            far = _move(far_goal, 0.0)
            self.assertFalse(far.get("isError"), far)
            far_payload = json.loads(far["content"][0]["text"])
            self.assertEqual(far_payload.get("status"), "moving")

            progressed = False
            mid_pos = small_pos
            for _ in range(40):
                time.sleep(_poll(0.4))
                cur = _agent()
                mid_pos = cur.get("position") or mid_pos
                dx = float(mid_pos.get("x", sx)) - sx
                if dx > 2.0:
                    progressed = True
                    break
                if not cur.get("moving"):
                    if cur.get("last_error") == "unreachable" and dx <= 0.5:
                        self.fail(
                            "long fog move accept→immediate unreachable with "
                            f"zero displacement from ({sx},{sy})"
                        )
                    break
            self.assertTrue(
                progressed,
                "long fog move made no progress toward goal "
                f"(pos={mid_pos}, last_error={_agent().get('last_error')!r})",
            )
            print(
                f"[live] long fog progressed to ({mid_pos.get('x')},{mid_pos.get('y')}) "
                f"(full arrival optional)"
            )

            # Cancel the long walk so later controls are not fighting it.
            cancel = _move(float(mid_pos.get("x", sx)), float(mid_pos.get("y", sy)))
            self.assertFalse(cancel.get("isError"), cancel)
            _wait_settled(max_loops=20)

            # Mid-corridor tile that was never walked must stay fogged for inspect.
            mid_x = 640.0
            inspect = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": mid_x, "y": 0.0, "radius": 2},
                },
            )["result"]
            self.assertFalse(inspect.get("isError"), inspect)
            inspect_payload = json.loads(inspect["content"][0]["text"])
            charted = int(inspect_payload.get("charted_tiles") or 0)
            self.assertEqual(
                charted,
                0,
                "corridor generate must not auto-chart mid-corridor "
                f"(inspect_terrain charted_tiles={charted})",
            )
            print(f"[live] mid-corridor inspect@{mid_x} charted_tiles=0 (FoW honest)")

            # Sync controls still hold — from spawn, not the far corridor end.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(water_tile, "no deep-water tile within ±200")
            water = _move(water_tile[0], water_tile[1])
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            cur_pos = _agent().get("position") or mid_pos
            short = _move(
                float(cur_pos.get("x", 0)) + 0.5,
                float(cur_pos.get("y", 0)),
            )
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            print("[live] long-fog controls: water invalid + already_there OK")
        finally:
            session.close()

    def test_move_short_floor_and_stop_distance(self) -> None:
        """#508/#633: under-1 already_there; ≥1 paths; long walk not ~1–2 short.

        Seed-agnostic (#767): spawn-relative hops on standable ground; the
        water sync control is discovered (``_discover_deep_water_tile``).
        """
        import math
        import time

        session = self._shared
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 50) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            def _dist(a: dict, gx: float, gy: float) -> float:
                return math.hypot(float(a.get("x", 0)) - gx, float(a.get("y", 0)) - gy)

            # Teleport home first: long_fog may have left the agent far out (#767).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 3.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            start = _wait_settled()
            pos = start.get("position") or {}
            x0 = float(pos.get("x", 0))
            y0 = float(pos.get("y", 0))
            print(f"[live] short-floor start pos=({x0},{y0})")

            # ~0.5 → sync arrived + reason=already_there; position unchanged.
            under = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": x0 + 0.5, "y": y0}},
            )["result"]
            self.assertFalse(under.get("isError"), under)
            under_payload = json.loads(under["content"][0]["text"])
            self.assertEqual(under_payload.get("status"), "arrived")
            self.assertEqual(under_payload.get("reason"), "already_there")
            after_under = _agent().get("position") or {}
            self.assertAlmostEqual(float(after_under.get("x", 0)), x0, delta=0.05)
            self.assertAlmostEqual(float(after_under.get("y", 0)), y0, delta=0.05)
            print("[live] under-1 → already_there; pos unchanged")

            # ≈1.0 / ≈1.2 / ≈2.0 → moving, displacement, settle within PATH_GOAL_RADIUS.
            # A straight east hop can meet a local tree/rock; fan directions
            # (map-tolerant, #767) and keep the first goal that displaces.
            for offset in (1.0, 1.2, 2.0):
                cur = _agent().get("position") or after_under
                cx = float(cur.get("x", x0))
                cy = float(cur.get("y", y0))
                before = {"x": cx, "y": cy}
                hop: dict = {}
                gx = gy = cx
                for dx, dy in ((offset, 0.0), (-offset, 0.0), (0.0, offset), (0.0, -offset)):
                    cand = session.request(
                        "tools/call",
                        {"name": "move", "arguments": {"x": cx + dx, "y": cy + dy}},
                    )["result"]
                    if cand.get("isError"):
                        continue
                    hop = cand
                    gx = cx + dx
                    gy = cy + dy
                    break
                self.assertTrue(hop, f"offset={offset}: all fan goals rejected")
                hop_payload = json.loads(hop["content"][0]["text"])
                self.assertEqual(
                    hop_payload.get("status"),
                    "moving",
                    f"offset={offset} expected pathing move, got {hop_payload}",
                )
                settled = _wait_settled()
                spos = settled.get("position") or {}
                moved = _dist(spos, before["x"], before["y"]) > 0.2
                if not moved:
                    # Blocked mid-path (obstacle between agent and goal):
                    # try the next fan direction once.
                    for dx, dy in ((-offset, 0.0), (0.0, offset), (0.0, -offset),
                                   (offset, 0.0)):
                        alt = session.request(
                            "tools/call",
                            {"name": "move",
                             "arguments": {"x": cx + dx, "y": cy + dy}},
                        )["result"]
                        if alt.get("isError"):
                            continue
                        settled = _wait_settled()
                        spos = settled.get("position") or {}
                        moved = _dist(spos, before["x"], before["y"]) > 0.2
                        gx = cx + dx
                        gy = cy + dy
                        if moved:
                            break
                self.assertTrue(moved, f"offset={offset} made no displacement")
                final_d = _dist(spos, gx, gy)
                self.assertLess(
                    final_d,
                    1.0,
                    f"offset={offset} settled {final_d:.3f} from goal (want <1)",
                )
                print(
                    f"[live] offset={offset} → moving; settle d={final_d:.3f} "
                    f"at ({spos.get('x')},{spos.get('y')})"
                )

            # Longer charted leg (≥10) must not stop ~1–2 short (#633).
            cur = _agent().get("position") or {}
            cx = float(cur.get("x", x0))
            cy = float(cur.get("y", y0))
            far_x = cx + 12.0
            far_y = cy
            far = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": far_x, "y": far_y}},
            )["result"]
            if far.get("isError"):
                far_x = cx - 12.0
                far = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": far_x, "y": far_y}},
                )["result"]
            self.assertFalse(far.get("isError"), far)
            self.assertEqual(json.loads(far["content"][0]["text"]).get("status"), "moving")
            far_settled = _wait_settled(max_loops=80)
            far_pos = far_settled.get("position") or {}
            far_d = _dist(far_pos, far_x, far_y)
            self.assertLess(
                far_d,
                1.0,
                f"long walk settled {far_d:.3f} from goal (want ≪1; #633)",
            )
            print(f"[live] long walk settle d={far_d:.3f} (not 1–2 short)")

            # Controls: water sync-invalid; under-1 still already_there.
            water_tile = _discover_deep_water_tile()
            self.assertIsNotNone(water_tile, "no deep-water tile within ±200")
            water = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": water_tile[0], "y": water_tile[1]}},
            )["result"]
            self.assertTrue(water.get("isError"), water)
            self.assertEqual(water["content"][0]["text"], "invalid destination")
            cur_pos = _agent().get("position") or far_pos
            short = session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {
                        "x": float(cur_pos.get("x", 0)) + 0.5,
                        "y": float(cur_pos.get("y", 0)),
                    },
                },
            )["result"]
            self.assertFalse(short.get("isError"), short)
            short_payload = json.loads(short["content"][0]["text"])
            self.assertEqual(short_payload.get("status"), "arrived")
            self.assertEqual(short_payload.get("reason"), "already_there")
            print("[live] short-floor controls: water invalid + already_there OK")
        finally:
            session.close()

    def test_cliff_pocket_escape_named_unreachable(self) -> None:
        """#630 escape: cliff-pocket path fail → unreachable (cliffs) and/or walk out.

        Seed-agnostic (#767): ``_discover_cliff_area`` finds the nearest cliff
        disc on the live world; the fixture teleports onto a standable tile
        beside it and picks a standable goal 20–45 tiles out (engine chest
        place-check). Asserts either walk displacement toward exit or
        ``last_error=unreachable (cliffs)`` (not bare ``unreachable``); a later
        open hop must still path. The teleport + first move lets the mod's
        orphan ``chart_vision`` chart the fixture area (console cannot write
        the mod's isolated explored-set, #767); teardown returns the agent to
        spawn. Enclosure itself is map-dependent — both outcomes are valid
        settles (as above).
        """
        import time

        session = self._shared
        pocket: dict | None = None
        try:
            session.initialize()

            def _agent() -> dict:
                st = session.request("tools/call", {"name": "get_state", "arguments": {}})
                self.assertFalse(st["result"].get("isError"), st)
                return json.loads(st["result"]["content"][0]["text"]).get("agent") or {}

            def _wait_settled(max_loops: int = 60) -> dict:
                cur = _agent()
                for _ in range(max_loops):
                    if not cur.get("moving"):
                        return cur
                    time.sleep(_poll(0.4))
                    cur = _agent()
                return cur

            # Warm spawn, then discover a cliff disc and fixture-teleport in.
            warm = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(warm.get("isError"), warm)
            _wait_settled(max_loops=30)

            cliff = _discover_cliff_area()
            self.assertIsNotNone(
                cliff,
                "no cliff entities within 640 tiles of spawn "
                "(fresh QA baseline 1111111111 has cliffs ~323 out)",
            )
            pocket_lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local force=game.forces['player'];"
                "local m=defines.build_check_type.manual;"
                f"local px,py={float(cliff['x']):.4f},{float(cliff['y']):.4f};"
                "local function standable(x,y) "
                "return s.can_place_entity{name='wooden-chest',"
                "position={x=math.floor(x)+0.5,y=math.floor(y)+0.5},"
                "build_check_type=m,force=force} end;"
                "local T=nil;"
                "for r=1,8 do "
                "for i=0,15 do "
                "local a=i*math.pi/8;"
                "local x=px+r*math.cos(a); local y=py+r*math.sin(a);"
                "if standable(x,y) then T={x=x,y=y}; break end end;"
                "if T then break end end;"
                "if not T then rcon.print('noT'); return end;"
                "local G=nil;"
                "for r=45,20,-1 do "
                "for i=0,23 do "
                "local a=i*math.pi/12;"
                "local x=T.x+r*math.cos(a); local y=T.y+r*math.sin(a);"
                "if standable(x,y) then G={x=x,y=y}; break end end;"
                "if G then break end end;"
                "if not G then rcon.print('noG'); return end;"
                "local ch=nil;"
                "for _,e in pairs(s.find_entities_filtered{name='character',"
                "force=force}) do ch=e; break end;"
                "if not ch then rcon.print('nochar'); return end;"
                "ch.teleport(T);"
                "rcon.print(helpers.table_to_json({tx=T.x,ty=T.y,gx=G.x,gy=G.y}))"
            )
            pocket_out = _rcon_exec(f"/silent-command {pocket_lua}").strip()
            self.assertTrue(
                pocket_out.startswith("{"),
                f"cliff pocket fixture failed on live world: {pocket_out!r}",
            )
            pocket = json.loads(pocket_out)
            print(f"[live] cliff pocket fixture {pocket_out}")

            before = _agent()
            before_pos = before.get("position") or {}
            bx = float(before_pos.get("x", pocket["tx"]))
            by = float(before_pos.get("y", pocket["ty"]))

            # Outside goal: standable tile 20–45 tiles from the pocket (may be
            # beyond a cliff band — both settle outcomes are asserted below).
            outside_x, outside_y = float(pocket["gx"]), float(pocket["gy"])
            move_out = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": outside_x, "y": outside_y}},
            )["result"]
            self.assertFalse(move_out.get("isError"), move_out)
            payload = json.loads(move_out["content"][0]["text"])
            self.assertEqual(payload.get("status"), "moving")

            after = _wait_settled(max_loops=80)
            after_pos = after.get("position") or {}
            ax = float(after_pos.get("x", bx))
            ay = float(after_pos.get("y", by))
            err = after.get("last_error")
            moved = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5 > 1.0
            print(
                f"[live] pocket settle pos=({ax},{ay}) moved={moved} "
                f"last_error={err!r}"
            )
            if not moved:
                self.assertEqual(
                    err,
                    "unreachable (cliffs)",
                    "zero-displacement pocket fail must name cliffs",
                )
            else:
                # Escape walk or partial progress — must not settle bare unreachable.
                self.assertNotEqual(err, "unreachable")

            # Post fail/escape: an open hop near the current stand must path.
            # Cliff bands can reject fixed offsets — try a small fan of goals.
            hop: dict = {}
            hop_goal = (ax, ay)
            for dx, dy in ((4.0, 0.0), (-4.0, 0.0), (0.0, 4.0), (0.0, -4.0),
                           (8.0, 0.0), (-8.0, 0.0), (0.0, 8.0), (0.0, -8.0)):
                cand = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": ax + dx, "y": ay + dy}},
                )["result"]
                if not cand.get("isError"):
                    hop = cand
                    hop_goal = (ax + dx, ay + dy)
                    break
            self.assertTrue(hop, "no accepted hop goal near pocket settle")
            hop_payload = json.loads(hop["content"][0]["text"])
            self.assertIn(hop_payload.get("status"), ("moving", "arrived"))
            hop_after = _wait_settled(max_loops=40)
            hop_pos = hop_after.get("position") or {}
            hop_err = hop_after.get("last_error")
            hx = float(hop_pos.get("x", ax))
            hy = float(hop_pos.get("y", ay))
            hop_moved = ((hx - ax) ** 2 + (hy - ay) ** 2) ** 0.5 > 0.5
            arrived = hop_payload.get("status") == "arrived"
            print(
                f"[live] post-pocket hop goal={hop_goal} pos=({hx},{hy}) "
                f"moved={hop_moved} arrived={arrived} last_error={hop_err!r}"
            )
            self.assertTrue(
                arrived or hop_moved or hop_err not in ("unreachable",),
                "permanent soft-brick after cliff pocket settle",
            )
            if hop_err == "unreachable" and not hop_moved and not arrived:
                self.fail("permanent soft-brick: hop accept→unreachable@0")
        finally:
            if pocket:
                try:
                    # Return the agent to spawn so later tests start clean.
                    _teleport_agent_to_spawn()
                except Exception:  # noqa: BLE001 — teardown best-effort
                    pass
            session.close()
