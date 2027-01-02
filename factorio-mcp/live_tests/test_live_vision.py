#!/usr/bin/env python3
"""Live RCON tests: vision domain (#832 split).

terrain/observe/vision, find_nearest, patches, place_preview. Pure move from the ``factorio-mcp/test_live.py``
monolith: assertions and fixtures unchanged; shared fixtures +
``LiveTestCase`` live in ``live_tests/support.py``. Run standalone:
``cd factorio-mcp && FACTOGENT_LIVE=1 python3 -m unittest live_tests.test_live_vision``.
"""

from __future__ import annotations

import base64
import json
import math
import os
import time
from typing import Any
import unittest

from live_tests.support import (
    LiveTestCase, _destroy_nearby, _discover_cliff_area,
    _ensure_agent_visible, _force_recreate_agent_character,
    _insert_main_items, _insert_main_items_batch,
    _nearest_placeable_ore, _poll, _rcon_exec, _set_recipe_enabled,
    _teleport_agent_near, _teleport_agent_to_spawn, _wait_ticks,
)


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestVision(LiveTestCase):
    def test_inspect_terrain_charted_only(self) -> None:
        """#358/#366/#591: charted terrain; fog outside ±200; water after starting chart.

        Seed-agnostic fixture (#767). After orphan bootstrap/ensure, freeplay-style
        ±200 starting chart (#591) + continuous 5×5 vision (#366/#468) explore spawn;
        a point outside ±200 stays empty without a long walk.
        """
        session = self._shared
        try:
            session.initialize()
            # Touch ensure/vision via a short land move so spawn pad is charted.
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            near = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 0, "y": 0, "radius": 8},
                },
            )["result"]
            self.assertFalse(near.get("isError"), near)
            near_obj = json.loads(near["content"][0]["text"])
            self.assertTrue(near_obj.get("ok"))
            self.assertEqual(near_obj.get("radius"), 8)
            self.assertGreater(int(near_obj.get("charted_tiles") or 0), 0)
            self.assertIn("counts", near_obj)
            self.assertIn("walkable", near_obj)
            self.assertIn("blocked", near_obj)
            self.assertIn("flags", near_obj)
            self.assertIsInstance(near_obj.get("sample"), list)
            self.assertLessEqual(len(near_obj["sample"]), 20)
            print(
                f"[live] inspect_terrain near spawn charted={near_obj['charted_tiles']} "
                f"walkable={near_obj['walkable']} blocked={near_obj['blocked']}"
            )

            # Outside freeplay ±200 starting chart (still far from continuous
            # 5×5). Discover an uncharted probe point: residual orphan-vision
            # marks from earlier runs can chart a fixed point on a reused
            # world (#767), so try a fan of far probes and use the first fog.
            outside_obj: dict = {}
            outside_pt: tuple[float, float] | None = None
            for px, py in (
                (300.0, 0.0), (0.0, 300.0), (-300.0, 0.0), (0.0, -300.0),
                (260.0, 180.0), (-260.0, -180.0), (180.0, 260.0), (-180.0, -260.0),
                (340.0, 120.0), (-340.0, -120.0), (120.0, -340.0), (-120.0, 340.0),
            ):
                probe = session.request(
                    "tools/call",
                    {
                        "name": "inspect_terrain",
                        "arguments": {"x": px, "y": py, "radius": 4},
                    },
                )["result"]
                self.assertFalse(probe.get("isError"), probe)
                pobj = json.loads(probe["content"][0]["text"])
                self.assertTrue(pobj.get("ok"))
                if int(pobj.get("charted_tiles") or 0) == 0:
                    outside_obj = pobj
                    outside_pt = (px, py)
                    break
            self.assertIsNotNone(
                outside_pt, "no uncharted point beyond ±200 (world over-charted?)"
            )
            print(
                "[live] inspect_terrain outside ±200 → empty charted payload "
                f"at {outside_pt}"
            )

            far = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 50000.0, "y": 50000.0, "radius": 4},
                },
            )["result"]
            self.assertFalse(far.get("isError"), far)
            far_obj = json.loads(far["content"][0]["text"])
            self.assertTrue(far_obj.get("ok"))
            self.assertEqual(int(far_obj.get("charted_tiles") or 0), 0)
            self.assertEqual(int(far_obj.get("walkable") or 0), 0)
            self.assertEqual(int(far_obj.get("blocked") or 0), 0)
            print("[live] inspect_terrain far fog → empty charted payload")

            # Fixture: water inside freeplay ±200 starting chart (#591 / #468).
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local found=nil;"
                "for _,t in pairs(s.find_tiles_filtered{area={{-200,-200},{200,200}},"
                "name={'water','water-shallow','water-mud','deepwater','deepwater-green',"
                "'water-green','water-wube'}}) do "
                "found=t; break end;"
                "if found then "
                "rcon.print(helpers.table_to_json({x=found.position.x,y=found.position.y,"
                "name=found.name}))"
                " else rcon.print('none') end"
            )
            water_out = _rcon_exec(f"/silent-command {lua}").strip()
            if water_out and water_out != "none":
                water_pos = json.loads(water_out)
                water = session.request(
                    "tools/call",
                    {
                        "name": "inspect_terrain",
                        "arguments": {
                            "x": water_pos["x"],
                            "y": water_pos["y"],
                            "radius": 2,
                        },
                    },
                )["result"]
                self.assertFalse(water.get("isError"), water)
                water_obj = json.loads(water["content"][0]["text"])
                self.assertTrue(water_obj.get("ok"))
                self.assertGreater(int(water_obj.get("charted_tiles") or 0), 0)
                self.assertTrue((water_obj.get("flags") or {}).get("water"))
                self.assertGreater(int(water_obj.get("blocked") or 0), 0)
                print(
                    f"[live] inspect_terrain water@{water_pos} "
                    f"flags={water_obj.get('flags')} blocked={water_obj.get('blocked')}"
                )
            else:
                print("[live] inspect_terrain: no water tile in ±200 (skip water assert)")
        finally:
            session.close()

    def test_inspect_terrain_cliff_entities(self) -> None:
        """#630: FoW-gated cliff entities on inspect_terrain + observe type=cliff.

        Seed-agnostic (#767): ``_discover_cliff_area`` generates rings outward
        until cliff entities exist (fresh 1111111111 world: nearest ~323 tiles
        out). Headless chart can't reach that far (no players on the force; the
        console can't write the mod's isolated explored-set), so the fixture
        teleports the agent beside the cliffs and lets the mod's orphan
        ``chart_vision`` mark the 5×5 window; teardown returns the agent to
        spawn. Soft-brick / pocket escape is OOS.
        """
        import time

        session = self._shared
        cliff_pos: dict | None = None
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # Control: open grass near spawn should not invent cliffs.
            clear = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 0, "y": 0, "radius": 8},
                },
            )["result"]
            self.assertFalse(clear.get("isError"), clear)
            clear_obj = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_obj.get("ok"))
            self.assertGreater(int(clear_obj.get("charted_tiles") or 0), 0)
            self.assertFalse((clear_obj.get("flags") or {}).get("cliff"))
            self.assertNotIn("cliffs", clear_obj)
            self.assertNotIn("cliff_count", clear_obj)
            print("[live] inspect_terrain spawn control → flags.cliff=false, no cliffs")

            # Locate real cliffs (generate rings; never chart), bookkeep (#468).
            cliff_pos = _discover_cliff_area()
            self.assertIsNotNone(
                cliff_pos,
                "no cliff entities within 640 tiles of spawn "
                "(fresh QA baseline 1111111111 has cliffs ~323 out)",
            )
            self.assertEqual(cliff_pos.get("name"), "cliff")
            # Put the agent beside the cliffs so the mod's orphan vision marks
            # the surrounding chunks (headless chart can't reach this far).
            self.assertTrue(
                _teleport_agent_near(float(cliff_pos["x"]), float(cliff_pos["y"])),
                "could not teleport agent beside discovered cliffs",
            )
            # ≥30-tick idle vision cadence marks the 5×5 window (#831: real
            # ticks, not wall clock — fast at 8×, correct at 1×).
            _wait_ticks(session, 30)

            terrain = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "radius": 12,
                    },
                },
            )["result"]
            self.assertFalse(terrain.get("isError"), terrain)
            terrain_obj = json.loads(terrain["content"][0]["text"])
            self.assertTrue(terrain_obj.get("ok"))
            self.assertGreater(int(terrain_obj.get("charted_tiles") or 0), 0)
            self.assertTrue((terrain_obj.get("flags") or {}).get("cliff"))
            cliffs = terrain_obj.get("cliffs")
            self.assertIsInstance(cliffs, list)
            self.assertGreater(len(cliffs), 0)
            self.assertLessEqual(len(cliffs), 20)
            self.assertGreater(int(terrain_obj.get("cliff_count") or 0), 0)
            self.assertIn("name", cliffs[0])
            self.assertIn("x", cliffs[0])
            self.assertIn("y", cliffs[0])
            # walkable remains tile SoT — do not require grass flipped to blocked.
            self.assertIn("walkable", terrain_obj)
            print(
                f"[live] inspect_terrain cliffs@{cliff_pos} "
                f"count={terrain_obj.get('cliff_count')} sample={len(cliffs)}"
            )

            # Fog: same world cliffs beyond explored bookkeeping must not leak.
            fog = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 50000.0, "y": 50000.0, "radius": 8},
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertEqual(int(fog_obj.get("charted_tiles") or 0), 0)
            self.assertFalse((fog_obj.get("flags") or {}).get("cliff"))
            self.assertNotIn("cliffs", fog_obj)
            print("[live] inspect_terrain far fog → no cliff peek")

            # observe / observe_counts / find_nearest type=cliff (no force).
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "radius": 16,
                        "type": "cliff",
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            self.assertTrue(obs_obj.get("ok"))
            entities = obs_obj.get("entities") or []
            self.assertGreater(len(entities), 0)
            self.assertEqual(entities[0].get("type"), "cliff")
            print(f"[live] observe type=cliff matched={len(entities)}")

            # force=player may correctly be empty (neutral cliffs) — document, do not fail.
            forced = session.request(
                "tools/call",
                {
                    "name": "observe_counts",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "radius": 16,
                        "type": "cliff",
                        "force": "player",
                    },
                },
            )["result"]
            self.assertFalse(forced.get("isError"), forced)
            forced_obj = json.loads(forced["content"][0]["text"])
            self.assertTrue(forced_obj.get("ok"))
            print(
                f"[live] observe_counts type=cliff force=player "
                f"matched={forced_obj.get('matched')}"
            )

            nearest = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": cliff_pos["x"],
                        "y": cliff_pos["y"],
                        "type": "cliff",
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(nearest.get("isError"), nearest)
            nearest_obj = json.loads(nearest["content"][0]["text"])
            self.assertTrue(nearest_obj.get("ok"))
            self.assertIn("hit", nearest_obj)
            self.assertEqual(nearest_obj["hit"].get("type"), "cliff")
            print(
                f"[live] find_nearest type=cliff hit@{nearest_obj['hit'].get('position')}"
            )
        finally:
            if cliff_pos:
                try:
                    _teleport_agent_to_spawn()
                except Exception:  # noqa: BLE001 — teardown best-effort
                    pass
            session.close()

    def test_find_nearest_charted_only(self) -> None:
        """#367: charted nearest; fog miss empty; uncharted candidates ignored.

        Seed-agnostic fixture (#767). Relies on orphan vision/ensure chart near spawn.
        """
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # Missing filters → bad arguments (surfaced as action/isError path).
            bad = session.request(
                "tools/call",
                {"name": "find_nearest", "arguments": {"x": 0, "y": 0}},
            )["result"]
            self.assertTrue(bad.get("isError"), bad)

            fog = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 50000.0,
                        "y": 50000.0,
                        "resource_name": "iron-ore",
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertNotIn("hit", fog_obj)
            self.assertEqual(int(fog_obj.get("charted_chunks_searched") or 0), 0)
            print("[live] find_nearest far fog → empty hit")

            # Near ore inside spawn vision (±~96 tiles / 5×5 chunks); far ore stays fog.
            # No force.chart fixture — headless never completes engine chart (#468).
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local near=nil; local far=nil;"
                "for _,e in pairs(s.find_entities_filtered{area={{-96,-96},{96,96}},"
                "type='resource',name='iron-ore'}) do "
                "local d=e.position.x*e.position.x+e.position.y*e.position.y;"
                "if not near or d<(near.position.x*near.position.x+near.position.y*near.position.y) then "
                "near=e end end;"
                "for _,e in pairs(s.find_entities_filtered{area={{800,800},{1200,1200}},"
                "type='resource',name='iron-ore'}) do far=e; break end;"
                "rcon.print(helpers.table_to_json({"
                "near=near and {x=near.position.x,y=near.position.y,name=near.name} or nil,"
                "far=far and {x=far.position.x,y=far.position.y,name=far.name} or nil}))"
            )
            ore_out = _rcon_exec(f"/silent-command {lua}").strip()
            ore_info = json.loads(ore_out) if ore_out else {}
            near = ore_info.get("near")
            if near:
                hit = session.request(
                    "tools/call",
                    {
                        "name": "find_nearest",
                        "arguments": {
                            "x": 0,
                            "y": 0,
                            "resource_name": "iron-ore",
                            "max_radius": 256,
                        },
                    },
                )["result"]
                self.assertFalse(hit.get("isError"), hit)
                hit_obj = json.loads(hit["content"][0]["text"])
                self.assertTrue(hit_obj.get("ok"))
                self.assertIn("hit", hit_obj)
                self.assertEqual(hit_obj["hit"].get("name"), "iron-ore")
                self.assertEqual(hit_obj["hit"].get("kind"), "resource")
                self.assertGreater(int(hit_obj.get("charted_chunks_searched") or 0), 0)
                hx = float(hit_obj["hit"]["position"]["x"])
                hy = float(hit_obj["hit"]["position"]["y"])
                # Hit proves position-chunk explore (agent.is_chunk_explored); do not
                # assert raw is_chunk_charted under headless (#468 / Rseding).
                self.assertLessEqual(abs(hx), 96.0)
                self.assertLessEqual(abs(hy), 96.0)
                # Far unexplored must not win over nearer explored.
                far = ore_info.get("far")
                if far:
                    far_d2 = float(far["x"]) ** 2 + float(far["y"]) ** 2
                    near_d2 = float(near["x"]) ** 2 + float(near["y"]) ** 2
                    if far_d2 > near_d2:
                        self.assertLess(hx * hx + hy * hy, far_d2)
                # #863: hit.amount is the charted patch total, in parity
                # with ore_patch_details at the same position.
                near_hit = hit_obj["hit"]
                det = session.request(
                    "tools/call",
                    {
                        "name": "ore_patch_details",
                        "arguments": {"x": hx, "y": hy},
                    },
                )["result"]
                self.assertFalse(det.get("isError"), det)
                details = json.loads(det["content"][0]["text"])
                self.assertTrue(details.get("found"), details)
                self.assertGreaterEqual(near_hit["tile_count"], 1)
                self.assertEqual(near_hit["tile_count"], details["tile_count"])
                self.assertEqual(near_hit["amount"], details["total_amount"])
                for flag in ("touches_fog", "truncated"):
                    if details.get(flag) is True:
                        self.assertIs(near_hit.get(flag), True, flag)
                    else:
                        self.assertNotIn(flag, near_hit)
                print(
                    f"[live] find_nearest patch total OK "
                    f"amount={near_hit['amount']} "
                    f"tiles={near_hit['tile_count']}"
                )
                print(
                    f"[live] find_nearest iron-ore hit@{hit_obj['hit']['position']} "
                    f"dist={hit_obj['hit'].get('distance')} position-chunk-charted"
                )
            else:
                print("[live] find_nearest: no iron-ore in ±200 (skip hit assert)")
        finally:
            session.close()

    def test_find_nearest_water_charted(self) -> None:
        """#570: water=true / tile= → kind=tile; fog empty; not type=water magic.

        Seed-agnostic fixture (#767). Starting chart / orphan vision should expose
        coast water near spawn (deepwater location is seed-dependent; the tool
        discovers it, nothing is pinned to a retired-seed coord).
        """
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # water=false → bad arguments (true-only).
            bad_false = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {"x": 0, "y": 0, "water": False},
                },
            )["result"]
            self.assertTrue(bad_false.get("isError"), bad_false)

            # Far fog control: no charted chunks → omit hit.
            fog = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 50000.0,
                        "y": 50000.0,
                        "water": True,
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertNotIn("hit", fog_obj)
            self.assertEqual(int(fog_obj.get("charted_chunks_searched") or 0), 0)
            print("[live] find_nearest water far fog → empty hit")

            hit = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 0,
                        "y": 0,
                        "water": True,
                        "max_radius": 256,
                    },
                },
            )["result"]
            self.assertFalse(hit.get("isError"), hit)
            hit_obj = json.loads(hit["content"][0]["text"])
            self.assertTrue(hit_obj.get("ok"))
            if "hit" in hit_obj:
                self.assertEqual(hit_obj["hit"].get("kind"), "tile")
                self.assertIn("water", str(hit_obj["hit"].get("name") or ""))
                self.assertNotIn("type", hit_obj["hit"])
                self.assertNotIn("unit_number", hit_obj["hit"])
                self.assertGreater(int(hit_obj.get("charted_chunks_searched") or 0), 0)
                print(
                    f"[live] find_nearest water=true hit@{hit_obj['hit']['position']} "
                    f"name={hit_obj['hit'].get('name')} dist={hit_obj['hit'].get('distance')}"
                )
            else:
                print("[live] find_nearest water=true: no charted water in ±256 (skip hit)")

            # type=water stays entity-type (not tile magic) — expect miss or non-tile.
            typed = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": 0,
                        "y": 0,
                        "type": "water",
                        "max_radius": 64,
                    },
                },
            )["result"]
            self.assertFalse(typed.get("isError"), typed)
            typed_obj = json.loads(typed["content"][0]["text"])
            self.assertTrue(typed_obj.get("ok"))
            if "hit" in typed_obj:
                self.assertNotEqual(typed_obj["hit"].get("kind"), "tile")
            print("[live] find_nearest type=water is not tile magic OK")
        finally:
            session.close()

    def test_find_patches_macro_regions(self) -> None:
        """#735: charted macro clusters — resources / water / factory + FoW.

        Origin defaults to the agent character; existence assertions are
        discover-then-assert (#766/#767): ``find_nearest`` (shared charted
        gate) decides which ores / water must appear within 512 — no fixed
        per-seed expectation. Factory fixture uses RCON create_entity
        (raise_built=false) near the agent and is destroyed afterwards.
        """
        bearings = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"}
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            def call_patches(arguments: dict[str, Any]) -> dict[str, Any]:
                res = session.request(
                    "tools/call",
                    {"name": "find_patches", "arguments": arguments},
                )
                self.assertFalse(res["result"].get("isError", False), res)
                return json.loads(res["result"]["content"][0]["text"])

            # Bad args: unknown kind / resource_name on a non-resources kind.
            bad_kind = session.request(
                "tools/call",
                {"name": "find_patches", "arguments": {"kind": "bogus"}},
            )["result"]
            self.assertTrue(bad_kind.get("isError"), bad_kind)
            bad_filter = session.request(
                "tools/call",
                {
                    "name": "find_patches",
                    "arguments": {"kind": "water", "resource_name": "iron-ore"},
                },
            )["result"]
            self.assertTrue(bad_filter.get("isError"), bad_filter)

            # (e) Far uncharted → zero scanned chunks, zero clusters.
            fog = call_patches(
                {
                    "x": 50000.0,
                    "y": 50000.0,
                    "kind": "resources",
                    "max_radius": 64,
                }
            )
            self.assertTrue(fog.get("ok"))
            self.assertEqual(int(fog["charted_chunks_scanned"]), 0)
            self.assertEqual(int(fog["total_clusters"]), 0)
            print("[live] find_patches far fog → 0 chunks / 0 clusters")

            # (a) Resources at agent origin: distinct patch clusters.
            res = call_patches({"max_radius": 512})
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("kind"), "resources")
            self.assertGreater(int(res["charted_chunks_scanned"]), 0)
            self.assertGreaterEqual(int(res["total_clusters"]), 1)
            seen_names: set[str] = set()
            for cluster in res["clusters"]:
                seen_names.add(str(cluster.get("name")))
                self.assertGreater(int(cluster["total_amount"]), 0)
                self.assertGreater(int(cluster["tile_count"]), 0)
                self.assertIn("left_top", cluster["bbox"])
                self.assertIn("right_bottom", cluster["bbox"])
                self.assertIn("x", cluster["centroid"])
                self.assertIn("y", cluster["centroid"])
                self.assertIn("x", cluster["nearest_tile"])
                self.assertIn("y", cluster["nearest_tile"])
                self.assertGreaterEqual(float(cluster["distance"]), 0.0)
                self.assertIn(cluster.get("bearing"), bearings)
            # Seed-agnostic (#766/#767): discover-then-assert — every ore that
            # ``find_nearest`` (shared charted gate, find_nearest.lua helpers)
            # sees within 512 must appear among the clusters; no fixed per-seed
            # ore set is assumed.
            state0 = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state0.get("isError", False), state0)
            pos0 = json.loads(state0["content"][0]["text"])["agent"]["position"]
            ax0, ay0 = float(pos0["x"]), float(pos0["y"])
            charted_ores: set[str] = set()
            for ore in ("iron-ore", "copper-ore", "coal", "stone"):
                probe = session.request(
                    "tools/call",
                    {
                        "name": "find_nearest",
                        "arguments": {
                            "x": ax0,
                            "y": ay0,
                            "resource_name": ore,
                            "max_radius": 512,
                        },
                    },
                )["result"]
                self.assertFalse(probe.get("isError", False), probe)
                probe_obj = json.loads(probe["content"][0]["text"])
                if "hit" in probe_obj:
                    charted_ores.add(ore)
                    self.assertIn(
                        ore,
                        seen_names,
                        f"{ore} charted within 512 (find_nearest hit) but "
                        "missing from find_patches resource clusters",
                    )
            print(f"[live] find_patches resources → {sorted(seen_names)}")

            # (b) resource_name filter narrows cleanly (existence gated on the
            # charted-ore probe above — seed-agnostic #766).
            iron = call_patches(
                {"resource_name": "iron-ore", "max_radius": 512}
            )
            self.assertTrue(iron.get("ok"))
            if "iron-ore" in charted_ores:
                self.assertGreaterEqual(int(iron["total_clusters"]), 1)
            for cluster in iron["clusters"]:
                self.assertEqual(cluster["name"], "iron-ore")
            print("[live] find_patches resource_name=iron-ore filter OK")

            # (c) Water bodies near spawn — discover-then-assert (#766): require
            # clusters only when charted water exists within 512.
            water_probe = session.request(
                "tools/call",
                {
                    "name": "find_nearest",
                    "arguments": {
                        "x": ax0,
                        "y": ay0,
                        "water": True,
                        "max_radius": 512,
                    },
                },
            )["result"]
            self.assertFalse(water_probe.get("isError", False), water_probe)
            water_probe_obj = json.loads(water_probe["content"][0]["text"])
            water = call_patches({"kind": "water", "max_radius": 512})
            self.assertTrue(water.get("ok"))
            if "hit" in water_probe_obj:
                self.assertGreaterEqual(
                    int(water["total_clusters"]),
                    1,
                    "charted water within 512 (find_nearest hit) but "
                    "find_patches kind=water found no clusters",
                )
            for body in water["clusters"]:
                self.assertGreater(int(body["tile_count"]), 0)
                self.assertIn(body.get("bearing"), bearings)
            print(f"[live] find_patches water → {water['total_clusters']}")

            # (d) Factory cluster fixture near the agent.
            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            state_obj = json.loads(state["content"][0]["text"])
            pos = state_obj["agent"]["position"]
            ax, ay = float(pos["x"]), float(pos["y"])
            offsets = [(4, 0), (-4, 0), (0, 4), (0, -4), (4, 4), (-4, -4)]
            for name, (dx, dy) in zip(
                ("stone-furnace", "stone-furnace", "transport-belt"), offsets
            ):
                lua = (
                    f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local pf=game.forces['player'];"
                    f"local e=s.create_entity{{name='{name}',"
                    f"position={{x={ax + dx},y={ay + dy}}},force=pf,"
                    f"raise_built=false}};"
                    f"rcon.print(e and 'ok' or 'fail')"
                )
                if _rcon_exec(f"/silent-command {lua}").strip() == "ok":
                    placed.append((name, ax + dx, ay + dy))
            self.assertGreaterEqual(len(placed), 2)
            fac = call_patches({"kind": "factory", "max_radius": 256})
            self.assertTrue(fac.get("ok"))
            self.assertGreaterEqual(int(fac["total_clusters"]), 1)
            found_fixture = False
            for cluster in fac["clusters"]:
                top = {
                    row["name"]: int(row["count"])
                    for row in cluster["top_entities"]
                }
                if "stone-furnace" in top:
                    found_fixture = True
                    self.assertGreaterEqual(int(cluster["entity_count"]), 2)
                    self.assertIn("transport-belt", top)
                    self.assertIn("nearest_entity", cluster)
                    self.assertNotIn("nearest_tile", cluster)
                    self.assertIn(cluster.get("bearing"), bearings)
            self.assertTrue(found_fixture, fac["clusters"])
            print("[live] find_patches factory → fixture clustered OK")

            # Truncation flag observable with a tiny limit.
            capped = call_patches({"max_radius": 512, "limit": 1})
            self.assertTrue(capped.get("ok"))
            self.assertEqual(len(capped["clusters"]), 1)
            self.assertEqual(
                bool(capped["truncated"]),
                int(capped["total_clusters"]) > 1,
            )
            print("[live] find_patches limit truncation OK")
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception:  # noqa: BLE001
                    pass
            session.close()

    def test_get_factory_overview(self) -> None:
        """#822: whole-surface functional zones + get_state.surfaces.

        Fixture pattern follows the find_patches factory fixture: RCON
        create_entity (raise_built=false) near the agent, destroyed after.
        The empty-base gate creates a temporary surface (fresh Space Age
        saves only have nauvis — lazy surface creation — and nauvis has
        the agent character; cross_name pattern from
        test_live_production.py). Pending world restart:
        run with FACTOGENT_LIVE=1 against the QA world after the mod/MCP
        restart (#822 live-deferred note in the PR body).
        """
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            def call_overview(arguments: dict[str, Any]) -> dict[str, Any]:
                res = session.request(
                    "tools/call",
                    {"name": "get_factory_overview", "arguments": arguments},
                )
                self.assertFalse(res["result"].get("isError", False), res)
                return json.loads(res["result"]["content"][0]["text"])

            # (a) get_state.surfaces lists nauvis + player-force counts.
            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state.get("isError", False), state)
            state_obj = json.loads(state["content"][0]["text"])
            surfaces = state_obj.get("surfaces")
            self.assertIsInstance(surfaces, list)
            self.assertEqual(len(surfaces), int(state_obj["surface_count"]))
            nauvis = next(
                (s for s in surfaces if s.get("name") == "nauvis"), None
            )
            self.assertIsNotNone(nauvis, "surfaces list is missing nauvis")
            self.assertIsInstance(nauvis.get("player_entities"), int)

            # (b) Empty base → zones [] on a freshly created surface
            # (temp surface; deleted in the inner finally).
            empty_name = "factogent-822-empty"
            created = _rcon_exec(
                "/silent-command "
                f"if not game.surfaces['{empty_name}'] then "
                f"game.create_surface('{empty_name}') end;"
                "rcon.print('ok')"
            )
            self.assertIn("ok", created)
            try:
                res = call_overview({"surface": empty_name})
                self.assertTrue(res.get("ok"))
                self.assertEqual(int(res["entity_count"]), 0)
                self.assertEqual(int(res["zone_count"]), 0)
                self.assertEqual(res["zones"], [])
                print(
                    f"[live] get_factory_overview empty base {empty_name} "
                    "→ zones []"
                )
            finally:
                try:
                    _rcon_exec(
                        "/silent-command "
                        f"if game.surfaces['{empty_name}'] then "
                        f"game.delete_surface('{empty_name}') end;"
                        "rcon.print('ok')"
                    )
                except Exception:  # noqa: BLE001
                    pass

            # (c) Fixture near the agent: furnace ×2 + drill + assembler
            # (recipe set). Statuses settle after a few ticks.
            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            pos = json.loads(state["content"][0]["text"])["agent"]["position"]
            ax, ay = float(pos["x"]), float(pos["y"])
            fixtures = [
                ("stone-furnace", 4, 0),
                ("stone-furnace", -4, 0),
                ("burner-mining-drill", 0, 4),
                ("assembling-machine-1", 0, -4),
            ]
            for name, dx, dy in fixtures:
                set_recipe = (
                    # iron-plate is a smelting recipe in 2.1 — an
                    # assembling machine needs an assembling recipe
                    # (iron-gear-wheel is available at tick 0; same
                    # choice as the other assembler fixtures here).
                    "if e then e.set_recipe('iron-gear-wheel') end;"
                    if name == "assembling-machine-1"
                    else ""
                )
                lua = (
                    f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local pf=game.forces['player'];"
                    f"local e=s.create_entity{{name='{name}',"
                    f"position={{x={ax + dx},y={ay + dy}}},force=pf,"
                    f"raise_built=false}};"
                    f"{set_recipe}"
                    "rcon.print(e and 'ok' or 'fail')"
                )
                if _rcon_exec(f"/silent-command {lua}").strip() == "ok":
                    placed.append((name, ax + dx, ay + dy))
            self.assertGreaterEqual(len(placed), 4)
            _wait_ticks(session, 3)

            res = call_overview({})
            self.assertTrue(res.get("ok"))
            self.assertGreaterEqual(int(res["entity_count"]), 4)
            # Deterministic zone pick: all three fixture machine types in
            # one zone, then the candidate whose center is nearest the
            # agent (fixtures sit within 4 tiles → zone center ≤ ~100).
            candidates = []
            for zone in res["zones"]:
                machines = zone.get("machines") or {}
                if (
                    machines.get("assembling-machine-1", 0) >= 1
                    and machines.get("stone-furnace", 0) >= 2
                    and machines.get("burner-mining-drill", 0) >= 1
                ):
                    center = zone.get("center") or {}
                    dist = math.hypot(
                        float(center.get("x", 1e9)) - ax,
                        float(center.get("y", 1e9)) - ay,
                    )
                    candidates.append((dist, zone))
            self.assertTrue(candidates, "fixture not clustered into one zone")
            candidates.sort(key=lambda pair: pair[0])
            fixture_zone = candidates[0][1]
            self.assertLessEqual(candidates[0][0], 100.0)
            machines = fixture_zone["machines"]
            self.assertGreaterEqual(int(machines["stone-furnace"]), 2)
            self.assertGreaterEqual(
                int(machines.get("burner-mining-drill", 0)), 1
            )
            self.assertIn("bbox", fixture_zone)
            self.assertIn("center", fixture_zone)
            # Assembler recipe aggregated via entity_runtime.recipe_name.
            self.assertIn(
                "iron-gear-wheel", fixture_zone.get("recipes") or {}
            )
            # Unfueled burner fixtures report a non-healthy status.
            self.assertIn("no_fuel", fixture_zone.get("problems") or {})
            # Top-level totals carry the fixture names.
            self.assertGreaterEqual(
                int(res["totals"].get("stone-furnace", 0)), 2
            )
            print("[live] get_factory_overview fixture zone OK")

            # (d) entity= filter narrows cleanly to the exact name.
            res = call_overview({"entity": "stone-furnace"})
            self.assertTrue(res.get("ok"))
            self.assertGreaterEqual(int(res["entity_count"]), 2)
            for zone in res["zones"]:
                self.assertEqual(set(zone["machines"]), {"stone-furnace"})
            print("[live] get_factory_overview entity=stone-furnace filter OK")
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception:  # noqa: BLE001
                    pass
            session.close()

    def test_map_tag_headless_contract(self) -> None:
        """#823 (fix round): headless-observable map_tag contract.

        Headless zero-player forces never complete the engine chart scan
        (#468 / Rseding) and the official 2.1.28 ``add_chart_tag`` requires
        a truly charted chunk ("The chunk must be charted for a tag to be
        valid at that location") — so headless ``set`` can never create a
        tag, and the engine gate returns ``uncharted`` honestly (this test
        pins that: the pre-fix bookkeeping gate passed and the engine nil
        surfaced as a confusing ``tag not created``).

        Headless-observable surface pinned here:

        (a) ``set`` near the agent AND at far uncharted coords →
            ``uncharted`` (clean error; fog stays uncharted — never
            charted). The far probe walks integer ChunkPositions (the API
            shape) and sets at the probed chunk's center tile.
        (b) ``list`` → ok, ascending, count == raw RCON non-blip
            ``find_chart_tags`` count (excluding the agent's ``Clanker``
            blip tag when present, per #823/#943; when the blip exists,
            assert it is filtered out of ``tags``).
        (c) ``delete`` absent number → ``unknown tag``; bad deletes
            (missing / 0 / -1 / 1.5) → ``bad arguments``.
        (d) bad-arg sets (missing text / empty / >80 bytes / non-numeric x
            / unknown key) → ``bad arguments``; unknown icon →
            ``unknown icon`` (icon resolution precedes the FoW gate);
            missing / unknown action → ``bad arguments``.

        JOIN-AND-WATCH QA (needs a connected client + engine-charted area;
        run at world restart — NOT headless-observable): full round trip —
        ``set`` near the agent → ``list`` includes it (agent pin excluded —
        the blip exists only with a client) → icon-variant round trip:
        assert ``icon.name`` echo for item (``iron-plate``; per the
        SignalID docs ``icon.type`` reads nil for item signals — the icon
        itself is a table), fluid (``water``) and virtual (``signal-A``)
        rows → ``delete`` removes each → ``delete`` on the pin number
        refuses ``cannot delete agent tag``. Clean up created tags with a
        KEYED RCON set (``[n]=true`` — an array literal like ``{5,7,9}``
        never matches a tag-number key; review blocker 2).

        Self-cleaning: the headless path creates no tags; the defensive
        keyed-set cleanup in ``finally`` destroys anything a ``set``
        unexpectedly created. Pending world restart: run with
        FACTOGENT_LIVE=1 after the mod/MCP restart (#823 live-deferred
        note in the PR body).
        """
        session = self._shared
        created_tags: list[int] = []
        try:
            session.initialize()

            def call_tag(arguments: dict[str, Any]) -> dict[str, Any]:
                return session.request(
                    "tools/call",
                    {"name": "map_tag", "arguments": arguments},
                )["result"]

            def call_set(arguments: dict[str, Any]) -> dict[str, Any]:
                """set call; track any tag it unexpectedly creates."""
                res = call_tag({"action": "set", **arguments})
                if not res.get("isError", False):
                    try:
                        obj = json.loads(res["content"][0]["text"])
                        created_tags.append(int(obj["tag"]["tag_number"]))
                    except (KeyError, ValueError, TypeError):
                        pass
                return res

            def call_tag_ok(arguments: dict[str, Any]) -> dict[str, Any]:
                res = call_tag(arguments)
                self.assertFalse(res.get("isError", False), res)
                return json.loads(res["content"][0]["text"])

            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state.get("isError", False), state)
            pos = json.loads(state["content"][0]["text"])["agent"]["position"]
            ax, ay = float(pos["x"]), float(pos["y"])

            # (a) headless: nothing is engine-charted → clean `uncharted`,
            # never the confusing `tag not created`.
            res = call_set({"x": ax + 2, "y": ay + 2, "text": "factogent-823"})
            self.assertTrue(res.get("isError", False), res)
            self.assertIn("uncharted", res["content"][0]["text"])

            # Far uncharted probe — integer ChunkPosition (review nit 3):
            # walk chunk coords until uncharted, then set at the probed
            # chunk's center tile so the gate checks the same chunk.
            far = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] "
                "or game.surfaces[1];"
                "local f=game.forces['player'];"
                f"local cx,cy={math.floor(ax) + 4000},{math.floor(ay)};"
                "local guard=0;"
                "while f.is_chunk_charted(s,{x=cx,y=cy}) and guard<200 do "
                "cx=cx+256 guard=guard+1 end;"
                "rcon.print(tostring(cx)..','..tostring(cy))"
            ).strip()
            cx, cy = (int(v) for v in far.split(","))
            fx, fy = cx * 32 + 16, cy * 32 + 16  # chunk-center tile
            res = call_set({"x": fx, "y": fy, "text": "factogent-823-far"})
            self.assertTrue(res.get("isError", False), res)
            self.assertIn("uncharted", res["content"][0]["text"])
            still = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] "
                "or game.surfaces[1];"
                "local f=game.forces['player'];"
                f"rcon.print(f.is_chunk_charted(s,{{x={cx},y={cy}}}) "
                "and 'charted' or 'uncharted')"
            ).strip()
            self.assertEqual(still, "uncharted")

            # (b) list — save read, works headless; excludes the agent's
            # Clanker blip tag when present (#823/#943), never drops real tags.
            obj = call_tag_ok({"action": "list"})
            self.assertTrue(obj.get("ok"), obj)
            self.assertFalse(obj.get("truncated", False), obj)
            rows = obj["tags"]
            numbers = [int(row["tag_number"]) for row in rows]
            self.assertEqual(numbers, sorted(numbers))
            self.assertEqual(int(obj["count"]), len(rows))
            raw_counts = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] "
                "or game.surfaces[1];"
                "local f=game.forces['player'];"
                "local non_blip,blip=0,0;"
                "for _,t in pairs(f.find_chart_tags(s)) do "
                "if t.valid then "
                "if t.text=='Clanker' then blip=blip+1 "
                "else non_blip=non_blip+1 end end end;"
                "rcon.print(tostring(non_blip)..','..tostring(blip))"
            ).strip()
            raw_non_blip, raw_blip = (int(v) for v in raw_counts.split(","))
            self.assertEqual(
                int(obj["count"]),
                raw_non_blip,
                f"map_tag list count must match non-blip tags "
                f"(non_blip={raw_non_blip}, blip={raw_blip}): {obj}",
            )
            if raw_blip > 0:
                self.assertFalse(
                    any(row.get("text") == "Clanker" for row in rows),
                    f"agent Clanker blip tag must be excluded from list: {rows}",
                )
            for row in rows:
                # Row shape {tag_number, position, text, icon?} — text
                # required (aligned with #904, review nit 5).
                self.assertIn("text", row)

            # (c) delete: unknown number + bad args.
            res = call_tag({"action": "delete", "tag_number": 999999})
            self.assertTrue(res.get("isError", False), res)
            self.assertIn("unknown tag", res["content"][0]["text"])
            for bad in (
                {"action": "delete"},
                {"action": "delete", "tag_number": 0},
                {"action": "delete", "tag_number": -1},
                {"action": "delete", "tag_number": 1.5},
            ):
                res = call_tag(bad)
                self.assertTrue(res.get("isError", False), res)
                self.assertIn("bad arguments", res["content"][0]["text"])

            # (d) bad-arg sets + unknown icon (resolution precedes gate)
            # + missing/unknown action.
            for bad in (
                {"x": ax + 1, "y": ay + 1},
                {"x": ax + 1, "y": ay + 1, "text": ""},
                {"x": ax + 1, "y": ay + 1, "text": "x" * 81},
                {"x": "abc", "y": ay + 1, "text": "t"},
                {"x": ax + 1, "y": ay + 1, "text": "t", "bogus": 1},
            ):
                res = call_tag({"action": "set", **bad})
                self.assertTrue(res.get("isError", False), res)
                self.assertIn("bad arguments", res["content"][0]["text"])
            res = call_set(
                {
                    "x": ax + 1,
                    "y": ay + 1,
                    "text": "t",
                    "icon": "not-a-prototype",
                }
            )
            self.assertTrue(res.get("isError", False), res)
            self.assertIn("unknown icon", res["content"][0]["text"])
            for bad in ({}, {"action": "foo"}, {"action": "SET"}):
                res = call_tag(bad)
                self.assertTrue(res.get("isError", False), res)
                self.assertIn("bad arguments", res["content"][0]["text"])
            print("[live] map_tag headless contract OK")
        finally:
            # Defensive self-clean: KEYED set (review blocker 2 — an array
            # literal {5,7,9} never matches a tag-number key). Headless runs
            # create nothing; this fires only if a set unexpectedly
            # succeeded (e.g. a charted world joined mid-run).
            if created_tags:
                keep = ",".join(f"[{n}]=true" for n in created_tags)
                try:
                    _rcon_exec(
                        "/silent-command local s=game.surfaces['nauvis'] "
                        "or game.surfaces[1];"
                        "local f=game.forces['player'];"
                        f"local keep={{{keep}}};"
                        "for _,t in pairs(f.find_chart_tags(s)) do "
                        "if t.valid and keep[t.tag_number] then "
                        "t.destroy() end end;"
                        "rcon.print('ok')"
                    )
                except Exception:  # noqa: BLE001
                    pass
            session.close()

    def test_ore_patch_details_charted_patch(self) -> None:
        """#737: single charted patch deep readout — exact sum, isolation, FoW.

        Discover-then-assert (#766/#767): patches are discovered at runtime via
        ``find_patches`` (shared charted gate) — nothing is pinned to seed map
        coords. The agent may sit far from spawn (earlier live move tests walk
        it), so discovery uses an explicit spawn origin. The exact-sum oracle
        (a) is an independent single-area RCON query over the patch bbox±12 —
        valid for patches interior to the starting pad (bbox equality against
        the tool result catches divergence). The ``touches_fog`` fixture (e)
        creates one ore tile at a starting-pad edge via RCON and destroys it
        afterwards; the east edge is skipped when a walked corridor already
        explored it (candidate list, not a skip). The multi-span fixture (g)
        builds a 3x3 ring with an empty center so one row_runs row carries two
        disjoint spans (plan §3 "sorted by y, then x_min").
        """
        session = self._shared
        fixture: dict[str, Any] | None = None
        try:
            session.initialize()

            def call_details(arguments: dict[str, Any]) -> dict[str, Any]:
                res = session.request(
                    "tools/call",
                    {"name": "ore_patch_details", "arguments": arguments},
                )
                self.assertFalse(res["result"].get("isError", False), res)
                return json.loads(res["result"]["content"][0]["text"])

            state0 = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state0.get("isError", False), state0)
            agent_pos = json.loads(state0["content"][0]["text"])["agent"]["position"]
            ax0, ay0 = float(agent_pos["x"]), float(agent_pos["y"])

            # Discovery: charted resource clusters around spawn (explicit origin —
            # the agent may have walked far during earlier live tests).
            patches_res = session.request(
                "tools/call",
                {
                    "name": "find_patches",
                    "arguments": {"x": 0.0, "y": 0.0, "max_radius": 512},
                },
            )["result"]
            self.assertFalse(patches_res.get("isError", False), patches_res)
            patches = json.loads(patches_res["content"][0]["text"])
            clusters = [
                c
                for c in patches.get("clusters", [])
                if "name" in c and c.get("tile_count", 0) > 0
            ]
            self.assertGreaterEqual(len(clusters), 1, "no charted resource clusters near spawn")

            # (a)+(f) exact-sum oracle + row_runs on the smallest interior patch
            # (bbox within ±140 of spawn → engine-charted → oracle valid).
            interior = [
                c
                for c in clusters
                if abs(float(c["bbox"]["left_top"]["x"])) <= 140
                and abs(float(c["bbox"]["left_top"]["y"])) <= 140
                and abs(float(c["bbox"]["right_bottom"]["x"])) <= 140
                and abs(float(c["bbox"]["right_bottom"]["y"])) <= 140
            ]
            self.assertGreaterEqual(len(interior), 1, "no interior charted patch")
            target = sorted(
                interior,
                key=lambda c: (int(c["tile_count"]), str(c["name"])),
            )[0]
            seed = target["nearest_tile"]
            sx, sy = float(seed["x"]), float(seed["y"])
            ore_name = str(target["name"])

            detail = call_details({"x": sx, "y": sy})
            self.assertTrue(detail.get("ok"))
            self.assertTrue(detail.get("found"))
            self.assertTrue(detail.get("charted"))
            self.assertEqual(detail.get("name"), ore_name)
            self.assertIn("resource_category", detail)
            self.assertGreater(int(detail["total_amount"]), 0)
            self.assertEqual(int(detail["tile_count"]), int(target["tile_count"]))
            self.assertFalse(detail.get("touches_fog"))
            self.assertFalse(detail.get("truncated"))
            self.assertGreaterEqual(int(detail["min_amount"]), 1)
            self.assertGreaterEqual(int(detail["max_amount"]), int(detail["min_amount"]))

            # Independent oracle: one engine area query + own BFS over the
            # bbox±12 window. No engine-chart gate: headless servers with zero
            # players keep is_chunk_charted false (the engine chart scan never
            # completes — docs/factorio-api.md agent-character section), so the
            # mod's FoW gate is bookkeeping-based. Valid because the patch is
            # interior: bbox equality against the tool result catches divergence.
            lx = float(target["bbox"]["left_top"]["x"]) - 12
            ly = float(target["bbox"]["left_top"]["y"]) - 12
            rx = float(target["bbox"]["right_bottom"]["x"]) + 12
            ry = float(target["bbox"]["right_bottom"]["y"]) + 12
            oracle_lua = (
                "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                "local tiles={};"
                "local area={{x=%s,y=%s},{x=%s,y=%s}};"
                "for _,e in pairs(surf.find_entities_filtered{area=area,type='resource',name='%s'}) do"
                " if e.valid then"
                "  local px,py=e.position.x,e.position.y;"
                "  if px>=%s and px<=%s and py>=%s and py<=%s then"
                "   local k=math.floor(px)..','..math.floor(py);"
                "   if not tiles[k] then tiles[k]={x=math.floor(px),y=math.floor(py),px=px,py=py,a=e.amount or 0} end"
                "  end"
                " end"
                " end;"
                "local sk=math.floor(%s)..','..math.floor(%s);"
                "if not tiles[sk] then rcon.print('ORACLE_SEED_MISSING') return end;"
                "local stk={tiles[sk]}; local vis={[sk]=true};"
                "local dirs={{-1,-1},{0,-1},{1,-1},{-1,0},{1,0},{-1,1},{0,1},{1,1}};"
                "local n,sum,mn,mx=0,0,math.huge,-math.huge;"
                "local bnx,bxx,bny,bxy,sxx,syy=math.huge,-math.huge,math.huge,-math.huge,0,0;"
                "local tl={};"
                "while #stk>0 do"
                " local t=table.remove(stk); n=n+1; sum=sum+t.a;"
                " if t.a<mn then mn=t.a end; if t.a>mx then mx=t.a end;"
                " if t.x<bnx then bnx=t.x end; if t.x>bxx then bxx=t.x end;"
                " if t.y<bny then bny=t.y end; if t.y>bxy then bxy=t.y end;"
                " sxx=sxx+t.px; syy=syy+t.py; tl[#tl+1]={x=t.x,y=t.y};"
                " for _,d in ipairs(dirs) do"
                "  local k=(t.x+d[1])..','..(t.y+d[2]); local nt=tiles[k];"
                "  if nt and not vis[k] then vis[k]=true; stk[#stk+1]=nt end"
                " end"
                " end;"
                "rcon.print(helpers.table_to_json({n=n,sum=sum,mn=mn,mx=mx,"
                "lx=bnx,ly=bny,rx=bxx,ry=bxy,cx=sxx/n,cy=syy/n,tiles=tl}))"
            ) % (lx, ly, rx, ry, ore_name, lx, rx, ly, ry, sx, sy)
            oracle = json.loads(_rcon_exec("/silent-command " + oracle_lua))
            self.assertGreater(int(oracle["n"]), 0)
            self.assertEqual(int(detail["total_amount"]), int(oracle["sum"]))
            self.assertEqual(int(detail["tile_count"]), int(oracle["n"]))
            self.assertEqual(int(detail["min_amount"]), int(oracle["mn"]))
            self.assertEqual(int(detail["max_amount"]), int(oracle["mx"]))
            self.assertEqual(int(detail["bbox"]["left_top"]["x"]), int(oracle["lx"]))
            self.assertEqual(int(detail["bbox"]["left_top"]["y"]), int(oracle["ly"]))
            self.assertEqual(int(detail["bbox"]["right_bottom"]["x"]), int(oracle["rx"]))
            self.assertEqual(int(detail["bbox"]["right_bottom"]["y"]), int(oracle["ry"]))
            self.assertLessEqual(abs(float(detail["centroid"]["x"]) - float(oracle["cx"])), 0.051)
            self.assertLessEqual(abs(float(detail["centroid"]["y"]) - float(oracle["cy"])), 0.051)
            print(f"[live] ore_patch_details exact sum OK ({ore_name} {detail['tile_count']} tiles)")

            # (f) include_coords row_runs: exact tile-set coverage, sorted rows.
            coords = call_details({"x": sx, "y": sy, "include_coords": True})
            self.assertTrue(coords.get("ok"))
            runs = coords.get("row_runs")
            self.assertIsInstance(runs, list)
            self.assertNotIn("coords_truncated", coords)
            covered: set[tuple[int, int]] = set()
            last_y = None
            last_x_max = None
            for run in runs:
                y = int(run["y"])
                x_min = int(run["x_min"])
                x_max = int(run["x_max"])
                if last_y is not None:
                    # Plan §3: sorted by y, then x_min — one y-row may carry
                    # TWO disjoint horizontal spans (review #778 finding 4).
                    self.assertTrue(
                        y > last_y or (y == last_y and x_min > last_x_max + 1),
                        f"row_runs must be sorted by y then x_min: {run}",
                    )
                last_y = y
                last_x_max = x_max
                for tx in range(x_min, x_max + 1):
                    covered.add((tx, y))
            self.assertEqual(len(covered), int(detail["tile_count"]))
            self.assertEqual(
                covered,
                {(int(t["x"]), int(t["y"])) for t in oracle["tiles"]},
                "row_runs tile set must equal the oracle component",
            )
            seed_tile = (math.floor(sx), math.floor(sy))
            self.assertIn(seed_tile, covered, "seed tile must be covered by row_runs")
            print("[live] ore_patch_details row_runs coverage OK")

            # (b) isolation: two same-name clusters ≥40 apart must not merge.
            by_name: dict[str, list[dict[str, Any]]] = {}
            for c in clusters:
                by_name.setdefault(str(c["name"]), []).append(c)
            pair = None
            for name in sorted(by_name):
                group = by_name[name]
                for i in range(len(group)):
                    for j in range(i + 1, len(group)):
                        ca, cb = group[i], group[j]
                        dist = math.hypot(
                            float(ca["centroid"]["x"]) - float(cb["centroid"]["x"]),
                            float(ca["centroid"]["y"]) - float(cb["centroid"]["y"]),
                        )
                        if dist > 40:
                            pair = (ca, cb)
                            break
                    if pair:
                        break
                if pair:
                    break
            self.assertIsNotNone(pair, "need two same-name clusters >40 apart")
            ca, cb = pair
            da = call_details(
                {"x": float(ca["nearest_tile"]["x"]), "y": float(ca["nearest_tile"]["y"])}
            )
            db = call_details(
                {"x": float(cb["nearest_tile"]["x"]), "y": float(cb["nearest_tile"]["y"])}
            )
            self.assertEqual(da.get("name"), str(ca["name"]))
            self.assertEqual(db.get("name"), str(cb["name"]))
            for self_d, other in ((da, cb), (db, ca)):
                ox, oy = float(other["centroid"]["x"]), float(other["centroid"]["y"])
                inside = (
                    int(self_d["bbox"]["left_top"]["x"]) <= ox <= int(self_d["bbox"]["right_bottom"]["x"])
                    and int(self_d["bbox"]["left_top"]["y"]) <= oy <= int(self_d["bbox"]["right_bottom"]["y"])
                )
                self.assertFalse(inside, "separated clusters must not merge")
            print("[live] ore_patch_details cluster isolation OK")

            # (c) charted empty tile → found:false charted:true, no payload leak.
            empty_lua = (
                "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                "local occ={};"
                "local area={{x=%s,y=%s},{x=%s,y=%s}};"
                "for _,e in pairs(surf.find_entities_filtered{area=area,type='resource'}) do"
                " if e.valid then occ[math.floor(e.position.x)..','..math.floor(e.position.y)]=true end"
                " end;"
                "local fx,fy=nil,nil;"
                "for ty=math.floor(%s)-20,math.floor(%s)+20 do"
                " for tx=math.floor(%s)-20,math.floor(%s)+20 do"
                "  if not occ[tx..','..ty] then fx,fy=tx+0.5,ty+0.5; break end"
                " end"
                " if fx then break end"
                " end;"
                "if fx then rcon.print(helpers.table_to_json({x=fx,y=fy})) else rcon.print('NO_EMPTY_TILE') end"
            ) % (ax0 - 24, ay0 - 24, ax0 + 24, ay0 + 24, ay0, ay0, ax0, ax0)
            empty_out = _rcon_exec("/silent-command " + empty_lua)
            self.assertNotIn("NO_EMPTY_TILE", empty_out, empty_out)
            empty_tile = json.loads(empty_out)
            empty_res = call_details({"x": float(empty_tile["x"]), "y": float(empty_tile["y"])})
            self.assertTrue(empty_res.get("ok"))
            self.assertFalse(empty_res.get("found"))
            self.assertTrue(empty_res.get("charted"))
            self.assertEqual(
                set(empty_res.keys()),
                {"ok", "found", "charted", "center", "tick"},
            )
            self.assertAlmostEqual(float(empty_res["center"]["x"]), float(empty_tile["x"]))
            self.assertAlmostEqual(float(empty_res["center"]["y"]), float(empty_tile["y"]))
            print("[live] ore_patch_details charted empty tile OK")

            # (d) far uncharted → found:false charted:false, no name leak.
            fog_res = call_details({"x": 50000.0, "y": 50000.0})
            self.assertTrue(fog_res.get("ok"))
            self.assertFalse(fog_res.get("found"))
            self.assertFalse(fog_res.get("charted"))
            self.assertEqual(
                set(fog_res.keys()),
                {"ok", "found", "charted", "center", "tick"},
            )
            self.assertAlmostEqual(float(fog_res["center"]["x"]), 50000.0)
            self.assertAlmostEqual(float(fog_res["center"]["y"]), 50000.0)
            print("[live] ore_patch_details far fog → charted:false OK")

            # (e) touches_fog fixture: one ore tile at a starting-pad edge whose
            # outward neighbor chunk is unexplored. West edge first — the east
            # corridor may already be explored by earlier live move tests.
            edges = (
                ("w", -223.5, 0.5),
                ("n", 0.5, -223.5),
                ("s", 0.5, 223.5),
                ("e", 223.5, 0.5),
            )
            fog_edge_verified = False
            # Console-created resources have unit_number == nil (probed live),
            # so fixtures are tracked/destroyed by POSITION, not unit number.
            def destroy_tile(tx: float, ty: float) -> None:
                try:
                    _rcon_exec(
                        "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                        "local box={{x=%s-0.5,y=%s},{x=%s+0.5,y=%s+1.0}};"
                        "for _,e in pairs(surf.find_entities_filtered{area=box,type='resource',name='iron-ore'}) do"
                        " if e.valid then e.destroy() end end; rcon.print('ok')"
                        % (tx, ty, tx, ty)
                    )
                except Exception:  # noqa: BLE001
                    pass

            for side, fix_x, fix_y in edges:
                fixture_lua = (
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local fcx=math.floor(%s/32); local fcy=math.floor(%s/32);"
                    "if not surf.is_chunk_generated({x=fcx,y=fcy}) then"
                    " surf.request_to_generate_chunks({x=fcx*32+16,y=fcy*32+16},1);"
                    " surf.force_generate_chunk_requests()"
                    " end;"
                    "local ty=nil;"
                    "for y=fcy*32,fcy*32+31 do"
                    " local box={{x=%s-0.5,y=y},{x=%s+0.5,y=y+1.0}};"
                    " local ents=surf.find_entities_filtered{area=box};"
                    " if not ents or #ents==0 then ty=y; break end"
                    " end;"
                    "if ty==nil then rcon.print('FIXTURE_OCCUPIED') else"
                    " local e=surf.create_entity{name='iron-ore',position={x=%s,y=ty+0.5}};"
                    " rcon.print(helpers.table_to_json({created=(e and e.valid) or false,y=ty}))"
                    "end"
                ) % (fix_x, fix_y, fix_x, fix_x, fix_x)
                fixture_out = _rcon_exec("/silent-command " + fixture_lua)
                self.assertNotIn("FIXTURE_OCCUPIED", fixture_out, fixture_out)
                fixture = json.loads(fixture_out)
                self.assertTrue(fixture.get("created"), fixture)
                fix_res = call_details({"x": fix_x, "y": float(fixture["y"]) + 0.5})
                if not fix_res.get("touches_fog"):
                    # This edge's outward chunk is already explored (e.g. a
                    # walked corridor) — drop the fixture, try the next edge.
                    destroy_tile(fix_x, float(fixture["y"]))
                    fixture = None
                    continue
                self.assertTrue(fix_res.get("found"))
                self.assertEqual(fix_res.get("name"), "iron-ore")
                self.assertGreaterEqual(int(fix_res["tile_count"]), 1)
                self.assertFalse(fix_res.get("truncated"))
                # No fogged tiles leak: with include_coords, every run tile sits
                # inside the explored pad (outward of the edge tile = impossible).
                fix_coords = call_details(
                    {"x": fix_x, "y": float(fixture["y"]) + 0.5, "include_coords": True}
                )
                for run in fix_coords.get("row_runs", []):
                    if side == "w":
                        self.assertGreaterEqual(int(run["x_min"]), -224)
                    elif side == "e":
                        self.assertLessEqual(int(run["x_max"]), 223)
                    elif side == "n":
                        self.assertGreaterEqual(int(run["y"]), -224)
                    else:
                        self.assertLessEqual(int(run["y"]), 223)
                print(f"[live] ore_patch_details touches_fog fixture OK (edge {side})")
                # #863: find_nearest on the same fixture tile reports the
                # same charted patch and the sparse touches_fog flag.
                fix_cy = float(fixture["y"]) + 0.5
                near_res = session.request(
                    "tools/call",
                    {
                        "name": "find_nearest",
                        "arguments": {
                            "x": fix_x,
                            "y": fix_cy,
                            "resource_name": "iron-ore",
                            "max_radius": 1,
                        },
                    },
                )["result"]
                self.assertFalse(near_res.get("isError", False), near_res)
                near_obj = json.loads(near_res["content"][0]["text"])
                self.assertIn("hit", near_obj, near_obj)
                fix_hit = near_obj["hit"]
                self.assertAlmostEqual(float(fix_hit["position"]["x"]), fix_x)
                self.assertAlmostEqual(float(fix_hit["position"]["y"]), fix_cy)
                self.assertIs(fix_hit.get("touches_fog"), True, fix_hit)
                self.assertNotIn("truncated", fix_hit)
                self.assertEqual(fix_hit["amount"], fix_res["total_amount"])
                self.assertEqual(fix_hit["tile_count"], fix_res["tile_count"])
                print(
                    f"[live] find_nearest touches_fog fixture OK (edge {side})"
                )
                # Keep `fixture` set so the outer finally destroys the tile
                # (position-based) — the success path cleans up too.
                fixture = {"x": fix_x, "y": float(fixture["y"])}
                fog_edge_verified = True
                break
            self.assertTrue(
                fog_edge_verified,
                "no starting-pad edge produced touches_fog (all outward "
                "neighbor chunks already explored?)",
            )

            # (g) row_runs multi-span fixture: one y-row with TWO disjoint
            # horizontal spans — a 3x3 ring with the center tile left empty,
            # created via RCON and destroyed afterwards. Proves the sortedness
            # contract tolerates multi-run rows (review #778 finding 4).
            ring_pos: tuple[int, int] | None = None
            try:
                ring_lua = (
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local bx,by=nil,nil;"
                    "for ty=-20,14 do"
                    " for tx=-20,14 do"
                    "  local clear=true;"
                    "  for yy=ty,ty+2 do"
                    "   for xx=tx,tx+2 do"
                    "    local box={{x=xx,y=yy},{x=xx+1.0,y=yy+1.0}};"
                    "    local ents=surf.find_entities_filtered{area=box};"
                    "    if ents and #ents>0 then clear=false break end"
                    "   end"
                    "   if not clear then break end"
                    "  end"
                    "  if clear then bx,by=tx,ty break end"
                    " end"
                    " if bx then break end"
                    " end;"
                    "if bx==nil then rcon.print('NO_CLEAR_3X3') else"
                    " local okall=true;"
                    " for dy=0,2 do for dx=0,2 do"
                    "  if not (dx==1 and dy==1) then"
                    "   local e=surf.create_entity{name='iron-ore',"
                    "position={x=bx+dx+0.5,y=by+dy+0.5}};"
                    "   if not (e and e.valid) then okall=false end"
                    "  end"
                    " end end;"
                    " rcon.print(helpers.table_to_json({bx=bx,by=by,ok=okall}))"
                    "end"
                )
                ring_out = _rcon_exec("/silent-command " + ring_lua)
                self.assertNotIn("NO_CLEAR_3X3", ring_out, ring_out)
                ring = json.loads(ring_out)
                self.assertTrue(ring.get("ok"), ring)
                bx, by = int(ring["bx"]), int(ring["by"])
                ring_pos = (bx, by)
                ring_res = call_details(
                    {"x": bx + 0.5, "y": by + 1.5, "include_coords": True}
                )
                self.assertTrue(ring_res.get("found"))
                self.assertEqual(ring_res.get("name"), "iron-ore")
                self.assertGreaterEqual(int(ring_res["tile_count"]), 8)
                ring_runs = ring_res.get("row_runs", [])
                self.assertTrue(ring_runs, "fixture row_runs must be present")
                # Same sortedness contract as (f) — multi-span rows allowed.
                last_y = None
                last_x_max = None
                for run in ring_runs:
                    ry = int(run["y"])
                    rx_min = int(run["x_min"])
                    rx_max = int(run["x_max"])
                    if last_y is not None:
                        self.assertTrue(
                            ry > last_y
                            or (ry == last_y and rx_min > last_x_max + 1),
                            f"row_runs sorted by y then x_min: {run}",
                        )
                    last_y, last_x_max = ry, rx_max
                # At least one y-row carries TWO disjoint spans (the ring's
                # middle row: gap at the empty center tile).
                per_row: dict[int, list[dict[str, Any]]] = {}
                for run in ring_runs:
                    per_row.setdefault(int(run["y"]), []).append(run)
                self.assertTrue(
                    any(len(v) >= 2 for v in per_row.values()),
                    f"fixture row must have two disjoint spans: {ring_runs}",
                )
                # All 8 ring tiles covered; the empty center is not.
                covered: set[tuple[int, int]] = set()
                for run in ring_runs:
                    for tx in range(int(run["x_min"]), int(run["x_max"]) + 1):
                        covered.add((tx, int(run["y"])))
                for dy in range(3):
                    for dx in range(3):
                        if not (dx == 1 and dy == 1):
                            self.assertIn((bx + dx, by + dy), covered)
                self.assertNotIn((bx + 1, by + 1), covered)
                print("[live] ore_patch_details row_runs multi-span fixture OK")
            finally:
                if ring_pos is not None:
                    rx, ry = ring_pos
                    try:
                        # The pre-creation scan guaranteed the 3x3 empty, so
                        # every iron-ore there now is fixture. Position-based
                        # (console-created resources have unit_number == nil).
                        _rcon_exec(
                            "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                            "for _,e in pairs(surf.find_entities_filtered{area={{x=%s,y=%s},{x=%s,y=%s}},type='resource',name='iron-ore'}) do"
                            " if e.valid then e.destroy() end end; rcon.print('ok')"
                            % (rx, ry, rx + 3, ry + 3)
                        )
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            if fixture is not None:
                destroy_tile(fixture["x"], fixture["y"])
            session.close()

    def test_ore_patch_details_mining_metadata(self) -> None:
        """#802: mining_time (+ required_fluid) on charted patches; fog-safe.

        Discovery-then-assert (#766/#767): find_patches around spawn →
        smallest interior SOLID-ore patch (crude-oil excluded — fluid spots
        carry the pumpjack path, not the drill mining_time gate) →
        ore_patch_details must carry positive mining_time (1.0 for
        iron-ore/copper-ore/coal/stone) and keep resource_category.
        Uncharted seed keeps the exact {ok,found,charted,center,tick}
        envelope — no mining_time leak.
        """
        session = self._shared
        try:
            session.initialize()

            def call_details(arguments: dict[str, Any]) -> dict[str, Any]:
                res = session.request(
                    "tools/call",
                    {"name": "ore_patch_details", "arguments": arguments},
                )
                self.assertFalse(res["result"].get("isError", False), res)
                return json.loads(res["result"]["content"][0]["text"])

            patches_res = session.request(
                "tools/call",
                {
                    "name": "find_patches",
                    "arguments": {"x": 0.0, "y": 0.0, "max_radius": 512},
                },
            )["result"]
            self.assertFalse(patches_res.get("isError", False), patches_res)
            patches = json.loads(patches_res["content"][0]["text"])
            interior = [
                c
                for c in patches.get("clusters", [])
                if c.get("name") != "crude-oil"
                and "name" in c
                and int(c.get("tile_count", 0)) > 0
                and abs(float(c["bbox"]["left_top"]["x"])) <= 140
                and abs(float(c["bbox"]["left_top"]["y"])) <= 140
                and abs(float(c["bbox"]["right_bottom"]["x"])) <= 140
                and abs(float(c["bbox"]["right_bottom"]["y"])) <= 140
            ]
            self.assertGreaterEqual(
                len(interior), 1, "no interior charted solid patch"
            )
            target = sorted(
                interior,
                key=lambda c: (int(c["tile_count"]), str(c["name"])),
            )[0]
            seed = target["nearest_tile"]
            detail = call_details(
                {"x": float(seed["x"]), "y": float(seed["y"])}
            )
            self.assertTrue(detail.get("ok"))
            self.assertTrue(detail.get("found"))
            self.assertTrue(detail.get("charted"))
            ore_name = str(detail.get("name"))
            self.assertEqual(ore_name, str(target["name"]))
            # (a) mining metadata present + positive; solid Nauvis ores 1.0.
            mining_time = detail.get("mining_time")
            self.assertIsInstance(mining_time, (int, float), detail)
            self.assertGreater(float(mining_time), 0.0, detail)
            if ore_name in ("iron-ore", "copper-ore", "coal", "stone"):
                self.assertAlmostEqual(
                    float(mining_time), 1.0, places=5, msg=detail
                )
            # (b) resource_category still present (mining.category reuse).
            self.assertIn("resource_category", detail)
            # (c) uncharted seed → exact envelope, no mining_time leak.
            fog_res = call_details({"x": 50000.0, "y": 50000.0})
            self.assertTrue(fog_res.get("ok"))
            self.assertFalse(fog_res.get("found"))
            self.assertFalse(fog_res.get("charted"))
            self.assertNotIn("mining_time", fog_res)
            self.assertEqual(
                set(fog_res.keys()),
                {"ok", "found", "charted", "center", "tick"},
            )
            print(f"[live] ore_patch_details mining metadata OK ({ore_name})")
        finally:
            session.close()

    def test_place_preview_charted_only(self) -> None:
        """#369: place_preview charted-only; offshore-pump cardinals; fog single-point.

        Seed-agnostic fixture (#767). Relies on orphan vision/ensure chart near spawn.
        """
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2.0, "y": 0.0}},
            )["result"]
            self.assertFalse(move.get("isError"), move)

            # Fogged single-point → charted false / all placeable false / ok (no engine peek).
            fog = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {
                        "name": "offshore-pump",
                        "x": 50000.0,
                        "y": 50000.0,
                        "directions": "cardinals",
                    },
                },
            )["result"]
            self.assertFalse(fog.get("isError"), fog)
            fog_obj = json.loads(fog["content"][0]["text"])
            self.assertTrue(fog_obj.get("ok"))
            self.assertFalse(fog_obj.get("charted"))
            self.assertEqual(fog_obj.get("radius"), 0)
            checks = fog_obj.get("checks") or []
            self.assertEqual(len(checks), 4)
            self.assertTrue(all(c.get("placeable") is False for c in checks))
            print("[live] place_preview fog single-point → charted=false placeable=false")

            # Fogged scan → empty valid with ok.
            fog_scan = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {
                        "name": "offshore-pump",
                        "x": 50000.0,
                        "y": 50000.0,
                        "radius": 4,
                        "directions": "cardinals",
                    },
                },
            )["result"]
            self.assertFalse(fog_scan.get("isError"), fog_scan)
            fog_scan_obj = json.loads(fog_scan["content"][0]["text"])
            self.assertTrue(fog_scan_obj.get("ok"))
            self.assertEqual(int(fog_scan_obj.get("charted_tiles_checked") or 0), 0)
            self.assertEqual(fog_scan_obj.get("valid") or [], [])
            print("[live] place_preview fog scan → empty valid")

            # Unknown entity / bad direction.
            bad = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "not-a-real-entity", "x": 0, "y": 0},
                },
            )["result"]
            self.assertTrue(bad.get("isError"), bad)

            # Near spawn-vision water (5×5 chunks / ±~96 tiles): offshore-pump greens.
            # Do not gate on is_chunk_charted — headless never flips it (#468).
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local water=nil;"
                "for _,t in pairs(s.find_tiles_filtered{area={{-96,-96},{96,96}}}) do "
                "if string.find(t.name,'water',1,true) then "
                "water=t.position; break end end;"
                "rcon.print(helpers.table_to_json("
                "{water=water and {x=water.x,y=water.y} or nil}))"
            )
            water_out = _rcon_exec(f"/silent-command {lua}").strip()
            water_info = json.loads(water_out) if water_out else {}
            water = water_info.get("water")
            if water:
                scan = session.request(
                    "tools/call",
                    {
                        "name": "place_preview",
                        "arguments": {
                            "name": "offshore-pump",
                            "x": float(water["x"]),
                            "y": float(water["y"]),
                            "radius": 8,
                            "directions": "cardinals",
                        },
                    },
                )["result"]
                self.assertFalse(scan.get("isError"), scan)
                scan_obj = json.loads(scan["content"][0]["text"])
                self.assertTrue(scan_obj.get("ok"))
                self.assertGreater(int(scan_obj.get("charted_tiles_checked") or 0), 0)
                valid = scan_obj.get("valid") or []
                self.assertGreaterEqual(len(valid), 1, scan_obj)
                hit = valid[0]
                self.assertIn(hit.get("direction"), ("north", "east", "south", "west"))
                # Soft place check when items+range allow (fixture insert + move).
                _rcon_exec(
                    "/silent-command local a=storage.agent_character_unit_number;"
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    "for _,e in pairs(s.find_entities_filtered{name='character',force=f}) do "
                    "if e.unit_number==a then e.insert{name='offshore-pump',count=1} break end end"
                )
                session.request(
                    "tools/call",
                    {
                        "name": "move",
                        "arguments": {"x": float(hit["x"]) + 2.0, "y": float(hit["y"])},
                    },
                )
                # Walk-settle before the soft place (#831: 2.0s @1× ≈ 120
                # ticks; tick-aware so it is fast at 8× and honest at 1×).
                _wait_ticks(session, 120)
                placed = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "offshore-pump",
                            "x": float(hit["x"]),
                            "y": float(hit["y"]),
                            "direction": hit["direction"],
                        },
                    },
                )["result"]
                if not placed.get("isError"):
                    self.assertTrue(json.loads(placed["content"][0]["text"]).get("ok"))
                    print(f"[live] place_preview offshore-pump hit@{hit} → place ok")
                else:
                    print(f"[live] place_preview hit@{hit}; place deferred (reach/items)")
            else:
                print("[live] place_preview: no charted water in ±128 (skip coast assert)")
        finally:
            session.close()

    def test_place_preview_enrichment(self) -> None:
        """Live #733/#804: ports, would_*, drill drop_tile_resource.

        Amendment 2 (#758 fixtures): drills via ``_nearest_placeable_ore``;
        projections asserted against placed ``entity.drop_position`` geometry
        (never lazy drop_target links, never update_connections()). Amendment 4:
        fluid-ports case (e) covers AC1.
        """
        import math
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        #: Last _move_settle stand point (#831): consecutive _place calls at
        #: the same stand (the 4-cardinal loop) skip the redundant re-walk.
        last_stand: list[tuple[float, float] | None] = [None]

        def _call(tool: str, args: dict) -> dict:
            res = session.request(
                "tools/call", {"name": tool, "arguments": args}
            )["result"]
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def _move_settle(x: float, y: float) -> None:
            session.request(
                "tools/call", {"name": "move", "arguments": {"x": x, "y": y}}
            )
            for _ in range(60):
                time.sleep(_poll(0.3))
                if not (_call("get_state", {}).get("agent") or {}).get("moving"):
                    break

        def _place(name: str, direction: str, x: float, y: float):
            stand = (x - 2.0, y)
            prev = last_stand[0]
            if (
                prev is None
                or abs(stand[0] - prev[0]) > 0.75
                or abs(stand[1] - prev[1]) > 0.75
            ):
                _move_settle(stand[0], stand[1])
            last_stand[0] = stand
            res = session.request(
                "tools/call",
                {"name": "place", "arguments": {
                    "name": name, "x": x, "y": y, "direction": direction}},
            )["result"]
            if res.get("isError", False):
                print(
                    f"[live] _place {name}@({x},{y}) error: "
                    f"{res['content'][0]['text'][:200]}"
                )
                return None
            obj = json.loads(res["content"][0]["text"])
            if not obj.get("ok"):
                print(f"[live] _place {name}@({x},{y}) not ok: {obj}")
                return None
            placed.append(
                (name, float(obj["position"]["x"]), float(obj["position"]["y"]))
            )
            return obj

        def _destroy(name: str, obj) -> None:
            if obj is None:
                return
            px = float(obj["position"]["x"])
            py = float(obj["position"]["y"])
            _destroy_nearby(name, px, py)
            # #831: drop from `placed` so the finally teardown does not
            # re-destroy the same entity (was 9 redundant RCON calls).
            placed[:] = [
                row
                for row in placed
                if not (
                    row[0] == name
                    and abs(row[1] - px) < 1e-6
                    and abs(row[2] - py) < 1e-6
                )
            ]

        try:
            session.initialize()
            session.notify("notifications/initialized")
            # Recreate body before fixtures (#758): get_state does not spawn.
            self.assertFalse(
                session.request(
                    "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
                )["result"].get("isError", False)
            )
            agent_unit = None
            agent_pos = (0.0, 0.0)
            for _ in range(20):
                agent = _call("get_state", {}).get("agent") or {}
                agent_unit = agent.get("unit_number")
                pos = agent.get("position") or {}
                if pos:
                    agent_pos = (float(pos["x"]), float(pos["y"]))
                if agent_unit:
                    break
                time.sleep(_poll(0.3))
            self.assertTrue(agent_unit, "agent body did not respawn")

            # One RCON call for all five stacks (#831; was 5 sequential calls).
            _insert_main_items_batch([
                ("burner-mining-drill", 5), ("electric-mining-drill", 1),
                ("stone-furnace", 2), ("wooden-chest", 2), ("inserter", 2),
            ])

            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore near spawn (map-tolerant)")

            # (#804) charted drill drop_tile_resource vs live resource read.
            def _live_drop_resource(drop: dict) -> tuple[str, int] | None:
                fx = math.floor(float(drop["x"]))
                fy = math.floor(float(drop["y"]))
                lua = (
                    "local s=game.surfaces['nauvis'] or "
                    "game.surfaces[1];"
                    "local hits=s.find_entities_filtered{"
                    "type='resource',area={{"
                    + f"{fx}+0.01,{fy}+0.01" + "},{"
                    + f"{fx}+0.99,{fy}+0.99" + "}}};"
                    "local e=hits[1];"
                    "if e and e.valid then "
                    "rcon.print(e.name..','..tostring(e.amount)) "
                    "else rcon.print('none') end"
                )
                raw = _rcon_exec("/silent-command " + lua).strip()
                if raw == "none" or "," not in raw:
                    return None
                name, amt = raw.split(",", 1)
                try:
                    return name, int(float(amt))
                except ValueError:
                    return None

            pv_scan = _call("place_preview", {
                "name": "burner-mining-drill",
                "x": ore[0], "y": ore[1],
                "radius": 8, "directions": "cardinals"})
            resource_hit = None
            clean_hit = None
            for r in (pv_scan.get("valid") or []):
                drop = r.get("drop_position")
                if not isinstance(drop, dict):
                    continue
                wdo = r.get("would_drop_on")
                dtr = r.get("drop_tile_resource")
                if (
                    resource_hit is None
                    and wdo == "ground"
                    and isinstance(dtr, dict)
                ):
                    resource_hit = r
                if (
                    clean_hit is None
                    and "drop_tile_resource" not in r
                    and (
                        wdo == "ground" or isinstance(wdo, dict)
                    )
                ):
                    clean_hit = r
            if resource_hit is None or clean_hit is None:
                print(
                    "[live] (#804) scan missed resource or clean "
                    "drop tile (map-tolerant); #733 cases continue"
                )
            else:
                rdrop = resource_hit["drop_position"]
                live_res = _live_drop_resource(rdrop)
                self.assertIsNotNone(live_res, resource_hit)
                self.assertEqual(
                    resource_hit.get("would_drop_on"),
                    "ground",
                    resource_hit,
                )
                self.assertEqual(
                    resource_hit["drop_tile_resource"].get("name"),
                    live_res[0],
                    resource_hit,
                )
                self.assertEqual(
                    int(resource_hit["drop_tile_resource"]["amount"]),
                    live_res[1],
                    resource_hit,
                )
                self.assertNotIn("drop_tile_resource", clean_hit)
                wdo_clean = clean_hit.get("would_drop_on")
                self.assertTrue(
                    wdo_clean == "ground"
                    or isinstance(wdo_clean, dict),
                    clean_hit,
                )
                _insert_main_items_batch(
                    [("burner-mining-drill", 1)]
                )
                placed_res = _place(
                    "burner-mining-drill",
                    str(resource_hit["direction"]),
                    float(resource_hit["x"]),
                    float(resource_hit["y"]),
                )
                self.assertIsNotNone(
                    placed_res,
                    "place on resource-drop site failed",
                )
                _destroy("burner-mining-drill", placed_res)
                print(
                    "[live] (#804) drop_tile_resource "
                    f"{live_res[0]}={live_res[1]} on ground chute; "
                    "clean drop omits the field; place succeeded"
                )

            # (b) cover_tile scan FIRST (needs one burner drill): a
            # stone-furnace site catching the drill's projected drop tile
            # (plan test 2). Runs before the 4-cardinal loop so the shared
            # burner-drill stock is never exhausted mid-test.
            ore_b = _nearest_placeable_ore(exclude=ore, min_dist=5.0) or ore
            drill = _place("burner-mining-drill", "north", ore_b[0], ore_b[1])
            if drill is None:
                self.skipTest("could not place cover-test drill (map-tolerant)")
            dp = drill.get("drop_position")
            self.assertIsInstance(dp, dict, drill)
            dtile = (math.floor(float(dp["x"])), math.floor(float(dp["y"])))
            pv = _call("place_preview", {
                "name": "stone-furnace",
                "x": float(drill["position"]["x"]), "y": float(drill["position"]["y"]),
                "radius": 3, "cover_tile": {"x": float(dp["x"]), "y": float(dp["y"])}})
            valid = pv.get("valid") or []
            self.assertTrue(valid, pv)
            for r in valid:
                bb = r.get("bounding_box")
                self.assertIsInstance(bb, dict, r)
                self.assertLess(float(bb["left_top"]["x"]), dtile[0] + 1)
                self.assertGreater(float(bb["right_bottom"]["x"]), dtile[0])
                self.assertLess(float(bb["left_top"]["y"]), dtile[1] + 1)
                self.assertGreater(float(bb["right_bottom"]["y"]), dtile[1])
            catch = next(
                (r for r in valid
                 if math.floor(float(r["x"])) == dtile[0]
                 and math.floor(float(r["y"])) == dtile[1]),
                None,
            )
            self.assertIsNotNone(catch, valid)
            got = _place("stone-furnace", "north", float(catch["x"]), float(catch["y"]))
            if got is None:
                self.skipTest("could not place catch furnace (map-tolerant)")
            self.assertEqual(
                (math.floor(float(got["position"]["x"])),
                 math.floor(float(got["position"]["y"]))),
                dtile,
                f"furnace misses drop tile: {got['position']} vs {dtile}",
            )
            # #760: drill → pre-placed catch furnace must be the drop target.
            pv = _call("place_preview", {"name": "burner-mining-drill",
                "x": float(drill["position"]["x"]),
                "y": float(drill["position"]["y"]), "direction": "north"})
            wdo = (pv.get("checks") or [{}])[0].get("would_drop_on")
            self.assertIsInstance(wdo, dict, pv)
            self.assertEqual(wdo.get("name"), "stone-furnace", pv)
            _destroy("stone-furnace", got)
            _destroy("burner-mining-drill", drill)
            print(f"[live] (b) cover_tile furnace catch on drop tile {dtile}")

            # (a) burner drill (2x2 even): all four cardinals — preview
            # snapped_position / drop_position equal placed geometry.
            for d in ("north", "east", "south", "west"):
                pv = _call("place_preview", {
                    "name": "burner-mining-drill", "x": ore[0], "y": ore[1],
                    "direction": d})
                self.assertTrue(pv.get("charted"), pv)
                row = (pv.get("checks") or [{}])[0]
                snapped, drop = row.get("snapped_position"), row.get("drop_position")
                self.assertIsInstance(snapped, dict, row)
                self.assertIsInstance(row.get("bounding_box"), dict, row)
                self.assertIsInstance(drop, dict, row)
                self.assertIsInstance(row.get("would_drop_on"), (dict, str), row)
                cov = row.get("would_cover_resources")
                self.assertIsInstance(cov, list, row)
                self.assertTrue(cov, row)
                self.assertIsInstance(cov[0].get("name"), str, row)
                got = _place("burner-mining-drill", d, ore[0], ore[1])
                if got is None:
                    self.skipTest("could not place drill (map-tolerant)")
                self.assertEqual(
                    (float(got["position"]["x"]), float(got["position"]["y"])),
                    (float(snapped["x"]), float(snapped["y"])),
                    f"snapped != placed for {d}",
                )
                pdp = got.get("drop_position")
                self.assertIsInstance(pdp, dict, got)
                self.assertAlmostEqual(float(pdp["x"]), float(drop["x"]), places=6)
                self.assertAlmostEqual(float(pdp["y"]), float(drop["y"]), places=6)
                _destroy("burner-mining-drill", got)
            print("[live] (a) burner drill snapped/drop == placed (4 cardinals)")

            # (a2) electric drill (3x3 odd) — north.
            ore_e = _nearest_placeable_ore(name="electric-mining-drill")
            if ore_e is None:
                self.skipTest("no ore placeable for electric drill (map-tolerant)")
            pv = _call("place_preview", {
                "name": "electric-mining-drill", "x": ore_e[0], "y": ore_e[1],
                "direction": "north"})
            row = (pv.get("checks") or [{}])[0]
            snapped, drop = row.get("snapped_position"), row.get("drop_position")
            self.assertIsInstance(snapped, dict, row)
            self.assertIsInstance(drop, dict, row)
            self.assertTrue(row.get("would_cover_resources"), row)
            got = _place("electric-mining-drill", "north", ore_e[0], ore_e[1])
            if got is None:
                self.skipTest("could not place electric drill (map-tolerant)")
            self.assertEqual(
                (float(got["position"]["x"]), float(got["position"]["y"])),
                (float(snapped["x"]), float(snapped["y"])),
            )
            pdp = got.get("drop_position")
            self.assertAlmostEqual(float(pdp["x"]), float(drop["x"]), places=6)
            self.assertAlmostEqual(float(pdp["y"]), float(drop["y"]), places=6)
            _destroy("electric-mining-drill", got)
            print("[live] (a2) electric drill snapped/drop == placed")

            # (a3) empty ground: geometry stays, would_cover_resources omitted.
            # Probe every offset in ONE Lua loop (#831; was up to 6 RCON
            # round-trips, one per offset).
            empty = None
            offs = ((4, 0), (-4, 0), (0, 4), (0, -4), (6, 6), (-6, -6))
            offs_lua = "{" + ",".join(f"{{{dx},{dy}}}" for dx, dy in offs) + "}"
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local offs=" + offs_lua + ";"
                "local ax,ay=" + repr(agent_pos[0]) + "," + repr(agent_pos[1]) + ";"
                "for i,o in ipairs(offs) do "
                "local ex,ey=ax+o[1],ay+o[2]; "
                "if #s.find_entities_filtered{type='resource',"
                "area={{ex-3.0,ey-3.0},{ex+3.0,ey+3.0}}}==0 then "
                "rcon.print(tostring(i)); return end end;"
                "rcon.print('0')"
            )
            idx = _rcon_exec(f"/silent-command {lua}").strip()
            if idx.isdigit() and int(idx) > 0:
                dx, dy = offs[int(idx) - 1]
                empty = (agent_pos[0] + dx, agent_pos[1] + dy)
            if empty is None:
                print("[live] (a3) no ore-free tile found (skip empty-ground)")
            else:
                pv = _call("place_preview", {
                    "name": "burner-mining-drill", "x": empty[0], "y": empty[1],
                    "direction": "north"})
                self.assertTrue(pv.get("charted"), pv)
                row = (pv.get("checks") or [{}])[0]
                self.assertNotIn("would_cover_resources", row)
                self.assertIsInstance(row.get("snapped_position"), dict, row)
                self.assertIsInstance(row.get("bounding_box"), dict, row)
                print("[live] (a3) empty ground omits would_cover_resources")

            # (c) drop_at scan: inserter sites dropping onto a pre-placed
            # chest; would_drop_on names the chest (plan test 3). Spiral
            # outward for a clear tile — probed in ONE Lua loop (#831; was up
            # to 56 RCON round-trips); fall back to clearing one tree/rock
            # tile (QA seed world — no fixture preservation needed).
            chest_xy = None
            spiral = [(dx, dy) for r in range(2, 9)
                      for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r),
                                     (r, r), (-r, -r), (r, -r), (-r, r))]
            spiral_lua = (
                "{" + ",".join(f"{{{dx},{dy}}}" for dx, dy in spiral) + "}"
            )
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local offs=" + spiral_lua + ";"
                "local ax,ay=" + repr(agent_pos[0]) + "," + repr(agent_pos[1]) + ";"
                "for i,o in ipairs(offs) do "
                "local cx,cy=ax+o[1],ay+o[2]; "
                "local n=0; "
                "for _,e in pairs(s.find_entities_filtered{position={x=cx,y=cy}}) do "
                "if e.valid and e.name~='character' then n=n+1 end end; "
                "if n==0 then rcon.print(tostring(i)); return end end;"
                "rcon.print('0')"
            )
            idx = _rcon_exec(f"/silent-command {lua}").strip()
            if idx.isdigit() and int(idx) > 0:
                dx, dy = spiral[int(idx) - 1]
                chest_xy = (agent_pos[0] + dx, agent_pos[1] + dy)
            if chest_xy is None and spiral:
                cx, cy = agent_pos[0] + spiral[0][0], agent_pos[1] + spiral[0][1]
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    f"game.surfaces[1];for _,e in pairs(s.find_entities_filtered{{position={{x={cx},y={cy}}}}}) do "
                    "if e.valid and (e.type=='tree' or e.type=='simple-entity'"
                    " or e.type=='corpse') then e.destroy() end end"
                )
                chest_xy = (cx, cy)
            if chest_xy is None:
                print("[live] (c) no clear chest tile found (skip drop_at)")
            else:
                chest = _place("wooden-chest", "north", chest_xy[0], chest_xy[1])
                if chest is None:
                    self.skipTest("could not place drop-at chest (map-tolerant)")
                cx0 = float(chest["position"]["x"])
                cy0 = float(chest["position"]["y"])
                ctile = (math.floor(cx0), math.floor(cy0))
                pv = _call("place_preview", {
                    "name": "inserter", "x": cx0, "y": cy0, "radius": 2,
                    "directions": "cardinals",
                    "drop_at": {"x": cx0, "y": cy0}})
                valid = pv.get("valid") or []
                self.assertTrue(valid, pv)
                for r in valid:
                    rdrop = r.get("drop_position")
                    self.assertIsInstance(rdrop, dict, r)
                    self.assertEqual(
                        (math.floor(float(rdrop["x"])), math.floor(float(rdrop["y"]))),
                        ctile,
                        f"drop_at leak: {r}",
                    )
                    wdo = r.get("would_drop_on")
                    self.assertIsInstance(wdo, (dict, str), r)
                    if isinstance(wdo, dict):
                        self.assertEqual(wdo.get("name"), "wooden-chest", r)
                    self.assertIsInstance(r.get("would_pickup_from"), (dict, str), r)
                    self.assertNotIn("drop_tile_resource", r)
                first = valid[0]
                got = _place(
                    "inserter", str(first["direction"]),
                    float(first["x"]), float(first["y"]),
                )
                if got is None:
                    self.skipTest("could not place drop-at inserter (map-tolerant)")
                gdp = got.get("drop_position")
                self.assertEqual(
                    (math.floor(float(gdp["x"])), math.floor(float(gdp["y"]))),
                    ctile,
                    f"placed inserter drop != chest tile: {gdp} vs {ctile}",
                )
                _destroy("inserter", got)
                _destroy("wooden-chest", chest)
                print(f"[live] (c) drop_at inserter onto chest tile {ctile}")

            # (d) fogged single-point: no world/port/resource fields (FoW —
            # plan test 4; beyond the ACs).
            pv = _call("place_preview", {
                "name": "burner-mining-drill", "x": agent_pos[0] + 600.0,
                "y": agent_pos[1], "direction": "north"})
            self.assertFalse(pv.get("charted"), pv)
            row = (pv.get("checks") or [{}])[0]
            for field in (
                "snapped_position", "bounding_box", "drop_position",
                "would_drop_on", "pickup_position", "would_pickup_from",
                "fluid_ports", "would_cover_resources",
                "drop_tile_resource",
            ):
                self.assertNotIn(field, row)
            print("[live] (d) fogged single-point emits no world fields")

            # (e) fluid entity: projected fluid_ports (amendment 4 — AC1).
            pv = _call("place_preview", {
                "name": "offshore-pump", "x": agent_pos[0] + 2.0,
                "y": agent_pos[1] + 2.0, "direction": "north"})
            self.assertTrue(pv.get("charted"), pv)
            row = (pv.get("checks") or [{}])[0]
            fports = row.get("fluid_ports")
            self.assertIsInstance(fports, list, row)
            self.assertTrue(fports, row)
            snapped = row.get("snapped_position")
            for port in fports:
                self.assertIsInstance(port.get("box_index"), int, port)
                ppos = port.get("position")
                self.assertIsInstance(ppos, dict, port)
                self.assertLess(abs(float(ppos["x"]) - float(snapped["x"])), 3.0, port)
                self.assertLess(abs(float(ppos["y"]) - float(snapped["y"])), 3.0, port)
            self.assertNotIn("would_cover_resources", row)
            print("[live] (e) offshore-pump fluid_ports projected")

            # (f) malformed cover_tile / drop_at -> bad arguments.
            for bad in (
                {"cover_tile": {"x": "nope", "y": 0.0}},
                {"drop_at": {"x": 1.0}},
            ):
                res = session.request(
                    "tools/call",
                    {"name": "place_preview", "arguments": {
                        "name": "stone-furnace", "x": agent_pos[0],
                        "y": agent_pos[1], **bad}},
                )["result"]
                self.assertTrue(res.get("isError", False), res)
                self.assertIn("bad arguments", res["content"][0]["text"])
            print("[live] (f) malformed filters -> bad arguments")
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] enrichment teardown warn: {exc}")
            session.close()

    def test_observe_ports_footprint(self) -> None:
        """Live #363/#354: direction+drop on drill, inserter from→to, footprints, mirroring."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed spawn-offset
            # placements below are in reach regardless of earlier tests
            # (#767: far-out agents made these skip "out of range").
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Catalog footprints: burner drill / stone furnace ≠ assembler-1 (3×3).
            footprints: dict[str, tuple[int, int]] = {}
            for iname in (
                "burner-mining-drill",
                "stone-furnace",
                "assembling-machine-1",
                "inserter",
            ):
                gi = session.request(
                    "tools/call", {"name": "get_item", "arguments": {"name": iname}}
                )["result"]
                self.assertFalse(gi.get("isError", False), gi)
                row = (json.loads(gi["content"][0]["text"]).get("items") or [None])[0]
                self.assertIsInstance(row, dict, iname)
                self.assertIsInstance(row.get("tile_width"), int, row)
                self.assertIsInstance(row.get("tile_height"), int, row)
                footprints[iname] = (int(row["tile_width"]), int(row["tile_height"]))
            self.assertEqual(footprints["assembling-machine-1"], (3, 3))
            self.assertNotEqual(
                footprints["burner-mining-drill"], footprints["assembling-machine-1"]
            )
            self.assertNotEqual(
                footprints["stone-furnace"], footprints["assembling-machine-1"]
            )

            self.assertGreaterEqual(_insert_main_items("burner-mining-drill", 2), 2)
            self.assertGreaterEqual(_insert_main_items("inserter", 2), 2)

            offsets = (
                (14, 14),
                (18, 14),
                (14, 18),
                (22, 14),
                (14, 22),
                (-14, 14),
                (14, -14),
            )

            def _place(name: str, direction: str) -> dict[str, Any] | None:
                for ox, oy in offsets:
                    if any(abs(px - ox) < 2 and abs(py - oy) < 2 for _, px, py in placed):
                        continue
                    place = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {
                                "name": name,
                                "x": float(ox),
                                "y": float(oy),
                                "direction": direction,
                            },
                        },
                    )["result"]
                    if place.get("isError", False):
                        continue
                    obj = json.loads(place["content"][0]["text"])
                    if not obj.get("ok"):
                        continue
                    px, py = obj["position"]["x"], obj["position"]["y"]
                    placed.append((name, px, py))
                    return obj
                return None

            north_drill = _place("burner-mining-drill", "north")
            east_drill = _place("burner-mining-drill", "east")
            if north_drill is None or east_drill is None:
                self.skipTest("could not place drills for ports assert (map-tolerant)")

            def _observe_named(name: str, x: float, y: float) -> dict[str, Any] | None:
                obs = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": float(x),
                            "y": float(y),
                            "radius": 4,
                            "name": name,
                        },
                    },
                )["result"]
                self.assertFalse(obs.get("isError", False), obs)
                body = json.loads(obs["content"][0]["text"])
                for ent in body.get("entities") or []:
                    if (
                        isinstance(ent, dict)
                        and ent.get("name") == name
                        and abs(float(ent["position"]["x"]) - x) < 1.1
                        and abs(float(ent["position"]["y"]) - y) < 1.1
                    ):
                        return ent
                return None

            n_ent = _observe_named(
                "burner-mining-drill",
                north_drill["position"]["x"],
                north_drill["position"]["y"],
            )
            e_ent = _observe_named(
                "burner-mining-drill",
                east_drill["position"]["x"],
                east_drill["position"]["y"],
            )
            self.assertIsNotNone(n_ent, north_drill)
            self.assertIsNotNone(e_ent, east_drill)
            assert n_ent is not None and e_ent is not None
            self.assertEqual(n_ent.get("direction"), "north")
            self.assertEqual(e_ent.get("direction"), "east")
            self.assertIs(n_ent.get("mirroring"), False)
            self.assertIn("drop_position", n_ent)
            self.assertIn("drop_position", e_ent)
            self.assertNotEqual(
                (n_ent["drop_position"]["x"], n_ent["drop_position"]["y"]),
                (e_ent["drop_position"]["x"], e_ent["drop_position"]["y"]),
            )
            self.assertEqual(
                (n_ent.get("tile_width"), n_ent.get("tile_height")),
                footprints["burner-mining-drill"],
            )

            north_ins = _place("inserter", "north")
            east_ins = _place("inserter", "east")
            if north_ins is None or east_ins is None:
                self.skipTest("could not place inserters for ports assert (map-tolerant)")
            ni = _observe_named(
                "inserter", north_ins["position"]["x"], north_ins["position"]["y"]
            )
            ei = _observe_named(
                "inserter", east_ins["position"]["x"], east_ins["position"]["y"]
            )
            self.assertIsNotNone(ni)
            self.assertIsNotNone(ei)
            assert ni is not None and ei is not None
            self.assertEqual(ni.get("direction"), "north")
            self.assertEqual(ei.get("direction"), "east")
            self.assertIn("pickup_position", ni)
            self.assertIn("drop_position", ni)
            self.assertNotEqual(
                (ni["pickup_position"]["x"], ni["pickup_position"]["y"]),
                (ei["pickup_position"]["x"], ei["pickup_position"]["y"]),
            )
            self.assertNotEqual(
                (ni["drop_position"]["x"], ni["drop_position"]["y"]),
                (ei["drop_position"]["x"], ei["drop_position"]["y"]),
            )
            # Place path does not set mirroring; field still present as false.
            self.assertIs(ni.get("mirroring"), False)
            print("[live] observe ports + footprint ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] observe-ports teardown warn: {exc}")
            session.close()

    def test_observe_fow_3tier_visibility(self) -> None:
        """#66/#657: 3-tier FoW (uncharted/charted/visible) + radar probe."""
        import time

        session = self._shared
        fx, fy = 2800.5, 2800.5
        fcx, fcy = int(fx // 32), int(fy // 32)
        near_pos: tuple[float, float] | None = None
        try:
            session.initialize()
            state = json.loads(
                session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]["content"][0]["text"]
            )
            apos = (state.get("agent") or {}).get("position") or {"x": 0, "y": 0}
            nx = round(float(apos["x"]) + 6.0) + 0.5
            ny = round(float(apos["y"]) + 6.0) + 0.5

            # Fixture far uncharted chunk: furnace, belt, pile, biter, spawner.
            setup_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player']; local ef=game.forces['enemy'];"
                f"s.request_to_generate_chunks({{x={fx},y={fy}}}, 1);"
                f"s.force_generate_chunk_requests();"
                f"for _,e in pairs(s.find_entities_filtered{{"
                f"position={{x={fx},y={fy}}},radius=14}}) do "
                f"if e.valid and e.type~='resource' then e.destroy() end end;"
                f"s.create_entity{{name='stone-furnace',position={{x={fx},y={fy}}},"
                f"force=pf,raise_built=false}};"
                f"s.create_entity{{name='transport-belt',position={{x={fx+2},y={fy}}},"
                f"force=pf,raise_built=false}};"
                f"s.spill_item_stack{{position={{x={fx-2},y={fy}}},"
                f"stack={{name='iron-plate',count=2}}}};"
                f"s.create_entity{{name='small-biter',position={{x={fx},y={fy+3}}},"
                f"force=ef,raise_built=false}};"
                f"s.create_entity{{name='biter-spawner',position={{x={fx},y={fy-5}}},"
                f"force=ef,raise_built=false}};"
                f"s.create_entity{{name='iron-ore',position={{x={fx+4},y={fy}}},"
                f"amount=500}};"
                f"rcon.print('ok')"
            )
            self.assertIn("ok", _rcon_exec(f"/silent-command {setup_lua}"))

            # 1. Uncharted: observe + observe_counts hide everything (#657).
            u_obs = json.loads(
                session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {"x": fx, "y": fy, "radius": 12},
                    },
                )["result"]["content"][0]["text"]
            )
            self.assertEqual(u_obs["matched"], 0, u_obs)
            self.assertEqual(u_obs.get("resources") or [], [], u_obs)
            u_enemy = json.loads(
                session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": fx,
                            "y": fy,
                            "radius": 12,
                            "force": "enemy",
                        },
                    },
                )["result"]["content"][0]["text"]
            )
            self.assertEqual(u_enemy["matched"], 0, u_enemy)
            u_cnt = json.loads(
                session.request(
                    "tools/call",
                    {
                        "name": "observe_counts",
                        "arguments": {"x": fx, "y": fy, "radius": 12},
                    },
                )["result"]["content"][0]["text"]
            )
            self.assertEqual(u_cnt["matched"], 0, u_cnt)

            # 2. Charted-fogged: static layout only, no live transient fields.
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=true;"
                "rcon.print('marked')"
            )
            if "marked" in mark:
                c_obs = json.loads(
                    session.request(
                        "tools/call",
                        {
                            "name": "observe",
                            "arguments": {"x": fx, "y": fy, "radius": 12},
                        },
                    )["result"]["content"][0]["text"]
                )
                ents = c_obs["entities"]
                names = {e["name"] for e in ents}
                self.assertIn("stone-furnace", names, ents)
                self.assertIn("biter-spawner", names, ents)
                self.assertNotIn("small-biter", names, ents)
                self.assertNotIn("item-on-ground", names, ents)
                for row in ents:
                    self.assertEqual(row.get("visibility"), "charted", row)
                    self.assertNotIn("status", row, row)
                    self.assertNotIn("health_ratio", row, row)
                    self.assertNotIn("belt_contents", row, row)
                    self.assertNotIn("stack", row, row)
                c_cnt = json.loads(
                    session.request(
                        "tools/call",
                        {
                            "name": "observe_counts",
                            "arguments": {"x": fx, "y": fy, "radius": 12},
                        },
                    )["result"]["content"][0]["text"]
                )
                self.assertEqual(c_cnt["status_counts"], {}, c_cnt)
                c_inv = session.request(
                    "tools/call",
                    {
                        "name": "get_entity_inventory",
                        "arguments": {
                            "x": fx,
                            "y": fy,
                            "name": "stone-furnace",
                        },
                    },
                )["result"]
                self.assertTrue(c_inv.get("isError", False), c_inv)
                self.assertEqual(c_inv["content"][0]["text"], "not visible")

            # 3. Visible (inside Clanker 5x5 window): full live detail + inv ok.
            near_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"local pos=s.find_non_colliding_position("
                f"'stone-furnace',{{x={nx},y={ny}}},16,1);"
                f"if not pos then rcon.print('none'); return end;"
                f"local e=s.create_entity{{name='stone-furnace',position=pos,"
                f"force=pf,raise_built=false}};"
                f"rcon.print(e and e.valid and (e.position.x..','..e.position.y) or 'none')"
            )
            near_out = _rcon_exec(f"/silent-command {near_lua}").strip()
            if "," in near_out:
                px_s, py_s = near_out.split(",", 1)
                near_pos = (float(px_s), float(py_s))
                v_obs = json.loads(
                    session.request(
                        "tools/call",
                        {
                            "name": "observe",
                            "arguments": {
                                "x": near_pos[0],
                                "y": near_pos[1],
                                "radius": 4,
                                "name": "stone-furnace",
                            },
                        },
                    )["result"]["content"][0]["text"]
                )
                self.assertGreaterEqual(v_obs["matched"], 1, v_obs)
                v_row = v_obs["entities"][0]
                self.assertNotIn("visibility", v_row, v_row)
                self.assertIn("health_ratio", v_row, v_row)
                v_inv = session.request(
                    "tools/call",
                    {
                        "name": "get_entity_inventory",
                        "arguments": {
                            "x": near_pos[0],
                            "y": near_pos[1],
                            "name": "stone-furnace",
                        },
                    },
                )["result"]
                self.assertFalse(v_inv.get("isError", False), v_inv)

            # 4. Informational headless radar probe (Step 1 / Risks).
            radar_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"s.create_entity{{name='electric-energy-interface',"
                f"position={{x={fx-6},y={fy}}},force=pf,raise_built=false}};"
                f"s.create_entity{{name='substation',"
                f"position={{x={fx-4},y={fy}}},force=pf,raise_built=false}};"
                f"s.create_entity{{name='radar',"
                f"position={{x={fx-4},y={fy+3}}},force=pf,raise_built=false}};"
                f"rcon.print('ok')"
            )
            _rcon_exec(f"/silent-command {radar_lua}")
            time.sleep(_poll(0.5))
            probe_vis = _rcon_exec(
                f"/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"rcon.print(tostring(pf.is_chunk_visible(s,{{x={fcx},y={fcy}}})))"
            ).strip()
            print(f"[live] #66 3-tier ok; headless radar is_chunk_visible={probe_vis}")
        finally:
            try:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=nil "
                    "end; rcon.print('ok')"
                )
                _rcon_exec(
                    f"/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"for _,e in pairs(s.find_entities_filtered{{"
                    f"position={{x={fx},y={fy}}},radius=16}}) do "
                    f"if e.valid then e.destroy() end end; rcon.print('ok')"
                )
                if near_pos:
                    _destroy_nearby("stone-furnace", near_pos[0], near_pos[1])
            except Exception as exc:  # noqa: BLE001
                print(f"[live] #66 teardown warn: {exc}")
            session.close()

    @unittest.skipUnless(
        os.environ.get("FACTOGENT_LIVE") == "1",
        "set FACTOGENT_LIVE=1 for live RCON",
    )
    def test_observe_recipe_and_unit_number(self) -> None:
        """#505: observe recipe/unit_number rows + #66 FoW tier gating.

        Visible tier: assembler unset → recipe omitted, after set_recipe →
        recipe matches, unit_number parity with place; smelting stone-furnace
        → recipe present. Charted tier (far fixture chunk): player-force
        crafter keeps recipe, non-player-force crafter recipe stays hidden,
        unset furnace omits recipe; uncharted tier leaks nothing.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        fx, fy = 2900.5, 2900.5  # far uncharted fixture chunk
        fcx, fcy = int(fx // 32), int(fy // 32)
        fow_marked = False
        fow_ents: list[str] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Test-only give (play path crafts after Automation): assembler +
            # furnace + smelting inputs.
            self.assertGreater(_insert_main_items("assembling-machine-1", 1), 0)
            self.assertGreater(_insert_main_items("stone-furnace", 1), 0)

            assembler_pos = None
            furnace_pos = None
            place_unit_number = None
            for ox, oy in ((4, 0), (5, 0), (4, 1), (-4, 0), (0, 4), (6, 0)):
                if assembler_pos is None:
                    # Stand west of 3×3 footprint so place is not blocked by
                    # character (same pattern as the #253 live test).
                    session.request(
                        "tools/call", {"name": "move", "arguments": {"x": ox - 3.0, "y": oy}}
                    )
                    for _ in range(16):
                        time.sleep(_poll(0.3))
                        state = session.request(
                            "tools/call", {"name": "get_state", "arguments": {}}
                        )
                        agent = (
                            json.loads(state["result"]["content"][0]["text"]).get("agent")
                            or {}
                        )
                        if not agent.get("moving"):
                            break
                    place_a = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {"name": "assembling-machine-1", "x": ox, "y": oy},
                        },
                    )["result"]
                    if not place_a.get("isError", False):
                        obj = json.loads(place_a["content"][0]["text"])
                        assembler_pos = (obj["position"]["x"], obj["position"]["y"])
                        place_unit_number = obj.get("unit_number")
                        placed.append(
                            ("assembling-machine-1", assembler_pos[0], assembler_pos[1])
                        )
                if furnace_pos is None:
                    place_f = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {"name": "stone-furnace", "x": ox + 6, "y": oy},
                        },
                    )["result"]
                    if not place_f.get("isError", False):
                        obj = json.loads(place_f["content"][0]["text"])
                        furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                if assembler_pos and furnace_pos:
                    break

            if assembler_pos is None:
                self.skipTest("could not place assembling-machine-1 (map-tolerant)")
            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            ax, ay = assembler_pos
            fx2, fy2 = furnace_pos

            def _observe_row(
                name: str, x: float, y: float, radius: float = 4.0
            ) -> dict[str, Any] | None:
                obs = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": float(x),
                            "y": float(y),
                            "radius": radius,
                            "name": name,
                        },
                    },
                )["result"]
                self.assertFalse(obs.get("isError", False), obs)
                body = json.loads(obs["content"][0]["text"])
                for ent in body.get("entities") or []:
                    if (
                        isinstance(ent, dict)
                        and ent.get("name") == name
                        and abs(float(ent["position"]["x"]) - x) < 0.01
                        and abs(float(ent["position"]["y"]) - y) < 0.01
                    ):
                        return ent
                return None

            def _walk_near(x: float, y: float) -> None:
                session.request(
                    "tools/call", {"name": "move", "arguments": {"x": x - 3.0, "y": y}}
                )
                for _ in range(16):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = json.loads(
                        state["result"]["content"][0]["text"]
                    ).get("agent") or {}
                    if not agent.get("moving"):
                        break

            # 1. Visible tier: unset assembler → recipe omitted; unit_number
            #    identity parity with the place payload.
            _walk_near(ax, ay)
            row = _observe_row("assembling-machine-1", ax, ay)
            self.assertIsNotNone(row, "assembler row not visible near agent")
            self.assertNotIn("recipe", row, row)
            self.assertNotIn("visibility", row, row)
            self.assertIsInstance(row.get("unit_number"), int, row)
            if place_unit_number is not None:
                self.assertEqual(row["unit_number"], place_unit_number, row)

            # 2. Visible tier: after set_recipe → recipe matches; clear → gone.
            _set_recipe_enabled("iron-gear-wheel", True)
            set_ok = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-gear-wheel",
                    },
                },
            )["result"]
            self.assertFalse(set_ok.get("isError", False), set_ok)
            row = _observe_row("assembling-machine-1", ax, ay)
            self.assertIsNotNone(row)
            self.assertEqual(row.get("recipe"), "iron-gear-wheel", row)

            clear_ok = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "",
                    },
                },
            )["result"]
            self.assertFalse(clear_ok.get("isError", False), clear_ok)
            row = _observe_row("assembling-machine-1", ax, ay)
            self.assertIsNotNone(row)
            self.assertNotIn("recipe", row, row)

            # 3. Visible tier: smelting stone-furnace → recipe present.
            # Smelting iron-ore runs the "iron-plate" recipe (item ≠ recipe
            # name — engine-verified 2.1.27).
            self.assertGreater(_insert_main_items("iron-ore", 2), 0)
            self.assertGreater(_insert_main_items("coal", 1), 0)
            session.request(
                "tools/call",
                {
                    "name": "move",
                    "arguments": {"x": fx2 + 2.0, "y": fy2},
                },
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            ins_ore = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx2,
                        "y": fy2,
                        "item": "iron-ore",
                        "inventory": "input",
                    },
                },
            )["result"]
            self.assertFalse(ins_ore.get("isError", False), ins_ore)
            ins_coal = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx2,
                        "y": fy2,
                        "item": "coal",
                        "inventory": "fuel",
                    },
                },
            )["result"]
            self.assertFalse(ins_coal.get("isError", False), ins_coal)
            smelt_recipe = None
            for _ in range(16):
                time.sleep(_poll(0.5))
                row = _observe_row("stone-furnace", fx2, fy2, radius=2.0)
                if row is not None and row.get("recipe"):
                    smelt_recipe = row["recipe"]
                    break
            self.assertEqual(
                smelt_recipe, "iron-plate", "furnace never reported a smelting recipe"
            )

            # 4. FoW tiers on a far fixture chunk (#66 honesty).
            setup_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player']; local ef=game.forces['enemy'];"
                f"s.request_to_generate_chunks({{x={fx},y={fy}}}, 1);"
                f"s.force_generate_chunk_requests();"
                f"for _,e in pairs(s.find_entities_filtered{{"
                f"position={{x={fx},y={fy}}},radius=14}}) do "
                f"if e.valid and e.type~='resource' then e.destroy() end end;"
                f"local a1=s.create_entity{{name='assembling-machine-1',"
                f"position={{x={fx},y={fy}}},force=pf,raise_built=false}};"
                f"local a2=s.create_entity{{name='assembling-machine-1',"
                f"position={{x={fx+4},y={fy}}},force=ef,raise_built=false}};"
                f"local fu=s.create_entity{{name='stone-furnace',"
                f"position={{x={fx},y={fy+4}}},force=pf,raise_built=false}};"
                f"if a1 then a1.set_recipe('iron-gear-wheel') end;"
                f"if a2 then a2.set_recipe('iron-gear-wheel') end;"
                f"local r1=(a1 and a1.get_recipe() and a1.get_recipe().name) or 'nil';"
                f"local r2=(a2 and a2.get_recipe() and a2.get_recipe().name) or 'nil';"
                f"rcon.print('setup:'..r1..','..r2)"
            )
            setup_out = _rcon_exec(f"/silent-command {setup_lua}").strip()
            self.assertIn("setup:iron-gear-wheel,iron-gear-wheel", setup_out, setup_out)
            fow_ents = ["assembling-machine-1", "stone-furnace"]

            # 4a. Uncharted: everything hidden — no recipe leak possible.
            u_obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {"x": fx, "y": fy, "radius": 12},
                },
            )["result"]
            u_body = json.loads(u_obs["content"][0]["text"])
            self.assertEqual(u_body["matched"], 0, u_body)

            # 4b. Charted fog: player crafter keeps recipe; enemy crafter
            # recipe stays hidden; unset furnace omits recipe.
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=true;"
                "rcon.print('marked')"
            )
            if "marked" in mark:
                fow_marked = True
                c_obs = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {"x": fx, "y": fy, "radius": 12},
                    },
                )["result"]
                c_body = json.loads(c_obs["content"][0]["text"])
                # Row-search asserts (not matched==N): natural resources in
                # the generated chunk also appear as entity rows (existing
                # observe contract — resources render in both lists).
                pa = None
                ea = None
                for ent in c_body["entities"]:
                    self.assertEqual(ent.get("visibility"), "charted", ent)
                    self.assertNotIn("status", ent, ent)
                    self.assertNotIn("health_ratio", ent, ent)
                    if ent.get("name") == "assembling-machine-1":
                        if ent.get("force") == "player":
                            pa = ent
                        else:
                            ea = ent
                    elif ent.get("name") == "stone-furnace":
                        self.assertEqual(ent.get("force"), "player", ent)
                        self.assertNotIn("recipe", ent, ent)
                self.assertIsNotNone(pa, c_body)
                self.assertIsNotNone(ea, c_body)
                self.assertEqual(pa.get("recipe"), "iron-gear-wheel", pa)
                self.assertIsInstance(pa.get("unit_number"), int, pa)
                self.assertNotIn("recipe", ea, ea)
                self.assertIsInstance(ea.get("unit_number"), int, ea)
            else:
                print("[live] #505 charted mark unavailable — tier gate skipped")

            print(
                f"[live] #505 recipe/unit_number ok: assembler={assembler_pos} "
                f"furnace={furnace_pos} smelt={smelt_recipe} fow_chunk=({fcx},{fcy})"
            )
        finally:
            if fow_marked:
                try:
                    _rcon_exec(
                        "/silent-command __factogent-api__ "
                        "if storage.agent_explored_chunks then "
                        f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=nil "
                        "end; rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] #505 fow unmark warn: {exc}")
            if fow_ents:
                try:
                    _rcon_exec(
                        f"/silent-command local s=game.surfaces['nauvis'] or "
                        f"game.surfaces[1];"
                        f"for _,e in pairs(s.find_entities_filtered{{"
                        f"position={{x={fx},y={fy}}},radius=16}}) do "
                        f"if e.valid and e.type~='resource' then e.destroy() end end;"
                        f"rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] #505 fow teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] #505 entity teardown warn {name}: {exc}")
            session.close()

    @unittest.skipUnless(
        os.environ.get("FACTOGENT_LIVE") == "1",
        "set FACTOGENT_LIVE=1 for live RCON",
    )
    def test_observe_map_live(self) -> None:
        """Live #734: default center @@, drill oo->covered, FoW ??, rulers."""
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            # 1. Default center (omit x/y) renders @@ at agent_tile.
            r_def = session.request(
                "tools/call", {"name": "observe_map", "arguments": {"radius": 4}}
            )["result"]
            self.assertFalse(r_def.get("isError", False), r_def)
            m_def = json.loads(r_def["content"][0]["text"])
            self.assertTrue(m_def.get("ok"))
            self.assertEqual(m_def["radius"], 4)
            self.assertIn("agent_tile", m_def)
            self.assertTrue(any("@@" in line for line in m_def["grid"]))
            self.assertIn("??=fog", m_def["symbol_key"])
            # #772: charted tile_counts (top-24, sums to charted_tiles).
            tc = m_def.get("tile_counts")
            self.assertIsInstance(tc, dict)
            self.assertGreater(len(tc), 0)
            self.assertLessEqual(len(tc), 24)
            self.assertTrue(
                all(isinstance(v, int) and v > 0 for v in tc.values())
            )
            tc_sum = sum(tc.values())
            self.assertLessEqual(tc_sum, m_def["charted_tiles"])
            if len(tc) < 24:
                self.assertEqual(tc_sum, m_def["charted_tiles"])

            # 2. Radius clamping (99 -> 16) and invalid args reject cleanly.
            r_clamp = session.request(
                "tools/call", {"name": "observe_map", "arguments": {"radius": 99}}
            )["result"]
            self.assertFalse(r_clamp.get("isError", False), r_clamp)
            self.assertEqual(
                json.loads(r_clamp["content"][0]["text"])["radius"], 16
            )
            for bad_args in ({"x": 0}, {"y": 0}, {"radius": -1}):
                r_bad = session.request(
                    "tools/call",
                    {"name": "observe_map", "arguments": bad_args},
                )["result"]
                self.assertTrue(r_bad.get("isError"), (bad_args, r_bad))

            # 3. Uncharted chunk renders strictly as ?? with zero leak.
            r_fog = session.request(
                "tools/call",
                {
                    "name": "observe_map",
                    "arguments": {"x": 8000, "y": 8000, "radius": 2},
                },
            )["result"]
            self.assertFalse(r_fog.get("isError", False), r_fog)
            m_fog = json.loads(r_fog["content"][0]["text"])
            self.assertEqual(m_fog["charted_tiles"], 0)
            self.assertEqual(m_fog["uncharted_tiles"], 25)
            self.assertEqual(m_fog["legend"], [])
            self.assertEqual(m_fog.get("tile_counts") or {}, {})
            data_rows = [ln for ln in m_fog["grid"] if "|" in ln]
            self.assertEqual(len(data_rows), 5)
            for ln in data_rows:
                cells = ln.split("|", 1)[1].strip().split()
                self.assertEqual(cells, ["??"] * 5)

            # 4. Large/negative coordinates keep all ruler & data rows aligned.
            r_big = session.request(
                "tools/call",
                {
                    "name": "observe_map",
                    "arguments": {"x": -120, "y": 120, "radius": 2},
                },
            )["result"]
            self.assertFalse(r_big.get("isError", False), r_big)
            big_grid = json.loads(r_big["content"][0]["text"])["grid"]
            self.assertGreaterEqual(len(big_grid), 8)
            lengths = {len(ln) for ln in big_grid}
            self.assertEqual(len(lengths), 1, big_grid)

            # 5. Placed 2x2 drill -> uncovered oo -> covered by belt replaces oo.
            at = m_def["agent_tile"]
            dx, dy = float(at["x"] + 3), float(at["y"])
            setup_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local pf=game.forces['player'];"
                f"local e=s.create_entity{{name='burner-mining-drill',"
                f"position={{x={dx},y={dy}}},direction=defines.direction.east,"
                f"force=pf,raise_built=false}};"
                f"rcon.print(e and 'ok' or 'fail')"
            )
            if _rcon_exec(f"/silent-command {setup_lua}").strip() == "ok":
                placed.append(("burner-mining-drill", dx, dy))
                r_dr = session.request(
                    "tools/call",
                    {
                        "name": "observe_map",
                        "arguments": {"x": dx, "y": dy, "radius": 3},
                    },
                )["result"]
                self.assertFalse(r_dr.get("isError", False), r_dr)
                m_dr = json.loads(r_dr["content"][0]["text"])
                self.assertTrue(any("oo" in ln for ln in m_dr["grid"]))
                dr_rows = [
                    row
                    for row in m_dr["legend"]
                    if row.get("name") == "burner-mining-drill"
                ]
                self.assertTrue(dr_rows, m_dr["legend"])
                self.assertEqual(dr_rows[0].get("drop_target"), "ground")
                dp = dr_rows[0]["drop_position"]
                belt_lua = (
                    f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local pf=game.forces['player'];"
                    f"local b=s.create_entity{{name='transport-belt',"
                    f"position={{x={dp['x']},y={dp['y']}}},"
                    f"direction=defines.direction.east,"
                    f"force=pf,raise_built=false}};"
                    f"rcon.print(b and 'ok' or 'fail')"
                )
                if _rcon_exec(f"/silent-command {belt_lua}").strip() == "ok":
                    placed.append(("transport-belt", dp["x"], dp["y"]))
                    r_cov = session.request(
                        "tools/call",
                        {
                            "name": "observe_map",
                            "arguments": {"x": dx, "y": dy, "radius": 3},
                        },
                    )["result"]
                    m_cov = json.loads(r_cov["content"][0]["text"])
                    self.assertFalse(any("oo" in ln for ln in m_cov["grid"]))
                    self.assertTrue(any("B>" in ln for ln in m_cov["grid"]))
        finally:
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception:  # noqa: BLE001
                    pass
            session.close()

    @unittest.skipUnless(
        os.environ.get("FACTOGENT_LIVE") == "1",
        "set FACTOGENT_LIVE=1 for live RCON",
    )
    def test_observe_schematic_live(self) -> None:
        """Live #736: observe_schematic returns a valid base64 PNG + legend.

        Read-only smoke over the shared session: image/png content block
        decodes from base64 with the PNG signature, the companion text block
        carries center/radius/bounds, and bad arguments fail closed exactly
        like observe_map. No world mutation.
        """
        session = self._shared
        try:
            session.initialize()
            r = session.request(
                "tools/call",
                {"name": "observe_schematic", "arguments": {"radius": 4}},
            )["result"]
            self.assertFalse(r.get("isError", False), r)
            self.assertEqual([c.get("type") for c in r["content"]],
                             ["image", "text"])
            image, text = r["content"]
            self.assertEqual(image.get("mimeType"), "image/png")
            png = base64.b64decode(image.get("data", ""))
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            legend = json.loads(text["text"])
            self.assertEqual(legend["radius"], 4)
            self.assertIn("center", legend)
            self.assertIn("bounds", legend)
            # Bad args (x without y) fail closed like observe_map.
            r_bad = session.request(
                "tools/call",
                {"name": "observe_schematic", "arguments": {"x": 0}},
            )["result"]
            self.assertTrue(r_bad.get("isError"), r_bad)
        finally:
            session.close()

    def test_get_entity_connections(self) -> None:
        """#829: get_entity reverse-topology connections, visible tier only.

        (a) chest with a target-first (#732) inserter dropping into it →
            connections.feeders role "in"; a second inserter picking up from
            the chest → role "out" once the engine wires pickup_target
            (lazy — bounded poll, #732 evidence);
        (b) two adjacent 1×1 pipes → connections.fluid_connections naming
            the neighbour pipe with a fluidbox_index (real 2.1
            get_fluid_box_neighbours, not the removed 1.x shape);
        (c) standalone unconnected chest → connections omitted entirely;
        (d) charted-fog (explored-bookkeeping) get_entity → connections
            strictly absent. Read path never spawns (#559/#66 invariant).
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        # Charted-fog fixture chunk (d): hoisted above the try so the
        # finally's storage clear is safe even on early failure.
        gx, gy = 2800.5, 2800.5
        fcx, fcy = int(gx // 32), int(gy // 32)
        try:
            session.initialize()

            def _get(x: float, y: float, **kw: object) -> dict:
                args = {"x": x, "y": y, **kw}
                return session.request(
                    "tools/call", {"name": "get_entity", "arguments": args}
                )["result"]

            def _fixture(name: str, x: float, y: float,
                         direction: str | None = None) -> bool:
                """Console fixture: generate, clear a small pad, create.

                The pad pre-clear skips every already-placed fixture
                position (review fix: sequential 1-tile-apart cluster
                placements must not destroy their own members).
                """
                dir_arg = (
                    f",direction=defines.direction.{direction}"
                    if direction
                    else ""
                )
                protect = ",".join(
                    f"{{x={px},y={py}}}" for _, px, py in placed
                )
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"s.request_to_generate_chunks({{x={x},y={y}}}, 1);"
                    "s.force_generate_chunk_requests();"
                    f"local protect={{{protect}}};"
                    "for _,e in pairs(s.find_entities_filtered{"
                    f"position={{x={x},y={y}}},radius=3}}) do "
                    "if e.valid and e.name~='character' and e.type~='tree' "
                    "and e.type~='resource' then "
                    "local skip=false;"
                    "for _,p in ipairs(protect) do "
                    "if math.abs(e.position.x-p.x)<0.5 "
                    "and math.abs(e.position.y-p.y)<0.5 then "
                    "skip=true; break end end;"
                    "if not skip then e.destroy() end end end;"
                    f"local e=s.create_entity{{name='{name}',"
                    f"position={{x={x},y={y}}}{dir_arg},"
                    "force=f,raise_built=false};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                )
                out = _rcon_exec("/silent-command " + lua)
                if "ok" in out:
                    placed.append((name, x, y))
                    return True
                return False

            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            for _ in range(10):
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break
                time.sleep(_poll(0.3))

            # (a) Feeder cluster — target-first (#732): chest first, then
            # the inserters. Engine-verified 2.1 inserter geometry:
            # pickup = the tile FACED, drop = the tile BEHIND (prototype
            # pickup {0,-1} / insert {0,1.2}, north=identity; pinned live
            # by #733 test_place_preview_enrichment(c) + probed in #732,
            # staging-732-script-path-links.md; the wiki intro prose is
            # the 2.1 outlier). So the south-facing inserter at
            # (cx, cy+1) has the chest BEHIND → drop → role "in"; the
            # east-facing one at (cx-1, cy) has the chest FACED →
            # pickup → role "out".
            cx, cy = 16.5, 4.5
            if not _fixture("iron-chest", cx, cy):
                self.skipTest("could not place chest fixture (terrain)")
            self.assertTrue(
                _fixture("inserter", cx, cy + 1.0, direction="south"),
                "in feeder fixture failed",
            )
            self.assertTrue(
                _fixture("inserter", cx - 1.0, cy, direction="east"),
                "out feeder fixture failed",
            )
            # (b) Fluid cluster: two adjacent 1×1 pipes (plan: "Connected
            # boiler + pipe (or two adjacent pipes)"). The 3×2 north-facing
            # boiler would snap Y to an integer — defeating the protect
            # list's strict <0.5 match — and (21.5, 4.5) lies inside its
            # own footprint (consultant review, both blockers).
            fx, fy = 20.5, 4.5
            if not _fixture("pipe", fx, fy):
                self.skipTest("could not place pipe fixture (terrain)")
            self.assertTrue(
                _fixture("pipe", fx + 1.0, fy),
                "adjacent pipe fixture failed",
            )
            # (c) Standalone chest, far from every other fixture.
            sx, sy = 16.5, 12.5
            if not _fixture("iron-chest", sx, sy):
                self.skipTest("could not place standalone chest fixture")

            # Visible-tier establishment (fixture fix, first live run):
            # the agent body was destroyed by _force_recreate_agent_character
            # and read tools never spawn it (#105/#225), so the charted tier
            # never carries connections (role 'in' never wired: None). One
            # write `move` recreates the body in vision of the cluster.
            _ensure_agent_visible(session, cx, cy, "iron-chest")

            # (a) feeders: poll for both roles (lazy wiring #732 —
            # drop_target wires ~1s after a target-first inserter;
            # pickup_target can lag minutes). ~3-minute window (180 × 1 s)
            # so the deferred QA run does not fail by design; early-break
            # once both roles are present.
            roles: set[str] = set()
            body: dict = {}
            for _ in range(180):
                res = _get(cx, cy, name="iron-chest")
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                feeders = (body.get("connections") or {}).get("feeders") or []
                roles = {row.get("role") for row in feeders}
                if "in" in roles and "out" in roles:
                    break
                time.sleep(_poll(1.0))
            self.assertIn(
                "in", roles,
                f"role 'in' never wired (#732): {body.get('connections')}",
            )
            self.assertIn(
                "out", roles,
                "feeders role 'out' never wired within the poll window "
                "(#732: pickup_target can lag minutes — extend the window "
                "before calling this broken)",
            )
            for row in (body.get("connections") or {}).get("feeders") or []:
                self.assertEqual(row.get("name"), "inserter", row)
                self.assertIsInstance(row.get("position"), dict, row)
                self.assertIn(row.get("role"), ("in", "out"), row)

            # (b) fluid_connections on the first pipe: the adjacent pipe
            # neighbour with a fluidbox_index (get_fluid_box_neighbours
            # shape; fluids_count = count of fluid storages, so empty
            # adjacent pipes still report their connection). Visible tier
            # first — the agent moved for (a) is out of vision here.
            _ensure_agent_visible(session, fx, fy, "pipe")
            res = _get(fx, fy, name="pipe")
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            fluid_rows = (
                (body.get("connections") or {}).get("fluid_connections") or []
            )
            pipe_rows = [r for r in fluid_rows if r.get("name") == "pipe"]
            self.assertTrue(
                pipe_rows, f"no pipe in fluid_connections: {fluid_rows}"
            )
            for row in pipe_rows:
                self.assertIsInstance(row.get("fluidbox_index"), int, row)
                self.assertIsInstance(row.get("position"), dict, row)

            # (c) standalone chest: connections omitted entirely — under
            # the VISIBLE tier only (charted fog also omits connections;
            # the omission is meaningful here, vacuous without).
            _ensure_agent_visible(session, sx, sy, "iron-chest")
            res = _get(sx, sy, name="iron-chest")
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertNotIn("connections", body, body)

            # (d) charted fog: mark a far chunk explored (never engine-chart
            # it), fixture a chest + feeder there, and require connections
            # strictly absent on the charted static row.
            if _fixture("iron-chest", gx, gy):
                _fixture("inserter", gx, gy + 1.0, direction="south")
                mark = _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "storage.agent_explored_chunks="
                    "storage.agent_explored_chunks or {};"
                    f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=true;"
                    "rcon.print('marked')"
                )
                self.assertIn("marked", mark, mark)
                res = _get(gx, gy, name="iron-chest")
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                self.assertEqual(body.get("visibility"), "charted", body)
                self.assertNotIn("connections", body, body)
        finally:
            # Nit (consultant): clear the charted-fog bookkeeping key —
            # same shape as the existing 3-tier test's cleanup.
            try:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fcx}:{fcy}']=nil "
                    "end; rcon.print('ok')"
                )
            except Exception:  # noqa: BLE001
                pass
            for name, px, py in placed:
                try:
                    _destroy_nearby(name, px, py)
                except Exception:  # noqa: BLE001
                    pass
            session.close()
