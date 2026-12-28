"""Unit tests for the run-monitor 2D HTML5 canvas World Viewport (#934)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from collector import PollResult, collect_snapshot  # noqa: E402
from history import RunHistoryStore  # noqa: E402
from state import RunState  # noqa: E402
from trace_tail import TraceSnapshot  # noqa: E402
import viewport  # noqa: E402


def _empty_trace() -> TraceSnapshot:
    return TraceSnapshot(
        available=False,
        events=[],
        total_seen=0,
        skipped_lines=0,
        last_event_ts=None,
        last_event_epoch=None,
    )


class TestViewportProjection(unittest.TestCase):
    def test_extract_entities_footprints_ghosts_and_skip_character(self) -> None:
        observe = {
            "entities": [
                {"name": "character", "position": {"x": 0.0, "y": 0.0}},
                {"name": "item-on-ground", "position": {"x": 1.0, "y": 1.0}},
                {
                    "name": "stone-furnace",
                    "type": "furnace",
                    "position": {"x": 2.0, "y": 3.0},
                    "tile_width": 2,
                    "tile_height": 2,
                    "status": "working",
                    "unit_number": 42,
                },
                {
                    "name": "entity-ghost",
                    "ghost": True,
                    "ghost_name": "transport-belt",
                    "type": "entity-ghost",
                    "position": {"x": 4.5, "y": 3.5},
                    "direction": "east",
                },
                {
                    "name": "burner-inserter",
                    "type": "inserter",
                    "position": {"x": 3.5, "y": 3.5},
                    "direction": 4,
                    "collision_box": {
                        "left_top": {"x": -0.35, "y": -0.35},
                        "right_bottom": {"x": 0.35, "y": 0.35},
                    },
                },
            ]
        }
        rows = viewport.extract_viewport_entities(observe, center_x=0.0, center_y=0.0)
        names = [r["name"] for r in rows]
        self.assertNotIn("character", names)
        self.assertNotIn("item-on-ground", names)
        self.assertEqual(len(rows), 3)

        furnace = next(r for r in rows if r["name"] == "stone-furnace")
        self.assertEqual((furnace["w"], furnace["h"]), (2.0, 2.0))
        self.assertEqual(furnace["status"], "working")
        self.assertEqual(furnace["unit_number"], 42)

        ghost = next(r for r in rows if r["name"] == "transport-belt")
        self.assertTrue(ghost.get("ghost"))
        self.assertEqual(ghost["dir"], 90)

        ins = next(r for r in rows if r["name"] == "burner-inserter")
        self.assertEqual(ins["dir"], 90)
        self.assertEqual((ins["w"], ins["h"]), (0.7, 0.7))

    def test_extract_patches_normalizes_resources_and_water(self) -> None:
        raw = [
            {
                "kind": "resources",
                "name": "iron-ore",
                "centroid": {"x": -20.4, "y": 12.6},
                "tile_count": 120,
                "total_amount": 180000,
                "bbox": {
                    "left_top": {"x": -26.0, "y": 8.0},
                    "right_bottom": {"x": -14.0, "y": 17.0},
                },
            },
            # Live find_patches(kind="water") omits "name" (find_patches.lua).
            {
                "kind": "water",
                "centroid": {"x": 30.0, "y": -15.0},
                "tile_count": 200,
            },
        ]
        out = viewport.extract_viewport_patches(raw)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["name"], "iron-ore")
        self.assertEqual(out[0]["total_amount"], 180000)
        self.assertIn("bbox", out[0])
        self.assertEqual(out[1]["kind"], "water")
        self.assertEqual(out[1]["name"], "water")

    def test_trail_appends_dedupes_and_caps(self) -> None:
        trail: list[dict[str, float]] = []
        viewport.update_trail(trail, {"x": 0.0, "y": 0.0}, max_points=3, min_step=0.5)
        # Sub-threshold micro-jitter ignored
        viewport.update_trail(trail, {"x": 0.2, "y": 0.1}, max_points=3, min_step=0.5)
        self.assertEqual(len(trail), 1)
        for i in range(1, 5):
            viewport.update_trail(
                trail, {"x": float(i), "y": 0.0}, max_points=3, min_step=0.5
            )
        self.assertEqual(len(trail), 3)
        self.assertEqual([p["x"] for p in trail], [2.0, 3.0, 4.0])


class TestViewportIntegration(unittest.TestCase):
    def test_snapshot_contains_viewport_and_clears_trail_on_world_reset(self) -> None:
        st = RunState(target="smelt-iron", history=RunHistoryStore(None))
        poll1 = PollResult(
            connected=True,
            state={
                "tick": 1200,
                "agent": {
                    "position": {"x": 5.0, "y": -2.0},
                    "surface": "nauvis",
                    "moving": {"moving": True, "goal": {"x": 10.0, "y": -2.0}},
                },
                "surfaces": [{"name": "nauvis"}],
            },
            observe={
                "entities": [
                    {
                        "name": "stone-furnace",
                        "type": "furnace",
                        "position": {"x": 6.0, "y": -2.0},
                        "tile_width": 2,
                        "tile_height": 2,
                    }
                ]
            },
            patches=[
                {
                    "kind": "resources",
                    "name": "coal",
                    "centroid": {"x": 12.0, "y": 4.0},
                    "tile_count": 50,
                }
            ],
        )
        snap1 = st.update(poll1, _empty_trace(), now=100.0)
        vp1 = snap1["viewport"]
        self.assertEqual(vp1["surface"], "nauvis")
        self.assertEqual(vp1["agent"]["x"], 5.0)
        self.assertTrue(vp1["agent"]["moving"])
        self.assertEqual(len(vp1["entities"]), 1)
        self.assertEqual(len(vp1["patches"]), 1)
        self.assertEqual(len(vp1["trail"]), 1)

        # World reset (tick drops 1200 -> 60): trail clears and restarts at new pos.
        poll2 = PollResult(
            connected=True,
            state={
                "tick": 60,
                "agent": {"position": {"x": 0.5, "y": 0.5}, "surface": "nauvis"},
            },
            observe={"entities": []},
        )
        snap2 = st.update(poll2, _empty_trace(), now=105.0)
        self.assertEqual(snap2["viewport"]["trail"], [{"x": 0.5, "y": 0.5}])

    def test_collector_collects_patches_when_supported(self) -> None:
        class _Actions:
            def call_tool(self, name: str):
                if name == "ping":
                    return {"content": [{"text": json.dumps({"ok": "pong", "mcp_version": "0.1", "mod_version": "0.1"})}]}
                if name == "get_state":
                    return {"content": [{"text": json.dumps({"tick": 60, "agent": {"position": {"x": 0, "y": 0}}})}]}
                return {"isError": True, "content": [{"text": "unexpected"}]}

            def call_inventory_tool(self):
                return {"content": [{"text": json.dumps({"inventories": {"main": {"items": []}}})}]}

            def call_action_tool(self, name: str, args: dict):
                if name == "get_research":
                    return {"content": [{"text": json.dumps({"researched": []})}]}
                if name == "observe":
                    return {"content": [{"text": json.dumps({"entities": []})}]}
                if name == "observe_counts":
                    return {"content": [{"text": json.dumps({"counts": {}, "status_counts": {}})}]}
                if name == "milestone_snapshot":
                    return {"content": [{"text": json.dumps({"production": {"all": {}}, "entities": {}, "researched": []})}]}
                if name == "find_patches":
                    kind = args["kind"]
                    cluster = (
                        {"name": "iron-ore", "centroid": {"x": 10, "y": 10}, "tile_count": 40}
                        if kind == "resources"
                        else {"centroid": {"x": -12, "y": 8}, "tile_count": 60}
                    )
                    return {"content": [{"text": json.dumps({"clusters": [cluster]})}]}
                return {"isError": True, "content": [{"text": "unknown"}]}

        res = collect_snapshot(actions=_Actions())
        self.assertTrue(res.connected)
        self.assertIsNotNone(res.patches)
        self.assertEqual(len(res.patches or []), 2)
        normalized = viewport.extract_viewport_patches(res.patches)
        self.assertEqual({p["name"] for p in normalized}, {"iron-ore", "water"})

    def test_index_html_has_world_canvas_and_controls(self) -> None:
        html = (_HERE / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="world-canvas"', html)
        self.assertIn('id="chk-vp-follow"', html)
        self.assertIn('id="viewport-tooltip"', html)
        self.assertIn("renderViewport(snap)", html)
        self.assertIn("Math.max(1.0, Math.min(40", html)
        self.assertNotIn("var(--mono)", html.split("function drawViewport")[1].split("function renderViewport")[0])

    def test_viewport_entities_preferred_with_truncation_and_observe_fallback(self) -> None:
        st = RunState(target="smelt-iron", history=RunHistoryStore(None))
        poll = PollResult(
            connected=True,
            state={
                "tick": 600,
                "agent": {"position": {"x": 0.0, "y": 0.0}, "surface": "nauvis"},
            },
            observe={"entities": [{"name": "iron-chest", "type": "container", "position": {"x": 1, "y": 1}}]},
            viewport_entities={
                "entities": [
                    {"name": "transport-belt", "type": "transport-belt", "position": {"x": i, "y": 0}}
                    for i in range(120)
                ],
                "total": 240,
                "truncated": True,
                "radius": 128,
            },
        )
        snap = st.update(poll, _empty_trace(), now=100.0)
        vp = snap["viewport"]
        self.assertEqual(vp["radius"], 128)
        self.assertEqual(len(vp["entities"]), 120)
        self.assertEqual(vp["total_entities"], 240)
        self.assertTrue(vp["truncated"])

        # Fallback to observe when viewport_entities is None (older mod).
        poll_fallback = PollResult(
            connected=True,
            state={
                "tick": 660,
                "agent": {"position": {"x": 0.0, "y": 0.0}, "surface": "nauvis"},
            },
            observe={"entities": [{"name": "iron-chest", "type": "container", "position": {"x": 1, "y": 1}}]},
            viewport_entities=None,
        )
        snap2 = st.update(poll_fallback, _empty_trace(), now=105.0)
        self.assertEqual(len(snap2["viewport"]["entities"]), 1)
        self.assertEqual(snap2["viewport"]["entities"][0]["name"], "iron-chest")

    def test_viewport_entities_mod_lua_contract(self) -> None:
        mod_dir = _HERE.parent / "factorio-api" / "mod" / "factogent-api"
        vp_lua = (mod_dir / "viewport_entities.lua").read_text(encoding="utf-8")
        ctrl_lua = (mod_dir / "control.lua").read_text(encoding="utf-8")
        self.assertIn("viewport_entities.RADIUS_DEFAULT = 128", vp_lua)
        self.assertIn("viewport_entities.RADIUS_MAX = 256", vp_lua)
        self.assertIn("viewport_entities.LIMIT_DEFAULT = 1500", vp_lua)
        self.assertIn("viewport_entities.LIMIT_MAX = 3000", vp_lua)
        self.assertIn("function viewport_entities.run(args)", vp_lua)
        self.assertIn('require("viewport_entities")', ctrl_lua)
        self.assertIn("viewport_entities = function(args)", ctrl_lua)


if __name__ == "__main__":
    unittest.main()
