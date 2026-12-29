#!/usr/bin/env python3
"""Offline tests: bounded `wait` tool (#981) on real agent.lua shapes."""

from __future__ import annotations

import json
import unittest
from unittest import mock

import mcp_announce
import mcp_wait
from mcp_actions import tool_result
from mcp_rcon import RconError
from mcp_test_support import load_server

MOVING = {"moving": True, "goal": {"x": 10, "y": 0}, "pathing": True}
WALKING = {"moving": True, "goal": {"x": 10, "y": 0},
           "path_index": 2, "path_len": 8}
MINING = {"mining": True, "position": {"x": 11, "y": 0},
          "name": "iron-ore", "remaining_ticks": 60, "duration_ticks": 120}
CRAFTING = {"size": 1, "progress": 0.5,
            "items": [{"recipe": "iron-gear-wheel", "count": 2, "index": 1}]}


def agent(**extra) -> dict:
    base = {
        "unit_number": 1,
        "position": {"x": 0, "y": 0},
        "inventory": {"slots": 80, "free_slots": 79, "distinct": 1},
        "crafting_queue": {"size": 0, "progress": 0, "items": {}},
    }
    base.update(extra)
    return base


def state(tick, who=None) -> dict:
    body = {"tick": tick, "speed": 1, "surface_count": 1,
            "surfaces": [{"name": "nauvis", "player_entities": 1}],
            "player_count": 0, "forces": []}
    if who is not None:
        body["agent"] = who
    return tool_result(json.dumps(body))


class Fake:
    """Clock plus a scripted get_state; the last frame repeats."""

    def __init__(self, frames, *, paused=False):
        self.frames = list(frames)
        self.now = 100.0
        self.sleeps: list[float] = []
        self.calls = 0
        self.paused = paused

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s

    def state(self):
        frame = self.frames[min(self.calls, len(self.frames) - 1)]
        self.calls += 1
        if isinstance(frame, dict) and "content" in frame:
            return frame
        tick = 1000 if self.paused else 1000 + int((self.now - 100) * 60)
        return state(tick, frame)

    def run(self, args):
        return mcp_wait.call_wait_tool(
            args, state_fn=self.state, sleep_fn=self.sleep,
            monotonic_fn=lambda: self.now,
        )


def body(res: dict) -> dict:
    assert not res["isError"], res
    return json.loads(res["content"][0]["text"])


class TestWaitModes(unittest.TestCase):
    def test_move(self):
        f = Fake([agent(moving=MOVING), agent(moving=WALKING), agent()])
        out = body(f.run({"until": "move"}))
        self.assertEqual(out["reason"], "completed")
        self.assertEqual(out["polls"], 3)
        self.assertEqual(out["waited_s"], 0.5)
        self.assertEqual(out["ticks_elapsed"], 30)
        self.assertEqual(out["tick"], 1030)
        self.assertEqual(out["until"], "move")
        self.assertEqual(out["agent"], agent())
        self.assertTrue(out["ok"])
        self.assertEqual(set(out), {"ok", "tick", "until", "reason",
                                    "waited_s", "ticks_elapsed", "polls",
                                    "agent"})

    def test_mine_covers_nested_move(self):
        f = Fake([agent(moving=MOVING), agent(moving=WALKING),
                  agent(mining=MINING), agent(crafting_queue=CRAFTING)])
        out = body(f.run({"until": "mine"}))
        self.assertEqual((out["reason"], out["polls"]), ("completed", 4))

    def test_craft_ignores_last_error(self):
        f = Fake([agent(crafting_queue=CRAFTING),
                  agent(last_error="stuck", moving=MOVING)])
        out = body(f.run({"until": "craft"}))
        self.assertEqual((out["reason"], out["polls"]), ("completed", 2))

    def test_idle_default(self):
        f = Fake([agent(moving=MOVING), agent(mining=MINING),
                  agent(crafting_queue=CRAFTING), agent()])
        out = body(f.run({}))
        self.assertEqual(out["until"], "idle")
        self.assertEqual((out["reason"], out["polls"]), ("completed", 4))

    def test_seconds(self):
        f = Fake([agent(moving=MOVING)])
        out = body(f.run({"until": "seconds", "seconds": 2}))
        self.assertEqual(f.sleeps, [2.0])
        self.assertEqual((out["reason"], out["polls"]), ("completed", 2))
        self.assertEqual(out["ticks_elapsed"], 120)

    def test_last_error(self):
        for until in ("move", "mine", "idle"):
            with self.subTest(until=until):
                f = Fake([agent(moving=MOVING), agent(last_error="stuck")])
                out = body(f.run({"until": until}))
                self.assertEqual(out["reason"], "error")
                self.assertEqual(out["agent"]["last_error"], "stuck")

    def test_no_agent_initially(self):
        f = Fake([None])
        out = body(f.run({"until": "move"}))
        self.assertEqual((out["reason"], out["polls"]), ("completed", 1))
        self.assertIsNone(out["agent"])
        self.assertEqual(f.sleeps, [])

    def test_agent_vanishes(self):
        for args in ({"until": "craft"}, {"until": "seconds", "seconds": 1}):
            with self.subTest(args=args):
                f = Fake([agent(crafting_queue=CRAFTING), None])
                out = body(f.run(args))
                self.assertEqual(out["reason"], "error")
                self.assertIsNone(out["agent"])

    def test_timeout_and_paused(self):
        f = Fake([agent(moving=MOVING)], paused=True)
        out = body(f.run({"until": "move", "timeout_s": 1.1}))
        self.assertEqual(out["reason"], "timeout")
        self.assertEqual(out["ticks_elapsed"], 0)
        self.assertAlmostEqual(sum(f.sleeps), 1.1)
        self.assertLessEqual(max(f.sleeps), mcp_wait.POLL_INTERVAL_S)
        self.assertIn("moving", out["agent"])

    def test_default_timeout(self):
        f = Fake([agent(moving=MOVING)])
        out = body(f.run({"until": "move"}))
        self.assertEqual((out["reason"], out["waited_s"]), ("timeout", 30.0))

    def test_finish_on_last_poll_is_completed(self):
        f = Fake([agent(moving=MOVING)] * 4 + [agent()])
        out = body(f.run({"until": "move", "timeout_s": 1}))
        self.assertEqual(out["waited_s"], 1.0)
        self.assertEqual(out["reason"], "completed")


