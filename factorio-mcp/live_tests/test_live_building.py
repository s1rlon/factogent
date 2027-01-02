#!/usr/bin/env python3
"""Live RCON tests: building domain (#832 split).

place/rotate/flip, belt contents, port targets, pickup. Pure move from the ``factorio-mcp/test_live.py``
monolith: assertions and fixtures unchanged; shared fixtures +
``LiveTestCase`` live in ``live_tests/support.py``. Run standalone:
``cd factorio-mcp && FACTOGENT_LIVE=1 python3 -m unittest live_tests.test_live_building``.
"""

from __future__ import annotations

import json
import math
import os
import time
import unittest

from live_tests.support import (
    LiveTestCase, _clear_character_main, _count_named_nearby,
    _destroy_nearby, _fixture_belt_line_items,
    _fixture_item_on_ground, _force_recreate_agent_character, _insert_main_items,
    _insert_main_items_batch, _inv_count, _nearest_placeable_ore, _poll,
    _rcon_exec, _rcon_main_item_counts, _set_recipe_enabled,
    _set_technologies_researched, _teleport_agent_near,
    _teleport_agent_to_spawn, _agent_resolve_prelude,
)


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestBuilding(LiveTestCase):
    def test_place_requires_items(self) -> None:
        """place of a non-starter entity fails missing items (no free-place; #102)."""
        session = self._shared
        try:
            session.initialize()
            # transport-belt is not in freeplay starters — proves item-cost place.
            # Checked before build_distance, so far coords still yield missing items.
            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "transport-belt", "x": 100, "y": 100},
                },
            )
            pr = place_result["result"]
            self.assertTrue(pr.get("isError", False), f"expected missing items: {pr}")
            self.assertEqual(pr["content"][0]["text"], "missing items")
        finally:
            session.close()

    def test_place_far_tile_out_of_range(self) -> None:
        """place beyond build_distance → out of range with no item spend (#198)."""
        session = self._shared
        try:
            session.initialize()
            # Ensure a body exists (place needs the agent; a prior test may
            # have destroyed it — #225 no-auto-respawn).
            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)
            # ``_rcon_main_item_counts`` nests counts under "per" (#767: the
            # old top-level read always yielded 0 → permanent skip).
            before = _rcon_main_item_counts(["stone-furnace"])
            furnace_before = int((before.get("per") or {}).get("stone-furnace") or 0)
            if furnace_before < 1:
                # Fixture: the baseline starter may have been spent by earlier
                # craft tests in the same suite run (#767).
                self.assertGreater(_insert_main_items("stone-furnace", 1), 0)
                furnace_before = 1
            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 10000, "y": 10000},
                },
            )["result"]
            self.assertTrue(place_result.get("isError", False), place_result)
            self.assertEqual(place_result["content"][0]["text"], "out of range")
            after = _rcon_main_item_counts(["stone-furnace"])
            self.assertEqual(int((after.get("per") or {}).get("stone-furnace") or 0), furnace_before)
            print("[live] place far tile out of range (no spend)")
        finally:
            session.close()

    def test_place_direction_cardinals(self) -> None:
        """place.direction string names orient a drill on all four cardinals (#197)."""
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

            # Unknown / numeric directions must fail before placement.
            bad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": 50,
                        "y": 50,
                        "direction": "not-a-direction",
                    },
                },
            )["result"]
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "bad arguments")

            bad_num = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": 50,
                        "y": 50,
                        "direction": 8,
                    },
                },
            )["result"]
            self.assertTrue(bad_num.get("isError", False), bad_num)
            self.assertEqual(bad_num["content"][0]["text"], "bad arguments")

            # Four drills for four cardinals (test fixture; starters only grant one).
            self.assertGreaterEqual(_insert_main_items("burner-mining-drill", 4), 4)

            expected = {
                "north": 0,
                "east": 4,
                "south": 8,
                "west": 12,
            }
            oriented: dict[str, bool] = {}
            # 2.1 ``require_resources_to_place``: a drill only hand-places where
            # its mining area touches ore — discover an ore tile and rotate all
            # four directions on it (destroy between rotations) instead of
            # fixed spawn-relative offsets that need ore on every seed (#767).
            ore_tile = _nearest_placeable_ore()
            self.assertIsNotNone(ore_tile, "no placeable ore within 48 of spawn")
            ox, oy = ore_tile
            # Walk beside the ore so the place reach succeeds.
            for wx, wy in ((ox - 2.0, oy), (ox + 2.0, oy), (ox, oy - 2.0), (ox, oy + 2.0)):
                walk = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": wx, "y": wy}},
                )["result"]
                if not walk.get("isError", False):
                    break
            # Ore can sit up to 48 tiles out: allow the same walk-settle budget
            # as test_place_vacuums_ground_piles (#768 review).
            for _ in range(40):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            for name, want in expected.items():
                place = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "burner-mining-drill",
                            "x": float(ox),
                            "y": float(oy),
                            "direction": name,
                        },
                    },
                )["result"]
                self.assertFalse(place.get("isError", False), place)
                obj = json.loads(place["content"][0]["text"])
                # Record before assertions: a mid-loop failure must not leak
                # the drill past the finally teardown (#768 review).
                pos0 = obj.get("position") or {}
                px0, py0 = pos0.get("x"), pos0.get("y")
                if px0 is not None and py0 is not None:
                    placed.append(("burner-mining-drill", float(px0), float(py0)))
                self.assertTrue(obj["ok"], obj)
                self.assertEqual(obj["direction"], name)
                px, py = obj["position"]["x"], obj["position"]["y"]
                raw = _rcon_exec(
                    "/silent-command "
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local ents=surf.find_entities_filtered{{name='burner-mining-drill',"
                    f"position={{x={px},y={py}}},radius=1}};"
                    "local d=-1;"
                    "for _,e in pairs(ents) do if e.valid then d=e.direction break end end;"
                    "rcon.print(tostring(d))"
                )
                self.assertEqual(
                    int(raw.strip()),
                    want,
                    f"in-world direction for {name}: got {raw!r}, want {want}",
                )
                oriented[name] = True
                # Free the tile for the next rotation (same ore, four cardinals).
                _destroy_nearby("burner-mining-drill", px, py)
            self.assertEqual(len(oriented), len(expected), oriented)
            print(f"[live] place direction cardinals ok ({sorted(oriented)})")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-direction teardown warn: {exc}")
            session.close()

    def test_place_line(self) -> None:
        """place_line axis-aligned drag placement (#910): belt inference +
        skip_existing overlap + partial stop + diagonal/range rejects + rails.

        Live gate deferred until the LAN world is back (plan #910); the
        straight-rail step-2 claim (tile dims vs build_grid_size) is gated
        here per the plan's nit disclosure.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed
            # spawn-relative placements below are in reach (#767 pattern).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break

            # (a) Belt line with direction omitted -> east inference, 5 sites.
            self.assertGreaterEqual(
                _insert_main_items("transport-belt", 10), 10
            )
            before = _rcon_main_item_counts(["transport-belt"])["per"][
                "transport-belt"
            ]
            line = session.request(
                "tools/call",
                {
                    "name": "place_line",
                    "arguments": {
                        "name": "transport-belt",
                        "x1": 1.5,
                        "y1": 0.5,
                        "x2": 5.5,
                        "y2": 0.5,
                    },
                },
            )["result"]
            self.assertFalse(line.get("isError", False), line)
            obj = json.loads(line["content"][0]["text"])
            self.assertTrue(obj["ok"], obj)
            self.assertEqual(obj["placed_count"], 5, obj)
            self.assertEqual(obj["direction"], "east", obj)
            for row in obj.get("placed") or []:
                placed.append(("transport-belt", row["x"], row["y"]))
            after = _rcon_main_item_counts(["transport-belt"])["per"][
                "transport-belt"
            ]
            self.assertEqual(before - after, 5, "5 belts spent")
            # All 5 concrete belts present, facing east (defines.direction 4).
            for row in obj.get("placed") or []:
                x, y = row["x"], row["y"]
                raw = _rcon_exec(
                    "/silent-command "
                    "local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local ents=surf.find_entities_filtered{"
                    "name='transport-belt',"
                    "position={x=" + str(x) + ",y=" + str(y) + "},"
                    "radius=0.6};"
                    "local n=0;"
                    "for _,e in pairs(ents) do if e.valid and e.direction==4 "
                    "then n=n+1 end end;"
                    "rcon.print(tostring(n))"
                )
                self.assertEqual(
                    int(raw.strip()), 1, f"east belt at {x},{y}: {raw!r}"
                )

            # (b) Overlapping re-run with skip_existing -> 3 skipped, 2 placed.
            overlap = session.request(
                "tools/call",
                {
                    "name": "place_line",
                    "arguments": {
                        "name": "transport-belt",
                        "x1": 3.5,
                        "y1": 0.5,
                        "x2": 7.5,
                        "y2": 0.5,
                        "skip_existing": True,
                    },
                },
            )["result"]
            self.assertFalse(overlap.get("isError", False), overlap)
            obj2 = json.loads(overlap["content"][0]["text"])
            self.assertEqual(obj2["skipped_count"], 3, obj2)
            self.assertEqual(obj2["placed_count"], 2, obj2)
            for row in obj2.get("placed") or []:
                placed.append(("transport-belt", row["x"], row["y"]))

            # (c) Missing items -> partial progress: 2 seeded, 5 requested.
            # Clear main first: cases (a)+(b) leave 3 belts in inventory
            # (_destroy_nearby does not clear inventory — consultant review).
            for name, x, y in placed:
                _destroy_nearby(name, x, y)
            placed.clear()
            _clear_character_main()
            self.assertGreaterEqual(_insert_main_items("transport-belt", 2), 2)
            partial = session.request(
                "tools/call",
                {
                    "name": "place_line",
                    "arguments": {
                        "name": "transport-belt",
                        "x1": 1.5,
                        "y1": 0.5,
                        "x2": 5.5,
                        "y2": 0.5,
                    },
                },
            )["result"]
            self.assertFalse(partial.get("isError", False), partial)
            obj3 = json.loads(partial["content"][0]["text"])
            self.assertEqual(obj3["placed_count"], 2, obj3)
            self.assertEqual(obj3["remaining_count"], 3, obj3)
            self.assertEqual(
                (obj3.get("stopped_at") or {}).get("reason"),
                "missing items",
                obj3,
            )
            for row in obj3.get("placed") or []:
                placed.append(("transport-belt", row["x"], row["y"]))
            # (f) needs a clear row: drop case (c)'s belts (they sit at
            # (1.5, 0.5)/(2.5, 0.5) until finally: — consultant review).
            for name, x, y in placed:
                _destroy_nearby(name, x, y)
            placed.clear()

            # (d) Diagonal line rejected before any placement.
            diag = session.request(
                "tools/call",
                {
                    "name": "place_line",
                    "arguments": {
                        "name": "transport-belt",
                        "x1": 1.5,
                        "y1": 0.5,
                        "x2": 3.5,
                        "y2": 2.5,
                    },
                },
            )["result"]
            self.assertTrue(diag.get("isError", False), diag)
            self.assertIn("axis-aligned", diag["content"][0]["text"])

            # (e) First site beyond build_distance -> out of range, no spend.
            before_far = _rcon_main_item_counts(["transport-belt"])["per"][
                "transport-belt"
            ]
            far = session.request(
                "tools/call",
                {
                    "name": "place_line",
                    "arguments": {
                        "name": "transport-belt",
                        "x1": 100.5,
                        "y1": 100.5,
                        "x2": 104.5,
                        "y2": 100.5,
                    },
                },
            )["result"]
            self.assertTrue(far.get("isError", False), far)
            self.assertEqual(far["content"][0]["text"], "out of range")
            after_far = _rcon_main_item_counts(["transport-belt"])["per"][
                "transport-belt"
            ]
            self.assertEqual(before_far, after_far, "no spend on out-of-range")

            # (f) Straight rails: horizontal run, direction omitted -> east,
            # step 2 (plan #910; tile-dims claim gated here). Odd 2x2 rail
            # grid coords — Factorio 2.x rail centers sit on odd coordinates
            # (consultant review); row y=3 clear of the belt row.
            self.assertGreaterEqual(_insert_main_items("rail", 4), 4)
            rails_before = _rcon_main_item_counts(["rail"])["per"]["rail"]
            rail_line = session.request(
                "tools/call",
                {
                    "name": "place_line",
                    "arguments": {
                        "name": "straight-rail",
                        "x1": 1,
                        "y1": 3,
                        "x2": 7,
                        "y2": 3,
                    },
                },
            )["result"]
            self.assertFalse(rail_line.get("isError", False), rail_line)
            obj4 = json.loads(rail_line["content"][0]["text"])
            self.assertEqual(obj4["direction"], "east", obj4)
            self.assertGreaterEqual(obj4["placed_count"], 2, obj4)
            for row in obj4.get("placed") or []:
                placed.append(("straight-rail", row["x"], row["y"]))
            rails_after = _rcon_main_item_counts(["rail"])["per"]["rail"]
            self.assertEqual(
                rails_before - rails_after, obj4["placed_count"], "rail spend"
            )
            print(f"[live] place_line ok (placed={obj4['placed_count']} rails)")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place_line teardown warn: {exc}")
            session.close()

    def test_place_tiles(self) -> None:
        """place_tiles tile rectangle walk (#914): stone-path paving,
        skip re-run, concrete upgrade refund, non-tile item reject, and
        concrete-on-water legality reject.

        Live gate deferred until the LAN world is back (plan #914): the
        exact 2.1 calls (place_as_tile_result / collides_with / set_tiles)
        were verified against the runtime-stage 2.1 docs (runtime-api.json
        + live 2.1.28 runtime pages) at implementation time;
        concrete-on-land-vs-water is pinned here (landfill
        on-water-vs-land rides the same mask mechanism).
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        restore: list[tuple[str, int, int]] = []
        try:
            session.initialize()
            # Order-independent start: teleport home so the fixed
            # spawn-relative placements below are in reach (#767 pattern).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break
            pos = agent.get("position") or {}
            ax = float(pos.get("x") or 0.0)
            ay = float(pos.get("y") or 0.0)

            # Discover a 2-wide x 3-tall all-land, entity-free rectangle
            # near the agent (seed-agnostic; #767). Reach-aware scan
            # (#921 follow-up): window unchanged, but each candidate is
            # filtered against the reach assert's 9.0 tile-center bound
            # so a far-corner find cannot pass the scan yet fail the
            # assert. Original tile names recorded for teardown restore.
            discover = (
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "local function scan() "
                "for ty=" + str(math.floor(ay) - 8) + ","
                + str(math.floor(ay) + 6) + " do "
                "for tx=" + str(math.floor(ax) - 8) + ","
                + str(math.floor(ax) + 6) + " do "
                "local names={};local ok=true "
                "for dy=0,2 do for dx=0,1 do "
                "local x,y=tx+dx,ty+dy "
                "local t=s.get_tile(x,y) "
                "if not t or not t.valid "
                "or t.collides_with('water_tile') then ok=false end "
                "names[#names+1]=(t and t.name) or '?' "
                "if ok and #s.find_entities_filtered"
                "({position={x=x+0.5,y=y+0.5},radius=0.5})>0 "
                "then ok=false end "
                "end end "
                "if ok then local near=true "
                "for dy=0,2 do for dx=0,1 do "
                "local rx,ry=tx+dx+0.5-(" + str(ax) + "),"
                "ty+dy+0.5-(" + str(ay) + ") "
                "if rx*rx+ry*ry>81.0 then near=false end "
                "end end "
                "if near then return {x=tx,y=ty,names=names} end end "
                "end end return nil end "
                "local out=scan() "
                "if out then rcon.print(helpers.table_to_json(out)) "
                "else rcon.print('null') end"
            )
            raw = _rcon_exec(discover)
            found = json.loads(raw) if raw.strip() not in ("", "null") else None
            self.assertIsNotNone(found, "no 2x3 land rect near spawn")
            x1 = int(found["x"])
            y1 = int(found["y"])
            names = list(found["names"])
            # Reach safety: every tile center inside build_distance-1.
            for dy in range(3):
                for dx in range(2):
                    cx = x1 + dx + 0.5
                    cy = y1 + dy + 0.5
                    self.assertLessEqual(
                        math.hypot(cx - ax, cy - ay), 9.0, "rect in reach"
                    )
            restore = [
                (names[dy * 2 + dx], x1 + dx, y1 + dy)
                for dy in range(3)
                for dx in range(2)
            ]

            # (a) Seed stone-brick x10; pave the 2x3 walkway.
            _clear_character_main()
            self.assertGreaterEqual(_insert_main_items("stone-brick", 10), 10)
            before = _rcon_main_item_counts(["stone-brick"])["per"][
                "stone-brick"
            ]
            pave = session.request(
                "tools/call",
                {
                    "name": "place_tiles",
                    "arguments": {
                        "name": "stone-brick",
                        "x1": x1,
                        "y1": y1,
                        "x2": x1 + 1,
                        "y2": y1 + 2,
                    },
                },
            )["result"]
            self.assertFalse(pave.get("isError", False), pave)
            obj = json.loads(pave["content"][0]["text"])
            self.assertTrue(obj["ok"], obj)
            self.assertEqual(obj["tile"], "stone-path", obj)
            self.assertEqual(obj["placed_count"], 6, obj)
            after = _rcon_main_item_counts(["stone-brick"])["per"][
                "stone-brick"
            ]
            self.assertEqual(before - after, 6, "6 stone-brick spent")
            check = (
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local n=0 "
                + "".join(
                    "if s.get_tile(" + str(x) + "," + str(y)
                    + ").name=='stone-path' then n=n+1 end "
                    for _, x, y in restore
                )
                + "rcon.print(tostring(n))"
            )
            self.assertEqual(int(_rcon_exec(check).strip()), 6, "stone-path")

            # (b) Re-run the same rectangle -> all skipped, no spend.
            rerun = session.request(
                "tools/call",
                {
                    "name": "place_tiles",
                    "arguments": {
                        "name": "stone-brick",
                        "x1": x1,
                        "y1": y1,
                        "x2": x1 + 1,
                        "y2": y1 + 2,
                    },
                },
            )["result"]
            self.assertFalse(rerun.get("isError", False), rerun)
            obj2 = json.loads(rerun["content"][0]["text"])
            self.assertEqual(obj2["placed_count"], 0, obj2)
            self.assertEqual(obj2["skipped_count"], 6, obj2)
            after2 = _rcon_main_item_counts(["stone-brick"])["per"][
                "stone-brick"
            ]
            self.assertEqual(after2, after, "no spend on skip")

            # (c) Seed concrete x6; upgrade -> refund 6 stone-brick.
            self.assertGreaterEqual(_insert_main_items("concrete", 6), 6)
            upgrade = session.request(
                "tools/call",
                {
                    "name": "place_tiles",
                    "arguments": {
                        "name": "concrete",
                        "x1": x1,
                        "y1": y1,
                        "x2": x1 + 1,
                        "y2": y1 + 2,
                    },
                },
            )["result"]
            self.assertFalse(upgrade.get("isError", False), upgrade)
            obj3 = json.loads(upgrade["content"][0]["text"])
            self.assertEqual(obj3["placed_count"], 6, obj3)
            self.assertEqual(obj3["tile"], "concrete", obj3)
            self.assertEqual(
                (obj3.get("refunded") or {}).get("stone-brick"), 6, obj3
            )

            # (d) Non-tile item rejected before any spend.
            bad = session.request(
                "tools/call",
                {
                    "name": "place_tiles",
                    "arguments": {
                        "name": "iron-plate",
                        "x1": x1,
                        "y1": y1,
                        "x2": x1,
                        "y2": y1,
                    },
                },
            )["result"]
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(
                bad["content"][0]["text"], "item cannot be placed as tile"
            )

            # (e) Concrete on water -> legality reject, no spend.
            water = (
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "local out=nil "
                "for ty=" + str(math.floor(ay) - 8) + ","
                + str(math.floor(ay) + 8) + " do "
                "for tx=" + str(math.floor(ax) - 8) + ","
                + str(math.floor(ax) + 8) + " do "
                "local t=s.get_tile(tx,ty) "
                "if t and t.valid and t.collides_with('water_tile') "
                "then out={x=tx,y=ty} end "
                "end end "
                "if out then rcon.print(helpers.table_to_json(out)) "
                "else rcon.print('null') end"
            )
            raw_w = _rcon_exec(water)
            wpt = json.loads(raw_w) if raw_w.strip() not in ("", "null") else None
            if wpt is None:
                print("[live] place_tiles: no water tile in scan — case (e) skipped")
            else:
                self.assertGreaterEqual(_insert_main_items("concrete", 6), 6)
                conc_before = _rcon_main_item_counts(["concrete"])["per"][
                    "concrete"
                ]
                wet = session.request(
                    "tools/call",
                    {
                        "name": "place_tiles",
                        "arguments": {
                            "name": "concrete",
                            "x1": wpt["x"],
                            "y1": wpt["y"],
                            "x2": wpt["x"],
                            "y2": wpt["y"],
                        },
                    },
                )["result"]
                self.assertTrue(wet.get("isError", False), wet)
                self.assertEqual(wet["content"][0]["text"], "cannot place tile")
                conc_after = _rcon_main_item_counts(["concrete"])["per"][
                    "concrete"
                ]
                self.assertEqual(conc_after, conc_before, "no spend on water")
            print("[live] place_tiles ok (rect " + str(x1) + "," + str(y1) + ")")
        finally:
            for name, x, y in restore:
                try:
                    _rcon_exec(
                        "/silent-command local s=game.surfaces['nauvis'] "
                        "or game.surfaces[1];s.set_tiles("
                        "{{name='" + name + "',position={x=" + str(x)
                        + ",y=" + str(y) + "}}}, true);rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place_tiles restore warn: {exc}")
            session.close()

    def test_rotate_flip_orientation(self) -> None:
        """Live rotate absolute/relative + flip; silent no-op → cannot rotate (#501)."""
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

            both = session.request(
                "tools/call",
                {
                    "name": "rotate",
                    "arguments": {"x": 0, "y": 0, "direction": "east", "reverse": False},
                },
            )["result"]
            self.assertTrue(both.get("isError", False), both)
            self.assertEqual(both["content"][0]["text"], "bad arguments")

            flip_both = session.request(
                "tools/call",
                {
                    "name": "flip",
                    "arguments": {"x": 0, "y": 0, "mirroring": True, "horizontal": True},
                },
            )["result"]
            self.assertTrue(flip_both.get("isError", False), flip_both)
            self.assertEqual(flip_both["content"][0]["text"], "bad arguments")

            self.assertGreaterEqual(_insert_main_items("transport-belt", 1), 1)
            ox, oy = 14.0, 14.0
            # Spawn reach is 10; 14,14 is ~19.8 tiles from (0,0). Walk
            # into range so this gate does not skip as out of range.
            near = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 10, "y": 10}}
            )["result"]
            self.assertFalse(near.get("isError", False), near)
            for _ in range(20):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break
            place = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "transport-belt",
                        "x": ox,
                        "y": oy,
                        "direction": "north",
                    },
                },
            )["result"]
            if place.get("isError", False):
                self.skipTest(f"could not place transport-belt for rotate gate: {place}")
            obj = json.loads(place["content"][0]["text"])
            self.assertTrue(obj["ok"], obj)
            px, py = float(obj["position"]["x"]), float(obj["position"]["y"])
            placed.append(("transport-belt", px, py))

            for want in ("east", "south", "west", "north"):
                rot = session.request(
                    "tools/call",
                    {
                        "name": "rotate",
                        "arguments": {
                            "x": px,
                            "y": py,
                            "name": "transport-belt",
                            "direction": want,
                        },
                    },
                )["result"]
                self.assertFalse(rot.get("isError", False), rot)
                body = json.loads(rot["content"][0]["text"])
                self.assertTrue(body["ok"], body)
                self.assertEqual(body["direction"], want)
                self.assertIn("mirroring", body)

            before = session.request(
                "tools/call",
                {
                    "name": "rotate",
                    "arguments": {"x": px, "y": py, "name": "transport-belt"},
                },
            )["result"]
            self.assertFalse(before.get("isError", False), before)
            stepped = json.loads(before["content"][0]["text"])
            self.assertTrue(stepped["ok"], stepped)
            self.assertEqual(stepped["direction"], "east")

            flip = session.request(
                "tools/call",
                {
                    "name": "flip",
                    "arguments": {
                        "x": px,
                        "y": py,
                        "name": "transport-belt",
                        "mirroring": True,
                    },
                },
            )["result"]
            if flip.get("isError", False):
                self.assertEqual(flip["content"][0]["text"], "cannot flip")
            else:
                fbody = json.loads(flip["content"][0]["text"])
                self.assertTrue(fbody["ok"], fbody)
                self.assertIs(fbody["mirroring"], True)

            # Square furnace often silently ignores direction writes.
            self.assertGreaterEqual(_insert_main_items("stone-furnace", 1), 1)
            fplace = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 18.0, "y": 14.0},
                },
            )["result"]
            if not fplace.get("isError", False):
                fobj = json.loads(fplace["content"][0]["text"])
                fx, fy = float(fobj["position"]["x"]), float(fobj["position"]["y"])
                placed.append(("stone-furnace", fx, fy))
                silent = session.request(
                    "tools/call",
                    {
                        "name": "rotate",
                        "arguments": {
                            "x": fx,
                            "y": fy,
                            "name": "stone-furnace",
                            "direction": "east",
                        },
                    },
                )["result"]
                if silent.get("isError", False):
                    self.assertEqual(silent["content"][0]["text"], "cannot rotate")
                else:
                    # Idempotent success only if engine already reports east.
                    sbody = json.loads(silent["content"][0]["text"])
                    self.assertEqual(sbody.get("direction"), "east")

            print(f"[live] rotate/flip belt=({px},{py}) ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_observe_belt_contents_lanes(self) -> None:
        """#583 Option A: observe belt_contents per-lane + total from transport lines."""
        import time

        def _assert_belt_lists(bc: object) -> dict:
            self.assertIsInstance(bc, dict, bc)
            assert isinstance(bc, dict)
            lanes = bc.get("lanes")
            self.assertIsInstance(lanes, list, bc)
            assert isinstance(lanes, list)
            self.assertEqual(len(lanes), 2, bc)
            for lane in lanes:
                self.assertIsInstance(lane, dict, lane)
                self.assertIsInstance(lane.get("items"), list, lane)
            self.assertIsInstance(bc.get("total"), list, bc)
            return bc

        def _observe_belt(bx: float, by: float) -> dict:
            observe = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": bx,
                        "y": by,
                        "radius": 4,
                        "name": "transport-belt",
                    },
                },
            )["result"]
            self.assertFalse(observe.get("isError", False), observe)
            body = json.loads(observe["content"][0]["text"])
            belts = [
                e
                for e in (body.get("entities") or [])
                if e.get("name") == "transport-belt"
                and abs(float(e["position"]["x"]) - bx) < 0.2
                and abs(float(e["position"]["y"]) - by) < 0.2
            ]
            self.assertTrue(belts, body)
            for other in body.get("entities") or []:
                if other.get("name") != "transport-belt":
                    self.assertNotIn("belt_contents", other, other)
                if other.get("ghost"):
                    self.assertNotIn("belt_contents", other, other)
            return belts[0]

        def _get_entity_belt(bx: float, by: float) -> dict:
            ge = session.request(
                "tools/call",
                {
                    "name": "get_entity",
                    "arguments": {
                        "x": bx,
                        "y": by,
                        "name": "transport-belt",
                    },
                },
            )["result"]
            self.assertFalse(ge.get("isError", False), ge)
            return json.loads(ge["content"][0]["text"])

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(12):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            self.assertGreater(_insert_main_items("transport-belt", 2), 0)

            belt_pos = None
            for ox, oy in ((6.5, 0.5), (8.5, 2.5), (-6.5, 0.5), (0.5, 6.5)):
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": ox - 2.0, "y": oy}},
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
                place = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "transport-belt",
                            "x": ox,
                            "y": oy,
                            "direction": "east",
                        },
                    },
                )["result"]
                if not place.get("isError", False):
                    obj = json.loads(place["content"][0]["text"])
                    belt_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("transport-belt", belt_pos[0], belt_pos[1]))
                    break

            if belt_pos is None:
                self.skipTest("could not place transport-belt (map-tolerant)")

            bx, by = belt_pos
            # Empty belt first (#592): lists must be [] not Lua {}.
            empty_row = _observe_belt(bx, by)
            empty_bc = _assert_belt_lists(empty_row.get("belt_contents"))
            for lane in empty_bc["lanes"]:
                self.assertEqual(lane["items"], [], lane)
            self.assertEqual(empty_bc["total"], [], empty_bc)
            empty_ge = _get_entity_belt(bx, by)
            empty_ge_bc = _assert_belt_lists(
                empty_ge.get("belt_contents")
            )
            for lane in empty_ge_bc["lanes"]:
                self.assertEqual(lane["items"], [], lane)
            self.assertEqual(empty_ge_bc["total"], [], empty_ge_bc)

            # Line 1 = left; seed iron-ore on left only.
            _fixture_belt_line_items(bx, by, 1, "iron-ore", 2)

            row = _observe_belt(bx, by)
            bc = _assert_belt_lists(row.get("belt_contents"))
            lanes = bc["lanes"]
            sides = {lane.get("side") for lane in lanes}
            self.assertEqual(sides, {"left", "right"}, bc)
            left = next(lane for lane in lanes if lane.get("side") == "left")
            right = next(
                lane for lane in lanes if lane.get("side") == "right"
            )
            left_items = left["items"]
            self.assertTrue(
                any(
                    it.get("name") == "iron-ore"
                    and int(it.get("count") or 0) >= 1
                    for it in left_items
                ),
                left,
            )
            self.assertEqual(right["items"], [], right)
            total = bc["total"]
            self.assertTrue(
                any(
                    it.get("name") == "iron-ore"
                    and int(it.get("count") or 0) >= 1
                    for it in total
                ),
                total,
            )
            occ_ge = _get_entity_belt(bx, by)
            _assert_belt_lists(occ_ge.get("belt_contents"))

            # Measured max for transport-belt should be 2.
            max_idx = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local e=surf.find_entities_filtered{{name='transport-belt',"
                f"position={{x={bx},y={by}}},radius=0.6}}[1];"
                f"rcon.print(tostring(e and e.get_max_transport_line_index() or -1))"
            )
            self.assertEqual(int(max_idx.strip()), 2, max_idx)
            print("[live] observe belt_contents lanes ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] belt_contents teardown warn: {exc}")
            session.close()

    def test_live_port_targets_and_place_metadata(self) -> None:
        """#732: live link targets on observe/place + place metadata.

        Covers drill→ground (`drop_target_kind="ground"`), **target-first**
        drill→cover (chest before drill), **target-first** inserter
        `pickup_target`/`drop_target` + rotate (belt/chest before inserter),
        belt-chain `belt_neighbours`, connected pipe fluidbox `target`, and
        `place` returning `unit_number` / `bounding_box` / live ports.

        Target-first fixture ordering per the plan amendment
        (`docs/plans/732-live-port-targets-and-place-metadata.md`,
        Amendment 2026-12-13): the target/neighbour entity is created
        *before* the linking entity, so link wiring must happen at creation.
        Live result (option (b), binding): script-placed links are NOT wired
        at creation for an idle drill cover (case (b) asserts the honest
        `drop_target`-absent / `kind="ground"` behavior); inserter link
        targets are printed as evidence, not asserted (wiring is not
        deterministic in a short window); `belt_neighbours`
        `{inputs, outputs}` is asserted in case (d) — confirmed live.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            # Recreate the body before fixtures: get_state does not spawn
            # (control.lua), so fire the spawning move and poll until the
            # orphan exists — otherwise _insert_main_items finds no body and
            # inserts 0 (same pattern as test_place_vacuums_ground_piles).
            # Order-independent start (#767): home before fixed-offset places.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            agent_unit = None
            for _ in range(20):
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                agent_unit = agent.get("unit_number")
                if agent_unit:
                    break
                time.sleep(_poll(0.3))
            self.assertTrue(agent_unit, "agent body did not respawn")

            def _move_settle(x: float, y: float) -> None:
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": x, "y": y}},
                )
                # 60 × 0.3 s: long walks to discovered-ore staging must fit
                # (early break on arrival keeps short walks cheap).
                for _ in range(60):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    raw = json.loads(state["result"]["content"][0]["text"])
                    agent = raw.get("agent") or {}
                    if not agent.get("moving"):
                        break

            def _place(
                name: str, direction: str, x: float, y: float
            ) -> dict | None:
                _move_settle(x - 2.0, y)
                res = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": name,
                            "x": x,
                            "y": y,
                            "direction": direction,
                        },
                    },
                )["result"]
                if res.get("isError", False):
                    print(f"[live] _place {name}@({x},{y}) error: "
                          f"{res['content'][0]['text'][:200]}")
                    return None
                obj = json.loads(res["content"][0]["text"])
                if not obj.get("ok"):
                    print(f"[live] _place {name}@({x},{y}) not ok: {obj}")
                    return None
                placed.append(
                    (
                        name,
                        float(obj["position"]["x"]),
                        float(obj["position"]["y"]),
                    )
                )
                return obj

            def _observe_entity(
                name: str, x: float, y: float, tol: float = 1.1
            ) -> dict | None:
                res = session.request(
                    "tools/call",
                    {
                        "name": "observe",
                        "arguments": {
                            "x": x,
                            "y": y,
                            "radius": 4,
                            "name": name,
                        },
                    },
                )["result"]
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                for ent in body.get("entities") or []:
                    if (
                        isinstance(ent, dict)
                        and ent.get("name") == name
                        and abs(float(ent["position"]["x"]) - x) < tol
                        and abs(float(ent["position"]["y"]) - y) < tol
                    ):
                        return ent
                return None

            for item, count in (
                ("burner-mining-drill", 2),
                ("wooden-chest", 2),
                ("inserter", 1),
                # 4 belts: case (c) pickup neighbour + 3-belt chain in (d).
                ("transport-belt", 4),
                ("pipe", 2),
            ):
                _insert_main_items(item, count)

            # (a) + (f): drill touching ore — place response carries
            # unit_number / bounding_box / tile dims / drop ports, and
            # drop_target_kind="ground" (drop tile uncovered). 2.1
            # require_resources_to_place: drills cannot be hand-placed off
            # ore, so discover the fixture position (map-tolerant).
            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore near spawn (map-tolerant)")
            drill = _place("burner-mining-drill", "north", ore[0], ore[1])
            if drill is None:
                self.skipTest("could not place drill (map-tolerant)")
            self.assertIsInstance(drill.get("unit_number"), int, drill)
            bb = drill.get("bounding_box")
            self.assertIsInstance(bb, dict, drill)
            assert isinstance(bb, dict)
            self.assertIn("left_top", bb)
            self.assertIn("right_bottom", bb)
            self.assertEqual(
                (drill.get("tile_width"), drill.get("tile_height")), (2, 2)
            )
            self.assertIsInstance(drill.get("drop_position"), dict, drill)
            self.assertEqual(drill.get("drop_target_kind"), "ground", drill)
            self.assertNotIn("drop_target", drill, drill)

            # (b): target-first (amended plan) — cover chest created BEFORE
            # the drill, on the derived drop tile. Live-verified snap rule:
            # a 2×2 drill requested at ore (x, y) puts its footprint origin
            # at floor(request), so the north drop tile is
            # (floor(x), floor(y)-1). Result (amended plan option (b),
            # binding): even target-first, the engine does NOT wire
            # drop_target for a script-placed cover while the drill is idle
            # (no fuel → no mining; probes also show it stays nil fueled
            # until mining starts). Honest assertion: drop_target absent,
            # kind "ground" — the cover still lands on the real drop tile
            # (geometry checked), and the mod emits exactly what the engine
            # wired. See docs/factorio-api.md for the limitation note.
            import math

            ore2 = _nearest_placeable_ore(
                exclude=ore, min_dist=5.0, cover=True
            )
            if ore2 is None:
                self.skipTest(
                    "no second placeable ore with a cover tile (map-tolerant)"
                )
            cover_x = math.floor(ore2[0]) + 0.5
            cover_y = math.floor(ore2[1]) - 0.5
            chest_b = _place("wooden-chest", "north", cover_x, cover_y)
            if chest_b is None:
                self.skipTest("could not place target-first cover chest")
            drill2 = _place("burner-mining-drill", "north", ore2[0], ore2[1])
            if drill2 is None:
                self.skipTest("could not place second drill (map-tolerant)")
            drop2 = drill2["drop_position"]
            self.assertIsInstance(drop2, dict, drill2)
            # Geometry: the derived cover tile must be the real drop tile.
            self.assertEqual(
                (
                    math.floor(float(chest_b["position"]["x"])),
                    math.floor(float(chest_b["position"]["y"])),
                ),
                (math.floor(float(drop2["x"])), math.floor(float(drop2["y"]))),
                f"cover tile != drop tile: chest={chest_b['position']} "
                f"drop={drop2}",
            )
            print(
                f"[live] (b) place drop_target={drill2.get('drop_target')} "
                f"kind={drill2.get('drop_target_kind')} drop={drop2} "
                f"chest={chest_b['position']}"
            )
            drill2_row = _observe_entity(
                "burner-mining-drill",
                float(drill2["position"]["x"]),
                float(drill2["position"]["y"]),
            )
            self.assertIsNotNone(drill2_row, drill2)
            assert drill2_row is not None
            # Honest option-(b) behavior: idle script-placed drill reports
            # ground spill even with the cover on its drop tile.
            self.assertNotIn("drop_target", drill2_row, drill2_row)
            self.assertEqual(
                drill2_row.get("drop_target_kind"), "ground", drill2_row
            )

            # (c): target-first (amended plan) — derived inserter geometry,
            # live-verified by probe: a north-facing 1x1 inserter snaps to
            # (floor(x)+0.5, floor(y)+0.5); pickup tile = the tile it faces
            # (north, sy-1), drop tile = the tile behind (south, sy+1). Belt
            # at the pickup tile + chest at the drop tile created BEFORE the
            # inserter; geometry self-checks catch a wrong derivation, then
            # rotate confirms updated ports in the response. Link targets are
            # printed, not asserted: live probes (#732 re-run) show the
            # script-path wiring is not deterministic inside a short window
            # (drop_target wires within ~1 s, pickup_target lags minutes),
            # so option (b) honest reporting applies — docs/skills record the
            # script-placement limitation instead.
            ins_req_x, ins_req_y = -10.0, 10.0
            ins_sx = math.floor(ins_req_x) + 0.5
            ins_sy = math.floor(ins_req_y) + 0.5
            belt_at_pick = _place("transport-belt", "east", ins_sx, ins_sy - 1.0)
            chest_at_drop = _place(
                "wooden-chest", "north", ins_sx, ins_sy + 1.0
            )
            if belt_at_pick is None or chest_at_drop is None:
                self.skipTest("no inserter neighbours (map-tolerant)")
            ins = _place("inserter", "north", ins_req_x, ins_req_y)
            if ins is None:
                self.skipTest("could not place inserter (map-tolerant)")
            self.assertIsInstance(ins.get("bounding_box"), dict, ins)
            self.assertIsInstance(ins.get("drop_position"), dict, ins)
            pick = ins.get("pickup_position")
            drop_i = ins["drop_position"]
            self.assertIsInstance(pick, dict, ins)
            assert isinstance(pick, dict)
            # Geometry: the pre-placed neighbour tiles must be the real ports.
            self.assertEqual(
                (
                    math.floor(float(pick["x"])),
                    math.floor(float(pick["y"])),
                ),
                (
                    math.floor(float(belt_at_pick["position"]["x"])),
                    math.floor(float(belt_at_pick["position"]["y"])),
                ),
                f"pickup tile != belt tile: pick={pick} "
                f"belt={belt_at_pick['position']}",
            )
            self.assertEqual(
                (
                    math.floor(float(drop_i["x"])),
                    math.floor(float(drop_i["y"])),
                ),
                (
                    math.floor(float(chest_at_drop["position"]["x"])),
                    math.floor(float(chest_at_drop["position"]["y"])),
                ),
                f"drop tile != chest tile: drop={drop_i} "
                f"chest={chest_at_drop['position']}",
            )
            print(
                f"[live] (c) place pickup_target={ins.get('pickup_target')} "
                f"drop_target={ins.get('drop_target')} pick={pick} "
                f"drop={drop_i}"
            )
            ins_row = _observe_entity(
                "inserter",
                float(ins["position"]["x"]),
                float(ins["position"]["y"]),
            )
            self.assertIsNotNone(ins_row, ins)
            assert ins_row is not None
            print(
                f"[live] (c) observe pickup_target={ins_row.get('pickup_target')} "
                f"drop_target={ins_row.get('drop_target')}"
            )
            rot = session.request(
                "tools/call",
                {
                    "name": "rotate",
                    "arguments": {
                        "x": float(ins["position"]["x"]),
                        "y": float(ins["position"]["y"]),
                        "direction": "south",
                        "name": "inserter",
                    },
                },
            )["result"]
            self.assertFalse(rot.get("isError", False), rot)
            rot_obj = json.loads(rot["content"][0]["text"])
            self.assertTrue(rot_obj.get("ok"), rot_obj)
            self.assertEqual(rot_obj.get("direction"), "south", rot_obj)
            self.assertIsInstance(rot_obj.get("drop_position"), dict, rot_obj)
            self.assertIsInstance(rot_obj.get("bounding_box"), dict, rot_obj)

            # (d): belt chain — middle belt shows inputs + outputs; end
            # belts show one side; place responses carry belt_neighbours.
            b1 = _place("transport-belt", "east", 10.5, -10.5)
            if b1 is None:
                self.skipTest("could not place belt chain (map-tolerant)")
            b2 = _place("transport-belt", "east", 11.5, -10.5)
            b3 = _place("transport-belt", "east", 12.5, -10.5)
            if b2 is None or b3 is None:
                self.skipTest("could not place belt chain (map-tolerant)")
            self.assertIn("belt_neighbours", b3, b3)
            # tol 0.4: chain belts are 1 tile apart — the loose default
            # matcher would return the neighbouring belt instead.
            mid = _observe_entity("transport-belt", 11.5, -10.5, tol=0.4)
            self.assertIsNotNone(mid, b2)
            assert mid is not None
            bn = mid.get("belt_neighbours")
            self.assertIsInstance(bn, dict, mid)
            assert isinstance(bn, dict)
            inputs = bn.get("inputs") or []
            outputs = bn.get("outputs") or []
            self.assertTrue(inputs, mid)
            self.assertTrue(outputs, mid)

            def _near(refs: list, x: float, y: float) -> bool:
                for r in refs:
                    if not isinstance(r, dict):
                        continue
                    pos = r.get("position")
                    if not isinstance(pos, dict):
                        continue
                    if abs(float(pos["x"]) - x) < 1.1 and abs(
                        float(pos["y"]) - y
                    ) < 1.1:
                        return True
                return False

            self.assertTrue(_near(inputs, 10.5, -10.5), mid)
            self.assertTrue(_near(outputs, 12.5, -10.5), mid)

            # (e): connected pipes — observe connection target + place
            # response fluidboxes with the connection target already wired.
            p1 = _place("pipe", "north", -10.0, -10.0)
            if p1 is None:
                self.skipTest("could not place pipe pair (map-tolerant)")
            p2 = _place("pipe", "north", -9.0, -10.0)
            if p2 is None:
                self.skipTest("could not place pipe pair (map-tolerant)")

            def _conn_targets(row: dict) -> list:
                targets = []
                for box in row.get("fluidboxes") or []:
                    if not isinstance(box, dict):
                        continue
                    for conn in box.get("connections") or []:
                        if not isinstance(conn, dict):
                            continue
                        if isinstance(conn.get("target"), dict):
                            targets.append(conn["target"])
                return targets

            p2_targets = _conn_targets(p2)
            self.assertTrue(p2.get("fluidboxes"), p2)
            self.assertTrue(
                any(t.get("name") == "pipe" for t in p2_targets), p2
            )
            p1_row = _observe_entity("pipe", -10.0, -10.0)
            self.assertIsNotNone(p1_row, p1)
            assert p1_row is not None
            p1_targets = _conn_targets(p1_row)
            self.assertTrue(
                any(
                    t.get("name") == "pipe"
                    and abs(float(t["position"]["x"]) + 9.0) < 1.1
                    for t in p1_targets
                ),
                p1_row,
            )
            print("[live] port targets + place metadata ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] port-targets teardown warn: {exc}")
            session.close()

    def test_place_vacuums_ground_piles(self) -> None:
        """Live #598: successful place vacuums footprint piles; drill overlap still blocks."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        piles: list[tuple[float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(12):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            self.assertGreater(_insert_main_items("stone-furnace", 3), 0)
            self.assertGreater(_insert_main_items("burner-mining-drill", 1), 0)

            # Clear pad near spawn for furnace place-over-pile.
            fx, fy = 12.0, 2.0
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx - 3.0, "y": fy}},
            )
            for _ in range(20):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Destroy blockers in the pad.
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{fx-1.5},{fy-1.5}}},"
                f"{{{fx+1.5},{fy+1.5}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )

            # Control: clear pad place without pile.
            clear = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(clear.get("isError", False), clear)
            clear_body = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_body.get("ok"), clear_body)
            placed.append(("stone-furnace", fx, fy))
            _destroy_nearby("stone-furnace", fx, fy)
            placed.pop()

            # Fixture pile + place → vacuum into main.
            _fixture_item_on_ground(fx, fy, "iron-ore", 11)
            piles.append((fx, fy))
            before = _rcon_main_item_counts(["iron-ore"])
            iron_before = int(before.get("per", {}).get("iron-ore") or 0)

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            preview_body = json.loads(preview["content"][0]["text"])
            checks = preview_body.get("checks") or []
            self.assertTrue(
                any(c.get("placeable") for c in checks),
                preview_body,
            )

            place = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(place.get("isError", False), place)
            place_body = json.loads(place["content"][0]["text"])
            self.assertTrue(place_body.get("ok"), place_body)
            placed.append(("stone-furnace", fx, fy))

            after = _rcon_main_item_counts(["iron-ore"])
            self.assertEqual(
                int(after.get("per", {}).get("iron-ore") or 0),
                iron_before + 11,
            )
            left = _count_named_nearby("item-on-ground", fx, fy, radius=1.2)
            self.assertEqual(left, 0, "pile should be vacuumed when inventory had room")

            # Drill footprint overlap at drop still cannot place (not a pile
            # false-block). 2.1 require_resources_to_place: the drill needs ore
            # under its mining area — use a discovered ore tile, not a fixed
            # spawn-relative pad that may be ore-free on this seed (#767).
            ore = _nearest_placeable_ore()
            self.assertIsNotNone(ore, "no placeable ore for drill overlap control")
            dx, dy = ore
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": dx - 3.0, "y": dy}},
            )
            # Long walk to the ore pad: allow enough settle time before the
            # place (reach is position-based) (#767).
            for _ in range(40):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{dx-3},{dy-3}}},"
                f"{{{dx+3},{dy+3}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )
            drill = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": dx,
                        "y": dy,
                        "direction": "east",
                    },
                },
            )["result"]
            self.assertFalse(drill.get("isError", False), drill)
            drill_body = json.loads(drill["content"][0]["text"])
            self.assertTrue(drill_body.get("ok"), drill_body)
            placed.append(("burner-mining-drill", dx, dy))
            # Read live drop_position and aim furnace there while drill remains.
            drop_raw = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local e=surf.find_entities_filtered{{name='burner-mining-drill',"
                f"position={{x={dx},y={dy}}},radius=1.0}}[1];"
                "if e and e.valid and e.drop_position then "
                "rcon.print(string.format('%.4f,%.4f',e.drop_position.x,e.drop_position.y)) "
                "else rcon.print('fail') end"
            )
            self.assertNotIn("fail", drop_raw, drop_raw)
            drop_x_s, drop_y_s = drop_raw.strip().split(",")
            drop_x, drop_y = float(drop_x_s), float(drop_y_s)
            blocked = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "stone-furnace",
                        "x": drop_x,
                        "y": drop_y,
                    },
                },
            )["result"]
            self.assertTrue(blocked.get("isError", False), blocked)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            err = str(blocked["content"][0]["text"]).lower()
            self.assertIn("cannot place", err)
            self.assertIn("occupied by", err)
            self.assertIn("burner-mining-drill", err)
            self.assertNotRegex(err, r"occupied by .*-ore")
            self.assertNotIn("occupied by iron-ore", err)
            self.assertNotIn("occupied by copper-ore", err)
            self.assertNotIn("occupied by coal", err)
            self.assertNotIn("occupied by stone", err)
            print("[live] place vacuum + drill-overlap control ok")
        finally:
            for px, py in piles:
                try:
                    _destroy_nearby("item-on-ground", px, py)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] pile teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-vacuum teardown warn: {exc}")
            session.close()

    def test_place_cannot_place_reasons(self) -> None:
        """Live #506: character / occupied / terrain suffixes; clear pad still ok."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            # Ensure a body exists before fixture inserts: destroy + #225
            # no-auto-respawn means only a write-ensure recreates it (#767).
            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)

            self.assertGreater(_insert_main_items("stone-furnace", 4), 0)

            fx, fy = 28.0, 4.0
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(24):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{fx-2},{fy-2}}},"
                f"{{{fx+2},{fy+2}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )

            # Character standing on furnace footprint → character on footprint.
            on_pad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertTrue(on_pad.get("isError", False), on_pad)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            self.assertIn(
                "character on footprint",
                str(on_pad["content"][0]["text"]).lower(),
            )

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            preview_body = json.loads(preview["content"][0]["text"])
            checks = preview_body.get("checks") or []
            self.assertTrue(checks, preview_body)
            self.assertFalse(checks[0].get("placeable"), checks[0])
            self.assertEqual(
                str(checks[0].get("reason", "")).lower(),
                "character on footprint",
            )

            # Step off pad → place ok.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx - 3.0, "y": fy}},
            )
            for _ in range(20):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            clear = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertFalse(clear.get("isError", False), clear)
            clear_body = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_body.get("ok"), clear_body)
            placed.append(("stone-furnace", fx, fy))

            # Occupied: second furnace on same pad.
            occupied = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": fx, "y": fy},
                },
            )["result"]
            self.assertTrue(occupied.get("isError", False), occupied)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            occ_err = str(occupied["content"][0]["text"]).lower()
            self.assertIn("cannot place", occ_err)
            self.assertIn("occupied by", occ_err)
            self.assertIn("stone-furnace", occ_err)

            # Terrain / water: aim into water when inspect_terrain finds it.
            terrain = session.request(
                "tools/call",
                {
                    "name": "inspect_terrain",
                    "arguments": {"x": 0, "y": 0, "radius": 16},
                },
            )["result"]
            self.assertFalse(terrain.get("isError", False), terrain)
            terrain_body = json.loads(terrain["content"][0]["text"])
            flags = terrain_body.get("flags") or {}
            sample = terrain_body.get("sample") or []
            water_tile = next(
                (
                    s
                    for s in sample
                    if isinstance(s.get("name"), str) and "water" in s["name"]
                ),
                None,
            )
            if flags.get("water") and water_tile:
                wx, wy = float(water_tile["x"]) + 0.5, float(water_tile["y"]) + 0.5
                session.request(
                    "tools/call",
                    {
                        "name": "move",
                        "arguments": {"x": wx - 2.0, "y": wy},
                    },
                )
                for _ in range(24):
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
                wet = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": "stone-furnace",
                            "x": wx,
                            "y": wy,
                        },
                    },
                )["result"]
                self.assertTrue(wet.get("isError", False), wet)
                # Place refusals are plain-text reasons, not JSON (#767 triage).
                wet_err = str(wet["content"][0]["text"]).lower()
                self.assertIn("cannot place", wet_err)
                self.assertTrue(
                    ("water" in wet_err)
                    or ("terrain" in wet_err)
                    or ("cliff" in wet_err),
                    wet_err,
                )
                print(f"[live] place cannot-place water/terrain ok: {wet_err}")
            else:
                print("[live] place cannot-place: no water sample in ±16 (skip)")

            print("[live] place cannot-place reasons ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-reasons teardown warn: {exc}")
            session.close()

    def test_place_drill_off_ore_reason(self) -> None:
        """Live #769: off-ore drill → no resource in mining area."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)
            for _ in range(24):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                agent = (
                    json.loads(state["content"][0]["text"]).get("agent") or {}
                )
                if not agent.get("moving"):
                    break

            self.assertGreater(_insert_main_items("stone-furnace", 2), 0)
            self.assertGreater(_insert_main_items("burner-mining-drill", 2), 0)

            inv0 = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv0.get("isError", False), inv0)
            drills_before = _inv_count(
                json.loads(inv0["content"][0]["text"])["inventories"]["main"][
                    "items"
                ],
                "burner-mining-drill",
            )

            # Map-tolerant: clear land where a furnace places and a burner
            # drill does not (require_resources_to_place), charted, in reach
            # after a short move.
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local f=game.forces['player'];"
                "local m=defines.build_check_type.manual;"
                "local found='none';"
                "for y=6,40 do for x=6,40 do "
                "local p={x=x,y=y};"
                "local area={{x-3,y-3},{x+3,y+3}};"
                "for _,e in pairs(s.find_entities_filtered{area=area}) do "
                "if e.valid and e.name~='character' "
                "and e.type~='resource' then "
                "e.destroy() end end;"
                "local fur=s.can_place_entity{name='stone-furnace',"
                "position=p,build_check_type=m,force=f};"
                "local dr=s.can_place_entity{name='burner-mining-drill',"
                "position=p,build_check_type=m,force=f};"
                "if fur and not dr then "
                "found=string.format('%.4f,%.4f',x,y); break end "
                "end; if found~='none' then break end end;"
                "rcon.print(found)"
            )
            raw = _rcon_exec(f"/silent-command {lua}").strip()
            if raw in ("", "none"):
                self.skipTest("no furnace-ok off-ore land in 6..40 for #769")
            fx, fy = (float(v) for v in raw.split(","))

            self.assertTrue(_teleport_agent_near(fx - 3.0, fy, radius=6))
            time.sleep(_poll(1.0))

            # Control: furnace on clear off-ore land still ok.
            furnace = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "stone-furnace",
                        "x": fx,
                        "y": fy,
                    },
                },
            )["result"]
            self.assertFalse(furnace.get("isError", False), furnace)
            placed.append(("stone-furnace", fx, fy))
            _destroy_nearby("stone-furnace", fx, fy)
            placed.clear()

            # Off-ore drill: classified reject; inventory unchanged.
            off = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": fx,
                        "y": fy,
                    },
                },
            )["result"]
            self.assertTrue(off.get("isError", False), off)
            off_err = str(off["content"][0]["text"]).lower()
            self.assertIn("cannot place: no resource in mining area", off_err)

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": fx,
                        "y": fy,
                    },
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            preview_body = json.loads(preview["content"][0]["text"])
            checks = preview_body.get("checks") or []
            self.assertTrue(checks, preview_body)
            self.assertFalse(checks[0].get("placeable"), checks[0])
            self.assertEqual(
                str(checks[0].get("reason", "")).lower(),
                "no resource in mining area",
            )

            inv1 = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            drills_after = _inv_count(
                json.loads(inv1["content"][0]["text"])["inventories"]["main"][
                    "items"
                ],
                "burner-mining-drill",
            )
            self.assertEqual(drills_after, drills_before)

            # Priority: character on the off-ore drill pad.
            prelude = _agent_resolve_prelude()
            _rcon_exec(
                f"/silent-command {prelude}"
                "local ch=nil; for _,e in pairs(surf.find_entities_filtered{"
                "name='character',force=force}) do "
                "if e.valid and ((unit and e.unit_number==unit) or "
                "(not unit)) then ch=e; break end end; "
                f"if ch then ch.teleport({{x={fx:.4f},y={fy:.4f}}}) end; "
                "rcon.print(ch and string.format('%.3f,%.3f',"
                "ch.position.x,ch.position.y) or 'none')"
            )
            near = False
            ax = ay = None
            for attempt in range(20):
                time.sleep(_poll(0.2))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                agent = (
                    json.loads(state["content"][0]["text"]).get("agent") or {}
                )
                pos = agent.get("position") or {}
                ax, ay = pos.get("x"), pos.get("y")
                if (
                    ax is not None
                    and ay is not None
                    and abs(float(ax) - fx) < 1.0
                    and abs(float(ay) - fy) < 1.0
                    and not agent.get("moving")
                ):
                    near = True
                    break
                if attempt % 5 == 4:
                    _rcon_exec(
                        f"/silent-command {prelude}"
                        "local ch=nil; for _,e in pairs("
                        "surf.find_entities_filtered{"
                        "name='character',force=force}) do "
                        "if e.valid and ((unit and e.unit_number==unit) "
                        "or (not unit)) then ch=e; break end end; "
                        f"if ch then ch.teleport({{x={fx:.4f},"
                        f"y={fy:.4f}}}) end; rcon.print('retp')"
                    )
            self.assertTrue(
                near, f"character not on pad {fx,fy}: {(ax, ay)}"
            )
            on_pad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": fx,
                        "y": fy,
                    },
                },
            )["result"]
            self.assertTrue(on_pad.get("isError", False), on_pad)
            self.assertIn(
                "character on footprint",
                str(on_pad["content"][0]["text"]).lower(),
            )
            self.assertNotIn(
                "no resource in mining area",
                str(on_pad["content"][0]["text"]).lower(),
            )

            # Uncharted preview stays reason-less (discover fog; #767).
            fog_pt = None
            fog_body = {}
            for px, py in (
                (300.0, 0.0),
                (0.0, 300.0),
                (-300.0, 0.0),
                (0.0, -300.0),
                (420.0, 420.0),
                (-420.0, -420.0),
            ):
                fog = session.request(
                    "tools/call",
                    {
                        "name": "place_preview",
                        "arguments": {
                            "name": "burner-mining-drill",
                            "x": px,
                            "y": py,
                        },
                    },
                )["result"]
                self.assertFalse(fog.get("isError", False), fog)
                fog_body = json.loads(fog["content"][0]["text"])
                if fog_body.get("charted") is False:
                    fog_pt = (px, py)
                    break
            self.assertIsNotNone(
                fog_pt, "no uncharted preview probe for #769 fog gate"
            )
            fog_checks = fog_body.get("checks") or []
            self.assertTrue(fog_checks, fog_body)
            self.assertFalse(fog_checks[0].get("placeable"), fog_checks[0])
            self.assertNotIn("reason", fog_checks[0])

            # On-ore drill still places.
            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore for #769 on-ore control")
            ox, oy = ore
            self.assertTrue(_teleport_agent_near(ox - 3.0, oy, radius=6))
            time.sleep(_poll(1.0))
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or "
                f"game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area="
                f"{{{{{ox-2},{oy-2}}},{{{ox+2},{oy+2}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' "
                "then e.destroy() end end; rcon.print('ok')"
            )
            on_ore = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": ox,
                        "y": oy,
                    },
                },
            )["result"]
            self.assertFalse(on_ore.get("isError", False), on_ore)
            placed.append(("burner-mining-drill", ox, oy))
            print(
                f"[live] drill off-ore reason ok pad=({fx},{fy}) "
                f"ore=({ox},{oy})"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] drill-off-ore teardown warn: {exc}")
            session.close()

    def test_place_ore_not_occupied(self) -> None:
        """Live #655: place on resource tile ok; character/drill reasons not *-ore."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            session.notify("notifications/initialized")

            # Ensure a body exists before fixture inserts: destroy + #225
            # no-auto-respawn means only a write-ensure recreates it (#767).
            warm = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(warm.get("isError", False), warm)

            # Map-tolerant: nearest charted resource (any ore name) near spawn.
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local best=nil; local best_d=nil;"
                "for _,e in pairs(s.find_entities_filtered{area={{-96,-96},{96,96}},"
                "type='resource'}) do "
                "if e.valid and e.name~='crude-oil' then "
                "local d=e.position.x*e.position.x+e.position.y*e.position.y;"
                "if not best_d or d<best_d then best=e; best_d=d end end end;"
                "if best then "
                "rcon.print(string.format('%s,%.4f,%.4f',best.name,best.position.x,"
                "best.position.y)) else rcon.print('none') end"
            )
            ore_raw = _rcon_exec(f"/silent-command {lua}").strip()
            if ore_raw == "none" or not ore_raw:
                self.skipTest("no non-oil resource in ±96 for #655 live gate")
            ore_name, ox_s, oy_s = ore_raw.split(",")
            ox, oy = float(ox_s), float(oy_s)
            # Aim at resource center; clear non-resource blockers on the pad.
            _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"for _,e in pairs(surf.find_entities_filtered{{area={{{{{ox-2},{oy-2}}},"
                f"{{{ox+2},{oy+2}}}}}}}) do "
                "if e.valid and e.name~='character' and e.type~='resource' then "
                "e.destroy() end end; rcon.print('ok')"
            )

            self.assertGreater(_insert_main_items("stone-furnace", 3), 0)
            self.assertGreater(_insert_main_items("burner-mining-drill", 1), 0)

            # Mislabel gate: character on ore-overlapping footprint → character class.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": ox, "y": oy}},
            )
            for _ in range(30):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            on_pad = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                },
            )["result"]
            self.assertTrue(on_pad.get("isError", False), on_pad)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            on_pad_err = str(on_pad["content"][0]["text"]).lower()
            self.assertIn("character on footprint", on_pad_err)
            self.assertNotIn("occupied by", on_pad_err)
            self.assertNotIn(ore_name.lower(), on_pad_err)

            preview = session.request(
                "tools/call",
                {
                    "name": "place_preview",
                    "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                },
            )["result"]
            self.assertFalse(preview.get("isError", False), preview)
            checks = json.loads(preview["content"][0]["text"]).get("checks") or []
            self.assertTrue(checks, preview)
            self.assertFalse(checks[0].get("placeable"), checks[0])
            self.assertEqual(
                str(checks[0].get("reason", "")).lower(),
                "character on footprint",
            )

            # Control: step off pad → place furnace on ore succeeds.
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": ox - 3.0, "y": oy}},
            )
            for _ in range(24):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            clear = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                },
            )["result"]
            self.assertFalse(clear.get("isError", False), clear)
            clear_body = json.loads(clear["content"][0]["text"])
            self.assertTrue(clear_body.get("ok"), clear_body)
            placed.append(("stone-furnace", ox, oy))
            _destroy_nearby("stone-furnace", ox, oy)
            placed.clear()

            # Real occupied on ore: drill then furnace at live drop → drill name.
            dx, dy = ox, oy
            drill = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": dx,
                        "y": dy,
                        "direction": "east",
                    },
                },
            )["result"]
            self.assertFalse(drill.get("isError", False), drill)
            drill_body = json.loads(drill["content"][0]["text"])
            self.assertTrue(drill_body.get("ok"), drill_body)
            placed.append(("burner-mining-drill", dx, dy))

            drop_raw = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local e=surf.find_entities_filtered{{name='burner-mining-drill',"
                f"position={{x={dx},y={dy}}},radius=1.0}}[1];"
                "if e and e.valid and e.drop_position then "
                "rcon.print(string.format('%.4f,%.4f',e.drop_position.x,e.drop_position.y)) "
                "else rcon.print('fail') end"
            )
            self.assertNotIn("fail", drop_raw, drop_raw)
            drop_x_s, drop_y_s = drop_raw.strip().split(",")
            drop_x, drop_y = float(drop_x_s), float(drop_y_s)

            blocked = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "stone-furnace",
                        "x": drop_x,
                        "y": drop_y,
                    },
                },
            )["result"]
            self.assertTrue(blocked.get("isError", False), blocked)
            # Place refusals are plain-text reasons, not JSON (#767 triage).
            blocked_err = str(blocked["content"][0]["text"]).lower()
            self.assertIn("cannot place", blocked_err)
            self.assertIn("occupied by", blocked_err)
            self.assertIn("burner-mining-drill", blocked_err)
            self.assertNotIn(f"occupied by {ore_name.lower()}", blocked_err)
            self.assertNotRegex(blocked_err, r"occupied by .*-ore")

            print(
                f"[live] place ore-not-occupied ok ore={ore_name}@{ox},{oy} "
                f"drop={drop_x},{drop_y}"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] place-ore teardown warn: {exc}")
            session.close()

    def test_pickup_items_ground_piles(self) -> None:
        """Live #582: character-centered F pickup; multi-pile; buildings untouched."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            # Settle on the REAL walk: ``moving.pathing`` only exists during
            # async pathfinding (agent.lua moving_snippet), so the old
            # ``.get("pathing")`` check exited on poll 1 mid-walk and the
            # spill landed behind the moving agent (#838 review). Match the
            # belt tests + tearDown: wait for ``moving`` to clear.
            agent = {}
            for _ in range(30):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            self.assertFalse(agent.get("moving"), f"agent did not settle before spill: {agent}")

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
            pos = agent.get("position") or {}
            cx, cy = float(pos["x"]), float(pos["y"])

            empty = session.request(
                "tools/call", {"name": "pickup_items", "arguments": {}}
            )["result"]
            self.assertFalse(empty.get("isError", False), empty)
            empty_body = json.loads(empty["content"][0]["text"])
            self.assertTrue(empty_body.get("ok"), empty_body)
            # Empty Lua table serializes as JSON {} — treat {} and [] alike (#767).
            self.assertFalse(empty_body.get("picked"), empty_body)
            self.assertEqual(empty_body.get("remaining"), 0)
            self.assertAlmostEqual(float(empty_body.get("radius") or 0), 1.0, places=3)

            # Spill two nearby piles + one far pile; place a furnace that must stay.
            lua = (
                f"local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local force=game.forces['player'];"
                f"local cx={cx}; local cy={cy};"
                "surf.spill_item_stack({position={x=cx+0.4,y=cy},stack={name='iron-ore',count=7},"
                "enable_looted=false,force=force,allow_belts=false});"
                "surf.spill_item_stack({position={x=cx,y=cy+0.4},stack={name='copper-plate',count=3},"
                "enable_looted=false,force=force,allow_belts=false});"
                "surf.spill_item_stack({position={x=cx+8,y=cy},stack={name='coal',count=5},"
                "enable_looted=false,force=force,allow_belts=false});"
                "local f=surf.create_entity{name='stone-furnace',position={cx+2,cy+2},"
                "force=force,raise_built=false};"
                "rcon.print(f and f.valid and 'ok' or 'fail')"
            )
            raw = _rcon_exec(f"/silent-command {lua}")
            self.assertIn("ok", raw, raw)
            placed.append(("stone-furnace", cx + 2, cy + 2))

            before = _rcon_main_item_counts(["iron-ore", "copper-plate", "coal"])
            iron_before = int(before.get("per", {}).get("iron-ore") or 0)
            copper_before = int(before.get("per", {}).get("copper-plate") or 0)
            coal_before = int(before.get("per", {}).get("coal") or 0)

            pick = session.request(
                "tools/call", {"name": "pickup_items", "arguments": {}}
            )["result"]
            self.assertFalse(pick.get("isError", False), pick)
            body = json.loads(pick["content"][0]["text"])
            self.assertTrue(body.get("ok"), body)
            picked = {row["name"]: int(row["count"]) for row in body.get("picked") or []}
            self.assertEqual(picked.get("iron-ore"), 7)
            self.assertEqual(picked.get("copper-plate"), 3)
            self.assertNotIn("coal", picked)
            rem = body.get("remaining")
            self.assertIsNotNone(rem, body)
            self.assertEqual(int(rem), 0)
            self.assertAlmostEqual(float(body.get("radius") or 0), 1.0, places=3)

            after = _rcon_main_item_counts(["iron-ore", "copper-plate", "coal"])
            self.assertEqual(
                int(after.get("per", {}).get("iron-ore") or 0), iron_before + 7
            )
            self.assertEqual(
                int(after.get("per", {}).get("copper-plate") or 0), copper_before + 3
            )
            self.assertEqual(int(after.get("per", {}).get("coal") or 0), coal_before)

            # Far coal still on ground; furnace still present.
            left = _rcon_exec(
                "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                "local n=0; for _,e in pairs(surf.find_entities_filtered{type='item-entity'}) do "
                "if e.valid and e.stack and e.stack.valid_for_read and e.stack.name=='coal' then "
                "n=n+e.stack.count end end; rcon.print(tostring(n))"
            )
            self.assertGreaterEqual(int(left.strip()), 5, left)
            furnace_n = _rcon_exec(
                f"/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local n=0; for _,e in pairs(surf.find_entities_filtered{{name='stone-furnace',"
                f"area={{{{ {cx+1},{cy+1} }},{{ {cx+3},{cy+3} }}}}}}) do "
                "if e.valid then n=n+1 end end; rcon.print(tostring(n))"
            )
            self.assertGreaterEqual(int(furnace_n.strip()), 1, furnace_n)
            print("[live] pickup_items multi-pile + building untouched ok")
        finally:
            try:
                _rcon_exec(
                    "/silent-command local surf=game.surfaces['nauvis'] or game.surfaces[1];"
                    "for _,e in pairs(surf.find_entities_filtered{type='item-entity'}) do "
                    "if e.valid then e.destroy() end end; rcon.print('ok')"
                )
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] pile teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] pickup teardown warn: {exc}")
            session.close()


    def test_trace_network_fluid_segment(self) -> None:
        """#785: trace_network — segment counts/endpoints/unconnected ports + FoW gates.

        Plan #785 test section: (a) connected boiler—pipe—pipe segment →
        accurate entity_count/pipe_count/endpoints + unconnected ports list;
        (a2) same segment injected wet via RCON → live fluid summary
        (#891 fix round: dry-only case let broken segment_fluid_summary
        pass);
        (b) lonely pipe off the segment → unconnected_ports non-empty,
        endpoints empty; (c) far uncharted seed → fail-closed ``uncharted``
        error before lookup (RCON-placed fixture, vision-test pattern);
        (d) charted-but-fogged (agent teleported away) → static
        topology + ``partial_visibility``, no live fluid.

        Fixture geometry (live probe, 2.1.25): ``tank`` is not a fluid entity
        (fluids_count=0) and the ~2×2 ``storage-tank`` has corner ports — the
        boiler is the slice-1 endpoint. An east-facing boiler snaps its center
        to (x.0, y.5); its water-box (fb1) pipe centers sit at
        center + (-0.5, ±2) (engine ``target_position`` probe), so the pipe
        chain hangs off the *south* water port; positions chain off each
        entity's actual snapped position returned by ``place``.
        """
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        cx, cy = -20.0, 8.0
        try:
            session.initialize()
            session.notify("notifications/initialized")

            def _move_settle(x: float, y: float) -> None:
                session.request(
                    "tools/call", {"name": "move", "arguments": {"x": x, "y": y}}
                )
                for _ in range(60):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = json.loads(state["result"]["content"][0]["text"]).get(
                        "agent"
                    ) or {}
                    if not agent.get("moving"):
                        break

            def _place(name: str, x: float, y: float, direction: str = "north"):
                _move_settle(x - 2.0, y)
                res = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": name,
                            "x": x,
                            "y": y,
                            "direction": direction,
                        },
                    },
                )["result"]
                if res.get("isError", False):
                    print(
                        f"[live] trace place {name}@({x},{y}) error: "
                        f"{res['content'][0]['text'][:200]}"
                    )
                    return None
                obj = json.loads(res["content"][0]["text"])
                if not obj.get("ok"):
                    print(f"[live] trace place {name}@({x},{y}) not ok: {obj}")
                    return None
                placed.append(
                    (name, float(obj["position"]["x"]), float(obj["position"]["y"]))
                )
                return obj

            def _trace(x: float, y: float) -> dict:
                return session.request(
                    "tools/call",
                    {"name": "trace_network", "arguments": {"x": x, "y": y}},
                )["result"]

            # The recreated orphan body only exists after the first WRITE MCP
            # call (#105/#225: reads never spawn) — move first, then insert.
            _move_settle(1.0, 0.0)
            # Teleport beside the pad and let idle chart_vision (30-tick
            # cadence) mark the 5×5 chunk window.
            _teleport_agent_near(cx + 1.0, cy, 10)
            time.sleep(1.5)
            _insert_main_items_batch([("pipe", 4), ("boiler", 1)])

            # (a) Connected segment: boiler(east) — pipe — pipe (water side).
            bo = _place("boiler", cx, cy - 1.0, "east")
            self.assertTrue(bo, "boiler fixture")
            bx, by = float(bo["position"]["x"]), float(bo["position"]["y"])
            pa = None
            for cxx, cyy in [(bx - 0.5, by + 2.0), (bx - 0.5, by - 2.0)]:
                pa = _place("pipe", cxx, cyy)
                if pa:
                    break
            self.assertTrue(pa, "pipe A fixture (boiler water port)")
            ax, ay = float(pa["position"]["x"]), float(pa["position"]["y"])
            pb = _place("pipe", ax + 1.0, ay)
            self.assertTrue(pb, "pipe B fixture")

            res_a = _trace(ax, ay)
            self.assertFalse(res_a.get("isError", False), res_a)
            obj_a = json.loads(res_a["content"][0]["text"])
            self.assertTrue(obj_a.get("ok"), obj_a)
            self.assertEqual(obj_a.get("kind"), "fluid", obj_a)
            self.assertEqual(obj_a.get("entity_count"), 3, obj_a)
            self.assertEqual(obj_a.get("pipe_count"), 2, obj_a)
            self.assertFalse(obj_a.get("truncated"), obj_a)
            self.assertFalse(obj_a.get("touches_fog"), obj_a)
            self.assertFalse(obj_a.get("partial_visibility"), obj_a)
            names = {ep.get("name") for ep in obj_a.get("endpoints") or []}
            self.assertEqual(names, {"boiler"}, obj_a)
            eps = obj_a.get("endpoints") or []
            self.assertTrue(eps and eps[0].get("fluidbox_index") == 1, obj_a)
            # PR-body claim: endpoint rows carry the prototype production
            # type + filter (live probe: boiler water box = input/water).
            self.assertTrue(eps and eps[0].get("production_type") == "input", obj_a)
            self.assertTrue(eps and eps[0].get("filter") == "water", obj_a)
            self.assertIsInstance(obj_a.get("unconnected_ports"), list, obj_a)
            self.assertGreaterEqual(len(obj_a.get("unconnected_ports") or []), 1, obj_a)
            # Dry segment → no fluid summary.
            self.assertNotIn("fluid", obj_a, obj_a)

            # (a2) Wet segment (#891 consultant fix round): the dry-only case
            # (a) let the broken segment_fluid_summary pass live testing —
            # inject water via RCON into pipe A and require the live fluid
            # summary. Water stays in the segment, so case (d)'s fluid
            # omission is then a wet-fog gate, not a dry triviality.
            injected = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                f"local ents=s.find_entities_filtered{{name='pipe',"
                f"position={{x={ax},y={ay}}},radius=0.6}};"
                "local n=0;"
                "for _,e in pairs(ents) do "
                "n=e.insert_fluid({name='water',amount=50}) or 0;"
                "break end;"
                "rcon.print(tostring(n))"
            )
            self.assertGreater(float(injected.strip()), 0, injected)
            res_a2 = _trace(ax, ay)
            self.assertFalse(res_a2.get("isError", False), res_a2)
            obj_a2 = json.loads(res_a2["content"][0]["text"])
            self.assertTrue(obj_a2.get("ok"), obj_a2)
            fluid_a2 = obj_a2.get("fluid") or {}
            self.assertEqual(fluid_a2.get("name"), "water", obj_a2)
            self.assertGreater(fluid_a2.get("amount", 0), 0, obj_a2)
            self.assertGreater(fluid_a2.get("capacity", 0), 0, obj_a2)

            # (b) Lonely pipe off the segment → open ports, no endpoints.
            lp = _place("pipe", ax + 5.0, ay)
            self.assertTrue(lp, "lonely pipe fixture")
            res_b = _trace(float(lp["position"]["x"]), float(lp["position"]["y"]))
            self.assertFalse(res_b.get("isError", False), res_b)
            obj_b = json.loads(res_b["content"][0]["text"])
            self.assertTrue(obj_b.get("ok"), obj_b)
            self.assertEqual(obj_b.get("entity_count"), 1, obj_b)
            self.assertEqual(obj_b.get("pipe_count"), 1, obj_b)
            self.assertEqual(obj_b.get("endpoints"), [], obj_b)
            self.assertGreaterEqual(
                len(obj_b.get("unconnected_ports") or []), 1, obj_b
            )

            # (c) Far uncharted seed → fail closed before entity lookup.
            far = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "local e=s.create_entity{name='pipe',"
                "position={x=2800.5,y=3200.5},force=game.forces['player']};"
                "rcon.print(e and e.valid and 'ok' or 'fail')"
            )
            self.assertEqual(far.strip(), "ok", far)
            try:
                res_c = _trace(2800.5, 3200.5)
                self.assertTrue(res_c.get("isError", False), res_c)
                text_c = res_c["content"][0]["text"]
                self.assertIn("uncharted", text_c, text_c)
            finally:
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "for _,e in pairs(s.find_entities_filtered{name='pipe',"
                    "area={{2800,3200},{2801,3201}}}) do "
                    "if e.valid then e.destroy() end end; rcon.print('ok')"
                )

            # (d) Charted-but-fogged: agent far away (>2 chunks from the pad,
            # outside the orphan 5×5 vision window) → static topology only.
            # The segment is still WET (case a2 water), so the fluid-omission
            # assertion below is the wet-fog gate.
            _teleport_agent_near(120.0, 120.0, 12)
            time.sleep(1.5)
            res_d = _trace(ax, ay)
            self.assertFalse(res_d.get("isError", False), res_d)
            obj_d = json.loads(res_d["content"][0]["text"])
            self.assertTrue(obj_d.get("ok"), obj_d)
            self.assertEqual(obj_d.get("entity_count"), 3, obj_d)
            self.assertTrue(obj_d.get("partial_visibility"), obj_d)
            self.assertFalse(obj_d.get("touches_fog"), obj_d)
            self.assertNotIn("fluid", obj_d, obj_d)
            print("[live] trace_network fluid segment ok")
        finally:
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] trace teleport teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] trace teardown warn: {exc}")
            session.close()

    def test_trace_network_belt_section(self) -> None:
        """#786: trace_network kind="belt" — section topology, feeders /
        consumers, open_ends, underground bridge, and FoW gates.

        Plan #786 test section: (a) 3-belt chain + splitter + feeder inserter
        + consumer inserter → exact belt_count, splitters, feeders,
        consumers, and contents.total (belt wet via the deterministic
        ``_fixture_belt_line_items`` helper — no inserter-run timing);
        (b) the dead-ended splitter tail appears in open_ends (no consumer
        on its tiles); (c) a paired underground bridges the gap in one
        trace — the far side beyond the underground is reached, which only
        works via ``underground_belt_neighbour`` (the 2.1 successor to the
        removed ``neighbours``; a regression to the removed API fails this
        test, not silently drops the bridge); (d) FoW gating — charted-fogged
        section → partial_visibility + empty contents.total (wet-fog gate);
        uncharted continuation belt → touches_fog + not counted.
        """
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        cx, cy = -20.0, 8.0
        ux, uy = cx + 8.0, cy - 6.0
        try:
            session.initialize()
            session.notify("notifications/initialized")

            def _move_settle(x: float, y: float) -> None:
                session.request(
                    "tools/call", {"name": "move", "arguments": {"x": x, "y": y}}
                )
                for _ in range(60):
                    time.sleep(_poll(0.3))
                    state = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )
                    agent = json.loads(state["result"]["content"][0]["text"]).get(
                        "agent"
                    ) or {}
                    if not agent.get("moving"):
                        break

            def _place(name: str, x: float, y: float, direction: str = "east"):
                _move_settle(x - 2.0, y)
                res = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {
                            "name": name,
                            "x": x,
                            "y": y,
                            "direction": direction,
                        },
                    },
                )["result"]
                if res.get("isError", False):
                    print(
                        f"[live] belt-trace place {name}@({x},{y}) error: "
                        f"{res['content'][0]['text'][:200]}"
                    )
                    return None
                obj = json.loads(res["content"][0]["text"])
                if not obj.get("ok"):
                    print(f"[live] belt-trace place {name}@({x},{y}) not ok: {obj}")
                    return None
                placed.append(
                    (name, float(obj["position"]["x"]), float(obj["position"]["y"]))
                )
                return obj

            def _trace(x: float, y: float) -> dict:
                return session.request(
                    "tools/call",
                    {"name": "trace_network", "arguments": {"x": x, "y": y}},
                )["result"]

            # The recreated orphan body only exists after the first WRITE MCP
            # call (#105/#225: reads never spawn) — move first, then insert.
            _move_settle(1.0, 0.0)
            # Teleport beside the pad and let idle chart_vision (30-tick
            # cadence) mark the 5×5 chunk window.
            _teleport_agent_near(cx + 1.0, cy, 10)
            time.sleep(1.5)
            _insert_main_items_batch(
                [
                    ("transport-belt", 6),
                    ("splitter", 1),
                    ("inserter", 2),
                    ("underground-belt", 2),
                ]
            )

            # (a) 3-belt east chain + splitter. Inserter port geometry per
            # the repo's live-probed convention (docs/staging-732-script-path-links.md,
            # observed on 2.1.25, asserted by the (c) place-ports test): a
            # north-facing inserter's pickup_position is the tile it FACES
            # (north), drop_position the tile BEHIND (south). Feeder inserter
            # one tile north of the middle belt facing north → drop (behind =
            # south) lands on the belt, pickup faces empty ground; consumer
            # inserter one tile south of the last belt facing north → pickup
            # (faced = north) is the belt, drop (behind = south) empty.
            b0 = _place("transport-belt", cx, cy)
            self.assertTrue(b0, "belt b0 fixture")
            b1 = _place("transport-belt", float(b0["position"]["x"]) + 1.0, cy)
            self.assertTrue(b1, "belt b1 fixture")
            b2 = _place(
                "transport-belt", float(b1["position"]["x"]) + 1.0, cy
            )
            self.assertTrue(b2, "belt b2 fixture")
            sp = _place(
                "splitter", float(b2["position"]["x"]) + 1.0, cy
            )
            self.assertTrue(sp, "splitter fixture")
            b0x, b0y = float(b0["position"]["x"]), float(b0["position"]["y"])
            b1x, b1y = float(b1["position"]["x"]), float(b1["position"]["y"])
            b2x, b2y = float(b2["position"]["x"]), float(b2["position"]["y"])
            fe = _place("inserter", b1x, b1y - 1.0, "north")
            self.assertTrue(fe, "feeder inserter fixture")
            ce = _place("inserter", b2x, b2y + 1.0, "north")
            self.assertTrue(ce, "consumer inserter fixture")

            # Wet two belts + both lanes deterministically within 4/lane cap
            # (#942: seed downstream b1 before upstream b0 so b0.clear never
            # touches b1's items; dead-end splitter + unpowered ce keep all 8
            # items inside the 4-belt section).
            _fixture_belt_line_items(b1x, b1y, 1, "iron-ore", 3)
            _fixture_belt_line_items(b0x, b0y, 1, "iron-ore", 3)
            _fixture_belt_line_items(b1x, b1y, 2, "copper-ore", 2)

            res_a = _trace(b1x, b1y)
            self.assertFalse(res_a.get("isError", False), res_a)
            obj_a = json.loads(res_a["content"][0]["text"])
            self.assertTrue(obj_a.get("ok"), obj_a)
            self.assertEqual(obj_a.get("kind"), "belt", obj_a)
            self.assertEqual(obj_a.get("belt_count"), 4, obj_a)
            self.assertFalse(obj_a.get("truncated"), obj_a)
            self.assertFalse(obj_a.get("touches_fog"), obj_a)
            self.assertFalse(obj_a.get("partial_visibility"), obj_a)
            self.assertIn("bbox", obj_a, obj_a)
            self.assertEqual(
                [s.get("name") for s in obj_a.get("splitters") or []],
                ["splitter"],
                obj_a,
            )
            self.assertEqual(
                [f.get("via") for f in obj_a.get("feeders") or []],
                ["inserter"],
                obj_a,
            )
            self.assertEqual(
                [c.get("via") for c in obj_a.get("consumers") or []],
                ["inserter"],
                obj_a,
            )
            totals = {
                t.get("name"): t.get("count")
                for t in (obj_a.get("contents") or {}).get("total") or []
            }
            self.assertEqual(totals.get("iron-ore"), 6, obj_a)
            self.assertEqual(totals.get("copper-ore"), 2, obj_a)
            # (b) Dead-ended splitter tail (no consumer on its tiles).
            self.assertEqual(
                [o.get("name") for o in obj_a.get("open_ends") or []],
                ["splitter"],
                obj_a,
            )

            # (c) Underground bridge: belt_before → ug input end → paired
            # output end → far belts. Only underground_belt_neighbour crosses
            # the gap. place.lua is a bare create_entity (no pairing logic),
            # and a script-created underground end defaults to type="input"
            # (2.1 create_entity underground-belt param), so the paired exit
            # end is created explicitly via RCON with type="output". Pair
            # offset ux+3 is within the vanilla basic-tier max_distance (5
            # tiles); both ends face the travel direction (east). Both ends
            # go into `placed` for teardown.
            bb = _place("transport-belt", ux - 1.0, uy)
            self.assertTrue(bb, "belt_before fixture")
            ug = _place("underground-belt", ux, uy)
            self.assertTrue(ug, "underground fixture")
            ug_x, ug_y = float(ug["position"]["x"]), float(ug["position"]["y"])
            out_x = ux + 3.0
            out_created = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "local e=s.create_entity{name='underground-belt',"
                f"position={{x={out_x},y={uy}}},"
                "direction=defines.direction.east,type='output',"
                "force=game.forces['player']};"
                "rcon.print(e and e.valid and 'ok' or 'fail')"
            )
            self.assertEqual(out_created.strip(), "ok", out_created)
            placed.append(("underground-belt", out_x, uy))
            pair_out = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "local out='';"
                f"for _,e in pairs(s.find_entities_filtered{{name='underground-belt',"
                f"area={{{{ {ux - 2.0},{uy - 2.0} }},{{ {ux + 12.0},{uy + 2.0} }}}}}}) do "
                "if e.valid then "
                "out=out..string.format('%.1f,%.1f;',e.position.x,e.position.y) "
                "end end;"
                "rcon.print(out)"
            )
            found_pairs = []
            for chunk in pair_out.strip().strip(";").split(";"):
                if "," in chunk:
                    px, py = chunk.split(",")
                    found_pairs.append((float(px), float(py)))
            self.assertEqual(
                len(found_pairs), 2, f"underground pair ends: {found_pairs}"
            )
            pair = next(
                p
                for p in found_pairs
                if abs(p[0] - ug_x) > 0.1 or abs(p[1] - ug_y) > 0.1
            )
            pair_x, pair_y = pair
            ba = _place("transport-belt", pair_x + 1.0, pair_y)
            self.assertTrue(ba, "belt_after fixture")
            ba2 = _place("transport-belt", pair_x + 2.0, pair_y)
            self.assertTrue(ba2, "belt_after2 fixture (far side)")
            res_c = _trace(float(bb["position"]["x"]), float(bb["position"]["y"]))
            self.assertFalse(res_c.get("isError", False), res_c)
            obj_c = json.loads(res_c["content"][0]["text"])
            self.assertTrue(obj_c.get("ok"), obj_c)
            self.assertEqual(obj_c.get("belt_count"), 5, obj_c)
            self.assertEqual(
                len(obj_c.get("undergrounds") or []), 2, obj_c
            )
            tail_xs = {
                (t.get("position") or {}).get("x") for t in obj_c.get("tails") or []
            }
            self.assertIn(float(ba2["position"]["x"]), tail_xs, obj_c)

            # (d1) Charted-but-fogged: agent far away → static topology +
            # partial_visibility; the WET section's contents are omitted
            # (wet-fog gate, not a dry triviality).
            _teleport_agent_near(120.0, 120.0, 12)
            time.sleep(1.5)
            res_d = _trace(b1x, b1y)
            self.assertFalse(res_d.get("isError", False), res_d)
            obj_d = json.loads(res_d["content"][0]["text"])
            self.assertTrue(obj_d.get("ok"), obj_d)
            self.assertEqual(obj_d.get("belt_count"), 4, obj_d)
            self.assertTrue(obj_d.get("partial_visibility"), obj_d)
            self.assertFalse(obj_d.get("touches_fog"), obj_d)
            self.assertEqual(
                (obj_d.get("contents") or {}).get("total"), [], obj_d
            )

            # (d2) Uncharted continuation: belt A in a starting-chart
            # chunk, belt B one tile east past the ±200 pad (chunk 7
            # starts at x=224) and outside the far agent's 5×5 window
            # → touches_fog + B not counted. 63.5/64.5 sit inside the
            # starting chart, so both belts stayed charted.
            created = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "local e1=s.create_entity{name='transport-belt',"
                "position={x=223.5,y=8.5},direction=defines.direction.east,"
                "force=game.forces['player']};"
                "local e2=s.create_entity{name='transport-belt',"
                "position={x=224.5,y=8.5},direction=defines.direction.east,"
                "force=game.forces['player']};"
                "rcon.print(e1 and e1.valid and e2 and e2.valid and 'ok' or 'fail')"
            )
            self.assertEqual(created.strip(), "ok", created)
            try:
                res_e = _trace(223.5, 8.5)
                self.assertFalse(res_e.get("isError", False), res_e)
                obj_e = json.loads(res_e["content"][0]["text"])
                self.assertTrue(obj_e.get("ok"), obj_e)
                self.assertEqual(obj_e.get("belt_count"), 1, obj_e)
                self.assertTrue(obj_e.get("touches_fog"), obj_e)
            finally:
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    "game.surfaces[1];"
                    "for _,e in pairs(s.find_entities_filtered{name='transport-belt',"
                    "area={{222,7},{227,10}}}) do "
                    "if e.valid then e.destroy() end end; rcon.print('ok')"
                )
            print("[live] trace_network belt section ok")
        finally:
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] belt-trace teleport teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] belt-trace teardown warn: {exc}")
            session.close()

    def test_blueprint_round_trip(self) -> None:
        """Blueprint capture → ghost stamp → hand revival round trip (#96).

        Plan #96 Step 4: capture a real 4-entity pattern (furnace +
        inserter + belt + assembler with a recipe), stamp ghosts only,
        collision rejection, partial then full ``build_ghosts`` revival
        with recipe retention, malformed/empty/uncharted rejections,
        and full teardown.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        items4 = [
            "stone-furnace",
            "transport-belt",
            "inserter",
            "assembling-machine-1",
        ]

        def _call(name: str, args: dict):
            return session.request(
                "tools/call", {"name": name, "arguments": args}
            )["result"]

        def _obj(res):
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def _count_ghosts(x: float, y: float, radius: float) -> int:
            out = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local n=0;"
                "for _,e in pairs(s.find_entities_filtered{"
                "type={'entity-ghost','tile-ghost'},"
                f"position={{x={x},y={y}}},radius={radius}}}) do "
                "if e.valid then n=n+1 end end;"
                "rcon.print(tostring(n))"
            )
            return int(out.strip())

        try:
            session.initialize()
            # Order-independent start: teleport home, then walk to the
            # origin so the fixture pad is inside the agent's explored
            # bookkeeping (#767 pattern; capture/place FoW gates #468).
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = _call("move", {"x": 0, "y": 0})
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Fixture hygiene: clear the pattern pad, the empty-capture
            # box, AND the stamp target around (20,0) (teardown clears
            # {{-3,-3},{24,10}}) so capture/place/stamp are deterministic
            # on any seed (#96 review nit: seed-dependent tree/rock flakes).
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "for _,e in pairs(s.find_entities_filtered"
                "{area={{-3,-3},{24,10}}}) do "
                "if e.valid and e.type~='character' then e.destroy() end end;"
                "rcon.print('ok')"
            )

            # Real 4-entity pattern: furnace + belt + inserter +
            # assembler (recipe set below). Force player so the capture
            # and the ghost force match.
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                "s.create_entity{name='stone-furnace',"
                "position={x=0,y=0},force=f};"
                "s.create_entity{name='transport-belt',"
                "position={x=3,y=0},force=f};"
                "s.create_entity{name='inserter',"
                "position={x=3,y=2},force=f};"
                "s.create_entity{name='assembling-machine-1',"
                "position={x=0,y=4},force=f};"
                "rcon.print('ok')"
            )
            sr = _call("set_recipe", {"x": 0, "y": 4, "recipe": "iron-gear-wheel"})
            self.assertFalse(sr.get("isError", False), sr)

            # 1) Capture: explored box → 0eNr... string + BOM summary.
            cap = _obj(
                _call(
                    "capture_blueprint",
                    {
                        "x1": -2,
                        "y1": -1,
                        "x2": 4,
                        "y2": 6,
                        "label": "bp96 live",
                    },
                )
            )
            self.assertTrue(cap.get("ok"), cap)
            self.assertEqual(cap.get("entity_count"), 4, cap)
            self.assertEqual(cap.get("label"), "bp96 live", cap)
            bp = cap.get("blueprint_string") or ""
            self.assertTrue(bp.startswith("0"), bp[:8])
            self.assertIn("iron-gear-wheel", cap.get("recipes") or [], cap)
            cost = cap.get("cost_to_build") or {}
            for item in items4:
                self.assertEqual(cost.get(item), 1, (item, cost))

            # 2) Stamp ghosts only at a clear offset (cardinal east).
            before = _rcon_main_item_counts(items4)
            stamp = _obj(
                _call(
                    "place_blueprint",
                    {
                        "blueprint_string": bp,
                        "x": 20,
                        "y": 0,
                        "direction": "east",
                    },
                )
            )
            self.assertTrue(stamp.get("ok"), stamp)
            self.assertEqual(stamp.get("entity_ghosts"), 4, stamp)
            self.assertEqual(stamp.get("total_ghosts"), 4, stamp)
            self.assertEqual(stamp.get("tile_ghosts"), 0, stamp)
            self.assertEqual(_count_ghosts(17, 3, 9), 4)
            # Zero real entities from the stamp; zero items spent.
            self.assertEqual(_count_named_nearby("stone-furnace", 17, 3, 9), 0)
            after = _rcon_main_item_counts(items4)
            self.assertEqual(after.get("per"), before.get("per"), after)

            # 3) Collision rejection: foreign blocker inside the stamp
            #    area → re-stamp errors with the blocked contract.
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                "s.create_entity{name='wooden-chest',"
                "position={x=16,y=2},force=f};"
                "rcon.print('ok')"
            )
            blocked = _call(
                "place_blueprint",
                {"blueprint_string": bp, "x": 20, "y": 0, "direction": "east"},
            )
            self.assertTrue(blocked.get("isError", False), blocked)
            self.assertIn(
                "cannot place blueprint: blocked",
                blocked["content"][0]["text"],
                blocked,
            )
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "for _,e in pairs(s.find_entities_filtered{name='wooden-chest',"
                "position={x=16,y=2},radius=2}) do "
                "if e.valid then e.destroy() end end;"
                "rcon.print('ok')"
            )

            # 4) build_ghosts: partial revival (belt + furnace held),
            #    then full revival; recipe must survive on the assembler.
            self.assertTrue(_teleport_agent_near(17, 3, radius=6))
            time.sleep(_poll(1.0))
            _insert_main_items("transport-belt", 2)
            _insert_main_items("stone-furnace", 2)
            mid_before = _rcon_main_item_counts(items4)
            part = _obj(_call("build_ghosts", {"radius": 10}))
            self.assertEqual(part.get("built_entities"), 2, part)
            self.assertEqual(part.get("built_tiles"), 0, part)
            self.assertEqual(part.get("missing_items_count"), 2, part)
            self.assertEqual(part.get("remaining_ghosts"), 2, part)
            mid_after = _rcon_main_item_counts(items4)
            per_b = mid_before.get("per") or {}
            per_a = mid_after.get("per") or {}
            self.assertEqual(
                per_a.get("transport-belt", 0),
                per_b.get("transport-belt", 0) - 1,
                (per_b, per_a),
            )
            self.assertEqual(
                per_a.get("stone-furnace", 0),
                per_b.get("stone-furnace", 0) - 1,
                (per_b, per_a),
            )
            _insert_main_items("inserter", 2)
            _insert_main_items("assembling-machine-1", 2)
            full = _obj(_call("build_ghosts", {"radius": 10}))
            self.assertEqual(full.get("built_entities"), 2, full)
            self.assertEqual(full.get("remaining_ghosts"), 0, full)
            recipe = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local r='nil';"
                "for _,e in pairs(s.find_entities_filtered{"
                "name='assembling-machine-1',position={x=17,y=3},"
                "radius=8}) do if e.valid then "
                "local rp=e.get_recipe(); r=(rp and rp.name) or 'nil' end end;"
                "rcon.print(r)"
            )
            self.assertEqual(recipe.strip(), "iron-gear-wheel", recipe)

            # 5) Rejections: malformed strings, non-cardinal direction,
            #    empty capture box, unexplored capture box.
            bad1 = _call(
                "place_blueprint", {"blueprint_string": "not-a-bp", "x": 20, "y": 0}
            )
            self.assertTrue(bad1.get("isError", False), bad1)
            self.assertEqual(bad1["content"][0]["text"], "invalid arguments")
            bad2 = _call(
                "place_blueprint", {"blueprint_string": "0'abc", "x": 20, "y": 0}
            )
            self.assertTrue(bad2.get("isError", False), bad2)
            diag = _call(
                "place_blueprint",
                {"blueprint_string": bp, "x": 20, "y": 0, "direction": "northeast"},
            )
            self.assertTrue(diag.get("isError", False), diag)
            empty = _call("capture_blueprint", {"x1": 5, "y1": 5, "x2": 8, "y2": 8})
            self.assertTrue(empty.get("isError", False), empty)
            self.assertEqual(empty["content"][0]["text"], "empty blueprint")
            far = _call(
                "capture_blueprint", {"x1": 500, "y1": 500, "x2": 502, "y2": 502}
            )
            self.assertTrue(far.get("isError", False), far)
            self.assertEqual(far["content"][0]["text"], "uncharted")
            print("[live] blueprint round-trip ok")
        finally:
            try:
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    "game.surfaces[1];"
                    "for _,e in pairs(s.find_entities_filtered"
                    "{area={{-3,-3},{24,10}}}) do "
                    "if e.valid and e.type~='character' then e.destroy() end end;"
                    "rcon.print('ok')"
                )
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] blueprint teardown warn: {exc}")
            try:
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    "game.surfaces[1];local f=game.forces['player'];"
                    "for _,e in pairs(s.find_entities_filtered"
                    "{name='character',force=f}) do "
                    "if e.valid and (e.player==nil or not e.player.valid) then "
                    "local inv=e.get_main_inventory();"
                    "if inv then "
                    "for _,n in ipairs({'stone-furnace','transport-belt',"
                    "'inserter','assembling-machine-1'}) do "
                    "inv.remove({name=n, count=10}) end end; break end end;"
                    "rcon.print('ok')"
                )
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] blueprint inv teardown warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] blueprint teleport teardown warn: {exc}")
            session.close()

    def test_blueprint_multitile_footprint(self) -> None:
        """Multi-tile footprint math: center extents, not left-top (#96).

        Consultant REQUEST-CHANGES finding 1: ``row.position`` /
        ``g.position`` are entity CENTERS. The old ``floor(position)..
        +size-1`` form shifted every multi-tile footprint right/down by
        ``floor(size/2)``, leaking ghosts into uncharted chunks and
        mis-reporting ``bbox``. The capture box {{-2,-2},{2,2}} is
        origin-centered and the furnace sits at the origin, so the
        blueprint-internal position is (0,0); stamping east at the chunk
        corner (0,0) lands the ghost center at (0,0), so its bbox must
        span the x=0 / y=0 chunk boundary and equal the ghost's true
        ``bounding_box`` tile extents.
        """
        import time

        _force_recreate_agent_character()
        session = self._shared

        def _call(name: str, args: dict):
            return session.request(
                "tools/call", {"name": name, "arguments": args}
            )["result"]

        def _obj(res):
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def _ghost_bbox(x: float, y: float, radius: float) -> str:
            # Ground truth: the stamped ghost's real bounding_box tile
            # extents (floor(left)..ceil(right)-1), read straight off the
            # entity — independent of the tool's own extent math.
            out = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local g=nil;"
                "for _,e in pairs(s.find_entities_filtered{"
                "type='entity-ghost',"
                f"position={{x={x},y={y}}},radius={radius}}}) do "
                "if e.valid then g=e; break end end;"
                "if g then local bb=g.bounding_box;"
                "rcon.print(math.floor(bb.left_top.x)..' '.."
                "math.floor(bb.left_top.y)..' '.."
                "(math.ceil(bb.right_bottom.x)-1)..' '.."
                "(math.ceil(bb.right_bottom.y)-1))"
                "else rcon.print('noghost') end"
            )
            return out.strip()

        def _count_ghosts(x: float, y: float, radius: float) -> int:
            out = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local n=0;"
                "for _,e in pairs(s.find_entities_filtered{"
                "type={'entity-ghost','tile-ghost'},"
                f"position={{x={x},y={y}}},radius={radius}}}) do "
                "if e.valid then n=n+1 end end;"
                "rcon.print(tostring(n))"
            )
            return int(out.strip())

        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            move = _call("move", {"x": 0, "y": 0})
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Clear capture + stamp area (seed-proof trees/rocks).
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "for _,e in pairs(s.find_entities_filtered"
                "{area={{-3,-3},{4,4}}}) do "
                "if e.valid and e.type~='character' then e.destroy() end end;"
                "rcon.print('ok')"
            )

            # A single 2×2 stone-furnace (multi-tile) at the origin.
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                "s.create_entity{name='stone-furnace',"
                "position={x=0,y=0},force=f};rcon.print('ok')"
            )

            # 1) Capture the 2×2 → blueprint string (internal (2,2)).
            cap = _obj(
                _call(
                    "capture_blueprint",
                    {"x1": -2, "y1": -2, "x2": 2, "y2": 2},
                )
            )
            self.assertTrue(cap.get("ok"), cap)
            self.assertEqual(cap.get("entity_count"), 1, cap)
            self.assertEqual(cap.get("width"), 2, cap)
            self.assertEqual(cap.get("height"), 2, cap)
            bp = cap.get("blueprint_string") or ""
            self.assertTrue(bp.startswith("0"), bp[:8])

            # Clear the fixture so the stamp is not already_present.
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];"
                "for _,e in pairs(s.find_entities_filtered"
                "{name='stone-furnace',position={x=0,y=0},radius=3}) do "
                "if e.valid then e.destroy() end end;rcon.print('ok')"
            )

            # 2) Stamp ghosts at the chunk corner (0,0), east → ghost center
            #    lands (0,0), so the bbox spans the x=0 / y=0 boundary.
            stamp = _obj(
                _call(
                    "place_blueprint",
                    {"blueprint_string": bp, "x": 0, "y": 0,
                     "direction": "east"},
                )
            )
            self.assertTrue(stamp.get("ok"), stamp)
            self.assertEqual(stamp.get("entity_ghosts"), 1, stamp)
            self.assertEqual(stamp.get("total_ghosts"), 1, stamp)
            self.assertEqual(_count_ghosts(0, 0, 3), 1, stamp)

            # 3) The returned bbox must equal the ghost's TRUE bounding_box
            #    tile extents (center-based). The shifted formula would be
            #    off by floor(size/2)=1 tile (min 0,0 / max 1,1).
            expected = _ghost_bbox(0, 0, 4)
            self.assertNotEqual(expected, "noghost", expected)
            ex, ey, Ex, Ey = (int(v) for v in expected.split())
            bbox = stamp.get("bbox") or {}
            self.assertEqual(bbox.get("min_x"), ex, (bbox, expected))
            self.assertEqual(bbox.get("min_y"), ey, (bbox, expected))
            self.assertEqual(bbox.get("max_x"), Ex, (bbox, expected))
            self.assertEqual(bbox.get("max_y"), Ey, (bbox, expected))

            # 4) The 2×2 footprint around the chunk corner spans a chunk
            #    boundary (the rotation crosses x=0 / y=0).
            self.assertTrue(
                (ex < 0 <= Ex) or (ey < 0 <= Ey),
                f"bbox does not cross a chunk boundary: {ex},{ey},{Ex},{Ey}",
            )
            print("[live] blueprint multitile footprint ok")
        finally:
            try:
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    "game.surfaces[1];"
                    "for _,e in pairs(s.find_entities_filtered"
                    "{area={{-3,-3},{4,4}}}) do "
                    "if e.valid and e.type~='character' then e.destroy() end end;"
                    "rcon.print('ok')"
                )
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] multitile teardown warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] multitile teleport teardown warn: {exc}")
            session.close()

    def _fr_call(self, session, name: str, args: dict):
        return session.request(
            "tools/call", {"name": name, "arguments": args}
        )["result"]

    def _fr_obj(self, res):
        self.assertFalse(res.get("isError", False), res)
        return json.loads(res["content"][0]["text"])

    def _fr_spawn(self, session) -> None:
        # Read-only ping does not spawn; recreate leaves no body
        # until a write call (#105 / #225).
        move = self._fr_call(session, "move", {"x": 0, "y": 0})
        self.assertFalse(move.get("isError", False), move)

    def _count_ground_items(self, x: float, y: float, radius: float) -> int:
        out = _rcon_exec(
            "/silent-command local s=game.surfaces['nauvis'] or "
            "game.surfaces[1];local n=0;"
            "for _,e in pairs(s.find_entities_filtered{"
            "type='item-entity',"
            f"position={{x={x},y={y}}},radius={radius}}}) do "
            "if e.valid then n=n+1 end end;"
            "rcon.print(tostring(n))"
        )
        return int(out.strip())

    def _clear_area(self, x1: float, y1: float, x2: float, y2: float) -> None:
        _rcon_exec(
            "/silent-command local s=game.surfaces['nauvis'] or "
            "game.surfaces[1];"
            f"for _,e in pairs(s.find_entities_filtered{{area={{{{{x1},{y1}}},"
            f"{{{x2},{y2}}}}}}}) do "
            "if e.valid and e.type~='character' then e.destroy() end end;"
            "rcon.print('ok')"
        )

    def test_place_fast_replace_assembler(self) -> None:
        """place(fast_replace=true) AM1→AM2 keeps recipe/inventory (#988)."""
        _force_recreate_agent_character()
        session = self._shared
        ax, ay = 17.5, 3.5
        try:
            session.initialize()
            ping = self._fr_call(session, "ping", {})
            self.assertFalse(ping.get("isError", False), ping)
            self._fr_spawn(session)
            _teleport_agent_near(ax, ay + 4.0)
            time.sleep(_poll(1.0))
            self._clear_area(14, 0, 22, 10)
            _set_technologies_researched(
                ["automation-2", "logistics", "logistics-2"]
            )
            _set_recipe_enabled("iron-gear-wheel", True)
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                f"local e=s.create_entity{{name='assembling-machine-1',"
                f"position={{x={ax},y={ay}}},force=f}};"
                "e.set_recipe('iron-gear-wheel');"
                "local inv=e.get_inventory(defines.inventory.crafter_input);"
                "if inv then inv.insert({name='iron-plate',count=4}) end;"
                "rcon.print(e and 'ok' or 'nil')"
            )
            _insert_main_items("assembling-machine-2", 1)
            before = _rcon_main_item_counts(
                ["assembling-machine-1", "assembling-machine-2"]
            )
            placed = self._fr_obj(
                self._fr_call(
                    session,
                    "place",
                    {
                        "name": "assembling-machine-2",
                        "x": ax,
                        "y": ay,
                        "fast_replace": True,
                    },
                )
            )
            self.assertTrue(placed.get("ok"), placed)
            self.assertTrue(placed.get("fast_replaced"), placed)
            self.assertEqual(
                placed.get("replaced_name"), "assembling-machine-1", placed
            )
            self.assertEqual(
                _count_named_nearby("assembling-machine-2", ax, ay, 1.5), 1
            )
            self.assertEqual(
                _count_named_nearby("assembling-machine-1", ax, ay, 1.5), 0
            )
            recipe = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local r='nil';local plates=0;"
                "for _,e in pairs(s.find_entities_filtered{"
                f"name='assembling-machine-2',position={{x={ax},y={ay}}},"
                "radius=1.5}) do if e.valid then "
                "local rp=e.get_recipe(); r=(rp and rp.name) or 'nil';"
                "local inv=e.get_inventory(defines.inventory.crafter_input);"
                "if inv then plates=inv.get_item_count('iron-plate') end "
                "end end; rcon.print(r..','..tostring(plates))"
            ).strip()
            self.assertEqual(recipe, "iron-gear-wheel,4", recipe)
            after = _rcon_main_item_counts(
                ["assembling-machine-1", "assembling-machine-2"]
            )
            per_b = before.get("per") or {}
            per_a = after.get("per") or {}
            self.assertEqual(
                per_a.get("assembling-machine-2", 0),
                per_b.get("assembling-machine-2", 0) - 1,
                (per_b, per_a),
            )
            self.assertEqual(
                per_a.get("assembling-machine-1", 0),
                per_b.get("assembling-machine-1", 0) + 1,
                (per_b, per_a),
            )
            self.assertEqual(self._count_ground_items(ax, ay, 3), 0)
            print("[live] place fast_replace assembler ok")
        finally:
            try:
                self._clear_area(14, 0, 22, 10)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace assembler teardown warn: {exc}")
            try:
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or "
                    "game.surfaces[1];local f=game.forces['player'];"
                    "for _,e in pairs(s.find_entities_filtered{"
                    "name='character',force=f}) do "
                    "if e.valid and (e.player==nil or not e.player.valid) then "
                    "local inv=e.get_main_inventory();"
                    "if inv then "
                    "inv.remove({name='assembling-machine-1',count=10});"
                    "inv.remove({name='assembling-machine-2',count=10});"
                    "end; break end end; rcon.print('ok')"
                )
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace assembler inv warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace assembler tp warn: {exc}")
            session.close()

    def test_place_fast_replace_belt(self) -> None:
        """place(fast_replace=true) upgrades transport-belt in place (#988)."""
        _force_recreate_agent_character()
        session = self._shared
        bx, by = 17.5, 6.5
        try:
            session.initialize()
            self._fr_spawn(session)
            _teleport_agent_near(bx, by + 3.0)
            time.sleep(_poll(1.0))
            self._clear_area(14, 4, 22, 12)
            _set_technologies_researched(
                ["logistics", "logistics-2"]
            )
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                f"s.create_entity{{name='transport-belt',"
                f"position={{x={bx},y={by}}},force=f,direction="
                "defines.direction.east};"
                "rcon.print('ok')"
            )
            _insert_main_items("fast-transport-belt", 1)
            before = _rcon_main_item_counts(
                ["transport-belt", "fast-transport-belt"]
            )
            placed = self._fr_obj(
                self._fr_call(
                    session,
                    "place",
                    {
                        "name": "fast-transport-belt",
                        "x": bx,
                        "y": by,
                        "direction": "east",
                        "fast_replace": True,
                    },
                )
            )
            self.assertTrue(placed.get("ok"), placed)
            self.assertTrue(placed.get("fast_replaced"), placed)
            self.assertEqual(
                placed.get("replaced_name"), "transport-belt", placed
            )
            self.assertEqual(
                _count_named_nearby("fast-transport-belt", bx, by, 1.5), 1
            )
            after = _rcon_main_item_counts(
                ["transport-belt", "fast-transport-belt"]
            )
            per_b = before.get("per") or {}
            per_a = after.get("per") or {}
            self.assertEqual(
                per_a.get("fast-transport-belt", 0),
                per_b.get("fast-transport-belt", 0) - 1,
                (per_b, per_a),
            )
            self.assertEqual(
                per_a.get("transport-belt", 0),
                per_b.get("transport-belt", 0) + 1,
                (per_b, per_a),
            )
            self.assertEqual(self._count_ground_items(bx, by, 3), 0)
            print("[live] place fast_replace belt ok")
        finally:
            try:
                self._clear_area(14, 4, 22, 12)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace belt teardown warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace belt tp warn: {exc}")
            session.close()

    def test_place_fast_replace_belt_neighbor(self) -> None:
        """fast_replace snapshots the belt at pos, not a neighbor (#988)."""
        _force_recreate_agent_character()
        session = self._shared
        bx, by = 17.5, 6.5
        ix, iy = 16.5, 6.5
        try:
            session.initialize()
            ping = self._fr_call(session, "ping", {})
            self.assertFalse(ping.get("isError", False), ping)
            self._fr_spawn(session)
            _teleport_agent_near(bx, by + 3.0)
            time.sleep(_poll(1.0))
            self._clear_area(14, 4, 22, 12)
            _set_technologies_researched(
                ["logistics", "logistics-2"]
            )
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                f"s.create_entity{{name='transport-belt',"
                f"position={{x={bx},y={by}}},force=f,direction="
                "defines.direction.east};"
                f"s.create_entity{{name='inserter',"
                f"position={{x={ix},y={iy}}},force=f,direction="
                "defines.direction.east};"
                "rcon.print('ok')"
            )
            _insert_main_items("fast-transport-belt", 1)
            before = _rcon_main_item_counts(
                ["transport-belt", "fast-transport-belt", "inserter"]
            )
            placed = self._fr_obj(
                self._fr_call(
                    session,
                    "place",
                    {
                        "name": "fast-transport-belt",
                        "x": bx,
                        "y": by,
                        "direction": "east",
                        "fast_replace": True,
                    },
                )
            )
            self.assertTrue(placed.get("ok"), placed)
            self.assertTrue(placed.get("fast_replaced"), placed)
            self.assertEqual(
                placed.get("replaced_name"), "transport-belt", placed
            )
            self.assertEqual(
                _count_named_nearby("fast-transport-belt", bx, by, 0.6), 1
            )
            self.assertEqual(
                _count_named_nearby("inserter", ix, iy, 0.6), 1
            )
            after = _rcon_main_item_counts(
                ["transport-belt", "fast-transport-belt", "inserter"]
            )
            per_b = before.get("per") or {}
            per_a = after.get("per") or {}
            self.assertEqual(
                per_a.get("fast-transport-belt", 0),
                per_b.get("fast-transport-belt", 0) - 1,
                (per_b, per_a),
            )
            self.assertEqual(
                per_a.get("transport-belt", 0),
                per_b.get("transport-belt", 0) + 1,
                (per_b, per_a),
            )
            self.assertEqual(
                per_a.get("inserter", 0),
                per_b.get("inserter", 0),
                (per_b, per_a),
            )
            self.assertEqual(self._count_ground_items(bx, by, 3), 0)
            print("[live] place fast_replace belt neighbor ok")
        finally:
            try:
                self._clear_area(14, 4, 22, 12)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace neighbor teardown warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001
                print(f"[live] fast_replace neighbor tp warn: {exc}")
            session.close()

    def test_build_ghosts_queued_upgrade(self) -> None:
        """RCON order_upgrade then MCP build_ghosts fulfills AM1→AM2 (#988)."""
        _force_recreate_agent_character()
        session = self._shared
        ax, ay = 17.5, 3.5
        try:
            session.initialize()
            self._fr_spawn(session)
            _teleport_agent_near(ax, ay + 4.0)
            time.sleep(_poll(1.0))
            self._clear_area(14, 0, 22, 10)
            _set_technologies_researched(
                ["automation-2", "logistics", "logistics-2"]
            )
            _set_recipe_enabled("iron-gear-wheel", True)
            marked = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                f"local e=s.create_entity{{name='assembling-machine-1',"
                f"position={{x={ax},y={ay}}},force=f}};"
                "e.set_recipe('iron-gear-wheel');"
                "local ok=e.order_upgrade({target='assembling-machine-2',"
                "force='player'});"
                "rcon.print(tostring(ok)..','..tostring(e.to_be_upgraded()))"
            ).strip()
            self.assertTrue(marked.startswith("true"), marked)
            _insert_main_items("assembling-machine-2", 1)
            before = _rcon_main_item_counts(
                ["assembling-machine-1", "assembling-machine-2"]
            )
            built = self._fr_obj(
                self._fr_call(session, "build_ghosts", {"radius": 10})
            )
            self.assertTrue(built.get("ok"), built)
            self.assertGreaterEqual(built.get("upgraded_count") or 0, 1, built)
            self.assertEqual(
                _count_named_nearby("assembling-machine-2", ax, ay, 1.5), 1
            )
            recipe = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local r='nil';"
                "for _,e in pairs(s.find_entities_filtered{"
                f"name='assembling-machine-2',position={{x={ax},y={ay}}},"
                "radius=1.5}) do if e.valid then "
                "local rp=e.get_recipe(); r=(rp and rp.name) or 'nil' "
                "end end; rcon.print(r)"
            ).strip()
            self.assertEqual(recipe, "iron-gear-wheel", recipe)
            after = _rcon_main_item_counts(
                ["assembling-machine-1", "assembling-machine-2"]
            )
            per_b = before.get("per") or {}
            per_a = after.get("per") or {}
            self.assertEqual(
                per_a.get("assembling-machine-2", 0),
                per_b.get("assembling-machine-2", 0) - 1,
                (per_b, per_a),
            )
            self.assertEqual(
                per_a.get("assembling-machine-1", 0),
                per_b.get("assembling-machine-1", 0) + 1,
                (per_b, per_a),
            )
            self.assertEqual(self._count_ground_items(ax, ay, 3), 0)
            print("[live] build_ghosts queued upgrade ok")
        finally:
            try:
                self._clear_area(14, 0, 22, 10)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] queued upgrade teardown warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001
                print(f"[live] queued upgrade tp warn: {exc}")
            session.close()

    def test_build_ghosts_underground_pair_upgrade(self) -> None:
        """Queued underground pair upgrades both ends with -2/+2 (#988)."""
        _force_recreate_agent_character()
        session = self._shared
        x1, y1 = 16.5, 8.5
        x2, y2 = 19.5, 8.5
        try:
            session.initialize()
            self._fr_spawn(session)
            _teleport_agent_near(18, 11.5)
            time.sleep(_poll(1.0))
            self._clear_area(14, 6, 22, 14)
            _set_technologies_researched(
                ["logistics", "logistics-2"]
            )
            marked = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or "
                "game.surfaces[1];local f=game.forces['player'];"
                f"local a=s.create_entity{{name='underground-belt',"
                f"position={{x={x1},y={y1}}},force=f,"
                "direction=defines.direction.east,"
                "type='input'};"
                f"local b=s.create_entity{{name='underground-belt',"
                f"position={{x={x2},y={y2}}},force=f,"
                "direction=defines.direction.east,"
                "type='output'};"
                "local oka=a.order_upgrade({target='fast-underground-belt',"
                "force='player'});"
                "local okb=b.order_upgrade({target='fast-underground-belt',"
                "force='player'});"
                "local n=(a.underground_belt_neighbour and 1 or 0);"
                "rcon.print(tostring(oka)..','..tostring(okb)..','"
                "..tostring(n))"
            ).strip()
            self.assertIn("true,true,1", marked.replace(" ", ""), marked)
            _insert_main_items("fast-underground-belt", 2)
            before = _rcon_main_item_counts(
                ["underground-belt", "fast-underground-belt"]
            )
            built = self._fr_obj(
                self._fr_call(session, "build_ghosts", {"radius": 10})
            )
            self.assertTrue(built.get("ok"), built)
            self.assertEqual(
                _count_named_nearby(
                    "fast-underground-belt", 18, 8.5, 4
                ),
                2,
            )
            self.assertEqual(
                _count_named_nearby("underground-belt", 18, 8.5, 4), 0
            )
            after = _rcon_main_item_counts(
                ["underground-belt", "fast-underground-belt"]
            )
            per_b = before.get("per") or {}
            per_a = after.get("per") or {}
            self.assertEqual(
                per_a.get("fast-underground-belt", 0),
                per_b.get("fast-underground-belt", 0) - 2,
                (per_b, per_a, built),
            )
            self.assertEqual(
                per_a.get("underground-belt", 0),
                per_b.get("underground-belt", 0) + 2,
                (per_b, per_a, built),
            )
            self.assertEqual(self._count_ground_items(18, 8.5, 5), 0)
            print("[live] underground pair upgrade ok", built)
        finally:
            try:
                self._clear_area(14, 6, 22, 14)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] ug pair teardown warn: {exc}")
            try:
                _teleport_agent_to_spawn()
            except Exception as exc:  # noqa: BLE001
                print(f"[live] ug pair tp warn: {exc}")
            session.close()
