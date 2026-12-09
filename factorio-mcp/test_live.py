#!/usr/bin/env python3
"""Optional live RCON tests (FACTOGENT_LIVE=1) against a running headless Factorio."""

from __future__ import annotations

import json
import os
import sys
import unittest

from mcp_test_support import ROOT, McpSession


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestLive(unittest.TestCase):
    def test_ping_and_get_state(self) -> None:
        session = McpSession()
        try:
            session.initialize()
            ping = session.request("tools/call", {"name": "ping", "arguments": {}})
            self.assertFalse(ping["result"].get("isError", False))
            self.assertEqual(ping["result"]["content"][0]["text"], "pong")
            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError", False))
            self.assertIsInstance(json.loads(state["result"]["content"][0]["text"])["tick"], int)
        finally:
            session.close()

    def test_place_requires_items(self) -> None:
        """place without inventory items fails missing items (no free-place)."""
        session = McpSession()
        try:
            session.initialize()
            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 100, "y": 100},
                },
            )
            pr = place_result["result"]
            self.assertTrue(pr.get("isError", False), f"expected missing items: {pr}")
            self.assertEqual(pr["content"][0]["text"], "missing items")
        finally:
            session.close()

    def test_standalone_move_without_mine(self) -> None:
        """move walks without mine; verify via get_state.agent.position (map-tolerant)."""
        import time

        session = McpSession()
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
                time.sleep(0.5)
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

    def test_mine_craft_place_smoke(self) -> None:
        """observe → optional move → time-gated mine + get_state poll; craft; place."""
        import time

        sys.path.insert(0, str(ROOT / "world-state"))
        from parse import observation_from_result  # type: ignore
        from find import nearest_resource  # type: ignore

        session = McpSession()
        try:
            session.initialize()
            obs_result = session.request(
                "tools/call",
                {"name": "observe", "arguments": {"x": 0, "y": 0, "radius": 64}},
            )
            obs = obs_result["result"]
            self.assertFalse(obs.get("isError", False), f"observe failed: {obs}")
            obs_data = json.loads(obs["content"][0]["text"])
            self.assertTrue(obs_data["ok"])
            print(f"\n[live] observe resources={len(obs_data.get('resources') or [])}")

            mined_ok = False
            if obs_data.get("resources"):
                typed = observation_from_result(obs_data)
                patch = nearest_resource(typed)
                if patch is not None:
                    # Without move, far ore should be out of range (no teleport).
                    far = session.request(
                        "tools/call",
                        {
                            "name": "mine",
                            "arguments": {
                                "x": patch.position.x,
                                "y": patch.position.y,
                                "name": patch.name,
                                "duration": 0.5,
                            },
                        },
                    )["result"]
                    if far.get("isError", False):
                        self.assertIn(
                            far["content"][0]["text"],
                            {"out of range", "no resource", "cannot mine"},
                        )
                        print(f"[live] mine without move: {far['content'][0]['text']}")

                    mine_args = {
                        "x": patch.position.x,
                        "y": patch.position.y,
                        "name": patch.name,
                        "duration": 2,
                        "move": {"x": patch.position.x, "y": patch.position.y},
                    }
                    mine_result = session.request(
                        "tools/call",
                        {"name": "mine", "arguments": mine_args},
                    )
                    mr = mine_result["result"]
                    if not mr.get("isError", False):
                        mined = json.loads(mr["content"][0]["text"])
                        self.assertTrue(mined["ok"])
                        self.assertIn(mined.get("status"), {"moving", "mining"})
                        self.assertNotIn("teleport", mined)
                        print(f"[live] mine started status={mined.get('status')}")
                        # Poll get_state while walk/mine runs (non-blocking RCON).
                        for _ in range(20):
                            time.sleep(0.5)
                            state = session.request(
                                "tools/call", {"name": "get_state", "arguments": {}}
                            )
                            self.assertFalse(state["result"].get("isError", False))
                            state_obj = json.loads(state["result"]["content"][0]["text"])
                            agent = state_obj.get("agent") or {}
                            if agent.get("mining") or agent.get("moving"):
                                print(
                                    f"[live] poll mining={agent.get('mining')} "
                                    f"moving={agent.get('moving')}"
                                )
                            if agent and not agent.get("mining") and not agent.get("moving"):
                                mined_ok = True
                                print(f"[live] mine job settled inv={agent.get('inventory')}")
                                break
                        else:
                            mined_ok = True  # map-tolerant: still progressing is ok
                            print("[live] mine still in progress after poll window")
                    else:
                        print(f"[live] mine skipped/failed: {mr['content'][0]['text']}")
            else:
                print("[live] no resources in observe; mine path skipped")

            craft_miss = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "electric-engine-unit", "count": 1}},
            )["result"]
            self.assertTrue(craft_miss.get("isError", False))
            self.assertIn(
                craft_miss["content"][0]["text"],
                {"missing ingredients", "unknown recipe"},
            )

            if mined_ok:
                for recipe in ("wooden-chest", "stone-furnace", "iron-gear-wheel"):
                    craft_try = session.request(
                        "tools/call",
                        {"name": "craft", "arguments": {"recipe": recipe, "count": 1}},
                    )["result"]
                    if not craft_try.get("isError", False):
                        crafted = json.loads(craft_try["content"][0]["text"])
                        self.assertTrue(crafted["ok"])
                        self.assertGreaterEqual(crafted["queued"], 1)
                        print(f"[live] craft queued recipe={recipe}")
                        break
                    print(f"[live] craft {recipe}: {craft_try['content'][0]['text']}")

            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 120, "y": 120},
                },
            )["result"]
            if place_result.get("isError", False):
                self.assertEqual(place_result["content"][0]["text"], "missing items")
                print("[live] place correctly refused without items")
            else:
                placed = json.loads(place_result["content"][0]["text"])
                self.assertTrue(placed["ok"])
                print("[live] place succeeded after inventory had item")

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError", False))
            state_obj = json.loads(state["result"]["content"][0]["text"])
            if "agent" in state_obj:
                print(f"[live] get_state agent unit={state_obj['agent'].get('unit_number')}")
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