class TestWaitErrors(unittest.TestCase):
    def test_rcon_error_propagates(self):
        err = tool_result("rcon unreachable", is_error=True)
        for args in ({}, {"until": "seconds", "seconds": 1}):
            self.assertEqual(Fake([err]).run(args), err)
            later = Fake([agent(moving=MOVING), err])
            self.assertEqual(later.run(args), err)

    def test_raised_transport_error(self):
        def boom():
            raise RconError("down")
        res = mcp_wait.call_wait_tool({}, state_fn=boom)
        self.assertTrue(res["isError"])

    def test_malformed_state(self):
        bad = ["nope", "[]", "{}", '{"tick":true}', '{"tick":"5"}',
               '{"tick":NaN}', '{"tick":1,"agent":[]}']
        for text in bad:
            with self.subTest(text=text):
                res = Fake([tool_result(text)]).run({})
                self.assertTrue(res["isError"])
                self.assertEqual(res["content"][0]["text"],
                                 mcp_wait.ERR_WAIT_STATE)

    def test_bad_arguments(self):
        huge = 10 ** 400
        cases = [
            None, [], "move", {"foo": 1}, {"until": "walk"},
            {"until": None}, {"until": ["move"]},
            {"until": "seconds"},
            {"until": "seconds", "seconds": 1, "timeout_s": 5},
            {"until": "seconds", "seconds": 1, "timeout_s": None},
            {"until": "move", "seconds": 1},
            {"until": "move", "seconds": None},
        ]
        for v in (True, "5", None, huge, float("nan"), float("inf"),
                  -1, 0, 45.1):
            cases.append({"until": "seconds", "seconds": v})
            cases.append({"timeout_s": v})
        cases.append({"timeout_s": 0.5})
        for args in cases:
            with self.subTest(args=args):
                f = Fake([agent()])
                res = f.run(args)
                self.assertTrue(res["isError"])
                self.assertEqual(res["content"][0]["text"], "bad arguments")
                self.assertEqual(f.calls, 0)

    def test_valid_bounds(self):
        v = mcp_wait.validate_wait_args
        self.assertEqual(v({}), ("idle", 30.0))
        self.assertEqual(v({"timeout_s": 1}), ("idle", 1.0))
        self.assertEqual(v({"until": "move", "timeout_s": 45}),
                         ("move", 45.0))
        self.assertEqual(v({"until": "seconds", "seconds": 0.1}),
                         ("seconds", 0.1))


class TestWaitRegistration(unittest.TestCase):
    def test_dispatch(self):
        mod = load_server()
        raw = state(5, agent())["content"][0]["text"]
        with mock.patch("mcp_actions.remote_call", return_value=raw) as rc:
            out = body(mod._dispatch_tool_call("wait", {"until": "move"}))
        rc.assert_called_once_with("get_state")
        self.assertEqual(out["tick"], 5)

    def test_schema_and_silence(self):
        mod = load_server()
        names = [t["name"] for t in mod.TOOLS]
        self.assertLess(names.index("wait"), len(names) - 3)
        tool = mod.TOOLS[names.index("wait")]
        self.assertEqual(tool["annotations"],
                         {"readOnlyHint": True, "idempotentHint": True})
        schema = tool["inputSchema"]
        self.assertFalse(schema["additionalProperties"])
        props = schema["properties"]
        self.assertEqual(tuple(props["until"]["enum"]),
                         mcp_wait.WAIT_UNTIL_MODES)
        self.assertNotIn("default", props["timeout_s"])
        for key in ("seconds", "timeout_s"):
            self.assertEqual(props[key]["maximum"], mcp_wait.MAX_WAIT_S)
        self.assertNotIn("wait", mcp_announce.ANNOUNCE_TOOLS)


if __name__ == "__main__":
    unittest.main()
