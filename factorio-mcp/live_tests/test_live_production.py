#!/usr/bin/env python3
"""Live RCON tests: production domain (#832 split).

mining, crafting, research, recipes, item catalog/throughput. Pure move from the ``factorio-mcp/test_live.py``
monolith: assertions and fixtures unchanged; shared fixtures +
``LiveTestCase`` live in ``live_tests/support.py``. Run standalone:
``cd factorio-mcp && FACTOGENT_LIVE=1 python3 -m unittest live_tests.test_live_production``.
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
import unittest

from live_tests.support import (
    LiveTestCase, _agent_unit_still_nil, _cancel_all_crafting, _clear_character_main,
    _clear_near_spawn_pad, _count_named_nearby, _destroy_nearby,
    _disable_by_script, _ensure_agent_visible,
    _fill_main_leave_room, _find_clear_pad, _fixture_entity_fuel,
    _fixture_entity_output, _fixture_item_on_ground, _fixture_pad,
    _force_recreate_agent_character,
    _insert_iron_plates, _insert_items, _insert_main_items, _inv_count,
    _item_production_input_count, _main_item_count, _nearest_placeable_ore, _poll,
    _rcon_entity_inv_count, _rcon_exec, _rcon_main_item_counts, _recipe_enabled,
    _set_recipe_enabled, _set_technologies_researched, _technology_researched,
    _teleport_agent_near, _teleport_agent_to_spawn, _wait_ticks,
)
from mcp_constants import CHARACTER_RESOURCE_REACH_DISTANCE
from mcp_test_support import McpSession, ROOT


def _place_machine(name: str, x: float, y: float) -> bool:
    """Console fixture (#844): generate chunks, clear a small pad, create entity."""
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        "local f=game.forces['player'];"
        "s.request_to_generate_chunks({x=%s,y=%s}, 1);"
        "s.force_generate_chunk_requests();"
        "for _,e in pairs(s.find_entities_filtered{position={x=%s,y=%s},"
        "radius=3}) do "
        "if e.valid and e.name~='character' and e.type~='tree' "
        "and e.type~='resource' then e.destroy() end end;"
        "local e=s.create_entity{name='%s',position={x=%s,y=%s},"
        "force=f,raise_built=false};"
        "rcon.print(e and e.valid and 'ok' or 'fail')"
    ) % (x, y, x, y, name, x, y)
    out = _rcon_exec("/silent-command " + lua)
    return "ok" in out


def _set_recipe_on(name: str, x: float, y: float, recipe: str) -> bool:
    """Console fixture (#844): set_recipe on the entity at (x, y)."""
    lua = (
        "local s=game.surfaces['nauvis'] or game.surfaces[1];"
        "for _,e in pairs(s.find_entities_filtered{name='%s',"
        "position={x=%s,y=%s},radius=1}) do "
        "if e.set_recipe('%s') then rcon.print('ok'); break end end"
        % (name, x, y, recipe)
    )
    return "ok" in _rcon_exec("/silent-command " + lua)


def _get_entity_at(session: McpSession, x: float, y: float, name: str) -> dict:
    """One get_entity tools/call (#844); returns the raw result envelope."""
    return session.request(
        "tools/call",
        {"name": "get_entity", "arguments": {"x": x, "y": y, "name": name}},
    )["result"]


def _teardown_placed(placed: list[tuple[str, float, float]]) -> None:
    """Best-effort teardown of #844 fixture machines."""
    for name, x, y in placed:
        try:
            _destroy_nearby(name, x, y)
        except Exception as exc:  # noqa: BLE001 — teardown best-effort
            print(f"[live] entity teardown warn {name}: {exc}")


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestProduction(LiveTestCase):
    def test_tree_mine_default_duration(self) -> None:
        """#390: omit duration fells a tree; name:'tree' → clear prototype error.

        Seed-agnostic fixture (#767). Relies on orphan vision/ensure chart near spawn.
        """
        import time

        session = self._shared
        try:
            session.initialize()

            # Unknown / type-as-name → clear error (not pcall bad arguments).
            bad = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {"x": 0.0, "y": 0.0, "name": "tree", "duration": 0.5},
                },
            )["result"]
            self.assertTrue(bad.get("isError"), bad)
            bad_text = bad["content"][0]["text"]
            self.assertIn("prototype", bad_text.lower())
            self.assertNotIn("bad arguments", bad_text.lower())
            print(f"[live] mine name=tree → {bad_text}")

            # Find a living tree near spawn via observe.
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": 0.0,
                        "y": 0.0,
                        "radius": 64,
                        "type": "tree",
                        "limit": 50,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            trees = [
                e
                for e in (obs_obj.get("entities") or [])
                if e.get("type") == "tree" and "stump" not in str(e.get("name") or "")
            ]
            if not trees:
                print("[live] no living trees in ±64 (skip default-duration fell)")
                return

            # #793: prefer an isolated target — same-name neighbors inside
            # the post-check radius (dead-tree-desert groves) made
            # fresh-world runs state-dependent.
            def _isolated(cand: dict) -> bool:
                cx = float(cand["position"]["x"])
                cy = float(cand["position"]["y"])
                return all(
                    math.hypot(
                        float(e["position"]["x"]) - cx,
                        float(e["position"]["y"]) - cy,
                    )
                    > 2.5
                    for e in trees
                    if e.get("name") == cand.get("name") and e is not cand
                )

            tree = next((t for t in trees if _isolated(t)), trees[0])
            tx = float(tree["position"]["x"])
            ty = float(tree["position"]["y"])
            tname = tree["name"]

            inv_before = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_before.get("isError"), inv_before)
            before_main = json.loads(inv_before["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_before = _inv_count(before_main, "wood")

            # Walk beside the tree (not onto center — invalid destination) then mine.
            mined = None
            last_err = None
            for dx, dy in ((-2.0, 0.0), (2.0, 0.0), (0.0, -2.0), (0.0, 2.0), (-1.5, -1.5)):
                move = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": tx + dx, "y": ty + dy}},
                )["result"]
                if move.get("isError"):
                    last_err = move["content"][0]["text"]
                    continue
                agent: dict = {}
                for _ in range(40):
                    time.sleep(_poll(0.5))
                    st = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )["result"]
                    if st.get("isError"):
                        continue
                    agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                    if not agent.get("moving"):
                        break
                # #793: hand-mining needs the character within resource
                # reach (~2.7); a blocked/interrupted walk leaves it farther
                # and the mine would take 0 damage. Try the next offset.
                apos = agent.get("position") or {}
                if apos and math.hypot(
                    float(apos.get("x") or 0.0) - tx,
                    float(apos.get("y") or 0.0) - ty,
                ) > CHARACTER_RESOURCE_REACH_DISTANCE:
                    last_err = "walk did not reach resource reach"
                    continue
                mine = session.request(
                    "tools/call",
                    {
                        "name": "mine",
                        "arguments": {"x": tx, "y": ty, "name": tname},
                    },
                )["result"]
                if mine.get("isError"):
                    last_err = mine["content"][0]["text"]
                    if "out of range" in last_err or "no resource" in last_err:
                        continue
                    self.fail(f"mine failed: {last_err}")
                mined = json.loads(mine["content"][0]["text"])
                break
            if mined is None:
                print(f"[live] tree mine deferred ({last_err})")
                return
            self.assertTrue(mined.get("ok"))
            self.assertIn(mined.get("status"), {"mining", "moving"})
            # Default duration → 10s → 600 ticks when mining starts in range.
            if mined.get("status") == "mining":
                self.assertEqual(int(mined.get("duration_ticks") or 0), 600)

            settled = False
            last_agent: dict = {}
            for _ in range(30):
                time.sleep(_poll(0.5))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                if st.get("isError"):
                    continue
                last_agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not last_agent.get("mining") and not last_agent.get("moving"):
                    settled = True
                    break
            self.assertTrue(settled, "mine job did not settle")
            # #474: successful fell must not look like async failure.
            self.assertNotEqual(last_agent.get("last_error"), "no resource")

            # Living tree gone (stump corpse OK); wood gained.
            obs2 = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": tx,
                        "y": ty,
                        "radius": 2,
                        "name": tname,
                        "limit": 10,
                    },
                },
            )["result"]
            self.assertFalse(obs2.get("isError"), obs2)
            # #793: assert the exact target (≤0.5 tiles of tx,ty) is gone —
            # a broad radius-2 same-name count flakes on same-name neighbors.
            living = [
                e
                for e in (json.loads(obs2["content"][0]["text"]).get("entities") or [])
                if e.get("name") == tname
                and math.hypot(
                    float(e["position"]["x"]) - tx,
                    float(e["position"]["y"]) - ty,
                )
                <= 0.5
            ]
            self.assertEqual(
                living, [],
                f"target {tname}@({tx},{ty}) still living after default mine",
            )

            inv_after = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_after.get("isError"), inv_after)
            after_main = json.loads(inv_after["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_after = _inv_count(after_main, "wood")
            self.assertGreater(
                wood_after, wood_before, "default tree mine should gain wood"
            )
            print(
                f"[live] default mine felled {tname}@{tx},{ty} "
                f"wood {wood_before}→{wood_after}"
            )

            # Stump remine stays no resource — do not mine corpses.
            stump_name = f"{tname}-stump"
            stump = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": tx,
                        "y": ty,
                        "name": stump_name,
                        "duration": 1,
                    },
                },
            )["result"]
            if stump.get("isError"):
                stump_text = stump["content"][0]["text"].lower()
                # Unknown stump prototype on some trees, or no resource — both OK.
                self.assertTrue(
                    "no resource" in stump_text or "unknown entity" in stump_text,
                    stump_text,
                )
                print(f"[live] stump remine → {stump['content'][0]['text']}")

            # #474: explicit short duration on a living tree is floored to 10s.
            trees2 = [
                e
                for e in (
                    json.loads(
                        session.request(
                            "tools/call",
                            {
                                "name": "observe",
                                "arguments": {
                                    "x": 0.0,
                                    "y": 0.0,
                                    "radius": 64,
                                    "type": "tree",
                                    "limit": 25,
                                },
                            },
                        )["result"]["content"][0]["text"]
                    ).get("entities")
                    or []
                )
                if e.get("type") == "tree" and "stump" not in str(e.get("name") or "")
            ]
            if trees2:
                t2 = trees2[0]
                short = session.request(
                    "tools/call",
                    {
                        "name": "mine",
                        "arguments": {
                            "x": float(t2["position"]["x"]),
                            "y": float(t2["position"]["y"]),
                            "name": t2["name"],
                            "duration": 0.5,
                        },
                    },
                )["result"]
                if not short.get("isError"):
                    short_body = json.loads(short["content"][0]["text"])
                    if short_body.get("status") == "mining":
                        self.assertEqual(
                            int(short_body.get("duration_ticks") or 0),
                            600,
                            "tree duration floor should raise 0.5s → 10s",
                        )
                        print(
                            f"[live] tree floor: duration=0.5 → "
                            f"{short_body.get('duration_ticks')} ticks"
                        )
        finally:
            session.close()

    def test_dense_tree_mine_selected_entity(self) -> None:
        """#632: dense dry-hairy-tree mine gains wood (entity select, not neighbor).

        Prefers a hairy tree with another living tree within ~2 tiles. QA
        baseline is seed-agnostic (#767). Falls back to any dense living pair
        when no hairy found.
        """
        import math
        import time

        session = self._shared
        try:
            session.initialize()
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": 0.0,
                        "y": 0.0,
                        "radius": 96,
                        "type": "tree",
                        "limit": 80,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            trees = [
                e
                for e in (obs_obj.get("entities") or [])
                if e.get("type") == "tree" and "stump" not in str(e.get("name") or "")
            ]
            if len(trees) < 2:
                print("[live] #632 skip: need ≥2 living trees in ±96")
                return

            def _pos(ent: dict) -> tuple[float, float]:
                return float(ent["position"]["x"]), float(ent["position"]["y"])

            def _has_neighbor(ent: dict) -> bool:
                ex, ey = _pos(ent)
                for other in trees:
                    if other is ent:
                        continue
                    ox, oy = _pos(other)
                    if math.hypot(ex - ox, ey - oy) <= 2.5:
                        return True
                return False

            dense = [t for t in trees if _has_neighbor(t)]
            hairy = [t for t in dense if "hairy" in str(t.get("name") or "")]
            if hairy:
                tree = hairy[0]
            elif dense:
                tree = dense[0]
            else:
                print("[live] #632 skip: no dense tree pair within 2.5 tiles")
                return

            tx, ty = _pos(tree)
            tname = str(tree["name"])

            inv_before = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_before.get("isError"), inv_before)
            before_main = json.loads(inv_before["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_before = _inv_count(before_main, "wood")

            def _wait_idle(max_iters: int = 60) -> None:
                for _ in range(max_iters):
                    time.sleep(_poll(0.5))
                    st = session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )["result"]
                    if st.get("isError"):
                        continue
                    agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                    if not agent.get("moving") and not agent.get("mining"):
                        return

            # Try clear stands beside the trunk (resource reach ≈2.7).
            stand_offsets = (
                (-2.0, 0.0),
                (2.0, 0.0),
                (0.0, -2.0),
                (0.0, 2.0),
                (-1.5, -1.5),
                (1.5, 1.5),
                (-1.0, 0.0),
                (1.0, 0.0),
            )
            mined = None
            last_err = None
            for dx, dy in stand_offsets:
                stand_x, stand_y = tx + dx, ty + dy
                move = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": stand_x, "y": stand_y}},
                )["result"]
                if move.get("isError"):
                    last_err = move["content"][0]["text"]
                    continue
                _wait_idle()
                mine = session.request(
                    "tools/call",
                    {
                        "name": "mine",
                        "arguments": {"x": tx, "y": ty, "name": tname},
                    },
                )["result"]
                if mine.get("isError"):
                    last_err = mine["content"][0]["text"]
                    if "out of range" in last_err or "no resource" in last_err:
                        continue
                    self.fail(f"dense mine failed: {last_err}")
                mined = json.loads(mine["content"][0]["text"])
                break

            self.assertIsNotNone(
                mined,
                f"could not start dense mine on {tname}@{tx},{ty}: {last_err}",
            )
            assert mined is not None
            self.assertTrue(mined.get("ok"), mined)
            self.assertIn(mined.get("status"), {"mining", "moving"})

            settled = False
            for _ in range(40):
                time.sleep(_poll(0.5))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                if st.get("isError"):
                    continue
                agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not agent.get("mining") and not agent.get("moving"):
                    settled = True
                    break
            self.assertTrue(settled, "dense tree mine job did not settle")

            after_obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": tx,
                        "y": ty,
                        "radius": 1.5,
                        "name": tname,
                        "limit": 10,
                    },
                },
            )["result"]
            self.assertFalse(after_obs.get("isError"), after_obs)
            after_ents = json.loads(after_obs["content"][0]["text"]).get("entities") or []
            living = [
                e
                for e in after_ents
                if e.get("name") == tname and "stump" not in str(e.get("name") or "")
            ]
            self.assertEqual(
                living, [], f"living {tname} still present after dense mine"
            )

            inv_after = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_after.get("isError"), inv_after)
            after_main = json.loads(inv_after["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            wood_after = _inv_count(after_main, "wood")
            self.assertGreater(
                wood_after, wood_before, "dense tree mine should gain wood"
            )
            print(
                f"[live] #632 dense mine felled {tname}@{tx},{ty} "
                f"wood {wood_before}→{wood_after}"
            )
        finally:
            session.close()

    def test_mine_craft_place_smoke(self) -> None:
        """observe_counts + observe → optional move → mine + get_state; craft; place."""
        import time

        sys.path.insert(0, str(ROOT / "world-state"))
        from collect import collect_observe  # type: ignore
        from find import nearest_resource  # type: ignore

        session = self._shared
        try:
            session.initialize()
            counts_result = session.request(
                "tools/call",
                {"name": "observe_counts", "arguments": {"x": 0, "y": 0, "radius": 64}},
            )["result"]
            self.assertFalse(
                counts_result.get("isError", False), f"observe_counts failed: {counts_result}"
            )
            counts_data = json.loads(counts_result["content"][0]["text"])
            self.assertTrue(counts_data["ok"])
            self.assertIn("matched", counts_data)
            self.assertIn("counts", counts_data)
            self.assertNotIn("entities", counts_data)
            self.assertNotIn("resources", counts_data)
            print(
                f"\n[live] observe_counts matched={counts_data.get('matched')} "
                f"status_keys={list((counts_data.get('status_counts') or {}).keys())[:5]}"
            )

            def fetch_page(args: dict) -> dict:
                reply = session.request("tools/call", {"name": "observe", "arguments": dict(args)})
                result = reply["result"]
                self.assertFalse(result.get("isError", False), f"observe failed: {result}")
                return json.loads(result["content"][0]["text"])

            # Small limit forces paging when the area is dense (#100
            # completeness); radius=32 keeps the page count bounded so the
            # paging loop stays cheap (#831 review: radius=64/limit=25 issued
            # ~70-80 sequential pages).
            typed = collect_observe(fetch_page, x=0, y=0, radius=32, limit=50)
            self.assertEqual(len(typed.entities), typed.matched)
            self.assertEqual(len(typed.resources), typed.resource_matched)
            print(
                f"[live] observe collected entities={typed.matched} "
                f"resources={typed.resource_matched}"
            )
            iron_only = fetch_page(
                {"x": 0, "y": 0, "radius": 64, "resource_name": "iron-ore", "limit": 100}
            )
            self.assertTrue(iron_only.get("ok"))
            for row in iron_only.get("resources") or []:
                self.assertEqual(row.get("name"), "iron-ore")
            # Ghost filter (map-tolerant): pages must only contain ghosts when requested.
            ghost_page = fetch_page({"x": 0, "y": 0, "radius": 64, "ghost": True, "limit": 50})
            self.assertTrue(ghost_page.get("ok"))
            for ent in ghost_page.get("entities") or []:
                self.assertTrue(ent.get("ghost"), f"non-ghost in ghost=true page: {ent}")
                self.assertIn("ghost_name", ent)

            mined_ok = False
            if typed.resources:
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
                            time.sleep(_poll(0.5))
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
                                inv_summary = agent.get("inventory")
                                print(
                                    f"[live] mine job settled "
                                    f"inv_summary={inv_summary}"
                                )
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
                {
                    "missing ingredients",
                    "unknown recipe",
                    "recipe locked",
                    "not hand-craftable",
                },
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
                # Far tile → out of range (#198); empty inventory → missing items.
                self.assertIn(
                    place_result["content"][0]["text"],
                    {"missing items", "out of range"},
                )
                print(f"[live] place correctly refused: {place_result['content'][0]['text']}")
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

    def test_mine_pile_under_machine_cover_reject(self) -> None:
        """#575: observe pile stack; covered pile → blocked by entity; pickup hatch.

        Seed-agnostic fixture (#767).
        """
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

            self.assertGreater(_insert_main_items("assembling-machine-1", 2), 0)

            assembler_pos = None
            for ox, oy in ((8.5, 0.5), (10.5, 2.5), (-8.5, 0.5), (0.5, 8.5)):
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": ox - 3.0, "y": oy}},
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
                        "arguments": {
                            "name": "assembling-machine-1",
                            "x": ox,
                            "y": oy,
                        },
                    },
                )["result"]
                if not place_a.get("isError", False):
                    obj = json.loads(place_a["content"][0]["text"])
                    assembler_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(
                        ("assembling-machine-1", assembler_pos[0], assembler_pos[1])
                    )
                    break

            if assembler_pos is None:
                self.skipTest("could not place assembling-machine-1 (map-tolerant)")

            ax, ay = assembler_pos
            # Inside AM1 collision (3×3 ≈ ±1.2): offset 0.8 from center.
            pile_x, pile_y = ax + 0.8, ay
            _fixture_item_on_ground(pile_x, pile_y, "automation-science-pack", 3)
            piles.append((pile_x, pile_y))

            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": pile_x - 2.0, "y": pile_y}},
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": pile_x,
                        "y": pile_y,
                        "radius": 4,
                        "name": "item-on-ground",
                        "limit": 20,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError"), obs)
            obs_obj = json.loads(obs["content"][0]["text"])
            pile_rows = [
                e
                for e in (obs_obj.get("entities") or [])
                if e.get("name") == "item-on-ground"
            ]
            self.assertTrue(pile_rows, obs_obj)
            stack = pile_rows[0].get("stack")
            self.assertIsInstance(stack, dict, pile_rows[0])
            self.assertEqual(stack.get("name"), "automation-science-pack")
            self.assertEqual(int(stack.get("count") or 0), 3)

            inv_before = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_before.get("isError"), inv_before)
            before_main = json.loads(inv_before["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            am_before = _inv_count(before_main, "assembling-machine-1")
            packs_before = _inv_count(before_main, "automation-science-pack")

            blocked = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": pile_x,
                        "y": pile_y,
                        "name": "item-on-ground",
                        "duration": 1,
                    },
                },
            )["result"]
            self.assertTrue(blocked.get("isError"), blocked)
            blocked_text = blocked["content"][0]["text"]
            self.assertIn("blocked by entity", blocked_text)
            self.assertIn("assembling-machine-1", blocked_text)
            self.assertEqual(
                _count_named_nearby("assembling-machine-1", ax, ay),
                1,
                "covering machine must remain after cover-reject",
            )

            inv_after = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            after_main = json.loads(inv_after["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            self.assertEqual(_inv_count(after_main, "assembling-machine-1"), am_before)
            self.assertEqual(
                _inv_count(after_main, "automation-science-pack"), packs_before
            )

            # Control: uncovered pile still mines.
            free_x, free_y = ax + 6.0, ay
            _fixture_item_on_ground(free_x, free_y, "iron-plate", 2)
            piles.append((free_x, free_y))
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": free_x - 1.5, "y": free_y}},
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break
            free_mine = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": free_x,
                        "y": free_y,
                        "name": "item-on-ground",
                        "duration": 2,
                    },
                },
            )["result"]
            self.assertFalse(free_mine.get("isError"), free_mine)
            free_obj = json.loads(free_mine["content"][0]["text"])
            self.assertTrue(free_obj.get("ok"))
            self.assertIn(free_obj.get("status"), {"mining", "moving"})
            for _ in range(20):
                time.sleep(_poll(0.4))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not agent.get("mining"):
                    break
            inv_free = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            free_main = json.loads(inv_free["content"][0]["text"])["inventories"][
                "main"
            ]["items"]
            self.assertGreaterEqual(
                _inv_count(free_main, "iron-plate"),
                _inv_count(before_main, "iron-plate") + 2,
            )

            # Control: intentional machine pickup via name=<building>.
            pickup = session.request(
                "tools/call",
                {
                    "name": "mine",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "duration": 3,
                    },
                },
            )["result"]
            self.assertFalse(pickup.get("isError"), pickup)
            pickup_obj = json.loads(pickup["content"][0]["text"])
            self.assertTrue(pickup_obj.get("ok"))
            self.assertIn(pickup_obj.get("status"), {"mining", "moving"})
            for _ in range(30):
                time.sleep(_poll(0.4))
                st = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                agent = json.loads(st["content"][0]["text"]).get("agent") or {}
                if not agent.get("mining"):
                    break
            self.assertEqual(
                _count_named_nearby("assembling-machine-1", ax, ay),
                0,
                "intentional name=<machine> pickup should remove the building",
            )
            # Remove from teardown list — already mined.
            placed[:] = [p for p in placed if p[0] != "assembling-machine-1"]
            print("[live] mine pile under machine cover-reject ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] cover-reject teardown warn: {exc}")
            for px, py in piles:
                try:
                    _destroy_nearby("item-on-ground", px, py)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] pile teardown warn: {exc}")
            session.close()

    def test_get_craft_queue_missing_empty_and_beyond_cap(self) -> None:
        """get_craft_queue: no spawn; empty []; full queue beyond get_state QUEUE_CAP (#106)."""
        _force_recreate_agent_character()
        session = self._shared
        try:
            session.initialize()

            # Missing character → isError; get_state still has no agent (no spawn).
            missing = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertTrue(missing.get("isError", False), missing)
            self.assertEqual(missing["content"][0]["text"], "no agent character")
            state0 = session.request("tools/call", {"name": "get_state", "arguments": {}})[
                "result"
            ]
            self.assertFalse(state0.get("isError", False))
            self.assertNotIn("agent", json.loads(state0["content"][0]["text"]))

            # Empty queue after create via move.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            empty = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertFalse(empty.get("isError", False), empty)
            empty_obj = json.loads(empty["content"][0]["text"])
            self.assertTrue(empty_obj["ok"])
            self.assertEqual(empty_obj["entries"], 0)
            self.assertEqual(empty_obj["items"], [])

            # Beyond QUEUE_CAP: insert plates (test fixture only), queue ≥30 crafts.
            # Alternate two default-enabled recipes (pipe is steam-power-locked on
            # 2.1 — #227): the engine merges consecutive identical crafts into one
            # counted entry, and fast crafts complete between MCP round-trips —
            # alternating + volume keeps >10 distinct entries even with drain
            # (#767 triage). #831 step-4 re-check: with the 0.2s/call RCON
            # stall gone, 30 crafts enqueue faster than the queue drains at
            # any clamped speed (entries 29–30 at 12×, 3 consecutive runs) —
            # the former _game_speed(1.0) wrap is no longer needed.
            _insert_iron_plates(400)
            recipes = ("iron-gear-wheel", "iron-chest")
            queued_set: set[str] = set()
            for i in range(30):
                recipe = recipes[i % len(recipes)]
                craft = session.request(
                    "tools/call",
                    {
                        "name": "craft",
                        "arguments": {"recipe": recipe, "count": 1},
                    },
                )["result"]
                self.assertFalse(
                    craft.get("isError", False),
                    f"craft {recipe} failed: {craft}",
                )
                queued_set.add(recipe)

            full = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertFalse(full.get("isError", False), full)
            full_obj = json.loads(full["content"][0]["text"])
            self.assertTrue(full_obj["ok"])
            entries = full_obj["entries"]
            items = full_obj["items"]
            self.assertGreater(entries, 10, full_obj)
            self.assertEqual(len(items), entries)
            indices = [row["index"] for row in items]
            self.assertEqual(len(indices), len(set(indices)))
            for row in items:
                self.assertIn(row["recipe"], queued_set)

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})[
                "result"
            ]
            self.assertFalse(state.get("isError", False))
            state_obj = json.loads(state["content"][0]["text"])
            snippet_items = state_obj["agent"]["crafting_queue"]["items"]
            self.assertLessEqual(len(snippet_items), 10)

            size = full_obj.get("size")
            print(
                f"[live] get_craft_queue entries={entries} size={size} "
                f"size_eq_entries={size == entries} snippet_items={len(snippet_items)}"
            )
        finally:
            try:
                _cancel_all_crafting()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] craft-queue teardown warn: {exc}")
            session.close()

    def test_craft_error_taxonomy_and_plates_only_pack(self) -> None:
        """#227: recipe locked / not hand-craftable / missing ingredients; plates-only pack."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)

            # Locked pack with direct ingredients present → recipe locked (not ingredients).
            _clear_character_main()
            _set_recipe_enabled("automation-science-pack", False)
            _insert_items({"iron-gear-wheel": 2, "copper-plate": 2, "iron-plate": 4})
            locked = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertTrue(locked.get("isError", False), locked)
            self.assertEqual(locked["content"][0]["text"], "recipe locked")

            # Optional early locked probe (iron-stick) — still recipe locked, not ingredients.
            _set_recipe_enabled("iron-stick", False)
            stick = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "iron-stick", "count": 1}},
            )["result"]
            self.assertTrue(stick.get("isError", False), stick)
            self.assertEqual(stick["content"][0]["text"], "recipe locked")

            # Smelting recipe name → not hand-craftable (category), never false ingredients.
            smelt = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "copper-plate", "count": 1}},
            )["result"]
            self.assertTrue(smelt.get("isError", False), smelt)
            self.assertEqual(smelt["content"][0]["text"], "not hand-craftable")

            # Enabled gear with empty ingredients → missing ingredients.
            _clear_character_main()
            _set_recipe_enabled("iron-gear-wheel", True)
            miss = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "iron-gear-wheel", "count": 1}},
            )["result"]
            self.assertTrue(miss.get("isError", False), miss)
            self.assertEqual(miss["content"][0]["text"], "missing ingredients")

            # Q3a: plates-only while pack locked → recipe locked; inventory stays plates-only.
            _clear_character_main()
            _set_recipe_enabled("automation-science-pack", False)
            _insert_items({"iron-plate": 10, "copper-plate": 5})
            q3a = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertTrue(q3a.get("isError", False), q3a)
            self.assertEqual(q3a["content"][0]["text"], "recipe locked")
            self.assertEqual(_main_item_count("iron-gear-wheel"), 0)
            self.assertEqual(_main_item_count("automation-science-pack"), 0)
            self.assertGreaterEqual(_main_item_count("iron-plate"), 10)
            self.assertGreaterEqual(_main_item_count("copper-plate"), 5)

            # Unlock pack (test-only) and craft from plates-only — engine intermediates (Q3b).
            _set_recipe_enabled("automation-science-pack", True)
            _set_recipe_enabled("iron-gear-wheel", True)
            before_iron = _main_item_count("iron-plate")
            before_copper = _main_item_count("copper-plate")
            pack_craft = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertFalse(
                pack_craft.get("isError", False),
                f"unlocked plates-only pack failed: {pack_craft}",
            )
            queued = json.loads(pack_craft["content"][0]["text"])
            self.assertTrue(queued["ok"])
            self.assertGreaterEqual(queued["queued"], 1)
            queue = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertFalse(queue.get("isError", False), queue)
            queue_obj = json.loads(queue["content"][0]["text"])
            recipes_seen = {row.get("recipe") for row in queue_obj.get("items") or []}
            print(
                f"[live] #227 plates-only queue entries={queue_obj.get('entries')} "
                f"recipes={sorted(recipes_seen)}"
            )
            # Wait for pack; accept gear prerequisite rows or final pack in inventory.
            got_pack = False
            for _ in range(120):
                time.sleep(_poll(0.5))
                if _main_item_count("automation-science-pack") >= 1:
                    got_pack = True
                    break
                q = session.request(
                    "tools/call", {"name": "get_craft_queue", "arguments": {}}
                )["result"]
                if not q.get("isError", False):
                    qo = json.loads(q["content"][0]["text"])
                    if int(qo.get("entries") or 0) == 0:
                        got_pack = _main_item_count("automation-science-pack") >= 1
                        break
            self.assertTrue(got_pack, "unlocked plates-only pack never appeared")
            self.assertLess(
                _main_item_count("iron-plate"),
                before_iron,
                "plates should decrease when intermediates/pack craft",
            )
            self.assertLessEqual(_main_item_count("copper-plate"), before_copper)
            print(
                f"[live] #227 pack ok iron={_main_item_count('iron-plate')} "
                f"copper={_main_item_count('copper-plate')} "
                f"pack={_main_item_count('automation-science-pack')}"
            )
        finally:
            try:
                _cancel_all_crafting()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] #227 craft teardown warn: {exc}")
            try:
                # Restore default-ish lock for pack so later tests match fresh-save expectations.
                _set_recipe_enabled("automation-science-pack", False)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] #227 recipe restore warn: {exc}")
            session.close()

    def test_craft_lab_credits_stats_and_unlocks_pack(self) -> None:
        """#235: MCP craft lab → production input count + automation-science-pack unlock."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        try:
            session.initialize()
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)

            # Fixture: unlock lab recipe via tech flags (not recipe-enable cheat for pack).
            # The 2.1 craft-item:lab research_trigger fires on the trigger tech
            # ``automation-science-pack`` itself; on a reused world (no re-seed
            # between slices) it may already be researched and the one-shot
            # cannot re-arm, so record the trigger state and only assert the
            # unlock when it was armed at start (#767/#768). Probe ``researched``
            # — 2.1 single-level techs report ``level == 1`` both before and
            # after research, so a level probe was unconditionally disarmed.
            trigger_armed = not _technology_researched("automation-science-pack")
            _set_technologies_researched(["steam-power", "electronics"], True)
            _set_recipe_enabled("automation-science-pack", False)
            self.assertFalse(
                _recipe_enabled("automation-science-pack"),
                "pack must start locked for this regression",
            )

            _clear_character_main()
            # Lab = 10 circuit + 10 gear + 4 belt.
            _insert_items(
                {
                    "electronic-circuit": 10,
                    "iron-gear-wheel": 10,
                    "transport-belt": 4,
                }
            )
            before_lab_stats = _item_production_input_count("lab")

            craft = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "lab", "count": 1}},
            )["result"]
            self.assertFalse(craft.get("isError", False), f"craft lab failed: {craft}")
            queued = json.loads(craft["content"][0]["text"])
            self.assertTrue(queued["ok"])
            self.assertGreaterEqual(queued["queued"], 1)

            got_lab = False
            for _ in range(180):
                time.sleep(_poll(0.5))
                if _main_item_count("lab") >= 1:
                    got_lab = True
                    break
                q = session.request(
                    "tools/call", {"name": "get_craft_queue", "arguments": {}}
                )["result"]
                if not q.get("isError", False):
                    qo = json.loads(q["content"][0]["text"])
                    if int(qo.get("entries") or 0) == 0:
                        got_lab = _main_item_count("lab") >= 1
                        break
            self.assertTrue(got_lab, "lab never appeared in inventory")

            # Give the craft-stats tick a moment after queue drain.
            time.sleep(_poll(0.5))
            after_lab_stats = _item_production_input_count("lab")
            self.assertGreaterEqual(
                after_lab_stats,
                before_lab_stats + 1,
                f"lab production input count did not rise: "
                f"before={before_lab_stats} after={after_lab_stats}",
            )
            if trigger_armed:
                print(
                    "[live] #235 trigger armed "
                    "(automation-science-pack unresearched); asserting unlock"
                )
                self.assertTrue(
                    _recipe_enabled("automation-science-pack"),
                    "automation-science-pack recipe should unlock after crafting lab",
                )
            else:
                # Reused world: the one-shot research_trigger already fired on
                # an earlier run and cannot re-arm (level is at minimum). The
                # unlock cannot be re-verified here; fixture-enable the recipe
                # so the plates-only pack craft below still exercises the
                # honest craft path (#767).
                _set_recipe_enabled("automation-science-pack", True)
                print(
                    "[live] #235 automation trigger already spent (reused "
                    "world); unlock not re-verified, recipe fixture-enabled"
                )

            # Plates-only pack craft without recipe-enable helper.
            _clear_character_main()
            _insert_items({"iron-plate": 10, "copper-plate": 5})
            pack_craft = session.request(
                "tools/call",
                {
                    "name": "craft",
                    "arguments": {"recipe": "automation-science-pack", "count": 1},
                },
            )["result"]
            self.assertFalse(
                pack_craft.get("isError", False),
                f"honest pack craft after lab unlock failed: {pack_craft}",
            )
            got_pack = False
            for _ in range(120):
                time.sleep(_poll(0.5))
                if _main_item_count("automation-science-pack") >= 1:
                    got_pack = True
                    break
                q = session.request(
                    "tools/call", {"name": "get_craft_queue", "arguments": {}}
                )["result"]
                if not q.get("isError", False):
                    qo = json.loads(q["content"][0]["text"])
                    if int(qo.get("entries") or 0) == 0:
                        got_pack = _main_item_count("automation-science-pack") >= 1
                        break
            self.assertTrue(got_pack, "pack never appeared after honest unlock")
            print(
                f"[live] #235 lab_stats={after_lab_stats} "
                f"pack={_main_item_count('automation-science-pack')}"
            )
        finally:
            try:
                _cancel_all_crafting()
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] #235 craft teardown warn: {exc}")
            try:
                _set_recipe_enabled("automation-science-pack", False)
            except Exception as exc:  # noqa: BLE001
                print(f"[live] #235 recipe restore warn: {exc}")
            session.close()

    def test_machine_inventory_insert_take_read(self) -> None:
        """Fuel drill + furnace fuel/input; take output; FoW get / write reach (#135/#559)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []

        def _stand_beside(x: float, y: float) -> None:
            """Teleport off any 2x2 footprint at (x, y), within reach of it."""
            self.assertTrue(
                _teleport_agent_near(x + 4, y, radius=2), "no agent to move"
            )

        try:
            session.initialize()

            # Read with no character must not spawn (#559: get is FoW-only, not char-gated).
            missing = session.request(
                "tools/call",
                {"name": "get_entity_inventory", "arguments": {"x": 0, "y": 0}},
            )["result"]
            self.assertTrue(missing.get("isError", False), missing)
            self.assertIn(
                missing["content"][0]["text"],
                ("no entity", "uncharted"),
            )
            self.assertNotEqual(missing["content"][0]["text"], "no agent character")
            self.assertTrue(_agent_unit_still_nil(), "get_entity_inventory must not spawn")

            # Order-independent start (#767): home before the fixed-offset
            # furnace/drill placements below.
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

            # Ensure fuel + ore in main for insert path (starters may lack coal/ore).
            self.assertGreater(_insert_main_items("coal", 20), 0)
            self.assertGreater(_insert_main_items("iron-ore", 10), 0)
            # A recreated body holds no starters (granted once per save).
            self.assertGreater(_insert_main_items("stone-furnace", 1), 0)
            self.assertGreater(_insert_main_items("burner-mining-drill", 1), 0)

            furnace_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_f = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                    },
                )["result"]
                if not place_f.get("isError", False):
                    obj = json.loads(place_f["content"][0]["text"])
                    furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("stone-furnace", *furnace_pos))
                    break
            self.assertIsNotNone(furnace_pos, "could not place stone-furnace")

            # A drill only places on ore (#732), so go to the nearest patch.
            ore = _nearest_placeable_ore()
            self.assertIsNotNone(ore, "no placeable ore within 48 tiles")
            _stand_beside(*ore)
            place_d = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {
                        "name": "burner-mining-drill",
                        "x": ore[0],
                        "y": ore[1],
                    },
                },
            )["result"]
            self.assertFalse(place_d.get("isError", False), place_d)
            obj = json.loads(place_d["content"][0]["text"])
            drill_pos = (obj["position"]["x"], obj["position"]["y"])
            placed.append(("burner-mining-drill", *drill_pos))

            fx, fy = furnace_pos
            dx, dy = drill_pos

            # Smelting or burning at the suite's boosted speed would change
            # the counts asserted below.
            _disable_by_script("stone-furnace", fx, fy)
            _disable_by_script("burner-mining-drill", dx, dy)

            _stand_beside(fx, fy)

            ins_fuel = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 5,
                    },
                },
            )["result"]
            self.assertFalse(ins_fuel.get("isError", False), ins_fuel)
            fuel_obj = json.loads(ins_fuel["content"][0]["text"])
            self.assertEqual(fuel_obj["inventory"], "fuel")
            self.assertEqual(fuel_obj["item"], "coal")
            self.assertEqual(fuel_obj["count"], 5)
            # #810: insert/take no longer echo agent_inventory.
            self.assertNotIn("agent_inventory", fuel_obj)

            ins_ore = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-ore",
                        "inventory": "input",
                        "count": 3,
                    },
                },
            )["result"]
            self.assertFalse(ins_ore.get("isError", False), ins_ore)

            read_f = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": fx, "y": fy, "name": "stone-furnace"},
                },
            )["result"]
            self.assertFalse(read_f.get("isError", False), read_f)
            read_obj = json.loads(read_f["content"][0]["text"])
            self.assertIn("fuel", read_obj["inventories"])
            self.assertIn("input", read_obj["inventories"])
            self.assertIn("output", read_obj["inventories"])
            # 2.1.28: an empty module inventory, not an absent one.
            self.assertEqual(read_obj["inventories"]["module"]["slots"], 0)
            self.assertGreaterEqual(
                _inv_count(read_obj["inventories"]["fuel"]["items"], "coal"), 5
            )
            self.assertGreaterEqual(
                _inv_count(read_obj["inventories"]["input"]["items"], "iron-ore"), 3
            )

            _fixture_entity_output("stone-furnace", fx, fy, "iron-plate", 2)
            take_plates = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-plate",
                        "inventory": "output",
                        "count": 2,
                    },
                },
            )["result"]
            self.assertFalse(take_plates.get("isError", False), take_plates)
            take_obj = json.loads(take_plates["content"][0]["text"])
            self.assertEqual(take_obj["count"], 2)
            self.assertEqual(take_obj["inventory"], "output")

            # #523: omit count → take all available plates in output.
            _fixture_entity_output("stone-furnace", fx, fy, "iron-plate", 3)
            take_all = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-plate",
                        "inventory": "output",
                    },
                },
            )["result"]
            self.assertFalse(take_all.get("isError", False), take_all)
            take_all_obj = json.loads(take_all["content"][0]["text"])
            self.assertEqual(take_all_obj["count"], 3)
            self.assertEqual(take_all_obj["inventory"], "output")

            # #528: omit count → insert all held coal into furnace fuel.
            held_coal = _main_item_count("coal")
            if held_coal < 2:
                self.assertGreater(_insert_main_items("coal", 4), 0)
                held_coal = _main_item_count("coal")
            self.assertGreaterEqual(held_coal, 2)
            ins_all = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                    },
                },
            )["result"]
            self.assertFalse(ins_all.get("isError", False), ins_all)
            ins_all_obj = json.loads(ins_all["content"][0]["text"])
            self.assertEqual(ins_all_obj["count"], held_coal)
            self.assertEqual(ins_all_obj["inventory"], "fuel")
            self.assertEqual(ins_all_obj["item"], "coal")
            self.assertEqual(_main_item_count("coal"), 0)
            # Re-seed coal for the drill fuel path below.
            self.assertGreater(_insert_main_items("coal", 10), 0)

            # Drill fuel + no input inventory.
            _stand_beside(dx, dy)

            ins_drill = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 3,
                    },
                },
            )["result"]
            self.assertFalse(ins_drill.get("isError", False), ins_drill)

            no_input = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "iron-ore",
                        "inventory": "input",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_input.get("isError", False), no_input)
            self.assertEqual(no_input["content"][0]["text"], "no inventory")

            no_output = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": dx,
                        "y": dy,
                        "name": "burner-mining-drill",
                        "item": "iron-ore",
                        "inventory": "output",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_output.get("isError", False), no_output)
            # 2.1.28 returns the fuel slot as the drill's output (#267).
            self.assertIn(
                no_output["content"][0]["text"], ("no inventory", "missing items")
            )

            read_d = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": dx, "y": dy, "name": "burner-mining-drill"},
                },
            )["result"]
            self.assertFalse(read_d.get("isError", False), read_d)
            drill_inv = json.loads(read_d["content"][0]["text"])["inventories"]
            self.assertIn("fuel", drill_inv)
            if "output" in drill_inv:
                self.assertEqual(drill_inv["output"], drill_inv["fuel"])
            self.assertNotIn("input", drill_inv)
            self.assertEqual(drill_inv["module"]["slots"], 0)
            # Electric-drill modules must not appear as input (#195); type-gate is
            # offline-asserted in entity_inventory.lua (CRAFTER_INV_TYPES).

            # Empty far aim → no entity (not out of range on get).
            far_empty = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": fx + 80, "y": fy + 80, "name": "stone-furnace"},
                },
            )["result"]
            self.assertTrue(far_empty.get("isError", False), far_empty)
            self.assertIn(
                far_empty["content"][0]["text"], ("no entity", "uncharted")
            )
            self.assertNotEqual(far_empty["content"][0]["text"], "out of range")

            # #559: beyond reach, still in vision; get ok, insert/take out of range.
            self.assertTrue(
                _teleport_agent_near(fx + 14, fy + 14, radius=2),
                "no agent to move",
            )
            far_get = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": fx, "y": fy, "name": "stone-furnace"},
                },
            )["result"]
            self.assertFalse(far_get.get("isError", False), far_get)
            far_get_obj = json.loads(far_get["content"][0]["text"])
            self.assertIn("fuel", far_get_obj["inventories"])
            oor = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(oor.get("isError", False), oor)
            self.assertEqual(oor["content"][0]["text"], "out of range")
            oor_take = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(oor_take.get("isError", False), oor_take)
            self.assertEqual(oor_take["content"][0]["text"], "out of range")

            # Uncharted FoW entity → uncharted (no inventory leak).
            fog_x, fog_y = 2400.5, 2400.5
            fog_cx, fog_cy = int(fog_x // 32), int(fog_y // 32)
            fog_lua = (
                f"local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local f=game.forces['player'];"
                f"s.request_to_generate_chunks({{x={fog_x},y={fog_y}}}, 1);"
                f"s.force_generate_chunk_requests();"
                f"for _,e in pairs(s.find_entities_filtered{{name='stone-furnace',"
                f"position={{x={fog_x},y={fog_y}}},radius=2}}) do "
                f"if e.valid then e.destroy() end end;"
                f"local e=s.create_entity{{name='stone-furnace',"
                f"position={{x={fog_x},y={fog_y}}},force=f,raise_built=false}};"
                f"rcon.print(e and e.valid and 'ok' or 'fail')"
            )
            fog_out = _rcon_exec(f"/silent-command {fog_lua}")
            self.assertIn("ok", fog_out, fog_out)
            placed.append(("stone-furnace", fog_x, fog_y))
            fog_get = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {
                        "x": fog_x,
                        "y": fog_y,
                        "name": "stone-furnace",
                    },
                },
            )["result"]
            self.assertTrue(fog_get.get("isError", False), fog_get)
            self.assertEqual(fog_get["content"][0]["text"], "uncharted")

            # #66: charted-but-fogged (outside 5x5 live window) → not visible.
            mark_fog = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=true;"
                "rcon.print('marked')"
            )
            if "marked" in mark_fog:
                charted_get = session.request(
                    "tools/call",
                    {
                        "name": "get_entity_inventory",
                        "arguments": {
                            "x": fog_x,
                            "y": fog_y,
                            "name": "stone-furnace",
                        },
                    },
                )["result"]
                self.assertTrue(charted_get.get("isError", False), charted_get)
                self.assertEqual(
                    charted_get["content"][0]["text"], "not visible"
                )
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=nil "
                    "end; rcon.print('cleared')"
                )

            # Cross-surface charted-but-not-visible get → not visible (#66).
            cross_name = "factogent-559-cross"
            cross_lua = (
                f"local name='{cross_name}';"
                "local s=game.surfaces[name];"
                "if not s then s=game.create_surface(name) end;"
                "local f=game.forces['player'];"
                "s.request_to_generate_chunks({x=0,y=0}, 1);"
                "s.force_generate_chunk_requests();"
                "for _,e in pairs(s.find_entities_filtered{name='stone-furnace',"
                "position={x=0.5,y=0.5},radius=2}) do "
                "if e.valid then e.destroy() end end;"
                "local e=s.create_entity{name='stone-furnace',"
                "position={x=0.5,y=0.5},force=f,raise_built=false};"
                "rcon.print(helpers.table_to_json({"
                "ok=e and e.valid and true or false, surface=s.name}))"
            )
            cross_raw = _rcon_exec(f"/silent-command {cross_lua}").strip()
            try:
                cross_info = json.loads(cross_raw) if cross_raw else {}
            except json.JSONDecodeError:
                cross_info = {}
            if cross_info.get("ok"):
                mark = _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                    f"storage.agent_explored_chunks['{cross_name}:0:0']=true;"
                    "rcon.print('marked')"
                )
                if "marked" in mark:
                    cross_get = session.request(
                        "tools/call",
                        {
                            "name": "get_entity_inventory",
                            "arguments": {
                                "x": 0.5,
                                "y": 0.5,
                                "name": "stone-furnace",
                                "surface": cross_name,
                            },
                        },
                    )["result"]
                    self.assertTrue(cross_get.get("isError", False), cross_get)
                    self.assertEqual(
                        cross_get["content"][0]["text"], "not visible"
                    )
                    cross_ins = session.request(
                        "tools/call",
                        {
                            "name": "insert",
                            "arguments": {
                                "x": 0.5,
                                "y": 0.5,
                                "name": "stone-furnace",
                                "item": "coal",
                                "inventory": "fuel",
                                "count": 1,
                                "surface": cross_name,
                            },
                        },
                    )["result"]
                    self.assertTrue(cross_ins.get("isError", False), cross_ins)
                    self.assertIn(
                        cross_ins["content"][0]["text"],
                        ("out of range", "no agent character"),
                    )
                    print("[live] cross-surface fogged get -> not visible; write denied")
                else:
                    print(
                        "[live] cross-surface: could not mark mod explored "
                        f"(mark={mark!r}); skip get assert"
                    )
                try:
                    _rcon_exec(
                        f"/silent-command local s=game.surfaces['{cross_name}'];"
                        "if s then for _,e in pairs(s.find_entities_filtered{"
                        "name='stone-furnace'}) do if e.valid then e.destroy() end end end;"
                        "rcon.print('ok')"
                    )
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] cross-surface teardown warn: {exc}")
            else:
                print(f"[live] cross-surface fixture skip ({cross_raw!r})")

            print(
                f"[live] machine inventory furnace={furnace_pos} drill={drill_pos} "
                "far-get/oor-write/uncharted/not-visible ok"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_write_aim_matches_get_entity(self) -> None:
        """Unnamed insert/take/set_recipe/get_entity_inventory aims.

        #770 vetoes, and #965: an aim on a building's tiles is that building.
        Each row builds a layout on an empty pad and aims without ``name``.
        A row with a blocker must fail naming it and move nothing, then work
        with ``name`` set to the machine. ``get_entity`` must return what the
        write used or named.
        """
        chest = ("wooden-chest", 0.5, 0.5)
        drill = ("burner-mining-drill", 1, 1)
        asm = ("assembling-machine-1", 0.5, 0.5)
        ore = [
            ("iron-ore", x + 0.5, y + 0.5)
            for x in range(-2, 3) for y in range(-2, 3)
        ]
        ore_west = [("iron-ore", -0.5, y + 0.5) for y in range(-2, 3)]
        # Inserter centre, and the assembler tile it is exactly as near to.
        sides = {
            "north": ((0.5, -1.5), (0.5, -0.5)),
            "south": ((0.5, 2.5), (0.5, 1.5)),
            "west": ((-1.5, 0.5), (-0.5, 0.5)),
            "east": ((2.5, 0.5), (1.5, 0.5)),
        }
        centre, corners = (0.5, 0.5), [(0, 0), (1, 1)]
        belt, pile = "transport-belt", "item-on-ground"
        # Chest diagonal to a 3x3 machine, and the machine tile beside it.
        side_chest, tile = ("wooden-chest", 2.5, 1.5), (1.5, 1.5)
        big_drill = ("electric-mining-drill", 0.5, 0.5)
        corner = [
            ("wooden-chest", 0.5, 1.5), ("inserter", 1.5, 0.5),
            ("lab", 2.5, 2.5),
        ]
        train = ("locomotive", 1, 1)
        rails = [("straight-rail", 1, y) for y in range(-3, 6, 2)]
        # (label, layout, machine, aims, expected blocker or None)
        rows = [
            ("chest on ore", [*ore, chest], chest, [centre, *corners], None),
            ("ore west", [*ore_west, chest], chest, [centre, *corners], None),
            (
                "drill on ore", [*ore, drill], drill,
                [(1, 1), (0.5, 0.5), (0, 0)], None,
            ),
            (
                "assembler on ore", [*ore, asm], asm,
                [centre, (1.5, 0.5), (1.5, 1.5)], None,
            ),
            (
                "belt north-west", [(belt, -0.5, -0.5), chest], chest,
                [(0, 0)], None,
            ),
            ("belt east", [(belt, 1.5, 0.5), chest], chest, [(1, 0)], belt),
            (
                "ore beside", [("iron-ore", 1.5, 0.5), chest], chest,
                [(1.5, 0.5)], "iron-ore",
            ),
            (
                "tree beside", [("tree-01", 1.5, 0.5), chest], chest,
                [(1.5, 0.5)], "tree-01",
            ),
            # The second aim is a tie on the chest's own tile: piles win it.
            (
                "pile beside", [(pile, 0.5, -0.5), chest], chest,
                [(0.5, -0.5), (0.5, 0)], pile,
            ),
            (
                "pile under assembler", [(pile, 1.5, 1.5), asm], asm,
                [(1.5, 1.5)], pile,
            ),
            # #965: a nearer neighbour does not take the aim.
            (
                "assembler, chest", [asm, side_chest], asm,
                [tile, (1.9, 1.9)], None,
            ),
            (
                "chest beside assembler", [asm, side_chest], side_chest,
                [(2.5, 1.5), (2.1, 1.5), (2, 1.5)], None,
            ),
            (
                "assembler, pole", [asm, ("small-electric-pole", 2.5, 1.5)],
                asm, [tile], None,
            ),
            (
                "assembler, belt", [asm, (belt, 2.5, 0.5)], asm,
                [(1.6, 0.5)], None,
            ),
            (
                "electric drill, chest", [big_drill, side_chest], side_chest,
                [tile], big_drill[0],
            ),
            (
                "electric drill on ore, chest",
                [*ore, big_drill, side_chest], side_chest,
                [tile], big_drill[0],
            ),
            (
                "two assemblers", [asm, (asm[0], 3.5, 2.5)], asm,
                [(1.9, 1.9)], None,
            ),
            (
                "assembler, chest, pile",
                [asm, side_chest, (pile, 0.4, 1.5)], asm, [tile], pile,
            ),
            # Diagonal tie at (1, 1): the lab owns the tile, not the chest.
            ("corner, chest first", corner, corner[0], [(1, 1)], "inserter"),
            (
                "corner, inserter first", [corner[1], corner[0], corner[2]],
                corner[0], [(1, 1)], "inserter",
            ),
            (
                "assembler, chest, ore",
                [asm, side_chest, ("iron-ore", 1.5, 1.5)], asm, [tile], None,
            ),
            (
                "assembler, chest, tree",
                [asm, side_chest, ("tree-01", 2.1, 2.3)], asm,
                [(1.9, 1.9)], None,
            ),
            (
                "assembler ghost, chest", [(*asm, "ghost"), side_chest],
                side_chest, [tile], "entity-ghost",
            ),
            (
                "enemy assembler, chest", [(*asm, "enemy"), side_chest],
                side_chest, [tile], "wrong force",
            ),
            (
                "assembler, stump", [asm, ("tree-01-stump", 1.4, 1.4)], asm,
                [tile], None,
            ),
            # What still wins: entities off the building grid, when nearer.
            (
                "assembler, car", [asm, ("car", 2.5, 1.5)],
                ("car", 2.5, 1.5), [tile], None,
            ),
            (
                "assembler, rock", [asm, ("big-rock", 2.5, 1.5)], asm,
                [tile], "big-rock",
            ),
            (
                "assembler, land mine", [asm, ("land-mine", 2.5, 1.5)], asm,
                [tile], "land-mine",
            ),
            # Its ghost is off the grid too, though entity-ghost is not.
            (
                "assembler, land mine ghost",
                [asm, ("land-mine", 2.5, 1.5, "ghost")], asm,
                [tile], "entity-ghost",
            ),
            (
                "locomotive ghost, chest",
                [(*train, "ghost"), ("wooden-chest", -0.5, 2.5)],
                ("wooden-chest", -0.5, 2.5), [(0.5, 2.5)], None,
            ),
            # Exact tie with its own rail: the machine rule keeps the train.
            (
                "locomotive", [*rails, train], train,
                [(1, 1), (1.4, 1.6)], None,
            ),
            ("chest alone", [chest], chest, [(1.5, 0.5), (1.4, 1.4)], None),
        ]
        for order in (1, -1):
            layout = [("burner-inserter", -1.5, 0.5), asm][::order]
            label = f"burner inserter order {order}"
            rows.append((label, layout, asm, [(-0.5, 0.5)], None))
            layout = [drill, (belt, 2.5, 2.5)][::order]
            label = f"burner drill edge order {order}"
            rows.append((label, layout, drill, [(2, 1.5)], None))
        for side, (at, near) in sides.items():
            for order in (1, -1):
                layout = [("inserter", *at), asm][::order]
                label = f"inserter {side} order {order}"
                rows.append((label, layout, asm, [near], None))
                rows.append((label, layout, asm, [at], "inserter"))

        # machine -> (item, inventory key)
        slots = {
            "wooden-chest": ("iron-plate", "output"),
            "burner-mining-drill": ("coal", "fuel"),
            "assembling-machine-1": ("iron-plate", "input"),
            "car": ("coal", "fuel"),
            "locomotive": ("coal", "fuel"),
        }
        half = 6
        _force_recreate_agent_character()
        session = self._shared
        session.initialize()

        def call(tool: str, x: float, y: float, **kw: object) -> tuple:
            res = session.request(
                "tools/call",
                {"name": tool, "arguments": {"x": x, "y": y, **kw}},
            )["result"]
            text = res["content"][0]["text"]
            if res.get("isError", False):
                return text, None
            return None, json.loads(text)

        # Any write recreates the body (reads never spawn, #105).
        call("take", 0, 0, item="coal", inventory="fuel")
        pad = _find_clear_pad(half)
        self.assertIsNotNone(pad, "no clear pad within 64 tiles")
        px, py = pad
        far_belt = (2400.5, 2400.5)
        explore = "storage.agent_explored_chunks['nauvis:75:75']"
        _set_recipe_enabled("iron-gear-wheel", True)
        self.assertTrue(_teleport_agent_near(px - 5, py - 5, radius=1))
        _insert_items({"iron-plate": 400, "coal": 200})

        ran = 0
        try:
            for label, layout, machine, aims, blocker in rows:
                name, mx, my = machine
                item, key = slots[name]
                at = (px + mx, py + my)

                def state() -> tuple:
                    """(recipe, items in the machine, items in main)."""
                    err, body = call("get_entity", *at, name=name)
                    self.assertIsNone(err, label)
                    return (
                        body.get("recipe"),
                        _rcon_entity_inv_count(name, *at, key, item),
                        _main_item_count(item),
                    )

                for aim in aims:
                    with self.subTest(layout=label, aim=aim):
                        _fixture_pad(px, py, half, layout)
                        ax, ay = px + aim[0], py + aim[1]
                        err, body = call("get_entity", *at, name=name)
                        self.assertIsNone(err)
                        unit = body["unit_number"]
                        stack = {"item": item, "inventory": key}
                        # (tool, args, change in machine, change in main)
                        steps = [
                            ("insert", {**stack, "count": 5}, 5, -5),
                            ("take", {**stack, "count": 2}, -2, 2),
                            ("get_entity_inventory", {}, 0, 0),
                        ]
                        if name == asm[0]:
                            recipe = {"recipe": "iron-gear-wheel"}
                            steps.insert(0, ("set_recipe", recipe, 0, 0))

                        want_err = f"no entity (nearest: {blocker})"
                        if blocker == "wrong force":
                            want_err = blocker
                        for tool, args, d_machine, d_main in steps:
                            before = state()
                            if blocker:
                                err, _ = call(tool, ax, ay, **args)
                                self.assertEqual(err, want_err, tool)
                                self.assertEqual(state(), before, tool)
                                args = {**args, "name": name}
                            err, body = call(tool, ax, ay, **args)
                            self.assertIsNone(err, tool)
                            self.assertEqual(
                                (body["name"], body["unit_number"]),
                                (name, unit), tool,
                            )
                            after = state()
                            self.assertEqual(
                                after[1:],
                                (before[1] + d_machine, before[2] + d_main),
                                tool,
                            )
                            want = args.get("recipe", before[0])
                            self.assertEqual(after[0], want, tool)
                            if tool == "get_entity_inventory":
                                items = body["inventories"][key]["items"]
                                self.assertEqual(_inv_count(items, item), 3)
                        if not blocker:
                            for tool in ("get_entity", "get_entity_inventory"):
                                for args in ({}, {"name": name}):
                                    err, body = call(tool, ax, ay, **args)
                                    self.assertIsNone(err, tool)
                                    self.assertEqual(
                                        body.get("unit_number"), unit, tool
                                    )
                        elif blocker not in (pile, "iron-ore", "tree-01"):
                            # get_entity skips piles, ore and trees.
                            err, body = call("get_entity", ax, ay)
                            self.assertIsNone(err)
                            want = blocker
                            if blocker == "wrong force":
                                want = layout[0][0]
                            self.assertEqual(body["name"], want)
                        if pile in [spec[0] for spec in layout]:
                            self.assertEqual(
                                _count_named_nearby(pile, px, py, 4), 1
                            )
                        ran += 1
            self.assertEqual(ran, sum(len(row[3]) for row in rows))

            # A blocker outside live vision must not be named (fog gate).
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'];"
                "s.request_to_generate_chunks({%s,%s},1);"
                "s.force_generate_chunk_requests()" % far_belt
            )
            _fixture_pad(*far_belt, 1, [(belt, 0, 0)])
            for tier, explored in (("uncharted", "nil"), ("charted", "true")):
                marked = _rcon_exec(
                    f"/silent-command __factogent-api__ {explore}={explored};"
                    "rcon.print('marked')"
                )
                self.assertIn("marked", marked)
                for tool, args in (
                    ("insert", {"item": "coal", "inventory": "fuel"}),
                    ("take", {"item": "coal", "inventory": "fuel"}),
                    ("set_recipe", {"recipe": "iron-gear-wheel"}),
                    ("get_entity_inventory", {}),
                ):
                    with self.subTest(layout=f"{tier} belt", tool=tool):
                        err, _ = call(tool, *far_belt, **args)
                        want = (
                            "uncharted" if tier == "uncharted" else "no entity"
                        )
                        self.assertEqual(err, want)
            print(f"[live] write aim: {ran} aims on pad {pad}, fog ok")
        finally:
            _fixture_pad(px, py, half, [])
            _destroy_nearby(belt, *far_belt)
            _rcon_exec(f"/silent-command __factogent-api__ {explore}=nil")
            _clear_character_main()
            _teleport_agent_to_spawn()

    def test_uncharted_aim_hides_machines(self) -> None:
        """#966: uncharted aims fail closed before lookup / wrong force.

        Empty, player-force, and enemy-force aims in an uncharted chunk
        all return ``uncharted`` on insert / take / set_recipe /
        get_entity_inventory (and get_entity). A charted aim whose
        enemy chest centre sits in an uncharted neighbour also returns
        ``uncharted``, not ``wrong force``. Fixtures use RCON
        ``create_entity``; no inventory transfer on the fog rows.
        """
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        explore_keys: list[str] = []
        session.initialize()

        def call(tool: str, x: float, y: float, **kw: object) -> tuple:
            res = session.request(
                "tools/call",
                {"name": tool, "arguments": {"x": x, "y": y, **kw}},
            )["result"]
            text = res["content"][0]["text"]
            if res.get("isError", False):
                return text, None
            return None, json.loads(text)

        def generate(x: float, y: float, radius: int = 1) -> None:
            out = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis']"
                " or game.surfaces[1];"
                f"s.request_to_generate_chunks({{x={x},y={y}}}, {radius});"
                "s.force_generate_chunk_requests();"
                "rcon.print('ok')"
            )
            self.assertIn("ok", out, out)

        def place(
            name: str, x: float, y: float, force: str = "player"
        ) -> None:
            lua = (
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                f"local f=game.forces['{force}'];"
                "for _,e in pairs(s.find_entities_filtered{"
                f"position={{x={x},y={y}}},radius=2}}) do "
                "if e.valid and e.name~='character' and e.type~='tree' "
                "and e.type~='resource' then e.destroy() end end;"
                f"local e=s.create_entity{{name='{name}',"
                f"position={{x={x},y={y}}},force=f,raise_built=false}};"
                "rcon.print(e and e.valid and 'ok' or 'fail')"
            )
            out = _rcon_exec("/silent-command " + lua)
            self.assertIn("ok", out, (name, x, y, force, out))
            placed.append((name, x, y))

        def mark(cx: int, cy: int, on: bool) -> None:
            key = f"nauvis:{cx}:{cy}"
            if on:
                explore_keys.append(key)
                lua = (
                    "__factogent-api__ "
                    "storage.agent_explored_chunks="
                    "storage.agent_explored_chunks or {};"
                    f"storage.agent_explored_chunks['{key}']=true;"
                    "rcon.print('marked')"
                )
            else:
                lua = (
                    "__factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['{key}']=nil end;"
                    "rcon.print('cleared')"
                )
            out = _rcon_exec("/silent-command " + lua)
            self.assertTrue(
                "marked" in out or "cleared" in out, out
            )

        tools = (
            ("insert", {"item": "coal", "inventory": "fuel"}),
            ("take", {"item": "coal", "inventory": "fuel"}),
            ("set_recipe", {"recipe": "iron-gear-wheel"}),
            ("get_entity_inventory", {}),
            ("get_entity", {}),
        )

        # Writes recreate the body; reads never spawn.
        call("take", 0, 0, item="coal", inventory="fuel")
        _set_recipe_enabled("iron-gear-wheel", True)
        _insert_items({"iron-plate": 20, "coal": 20})

        un_empty = (2920.5, 2920.5)
        un_player = (2924.5, 2920.5)
        un_enemy = (2928.5, 2920.5)
        try:
            generate(*un_empty, 2)
            place("stone-furnace", *un_player)
            place("wooden-chest", *un_enemy, force="enemy")

            for label, aim in (
                ("empty", un_empty),
                ("player-force", un_player),
                ("enemy-force", un_enemy),
            ):
                for tool, args in tools:
                    with self.subTest(aim=label, tool=tool):
                        err, _ = call(tool, *aim, **args)
                        self.assertEqual(err, "uncharted", (label, tool, err))

            # Chunk-edge: charted aim, enemy chest centre in uncharted
            # neighbour, within MINE_RADIUS (1).
            edge_aim = (3199.25, 3200.5)
            edge_chest = (3200.2, 3200.5)
            generate(edge_aim[0], edge_aim[1], 2)
            generate(edge_chest[0], edge_chest[1], 1)
            place("wooden-chest", *edge_chest, force="enemy")
            aim_cx = int(edge_aim[0] // 32)
            aim_cy = int(edge_aim[1] // 32)
            chest_cx = int(edge_chest[0] // 32)
            self.assertEqual(chest_cx, aim_cx + 1)
            self.assertEqual(int(edge_chest[1] // 32), aim_cy)
            mark(aim_cx, aim_cy, True)
            for tool, args in tools:
                with self.subTest(aim="chunk-edge", tool=tool):
                    err, _ = call(tool, *edge_aim, **args)
                    self.assertEqual(err, "uncharted", (tool, err))

            # Regression: visible in-reach writes/reads still succeed.
            _teleport_agent_to_spawn()
            vis_furnace = (4.5, 4.5)
            vis_asm = (8.5, 4.5)
            generate(*vis_furnace, 1)
            place("stone-furnace", *vis_furnace)
            place("assembling-machine-1", *vis_asm)
            self.assertTrue(_teleport_agent_near(*vis_furnace, radius=2))
            err, body = call(
                "insert", *vis_furnace,
                item="coal", inventory="fuel", count=2,
            )
            self.assertIsNone(err, err)
            self.assertEqual(body["count"], 2)
            err, body = call(
                "take", *vis_furnace,
                item="coal", inventory="fuel", count=1,
            )
            self.assertIsNone(err, err)
            err, body = call("get_entity_inventory", *vis_furnace)
            self.assertIsNone(err, err)
            self.assertIn("fuel", body["inventories"])
            err, body = call(
                "set_recipe", *vis_asm, recipe="iron-gear-wheel"
            )
            self.assertIsNone(err, err)
            self.assertEqual(body.get("recipe"), "iron-gear-wheel")

            # Far charted/visible writes stay out of range.
            self.assertTrue(
                _teleport_agent_near(
                    vis_furnace[0] + 14, vis_furnace[1] + 14, radius=2
                )
            )
            err, _ = call(
                "insert", *vis_furnace,
                item="coal", inventory="fuel", count=1,
            )
            self.assertEqual(err, "out of range")
            err, _ = call(
                "take", *vis_furnace,
                item="coal", inventory="fuel", count=1,
            )
            self.assertEqual(err, "out of range")
            err, _ = call(
                "set_recipe", *vis_asm, recipe="iron-gear-wheel"
            )
            self.assertEqual(err, "out of range")

            # Charted fog: get_entity_inventory still not visible.
            fog = (2804.5, 2804.5)
            generate(*fog, 1)
            place("stone-furnace", *fog)
            mark(int(fog[0] // 32), int(fog[1] // 32), True)
            err, _ = call("get_entity_inventory", *fog)
            self.assertEqual(err, "not visible")
            print("[live] #966 uncharted aim hides machines")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] entity teardown warn {name}: {exc}")
            for key in explore_keys:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['{key}']=nil end;"
                    "rcon.print('cleared')"
                )
            _clear_character_main()
            _teleport_agent_to_spawn()
            session.close()

    def test_covering_aim_mine_rotate_trace(self) -> None:
        """#971: unnamed mine/rotate/flip/trace use the covering 3x3.

        Coordinates are pad offsets: 3x3 at (0.5, 0.5), neighbour at
        (2.5, 1.5), unnamed aim (1.5, 1.5). Named and centre-aim controls
        stay. Mine keeps ore/tree/pile and the #575 cover reject.
        """
        half = 6
        _force_recreate_agent_character()
        session = self._shared
        session.initialize()

        def call(tool: str, x: float, y: float, **kw: object) -> tuple:
            res = session.request(
                "tools/call",
                {"name": tool, "arguments": {"x": x, "y": y, **kw}},
            )["result"]
            text = res["content"][0]["text"]
            if res.get("isError", False):
                return text, None
            return None, json.loads(text)

        def stop_mine() -> None:
            _rcon_exec(
                "/silent-command local n="
                "storage.agent_character_unit_number;"
                "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "if n then for _,e in pairs("
                "s.find_entities_filtered{name='character'}) do "
                "if e.unit_number==n then "
                "e.mining_state={mining=false} end end end;"
                "storage.agent_mine=nil; rcon.print('stopped')"
            )

        def near(x: float, y: float, radius: float = 2.0) -> None:
            self.assertTrue(_teleport_agent_near(x, y, radius=radius))

        def still(name: str, x: float, y: float) -> None:
            err, body = call("get_entity", x, y, name=name)
            self.assertIsNone(err, (name, x, y, err))
            self.assertEqual(body["name"], name)

        def covered(big: str, layout: list) -> tuple[float, float]:
            _fixture_pad(px, py, half, layout)
            err, body = call("get_entity", aim_x, aim_y)
            self.assertIsNone(err, err)
            self.assertEqual(body["name"], big)
            return px + 0.5, py + 0.5

        # Any write recreates the body (reads never spawn, #105).
        call("mine", 0, 0, duration=0.05)
        stop_mine()
        pad = _find_clear_pad(half)
        self.assertIsNotNone(pad, "no clear pad within 64 tiles")
        px, py = pad
        aim_x, aim_y = px + 1.5, py + 1.5
        near_x, near_y = px + 2.5, py + 1.5
        asm = ("assembling-machine-1", 0.5, 0.5)
        plant = ("chemical-plant", 0.5, 0.5)
        tank = ("storage-tank", 0.5, 0.5)
        chest = ("wooden-chest", 2.5, 1.5)
        belt = ("transport-belt", 2.5, 1.5)
        inserter = ("inserter", 2.5, 1.5)
        under = ("underground-belt", 2.5, 1.5)
        pipe = ("pipe", 2.5, 1.5)
        try:
            with self.subTest(row="mine assembler+chest"):
                bx, by = covered(asm[0], [asm, chest])
                near(bx, by)
                err, body = call("mine", aim_x, aim_y, duration=0.05)
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], asm[0])
                self.assertEqual(
                    (body["position"]["x"], body["position"]["y"]),
                    (bx, by),
                )
                stop_mine()
                still(asm[0], bx, by)
                still(chest[0], near_x, near_y)

            with self.subTest(row="mine named assembler"):
                bx, by = covered(asm[0], [asm, chest])
                near(bx, by)
                err, body = call(
                    "mine", aim_x, aim_y,
                    name=asm[0], duration=0.05,
                )
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], asm[0])
                stop_mine()
                still(chest[0], near_x, near_y)

            with self.subTest(row="mine centre assembler"):
                bx, by = covered(asm[0], [asm, chest])
                near(bx, by)
                err, body = call("mine", bx, by, duration=0.05)
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], asm[0])
                stop_mine()
                still(chest[0], near_x, near_y)

            with self.subTest(row="rotate plant+belt"):
                bx, by = covered(plant[0], [plant, belt])
                near(bx, by)
                _, before_big = call("get_entity", bx, by, name=plant[0])
                _, before_nb = call(
                    "get_entity", near_x, near_y, name=belt[0]
                )
                err, body = call("rotate", aim_x, aim_y)
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], plant[0])
                self.assertNotEqual(
                    body["direction"], before_big["direction"]
                )
                _, after_nb = call(
                    "get_entity", near_x, near_y, name=belt[0]
                )
                self.assertEqual(
                    after_nb["direction"], before_nb["direction"]
                )

            with self.subTest(row="rotate plant+inserter east"):
                bx, by = covered(plant[0], [plant, inserter])
                near(bx, by)
                _, before_nb = call(
                    "get_entity", near_x, near_y, name=inserter[0]
                )
                err, body = call(
                    "rotate", aim_x, aim_y, direction="east"
                )
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], plant[0])
                self.assertEqual(body["direction"], "east")
                _, after_nb = call(
                    "get_entity", near_x, near_y, name=inserter[0]
                )
                self.assertEqual(
                    after_nb["direction"], before_nb["direction"]
                )

            with self.subTest(row="flip plant+underground"):
                bx, by = covered(plant[0], [plant, under])
                near(bx, by)
                _, before_big = call("get_entity", bx, by, name=plant[0])
                _, before_nb = call(
                    "get_entity", near_x, near_y, name=under[0]
                )
                err, body = call(
                    "flip", aim_x, aim_y, horizontal=True
                )
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], plant[0])
                self.assertNotEqual(
                    (body.get("mirroring"), body.get("direction")),
                    (
                        before_big.get("mirroring"),
                        before_big.get("direction"),
                    ),
                )
                _, after_nb = call(
                    "get_entity", near_x, near_y, name=under[0]
                )
                self.assertEqual(
                    (
                        after_nb.get("direction"),
                        after_nb.get("mirroring"),
                    ),
                    (
                        before_nb.get("direction"),
                        before_nb.get("mirroring"),
                    ),
                )

            with self.subTest(row="trace tank+pipe"):
                covered(tank[0], [tank, pipe])
                err, body = call("trace_network", aim_x, aim_y)
                self.assertIsNone(err, err)
                self.assertEqual(body["seed"]["name"], tank[0])

            with self.subTest(row="trace tank+chest"):
                covered(tank[0], [tank, chest])
                err, body = call("trace_network", aim_x, aim_y)
                self.assertIsNone(err, err)
                self.assertEqual(body["seed"]["name"], tank[0])

            with self.subTest(row="trace named tank"):
                covered(tank[0], [tank, pipe])
                err, body = call(
                    "trace_network", aim_x, aim_y, name=tank[0]
                )
                self.assertIsNone(err, err)
                self.assertEqual(body["seed"]["name"], tank[0])

            with self.subTest(row="mine pile under assembler"):
                pile = ("item-on-ground", 1.5, 1.5)
                _fixture_pad(px, py, half, [asm, pile])
                near(px + 0.5, py + 0.5)
                err, _ = call("mine", aim_x, aim_y, duration=0.05)
                self.assertIsNotNone(err)
                self.assertIn("blocked by entity", err)
                self.assertIn(asm[0], err)
                still(asm[0], px + 0.5, py + 0.5)

            with self.subTest(row="mine uncovered ore"):
                _fixture_pad(px, py, half, [("iron-ore", 0.5, 0.5)])
                near(px + 0.5, py + 0.5, radius=1.0)
                err, body = call("mine", px + 0.5, py + 0.5, duration=0.05)
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], "iron-ore")
                stop_mine()

            with self.subTest(row="mine uncovered tree"):
                _fixture_pad(px, py, half, [("tree-01", 0.5, 0.5)])
                near(px + 0.5, py + 0.5, radius=1.0)
                err, body = call("mine", px + 0.5, py + 0.5)
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], "tree-01")
                stop_mine()

            with self.subTest(row="mine uncovered pile"):
                _fixture_pad(
                    px, py, half, [("item-on-ground", 0.5, 0.5)]
                )
                near(px + 0.5, py + 0.5)
                err, body = call("mine", px + 0.5, py + 0.5, duration=0.05)
                self.assertIsNone(err, err)
                self.assertEqual(body["name"], "item-on-ground")
                stop_mine()
            print(f"[live] covering aim mine/rotate/trace on pad {pad}")
        finally:
            stop_mine()
            _fixture_pad(px, py, half, [])
            _teleport_agent_to_spawn()

    def test_get_entity_unified_inspect(self) -> None:
        """get_entity (#771): 3-tier FoW + assembler runtime + drill mining + module + fog.

        (a) assembler recipe/crafting_speed/inventories/bounding_box;
        (b) burner drill burner/mining_target/drop_position/fuel;
        (c) electric drill module_slots + inventories.module;
        (d) charted fog → static row only; hidden units/piles → "no entity";
        (e) uncharted → fail-closed "uncharted" even when an entity exists.
        Read path never spawns (#559/#66 invariant).
        """
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()

            def _get(x: float, y: float, **kw: object) -> dict:
                args = {"x": x, "y": y, **kw}
                return session.request(
                    "tools/call", {"name": "get_entity", "arguments": args}
                )["result"]

            def _fixture_machine(name: str, x: float, y: float) -> bool:
                """Console fixture: generate chunks, clear a small pad, create entity."""
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    "s.request_to_generate_chunks({x=%s,y=%s}, 1);"
                    "s.force_generate_chunk_requests();"
                    "for _,e in pairs(s.find_entities_filtered{position={x=%s,y=%s},"
                    "radius=3}) do "
                    "if e.valid and e.name~='character' and e.type~='tree' "
                    "and e.type~='resource' then e.destroy() end end;"
                    "local e=s.create_entity{name='%s',position={x=%s,y=%s},"
                    "force=f,raise_built=false};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                ) % (x, y, x, y, name, x, y)
                out = _rcon_exec("/silent-command " + lua)
                return "ok" in out

            # No-spawn invariant (#559/#66): read with no character must not
            # create one (find-only, same invariant as get_entity_inventory).
            missing = _get(0, 0)
            self.assertTrue(missing.get("isError", False), missing)
            self.assertIn(missing["content"][0]["text"], ("no entity", "uncharted"))
            self.assertTrue(_agent_unit_still_nil(), "get_entity must not spawn")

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

            # (a) Assembler with recipe: static layout + live runtime + inventories.
            asm = None
            for ax, ay in ((8.5, 8.5), (-8.5, 8.5), (8.5, -8.5), (12.5, 0.5)):
                if _fixture_machine("assembling-machine-1", ax, ay):
                    asm = (ax, ay)
                    break
            if asm is None:
                self.skipTest(
                    "could not place assembling-machine-1 fixture (terrain)"
                )
            placed.append(("assembling-machine-1", asm[0], asm[1]))
            rec = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                "for _,e in pairs(s.find_entities_filtered{name='assembling-machine-1',"
                "position={x=%s,y=%s},radius=1}) do "
                "if e.set_recipe('iron-gear-wheel') then rcon.print('ok'); break end end"
                % (asm[0], asm[1])
            )
            self.assertIn("ok", rec, rec)
            res = _get(asm[0], asm[1], name="assembling-machine-1")
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertEqual(body.get("name"), "assembling-machine-1", body)
            self.assertIsInstance(body.get("unit_number"), int, body)
            self.assertEqual(body.get("recipe"), "iron-gear-wheel", body)
            self.assertGreater(float(body.get("crafting_speed", 0)), 0.0, body)
            self.assertIn("bounding_box", body, body)
            inv = body.get("inventories") or {}
            self.assertIn("input", inv, inv)
            self.assertIn("output", inv, inv)
            self.assertNotIn("fuel", inv, inv)
            self.assertIn("tick", body, body)

            # (b) Burner drill on ore: burner + mining runtime + drop port + fuel.
            ore = _nearest_placeable_ore()
            if ore is None:
                self.skipTest("no placeable ore within 48 tiles (map-dependent)")
            dx, dy = ore
            self.assertTrue(
                _fixture_machine("burner-mining-drill", dx, dy), "drill fixture failed"
            )
            placed.append(("burner-mining-drill", dx, dy))
            self.assertGreater(
                _fixture_entity_fuel("burner-mining-drill", dx, dy, "coal", 10), 0
            )
            session.request(
                "tools/call", {"name": "move", "arguments": {"x": dx, "y": dy}}
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(
                    state["result"]["content"][0]["text"]
                ).get("agent") or {}
                if not agent.get("moving"):
                    break
            body = None
            for _ in range(30):
                res = _get(dx, dy, name="burner-mining-drill")
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                if "mining_target" in body:
                    break
                time.sleep(_poll(0.5))
            self.assertIsNotNone(body)
            self.assertIn("mining_target", body, body)
            self.assertIsInstance(body["mining_target"].get("name"), str, body)
            self.assertIn("mining_progress", body, body)
            self.assertIn("burner", body, body)
            self.assertEqual(body["burner"].get("currently_burning"), "coal", body)
            self.assertIn("drop_position", body, body)
            inv = body.get("inventories") or {}
            self.assertIn("fuel", inv, inv)
            self.assertIn("tick", body, body)

            # (c) Module-capable machine: module_slots + inventories.module.
            em = None
            for ex, ey in (
                (dx + 6.5, dy + 0.5),
                (dx - 6.5, dy + 0.5),
                (dx + 0.5, dy + 6.5),
                (dx + 0.5, dy - 6.5),
            ):
                if _fixture_machine("electric-mining-drill", ex, ey):
                    em = (ex, ey)
                    break
            if em is None:
                self.skipTest("could not place electric-mining-drill fixture (terrain)")
            placed.append(("electric-mining-drill", em[0], em[1]))
            res = _get(em[0], em[1], name="electric-mining-drill")
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertEqual(int(body.get("module_slots", 0)), 3, body)
            inv = body.get("inventories") or {}
            self.assertIn("module", inv, inv)
            self.assertEqual(inv["module"].get("items"), [], inv)

            # (d) Charted-but-fogged far chunk: static row only; hidden units/piles.
            fog_x, fog_y = 2800.5, 2800.5
            fog_cx, fog_cy = int(fog_x // 32), int(fog_y // 32)
            self.assertTrue(
                _fixture_machine("stone-furnace", fog_x, fog_y), "fog fixture failed"
            )
            placed.append(("stone-furnace", fog_x, fog_y))
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks or {};"
                f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=true;"
                "rcon.print('marked')"
            )
            self.assertIn("marked", mark, mark)
            try:
                res = _get(fog_x, fog_y, name="stone-furnace")
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                self.assertEqual(body.get("visibility"), "charted", body)
                self.assertNotIn("inventories", body, body)
                for key in (
                    "crafting_progress",
                    "burner",
                    "mining_target",
                    "energy",
                    "status",
                    "health_ratio",
                ):
                    self.assertNotIn(key, body, body)
                self.assertIn("bounding_box", body, body)
                self.assertIn("tick", body, body)

                # Moving non-player units + ground piles stay hidden under fog.
                pile_x, pile_y = fog_x + 2.5, fog_y + 2.5
                pile = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local e=s.create_entity{name='item-on-ground',"
                    "position={x=%s,y=%s},"
                    "stack={name='iron-plate',count=1}};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                    % (pile_x, pile_y)
                )
                self.assertIn("ok", pile, pile)
                placed.append(("item-on-ground", pile_x, pile_y))
                hidden = _get(pile_x, pile_y, name="item-on-ground")
                self.assertTrue(hidden.get("isError", False), hidden)
                self.assertEqual(hidden["content"][0]["text"], "no entity", hidden)

                biter_x, biter_y = fog_x - 2.5, fog_y - 2.5
                biter = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['enemy'];"
                    "local e=s.create_entity{name='small-biter',"
                    "position={x=%s,y=%s},force=f};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                    % (biter_x, biter_y)
                )
                self.assertIn("ok", biter, biter)
                placed.append(("small-biter", biter_x, biter_y))
                hidden = _get(biter_x, biter_y, name="small-biter")
                self.assertTrue(hidden.get("isError", False), hidden)
                self.assertEqual(hidden["content"][0]["text"], "no entity", hidden)
            finally:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['nauvis:{fog_cx}:{fog_cy}']=nil "
                    "end; rcon.print('cleared')"
                )

            # (e) Uncharted: fail closed BEFORE the lookup — an entity that
            # exists in an unexplored chunk still errors "uncharted".
            un_x, un_y = 2860.5, 2860.5
            self.assertTrue(
                _fixture_machine("stone-furnace", un_x, un_y), "uncharted fixture failed"
            )
            placed.append(("stone-furnace", un_x, un_y))
            res = _get(un_x, un_y, name="stone-furnace")
            self.assertTrue(res.get("isError", False), res)
            self.assertEqual(res["content"][0]["text"], "uncharted", res)

            print(f"[live] get_entity assembler={asm} drill={ore} module={em} fog ok")
        finally:
            for name, x, y in placed:
                try:
                    if name == "small-biter":
                        _rcon_exec(
                            "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                            "for _,e in pairs(s.find_entities_filtered{name='small-biter',"
                            "position={x=%s,y=%s},radius=16}) do "
                            "if e.valid then e.destroy() end end; rcon.print('ok')"
                            % (x, y)
                        )
                    else:
                        _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_get_entity_recipe_rates_gear_arithmetic(self) -> None:
        """#844: AM-1 + iron-gear-wheel → exact 2 iron-plate/s in, 1 gear/s out.

        AM-1 crafting_speed 0.5, gear energy 0.5 (craft seconds at speed 1)
        → 1 cycle/s. The exact arithmetic only holds if vanilla products
        carry independent_probability == 1.0 + a trivial shared_probability
        range — the gate implicitly confirms both real field shapes.
        """
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            asm = None
            for ax, ay in ((8.5, 8.5), (-8.5, 8.5), (8.5, -8.5), (12.5, 0.5)):
                if _place_machine("assembling-machine-1", ax, ay):
                    asm = (ax, ay)
                    break
            if asm is None:
                self.skipTest(
                    "could not place assembling-machine-1 fixture (terrain)"
                )
            placed.append(("assembling-machine-1", asm[0], asm[1]))
            self.assertTrue(
                _set_recipe_on(
                    "assembling-machine-1", asm[0], asm[1], "iron-gear-wheel"
                )
            )
            # Visible-tier establishment (fixture fix, first live run):
            # _force_recreate_agent_character() destroyed the agent body and
            # read tools never spawn it (#105/#225), so the charted static
            # row carries no crafting_speed / recipe_rates. One write `move`
            # recreates the body in vision of the fixture (place_line #910
            # precedent); the helper polls until the visible row lands.
            _ensure_agent_visible(
                session, asm[0], asm[1], "assembling-machine-1"
            )
            res = _get_entity_at(
                session, asm[0], asm[1], "assembling-machine-1"
            )
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            self.assertEqual(body.get("recipe"), "iron-gear-wheel", body)
            self.assertEqual(float(body.get("crafting_speed", 0)), 0.5, body)
            rates = body.get("recipe_rates")
            self.assertIsInstance(rates, dict, body)
            self.assertEqual(
                rates.get("inputs"),
                [{"name": "iron-plate", "per_sec": 2.0}],
                body,
            )
            self.assertEqual(
                rates.get("outputs"),
                [{"name": "iron-gear-wheel", "per_sec": 1.0}],
                body,
            )
            print(f"[live] recipe_rates gear arithmetic at {asm} ok")
        finally:
            _teardown_placed(placed)
            session.close()

    def test_get_entity_recipe_rates_productivity_module(self) -> None:
        """#844: AM-2 + productivity-module → outputs reflect −5% speed AND
        +4% productivity; inputs reflect reduced speed only (no productivity).
        """
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            asm = None
            for ax, ay in ((8.5, 8.5), (-8.5, 8.5), (8.5, -8.5), (12.5, 0.5)):
                if _place_machine("assembling-machine-2", ax, ay):
                    asm = (ax, ay)
                    break
            if asm is None:
                self.skipTest(
                    "could not place assembling-machine-2 fixture (terrain)"
                )
            placed.append(("assembling-machine-2", asm[0], asm[1]))
            self.assertTrue(
                _set_recipe_on(
                    "assembling-machine-2", asm[0], asm[1], "iron-gear-wheel"
                )
            )
            # Test-only fixture: unlock the module tech if this world gates
            # it, then insert one productivity-module via the module
            # inventory (machine-module writes stay out of MCP scope, #163).
            _set_technologies_researched(["productivity-module"])
            mod_out = _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] "
                "or game.surfaces[1];"
                "local found;"
                "for _,e in pairs(s.find_entities_filtered{"
                "name='assembling-machine-2',"
                "position={x=%s,y=%s},radius=1}) do found=e break end;"
                "if not found then rcon.print('nofound') "
                "elseif not found.get_module_inventory() "
                "then rcon.print('no-inv') "
                "else local inv=found.get_module_inventory();"
                "local okk,n=pcall(function() return inv.insert"
                "({name='productivity-module',count=1}) end);"
                "if not okk or not n or n<1 then rcon.print('reject') "
                "else rcon.print('ok') end end" % (asm[0], asm[1])
            )
            if "ok" not in mod_out:
                self.skipTest(
                    f"productivity module not insertable: {mod_out!r}"
                )
            # Visible-tier establishment — same fixture fix as the gear
            # arithmetic test above (charted row has no crafting_speed /
            # recipe_rates / effects).
            _ensure_agent_visible(
                session, asm[0], asm[1], "assembling-machine-2"
            )
            res = _get_entity_at(
                session, asm[0], asm[1], "assembling-machine-2"
            )
            self.assertFalse(res.get("isError", False), res)
            body = json.loads(res["content"][0]["text"])
            rates = body.get("recipe_rates") or {}
            ins = rates.get("inputs") or []
            outs = rates.get("outputs") or []
            self.assertEqual([r["name"] for r in ins], ["iron-plate"], body)
            self.assertEqual(
                [r["name"] for r in outs], ["iron-gear-wheel"], body
            )
            eff_speed = float(body.get("crafting_speed", 0))
            eff_prod = float((body.get("effects") or {}).get("productivity", 0))
            # Vanilla productivity-module: -5% speed, +4% productivity on
            # the effective entity values (force+beacon+module included).
            self.assertLess(eff_speed, 0.75, body)
            self.assertAlmostEqual(eff_speed, 0.75 * 0.95, places=6)
            self.assertAlmostEqual(eff_prod, 0.04, places=9)
            cycles = eff_speed / 0.5  # iron-gear-wheel energy 0.5
            # Inputs: reduced crafting_speed only — no productivity.
            self.assertAlmostEqual(ins[0]["per_sec"], 2.0 * cycles, places=4)
            # Outputs: reduced speed AND +4% productivity.
            self.assertAlmostEqual(
                outs[0]["per_sec"], 1.0 * (1 + eff_prod) * cycles, places=4
            )
            print(f"[live] recipe_rates productivity module at {asm} ok")
        finally:
            _teardown_placed(placed)
            session.close()

    def test_get_entity_recipe_rates_omitted_when_idle(self) -> None:
        """#844: unconfigured assembler / chest → recipe_rates omitted."""
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            targets: list[tuple[str, float, float]] = []
            spots = ((8.5, 8.5), (-8.5, 8.5), (8.5, -8.5), (12.5, 0.5))
            used: list[tuple[float, float]] = []
            for name in ("assembling-machine-1", "iron-chest"):
                spot = None
                for ax, ay in spots:
                    # Skip spots a prior fixture already holds: _place_machine's
                    # radius-3 pad clear would destroy it (both machines would
                    # end up stacked on one spot, the first silently gone).
                    if (ax, ay) in used:
                        continue
                    if _place_machine(name, ax, ay):
                        spot = (ax, ay)
                        break
                if spot is None:
                    self.skipTest(f"could not place {name} fixture (terrain)")
                used.append(spot)
                placed.append((name, spot[0], spot[1]))
                targets.append((name, spot[0], spot[1]))
            for name, x, y in targets:
                # Visible-tier establishment (fixture fix): the charted tier
                # also omits recipe_rates — the idle omission is only
                # meaningful under the visible tier (see the gear test).
                _ensure_agent_visible(session, x, y, name)
                res = _get_entity_at(session, x, y, name)
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                self.assertNotIn("recipe_rates", body, body)
            print("[live] recipe_rates idle omission ok")
        finally:
            _teardown_placed(placed)
            session.close()

    def test_get_entity_recipe_rates_absent_under_fog(self) -> None:
        """#844: charted (fog) get_entity → recipe_rates strictly absent."""
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        fog_x, fog_y = 2832.5, 2800.5
        fog_cx, fog_cy = int(fog_x // 32), int(fog_y // 32)
        try:
            session.initialize()
            self.assertTrue(
                _place_machine("assembling-machine-1", fog_x, fog_y),
                "fog fixture failed",
            )
            placed.append(("assembling-machine-1", fog_x, fog_y))
            self.assertTrue(
                _set_recipe_on(
                    "assembling-machine-1", fog_x, fog_y, "iron-gear-wheel"
                )
            )
            # Charted-but-not-visible: mark the chunk explored only.
            key = f"nauvis:{fog_cx}:{fog_cy}"
            mark = _rcon_exec(
                "/silent-command __factogent-api__ "
                "storage.agent_explored_chunks=storage.agent_explored_chunks "
                "or {};"
                f"storage.agent_explored_chunks['{key}']=true;"
                "rcon.print('marked')"
            )
            self.assertIn("marked", mark, mark)
            try:
                res = _get_entity_at(
                    session, fog_x, fog_y, "assembling-machine-1"
                )
                self.assertFalse(res.get("isError", False), res)
                body = json.loads(res["content"][0]["text"])
                self.assertEqual(body.get("visibility"), "charted", body)
                self.assertNotIn("recipe_rates", body, body)
                print("[live] recipe_rates charted-fog absence ok")
            finally:
                _rcon_exec(
                    "/silent-command __factogent-api__ "
                    "if storage.agent_explored_chunks then "
                    f"storage.agent_explored_chunks['{key}']=nil "
                    "end; rcon.print('cleared')"
                )
        finally:
            _teardown_placed(placed)
            session.close()

    def test_partial_insert_take_rolls_back(self) -> None:
        """Partial capacity insert/take returns cannot insert with no net transfer (#196)."""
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

            furnace_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_f = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                    },
                )["result"]
                if not place_f.get("isError", False):
                    obj = json.loads(place_f["content"][0]["text"])
                    furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                    break

            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            fx, fy = furnace_pos
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # --- insert: nearly-full fuel so only a few coal fit ---
            fueled = _fixture_entity_fuel("stone-furnace", fx, fy, "coal", 49)
            self.assertGreater(fueled, 0, "need some coal already in fuel")
            self.assertLess(fueled, 50, "need free fuel capacity < requested count")
            self.assertGreaterEqual(
                _insert_main_items("coal", 20), 20, "need coal in character main"
            )
            main_before = _rcon_main_item_counts(["coal"])["per"]["coal"]
            fuel_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "fuel", "coal"
            )
            free_fuel = 50 - fuel_before
            self.assertGreater(free_fuel, 0)
            self.assertLess(free_fuel, 20)

            ins = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 20,
                    },
                },
            )["result"]
            self.assertTrue(ins.get("isError", False), ins)
            self.assertEqual(ins["content"][0]["text"], "cannot insert")
            main_after = _rcon_main_item_counts(["coal"])["per"]["coal"]
            fuel_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "fuel", "coal"
            )
            self.assertEqual(main_after, main_before, "insert must not net-move coal from main")
            self.assertEqual(fuel_after, fuel_before, "insert must not net-move coal into fuel")

            # --- take: character main almost full so only a few plates fit ---
            kept = _fill_main_leave_room("wood", "iron-plate", 5)
            self.assertGreaterEqual(kept, 0)
            _fixture_entity_output("stone-furnace", fx, fy, "iron-plate", 40)
            plate_main_before = _rcon_main_item_counts(["iron-plate"])["per"].get(
                "iron-plate", 0
            )
            plate_out_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "iron-plate"
            )
            self.assertGreaterEqual(plate_out_before, 40)
            self.assertEqual(plate_main_before, kept)

            take = session.request(
                "tools/call",
                {
                    "name": "take",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "iron-plate",
                        "inventory": "output",
                        "count": 40,
                    },
                },
            )["result"]
            self.assertTrue(take.get("isError", False), take)
            self.assertEqual(take["content"][0]["text"], "cannot insert")
            plate_main_after = _rcon_main_item_counts(["iron-plate"])["per"].get(
                "iron-plate", 0
            )
            plate_out_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "iron-plate"
            )
            self.assertEqual(
                plate_main_after,
                plate_main_before,
                "take must not net-move plates into main",
            )
            self.assertEqual(
                plate_out_after,
                plate_out_before,
                "take must not net-remove plates from output",
            )
            print(
                f"[live] partial rollback furnace={furnace_pos} "
                f"fuel_free={free_fuel} plate_kept={kept} ok"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_insert_no_count_partial_fill(self) -> None:
        """No-count insert fills to capacity, keeps the partial, remainder in hand (#880)."""
        import time

        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            # Order-independent start (#767): teleport home, then a
            # spawn-relative console fixture (_place_machine) — no place-item
            # dependency, so the test runs on fresh AND reused saves.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))

            # MCP write call: recreates the agent body destroyed above
            # (read/console calls never spawn — #105/#225) and parks it at
            # spawn so the offsets below are in reach.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 0, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )
                agent = json.loads(state["result"]["content"][0]["text"]).get(
                    "agent"
                ) or {}
                if not agent.get("moving"):
                    break

            furnace_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                if _place_machine("stone-furnace", float(ox), float(oy)):
                    furnace_pos = (float(ox), float(oy))
                    placed.append(("stone-furnace", float(ox), float(oy)))
                    break

            if furnace_pos is None:
                self.skipTest(
                    "could not place stone-furnace fixture (map-tolerant)"
                )

            fx, fy = furnace_pos
            # No move onto the machine tile (#321 rejects unwalkable goals);
            # the spawn-relative offsets are ≤4 tiles — well inside the
            # vanilla interact reach, so insert works from the agent's spot.

            # --- no-count insert: held > free capacity → partial kept ---
            fueled = _fixture_entity_fuel("stone-furnace", fx, fy, "coal", 30)
            self.assertGreater(fueled, 0, "need some coal already in fuel")
            self.assertLess(fueled, 50, "need free fuel capacity > 0")
            self.assertGreaterEqual(
                _insert_main_items("coal", 120), 60,
                "need coal in character main",
            )
            main_before = _rcon_main_item_counts(["coal"])["per"]["coal"]
            fuel_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "fuel", "coal"
            )
            free_fuel = 50 - fuel_before
            self.assertGreater(free_fuel, 0)
            self.assertLess(free_fuel, main_before)

            ins = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                    },
                },
            )["result"]
            self.assertFalse(ins.get("isError", False), ins)
            obj = json.loads(ins["content"][0]["text"])
            self.assertEqual(obj["item"], "coal")
            self.assertEqual(obj["inventory"], "fuel")
            # Payload reports the ACTUAL moved count (= free capacity),
            # not the held amount (#880 truthful count).
            self.assertEqual(obj["count"], free_fuel)
            fuel_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "fuel", "coal"
            )
            main_after = _rcon_main_item_counts(["coal"])["per"]["coal"]
            self.assertEqual(fuel_after, 50, "fuel slot must be full")
            self.assertEqual(
                main_after,
                main_before - free_fuel,
                "remainder must stay in character main",
            )

            # --- inserted == 0: machine full → cannot insert, no net transfer
            main_before_zero = _rcon_main_item_counts(["coal"])["per"]["coal"]
            ins_zero = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "fuel",
                    },
                },
            )["result"]
            self.assertTrue(ins_zero.get("isError", False), ins_zero)
            self.assertEqual(ins_zero["content"][0]["text"], "cannot insert")
            self.assertEqual(
                _rcon_main_item_counts(["coal"])["per"]["coal"],
                main_before_zero,
                "zero-fill insert must not net-move coal from main",
            )
            self.assertEqual(
                _rcon_entity_inv_count(
                    "stone-furnace", fx, fy, "fuel", "coal"
                ),
                50,
                "zero-fill insert must not net-move coal into fuel",
            )
            print(
                f"[live] no-count partial fill furnace={furnace_pos} "
                f"free={free_fuel} held={main_before} ok"
            )
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_crafter_output_insert_rejected(self) -> None:
        """Coal→furnace output returns cannot insert with no inventory mutation (#208)."""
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

            self.assertGreater(_insert_main_items("coal", 5), 0)

            furnace_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_f = session.request(
                    "tools/call",
                    {
                        "name": "place",
                        "arguments": {"name": "stone-furnace", "x": ox, "y": oy},
                    },
                )["result"]
                if not place_f.get("isError", False):
                    obj = json.loads(place_f["content"][0]["text"])
                    furnace_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("stone-furnace", furnace_pos[0], furnace_pos[1]))
                    break

            if furnace_pos is None:
                self.skipTest("could not place stone-furnace (map-tolerant)")

            fx, fy = furnace_pos
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": fx, "y": fy}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            main_before = _rcon_main_item_counts(["coal"])["per"]["coal"]
            out_before = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "coal"
            )

            rejected = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "item": "coal",
                        "inventory": "output",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(rejected.get("isError", False), rejected)
            self.assertEqual(rejected["content"][0]["text"], "cannot insert")

            main_after = _rcon_main_item_counts(["coal"])["per"]["coal"]
            out_after = _rcon_entity_inv_count(
                "stone-furnace", fx, fy, "output", "coal"
            )
            self.assertEqual(main_after, main_before, "character coal must be unchanged")
            self.assertEqual(out_after, out_before, "furnace output must stay empty of coal")
            print(f"[live] crafter output insert reject furnace={furnace_pos} ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_lab_feed_and_set_research(self) -> None:
        """Lab insert uses lab_input; set_research queues tech on force player (#229)."""
        import time

        def _player_force_research() -> tuple[str | None, float]:
            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            payload = json.loads(state["result"]["content"][0]["text"])
            for force in payload.get("forces") or []:
                if force.get("name") == "player":
                    return force.get("current_research"), float(
                        force.get("research_progress") or 0
                    )
            return None, 0.0

        def _cancel_research_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={}; f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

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

            # Fixture (#261): unlock automation-science-pack tech (2.1 prereq for
            # automation) + lab item + red packs. Pack give alone leaves automation locked.
            _set_technologies_researched(["automation-science-pack"], researched=True)
            self.assertGreater(_insert_main_items("lab", 1), 0)
            self.assertGreater(_insert_main_items("automation-science-pack", 10), 0)

            lab_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0)):
                place_lab = session.request(
                    "tools/call",
                    {"name": "place", "arguments": {"name": "lab", "x": ox, "y": oy}},
                )["result"]
                if not place_lab.get("isError", False):
                    obj = json.loads(place_lab["content"][0]["text"])
                    lab_pos = (obj["position"]["x"], obj["position"]["y"])
                    placed.append(("lab", lab_pos[0], lab_pos[1]))
                    break

            if lab_pos is None:
                self.skipTest("could not place lab (map-tolerant)")

            lx, ly = lab_pos
            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": lx, "y": ly}},
            )
            for _ in range(16):
                time.sleep(_poll(0.4))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            feed = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": lx,
                        "y": ly,
                        "name": "lab",
                        "item": "automation-science-pack",
                        "inventory": "input",
                        "count": 5,
                    },
                },
            )["result"]
            self.assertFalse(feed.get("isError", False), feed)
            feed_obj = json.loads(feed["content"][0]["text"])
            self.assertEqual(feed_obj["inventory"], "input")
            self.assertEqual(feed_obj["item"], "automation-science-pack")
            self.assertEqual(feed_obj["count"], 5)

            read_lab = session.request(
                "tools/call",
                {
                    "name": "get_entity_inventory",
                    "arguments": {"x": lx, "y": ly, "name": "lab"},
                },
            )["result"]
            self.assertFalse(read_lab.get("isError", False), read_lab)
            lab_inv = json.loads(read_lab["content"][0]["text"])["inventories"]
            self.assertIn("input", lab_inv)
            self.assertNotIn("fuel", lab_inv)
            self.assertNotIn("output", lab_inv)
            self.assertGreaterEqual(
                _inv_count(lab_inv["input"]["items"], "automation-science-pack"), 5
            )

            # Lab fuel/output stay unavailable.
            no_fuel = session.request(
                "tools/call",
                {
                    "name": "insert",
                    "arguments": {
                        "x": lx,
                        "y": ly,
                        "name": "lab",
                        "item": "coal",
                        "inventory": "fuel",
                        "count": 1,
                    },
                },
            )["result"]
            self.assertTrue(no_fuel.get("isError", False), no_fuel)
            self.assertEqual(no_fuel["content"][0]["text"], "no inventory")

            unknown = session.request(
                "tools/call",
                {
                    "name": "set_research",
                    "arguments": {"name": "not-a-real-technology-xyz"},
                },
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown technology")

            _cancel_research_queue()
            _set_technologies_researched(["automation"], researched=False)

            available = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {"filter": "available", "name": "automation"},
                },
            )["result"]
            self.assertFalse(available.get("isError", False), available)
            avail_obj = json.loads(available["content"][0]["text"])
            self.assertEqual(avail_obj.get("matched"), 1)
            self.assertEqual(len(avail_obj.get("technologies") or []), 1)
            auto_row = avail_obj["technologies"][0]
            self.assertEqual(auto_row["name"], "automation")
            self.assertTrue(auto_row.get("available"))
            self.assertIsInstance(auto_row.get("prerequisites"), list)
            cost = auto_row.get("science_cost") or {}
            self.assertIn("count", cost)
            self.assertIn("ingredients", cost)
            self.assertIsInstance(cost["ingredients"], list)
            self.assertTrue(
                any(
                    row.get("name") == "automation-science-pack"
                    for row in cost["ingredients"]
                ),
                cost,
            )
            # Pack-cost tech has no research_trigger; omit key (not null).
            self.assertNotIn("research_trigger", auto_row)

            # #520: known 2.1 craft-item trigger tech.
            pack_trig = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {
                        "filter": ["researched", "available", "locked"],
                        "name": "automation-science-pack",
                    },
                },
            )["result"]
            self.assertFalse(pack_trig.get("isError", False), pack_trig)
            pack_obj = json.loads(pack_trig["content"][0]["text"])
            self.assertEqual(pack_obj.get("matched"), 1)
            pack_row = pack_obj["technologies"][0]
            self.assertEqual(pack_row["name"], "automation-science-pack")
            trigger = pack_row.get("research_trigger") or {}
            self.assertEqual(trigger.get("type"), "craft-item")
            self.assertEqual(trigger.get("item"), "lab")

            queued = session.request(
                "tools/call",
                {"name": "set_research", "arguments": {"name": "automation"}},
            )["result"]
            self.assertFalse(queued.get("isError", False), queued)
            queued_obj = json.loads(queued["content"][0]["text"])
            self.assertTrue(queued_obj.get("queued"))
            self.assertEqual(queued_obj.get("name"), "automation")
            self.assertEqual(queued_obj.get("current_research"), "automation")

            current, _progress = _player_force_research()
            self.assertEqual(current, "automation")

            current_list = session.request(
                "tools/call",
                {"name": "get_research", "arguments": {"filter": ["current", "queued"]}},
            )["result"]
            self.assertFalse(current_list.get("isError", False), current_list)
            cur_obj = json.loads(current_list["content"][0]["text"])
            self.assertEqual(cur_obj.get("current_research"), "automation")
            self.assertIn("automation", cur_obj.get("queue") or [])
            self.assertGreaterEqual(cur_obj.get("matched") or 0, 1)
            self.assertTrue(
                any(
                    row.get("name") == "automation" and row.get("current")
                    for row in cur_obj.get("technologies") or []
                ),
                cur_obj,
            )

            # Already researched → cannot research (no researched=true cheat on play path).
            _cancel_research_queue()
            _set_technologies_researched(["automation"], researched=True)
            already = session.request(
                "tools/call",
                {"name": "set_research", "arguments": {"name": "automation"}},
            )["result"]
            self.assertTrue(already.get("isError", False), already)
            self.assertEqual(already["content"][0]["text"], "cannot research")
            print(f"[live] lab feed + set_research lab={lab_pos} ok")
        finally:
            try:
                _cancel_research_queue()
                _set_technologies_researched(["automation"], researched=False)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_set_research_actions_queue_prioritize_cancel_clear(self) -> None:
        """#780: set_research actions — queue / prioritize / cancel / clear.

        Queue lifecycle on force player (queue state is force-global; no lab
        needed): queue two available non-trigger techs, prioritize the back
        one to the front, cancel (current, queued, idempotent, not-queued),
        clear empties the queue. Response keeps the pre-#780 keys
        (name/queued/current_research/research_progress) and adds action/queue
        (true back-compat superset). clear + non-nil name is rejected with
        bad arguments (binding reject decision, not silent-ignore).
        """

        def _cancel_research_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={};"
                " f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

        def _set_research(args: dict) -> tuple[bool, dict | None, str]:
            """Return (is_error, parsed-ok-payload-or-None, raw text)."""
            result = session.request(
                "tools/call",
                {"name": "set_research", "arguments": args},
            )["result"]
            is_err = bool(result.get("isError", False))
            text = result["content"][0]["text"]
            if is_err:
                return True, None, text
            return False, json.loads(text), text

        session = self._shared
        try:
            session.initialize()
            # Fixture (#261 pattern): unlock automation's 2.1 prereq chain.
            _set_technologies_researched(["automation-science-pack"],
                                          researched=True)

            # Pick two available non-trigger techs with no direct prereq
            # between them (cancel_current_research drops dependents, so the
            # pair must survive each other's cancellation).
            avail = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {"filter": "available", "limit": 200},
                },
            )["result"]
            self.assertFalse(avail.get("isError", False), avail)
            avail_obj = json.loads(avail["content"][0]["text"])
            rows = avail_obj.get("technologies") or []
            pair: tuple[str, str] | None = None
            for row_a in rows:
                if row_a.get("research_trigger"):
                    continue
                for row_b in rows:
                    if (
                        row_b["name"] == row_a["name"]
                        or row_b.get("research_trigger")
                        or row_a["name"] in (row_b.get("prerequisites") or [])
                        or row_b["name"] in (row_a.get("prerequisites") or [])
                    ):
                        continue
                    pair = (row_a["name"], row_b["name"])
                    break
                if pair:
                    break
            if pair is None:
                self.skipTest(
                    "no two independent available techs (world state)"
                )
            tech_a, tech_b = pair

            # Binding reject decision: clear + non-nil name → bad arguments.
            is_err, _, text = _set_research({"action": "clear", "name": tech_a})
            self.assertTrue(is_err)
            self.assertEqual(text, "bad arguments")

            # Unknown action → bad arguments (mod-side enum guard).
            is_err, _, text = _set_research({"action": "nope", "name": tech_a})
            self.assertTrue(is_err)
            self.assertEqual(text, "bad arguments")

            # queue/prioritize without name → bad arguments.
            for args in ({"action": "queue"}, {"action": "prioritize"}):
                is_err, _, text = _set_research(args)
                self.assertTrue(is_err, args)
                self.assertEqual(text, "bad arguments")

            # queue (default action): pre-#780 keys intact + action/queue.
            _cancel_research_queue()
            is_err, obj, _ = _set_research({"name": tech_a})
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("action"), "queue")
            self.assertTrue(obj.get("queued"))
            self.assertEqual(obj.get("name"), tech_a)
            self.assertEqual(obj.get("current_research"), tech_a)
            self.assertEqual(obj.get("queue"), [tech_a])
            self.assertIn("research_progress", obj)

            is_err, obj, _ = _set_research({"action": "queue", "name": tech_b})
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("queue"), [tech_a, tech_b])

            # prioritize tech_b → front of the queue; both entries survive.
            is_err, obj, _ = _set_research(
                {"action": "prioritize", "name": tech_b}
            )
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("action"), "prioritize")
            self.assertEqual(obj.get("name"), tech_b)
            self.assertNotIn("queued", obj)  # queued: queue action only
            self.assertEqual(obj.get("queue"), [tech_b, tech_a])
            self.assertEqual(obj.get("current_research"), tech_b)

            # cancel (no name): stops current (front); queue advances.
            is_err, obj, _ = _set_research({"action": "cancel"})
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("action"), "cancel")
            self.assertEqual(obj.get("cancelled"), tech_b)
            self.assertEqual(obj.get("current_research"), tech_a)
            self.assertEqual(obj.get("queue"), [tech_a])

            # cancel current tech_a by name; queue empties.
            is_err, obj, _ = _set_research({"action": "cancel", "name": tech_a})
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("cancelled"), tech_a)
            self.assertEqual(obj.get("current_research"), None)
            self.assertEqual(obj.get("queue"), [])

            # Idempotent cancel with nothing researching (not an error).
            is_err, obj, _ = _set_research({"action": "cancel"})
            self.assertFalse(is_err, obj)
            self.assertNotIn("cancelled", obj)
            self.assertEqual(obj.get("current_research"), None)
            self.assertEqual(obj.get("queue"), [])

            # cancel a queued (non-current) tech by name; not-queued after.
            _set_research({"name": tech_a})
            _set_research({"name": tech_b})
            is_err, obj, _ = _set_research({"action": "cancel", "name": tech_b})
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("cancelled"), tech_b)
            self.assertEqual(obj.get("queue"), [tech_a])
            self.assertEqual(obj.get("current_research"), tech_a)
            is_err, _, text = _set_research(
                {"action": "cancel", "name": tech_b}
            )
            self.assertTrue(is_err)
            self.assertEqual(text, "not queued")

            # Prioritize validation: researched / locked / unknown.
            is_err, _, text = _set_research(
                {"action": "prioritize", "name": "automation-science-pack"}
            )
            self.assertTrue(is_err)
            self.assertEqual(text, "already researched")

            locked = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {"filter": "locked", "limit": 200},
                },
            )["result"]
            locked_obj = json.loads(locked["content"][0]["text"])
            locked_rows = [
                row
                for row in (locked_obj.get("technologies") or [])
                if not row.get("research_trigger")
            ]
            if locked_rows:
                is_err, _, text = _set_research(
                    {"action": "prioritize", "name": locked_rows[0]["name"]}
                )
                self.assertTrue(is_err)
                self.assertEqual(text, "cannot queue")

            is_err, _, text = _set_research(
                {"action": "prioritize", "name": "not-a-real-technology-xyz"}
            )
            self.assertTrue(is_err)
            self.assertEqual(text, "unknown technology")

            # clear empties queue + cancels current research.
            is_err, obj, _ = _set_research({"action": "clear"})
            self.assertFalse(is_err, obj)
            self.assertEqual(obj.get("action"), "clear")
            self.assertEqual(obj.get("current_research"), None)
            self.assertEqual(obj.get("queue"), [])
            print(
                f"[live] set_research actions a={tech_a} b={tech_b} ok"
            )
        finally:
            try:
                _cancel_research_queue()
                _set_technologies_researched(
                    ["automation-science-pack"], researched=False
                )
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research actions teardown warn: {exc}")
            session.close()

    def test_get_research_effects_successors_and_levels(self) -> None:
        """Sparse effects/unlocks + successors + level metadata on
        get_research (#779).

        automation (researched + queued rows): unlocks_recipes includes
        assembling-machine-1, successors includes automation-2, other_effects
        omitted (unlock-recipe-only tech), level fields omitted (single-level).
        health (infinite): infinite=true on the live 4294967295 sentinel, no
        max_level; other_effects character-health-bonus modifier. braking-
        force-2 (finite multi-level): max_level=2 + train-braking-force-bonus.
        Top-level research_progress stays in [0, 1] on active research
        (pre-existing field, regression guard).
        """

        def _cancel_research_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={};"
                " f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

        def _read_tech(name: str, filters: list[str]) -> dict:
            res = session.request(
                "tools/call",
                {
                    "name": "get_research",
                    "arguments": {"name": name, "filter": filters},
                },
            )["result"]
            self.assertFalse(res.get("isError", False), res)
            obj = json.loads(res["content"][0]["text"])
            self.assertEqual(obj.get("matched"), 1, obj)
            return obj

        _cancel_research_queue()
        _set_technologies_researched(["automation-science-pack"], True)
        _set_technologies_researched(["automation"], researched=False)
        session = self._shared
        try:
            session.initialize()

            # Researched row: unlocks + successors present; single-level and
            # recipe-only techs omit the other sparse keys.
            _set_technologies_researched(["automation"], researched=True)
            obj = _read_tech("automation", ["researched"])
            row = obj["technologies"][0]
            unlocks = row.get("unlocks_recipes") or []
            self.assertIn("assembling-machine-1", unlocks)
            self.assertEqual(unlocks, sorted(unlocks))
            successors = row.get("successors") or []
            self.assertIn("automation-2", successors)
            self.assertEqual(successors, sorted(successors))
            self.assertNotIn("other_effects", row)
            self.assertNotIn("level", row)
            self.assertNotIn("max_level", row)
            self.assertNotIn("infinite", row)

            # Queued row: same sparse fields; research_progress regression.
            _set_technologies_researched(["automation"], researched=False)
            queued = session.request(
                "tools/call",
                {"name": "set_research", "arguments": {"name": "automation"}},
            )["result"]
            self.assertFalse(queued.get("isError", False), queued)
            obj = _read_tech("automation", ["queued"])
            row = obj["technologies"][0]
            self.assertTrue(row.get("queued"))
            unlocks = row.get("unlocks_recipes") or []
            self.assertIn("assembling-machine-1", unlocks)
            self.assertIn("automation-2", row.get("successors") or [])
            progress = obj.get("research_progress")
            self.assertIsInstance(progress, (int, float))
            self.assertGreaterEqual(progress, 0.0)
            self.assertLessEqual(progress, 1.0)

            # Infinite tech: live 0xffffffff sentinel → infinite=true, no
            # max_level; other_effects carries the bonus modifier.
            obj = _read_tech("health", ["researched", "available", "locked"])
            row = obj["technologies"][0]
            self.assertTrue(row.get("infinite"))
            self.assertIsInstance(row.get("level"), int)
            self.assertNotIn("max_level", row)
            effects = row.get("other_effects") or []
            self.assertEqual(len(effects), 1)
            self.assertEqual(effects[0].get("type"), "character-health-bonus")
            self.assertIsInstance(effects[0].get("modifier"), (int, float))

            # Finite multi-level tech: max_level + level, no infinite;
            # other_effects carries the braking-force bonus.
            obj = _read_tech(
                "braking-force-2", ["researched", "available", "locked"]
            )
            row = obj["technologies"][0]
            self.assertEqual(row.get("max_level"), 2)
            self.assertIsInstance(row.get("level"), int)
            self.assertNotIn("infinite", row)
            effects = row.get("other_effects") or []
            self.assertEqual(len(effects), 1)
            self.assertEqual(
                effects[0].get("type"), "train-braking-force-bonus"
            )
            self.assertIsInstance(effects[0].get("modifier"), (int, float))
            print("[live] get_research effects/successors/levels ok")
        finally:
            try:
                _cancel_research_queue()
                _set_technologies_researched(["automation"], researched=False)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research teardown warn: {exc}")
            session.close()

    def test_get_research_path_to_and_filters(self) -> None:
        """path_to planner + search/unlocks/available_packs/limit (#781).

        (a) path_to="logistic-science-pack": topologically valid
        missing_prerequisites (every unresearched prereq before its
        dependent), summed total_science_cost matching per-row recompute,
        blocking_triggers matching the missing rows' research_trigger set.
        (b) unlocks="assembling-machine-1" returns automation.
        (c) search matches case-insensitively (tech name + recipe name).
        (d) available_packs keeps only subset-cost techs; bad arrays reject.
        (e) limit caps; omitted limit + locked → default cap 50 + truncated.
        """

        def _cancel_queue() -> None:
            lua = (
                "local f=game.forces['player'];"
                "if f then f.research_queue={};"
                " f.cancel_current_research() end;"
                "rcon.print('ok')"
            )
            out = _rcon_exec(f"/silent-command {lua}")
            assert "ok" in out, f"cancel research failed: {out!r}"

        def _call(session: McpSession, args: dict) -> dict:
            res = session.request("tools/call", {"name": "get_research",
                                                 "arguments": args})["result"]
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def _read_row(session: McpSession, name: str) -> dict:
            obj = _call(
                session,
                {
                    "name": name,
                    "filter": ["current", "queued", "locked",
                               "researched", "available"],
                },
            )
            self.assertEqual(obj.get("matched"), 1, obj)
            return obj["technologies"][0]

        ALL_FILTERS = ["current", "queued", "locked", "researched",
                       "available"]
        _cancel_queue()
        _set_technologies_researched(["logistic-science-pack"],
                                     researched=False)
        session = self._shared
        try:
            session.initialize()

            # (a) path_to planner: topological order + totals + triggers.
            obj = _call(session, {"path_to": "logistic-science-pack"})
            self.assertEqual(obj.get("path_to"), "logistic-science-pack")
            self.assertFalse(obj.get("already_researched"))
            missing = obj.get("missing_prerequisites") or []
            self.assertGreater(len(missing), 0, obj)
            self.assertEqual(obj.get("missing_count"), len(missing))
            names = [row.get("name") for row in missing]
            index = {n: i for i, n in enumerate(names)}
            self.assertEqual(len(index), len(names), "duplicate rows")
            # Every row carries available + science_cost.
            for row in missing:
                self.assertIsInstance(row.get("available"), bool)
                self.assertIsInstance(row.get("science_cost"), dict)
            # Topological validity + totals recompute from product rows.
            totals: dict[str, float] = {}
            expected_triggers: list[str] = []
            for row in missing:
                tname = row["name"]
                trow = _read_row(session, tname)
                self.assertFalse(trow.get("researched"), tname)
                if "research_trigger" in trow:
                    expected_triggers.append(tname)
                for ing in (row.get("science_cost") or {}).get(
                    "ingredients"
                ) or []:
                    count = (row.get("science_cost") or {}).get("count") or 0
                    totals[ing["name"]] = (
                        totals.get(ing["name"], 0) + ing["amount"] * count
                    )
                for pname in trow.get("prerequisites") or []:
                    if pname in index:
                        self.assertLess(
                            index[pname], index[tname],
                            f"{pname} must precede {tname}",
                        )
                    else:
                        # Not missing → must already be researched.
                        prow = _read_row(session, pname)
                        self.assertTrue(prow.get("researched"), pname)
            got_totals = obj.get("total_science_cost") or {}
            self.assertGreater(len(got_totals), 0, obj)
            for pack, amount in got_totals.items():
                self.assertGreater(amount, 0, pack)
                self.assertIn(pack, totals, pack)
                self.assertAlmostEqual(amount, totals[pack], places=3)
            for pack in totals:
                self.assertIn(pack, got_totals, pack)
            # blocking_triggers: exactly the missing trigger techs, in order.
            triggers = obj.get("blocking_triggers") or []
            self.assertIsInstance(triggers, list)
            self.assertEqual(
                [t.get("name") for t in triggers], expected_triggers
            )
            for t in triggers:
                self.assertIsInstance(t.get("available"), bool)
                self.assertIsInstance(t.get("research_trigger"), dict)

            # already_researched target: empty plan.
            _set_technologies_researched(["logistic-science-pack"], True)
            obj = _call(session, {"path_to": "logistic-science-pack"})
            self.assertTrue(obj.get("already_researched"))
            self.assertEqual(obj.get("missing_count"), 0)
            self.assertEqual(obj.get("missing_prerequisites"), [])
            _set_technologies_researched(["logistic-science-pack"],
                                         researched=False)

            # Error cases: unknown tech; path_to + name exclusivity.
            unknown = session.request(
                "tools/call",
                {"name": "get_research",
                 "arguments": {"path_to": "not-a-real-tech-xyz"}},
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"],
                             "unknown technology")
            both = session.request(
                "tools/call",
                {"name": "get_research",
                 "arguments": {"path_to": "automation",
                               "name": "automation"}},
            )["result"]
            self.assertTrue(both.get("isError", False), both)
            self.assertEqual(both["content"][0]["text"], "bad arguments")

            # (b) unlocks: exact recipe name → automation.
            obj = _call(session, {"unlocks": "assembling-machine-1"})
            rows = obj.get("technologies") or []
            self.assertGreaterEqual(len(rows), 1, obj)
            self.assertIn(
                "automation", [r.get("name") for r in rows]
            )

            # (c) search: case-insensitive tech-name + recipe-name match.
            obj = _call(session, {"search": "SCIENCE"})
            names = [r.get("name") for r in obj.get("technologies") or []]
            self.assertIn("automation-science-pack", names)
            obj = _call(session, {"search": "assembling-machine"})
            names = [r.get("name") for r in obj.get("technologies") or []]
            self.assertIn("automation", names)

            # (d) available_packs: subset-cost filter + bad-array rejects.
            packs = ["automation-science-pack"]
            filtered = _call(
                session, {"filter": ALL_FILTERS, "available_packs": packs}
            )
            allowed = set(packs)
            for row in filtered.get("technologies") or []:
                for ing in (row.get("science_cost") or {}).get(
                    "ingredients"
                ) or []:
                    self.assertIn(ing["name"], allowed, row.get("name"))
            unfiltered = _call(
                session, {"filter": ALL_FILTERS, "limit": 200}
            )
            filtered_names = {
                r.get("name") for r in filtered.get("technologies") or []
            }
            for row in unfiltered.get("technologies") or []:
                outside = any(
                    ing["name"] not in allowed
                    for ing in (row.get("science_cost") or {}).get(
                        "ingredients"
                    ) or []
                )
                if outside:
                    self.assertNotIn(row.get("name"), filtered_names)
            for bad_args in ({"available_packs": []},
                             {"available_packs": [""]}):
                bad = session.request(
                    "tools/call",
                    {"name": "get_research", "arguments": bad_args},
                )["result"]
                self.assertTrue(bad.get("isError", False), bad_args)
                self.assertEqual(bad["content"][0]["text"], "bad arguments")

            # (e) limit: explicit cap + default locked cap with truncated.
            obj = _call(session, {"filter": "locked", "limit": 5})
            self.assertLessEqual(len(obj.get("technologies") or []), 5)
            obj = _call(session, {"filter": "locked"})
            techs = obj.get("technologies") or []
            self.assertLessEqual(len(techs), 50)
            if obj.get("truncated"):
                self.assertEqual(len(techs), 50)
                self.assertGreater(obj.get("matched"), 50)
            else:
                self.assertEqual(obj.get("matched"), len(techs))
            for bad_limit in ({"filter": "locked", "limit": 0},
                              {"filter": "locked", "limit": 201}):
                bad = session.request(
                    "tools/call",
                    {"name": "get_research", "arguments": bad_limit},
                )["result"]
                self.assertTrue(bad.get("isError", False), bad_limit)

            print("[live] get_research path_to + filters ok")
        finally:
            try:
                _cancel_queue()
                _set_technologies_researched(["logistic-science-pack"],
                                             researched=False)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] research teardown warn: {exc}")
            session.close()

    def test_set_recipe_assembler_and_furnace_reject(self) -> None:
        """Assembling-machine set/clear; furnace → not assembling-machine (#253).

        Seed-agnostic fixture (#767; disposable world contract #284/#288).
        """
        import time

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
            for _ in range(10):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

            # Test-only give: assembler item (play path crafts after Automation).
            self.assertGreater(_insert_main_items("assembling-machine-1", 1), 0)
            self.assertGreater(_insert_main_items("stone-furnace", 1), 0)
            _set_recipe_enabled("iron-gear-wheel", True)

            assembler_pos = None
            furnace_pos = None
            for ox, oy in ((4, 0), (5, 0), (4, 1), (-4, 0), (0, 4), (6, 0)):
                if assembler_pos is None:
                    # Stand west of 3×3 footprint so place is not blocked by character.
                    session.request(
                        "tools/call",
                        {
                            "name": "move",
                            "arguments": {"x": ox - 3.0, "y": oy},
                        },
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
                            "arguments": {
                                "name": "assembling-machine-1",
                                "x": ox,
                                "y": oy,
                            },
                        },
                    )["result"]
                    if not place_a.get("isError", False):
                        obj = json.loads(place_a["content"][0]["text"])
                        assembler_pos = (obj["position"]["x"], obj["position"]["y"])
                        placed.append(
                            ("assembling-machine-1", assembler_pos[0], assembler_pos[1])
                        )
                if furnace_pos is None:
                    place_f = session.request(
                        "tools/call",
                        {
                            "name": "place",
                            "arguments": {
                                "name": "stone-furnace",
                                "x": ox + 6,
                                "y": oy,
                            },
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
            fx, fy = furnace_pos

            session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": ax - 3.0, "y": ay}},
            )
            for _ in range(16):
                time.sleep(_poll(0.3))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                if not agent.get("moving"):
                    break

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
            set_obj = json.loads(set_ok["content"][0]["text"])
            self.assertEqual(set_obj.get("recipe"), "iron-gear-wheel")
            self.assertEqual(set_obj.get("name"), "assembling-machine-1")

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
            clear_obj = json.loads(clear_ok["content"][0]["text"])
            self.assertIsNone(clear_obj.get("recipe"))

            # After clear, observe status can show no_recipe (map-tolerant if omitted).
            # An unpowered assembler reports no_power first — both are honest
            # post-clear statuses without power infrastructure near spawn (#767).
            obs = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "radius": 4,
                        "name": "assembling-machine-1",
                        "limit": 10,
                    },
                },
            )["result"]
            self.assertFalse(obs.get("isError", False), obs)
            entities = json.loads(obs["content"][0]["text"]).get("entities") or []
            if entities:
                status = entities[0].get("status")
                if status is not None:
                    self.assertIn(status, ("no_recipe", "no_power"), status)

            unknown = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "not-a-real-recipe-xyz",
                    },
                },
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown recipe")

            # Locked recipe: disable then attempt set (no cheat-enable on play path).
            _set_recipe_enabled("iron-stick", False)
            locked = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-stick",
                    },
                },
            )["result"]
            self.assertTrue(locked.get("isError", False), locked)
            self.assertEqual(locked["content"][0]["text"], "recipe locked")

            # Category mismatch (smelting) → cannot set recipe.
            _set_recipe_enabled("iron-plate", True)
            cannot = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": ax,
                        "y": ay,
                        "name": "assembling-machine-1",
                        "recipe": "iron-plate",
                    },
                },
            )["result"]
            self.assertTrue(cannot.get("isError", False), cannot)
            self.assertEqual(cannot["content"][0]["text"], "cannot set recipe")

            # Walk beside the furnace (not onto its center — the agent cannot
            # stand on the footprint and a goal-on-entity move can be
            # sync-rejected, leaving the agent out of range, #767).
            moved = False
            agent: dict = {}
            for dx, dy in ((2.0, 0.0), (-2.0, 0.0), (0.0, 2.0), (0.0, -2.0)):
                session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": fx + dx, "y": fy + dy}},
                )
                for _ in range(16):
                    time.sleep(_poll(0.3))
                    state = session.request("tools/call", {"name": "get_state", "arguments": {}})
                    agent = json.loads(state["result"]["content"][0]["text"]).get("agent") or {}
                    if not agent.get("moving"):
                        break
                cur = agent.get("position") or {}
                if (
                    abs(float(cur.get("x", fx)) - fx) <= 3.0
                    and abs(float(cur.get("y", fy)) - fy) <= 3.0
                ):
                    moved = True
                    break
            self.assertTrue(moved, "could not walk beside the furnace fixture")

            furnace_reject = session.request(
                "tools/call",
                {
                    "name": "set_recipe",
                    "arguments": {
                        "x": fx,
                        "y": fy,
                        "name": "stone-furnace",
                        "recipe": "iron-plate",
                    },
                },
            )["result"]
            self.assertTrue(furnace_reject.get("isError", False), furnace_reject)
            self.assertEqual(
                furnace_reject["content"][0]["text"], "not assembling-machine"
            )

            print(
                f"[live] set_recipe assembler={assembler_pos} furnace={furnace_pos} ok"
            )
        finally:
            try:
                _set_recipe_enabled("iron-gear-wheel", True)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] recipe enable teardown warn: {exc}")
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001 — teardown best-effort
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

    def test_get_item_catalog(self) -> None:
        """Live get_item: craft cost, place_cost, locked unlock_path, unknown item (#258/#271)."""
        session = self._shared
        try:
            session.initialize()
            session.notify("notifications/initialized")

            gear = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "iron-gear-wheel"}},
            )["result"]
            self.assertFalse(gear.get("isError", False), gear)
            gear_obj = json.loads(gear["content"][0]["text"])
            self.assertEqual(gear_obj.get("matched"), 1)
            gear_row = (gear_obj.get("items") or [None])[0]
            self.assertIsInstance(gear_row, dict)
            self.assertEqual(gear_row.get("name"), "iron-gear-wheel")
            recipes = gear_row.get("recipes") or []
            self.assertGreaterEqual(len(recipes), 1)
            self.assertTrue(
                any(
                    any(
                        ing.get("name") == "iron-plate" and int(ing.get("amount") or 0) >= 1
                        for ing in (rec.get("ingredients") or [])
                        if isinstance(ing, dict)
                    )
                    for rec in recipes
                    if isinstance(rec, dict)
                ),
                recipes,
            )
            for rec in recipes:
                if isinstance(rec, dict):
                    cat = rec.get("category")
                    self.assertIsInstance(cat, str, rec)
                    self.assertTrue(cat, rec)
            self.assertTrue(gear_row.get("hand_craftable") or gear_row.get("unlocked"))
            self.assertEqual(gear_row.get("type"), "item")

            placeable = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "stone-furnace"}},
            )["result"]
            self.assertFalse(placeable.get("isError", False), placeable)
            place_obj = json.loads(placeable["content"][0]["text"])
            place_row = (place_obj.get("items") or [None])[0]
            self.assertIsInstance(place_row, dict)
            self.assertEqual(place_row.get("type"), "item")
            self.assertEqual(place_row.get("place_result"), "stone-furnace")
            self.assertEqual(place_row.get("place_result_type"), "furnace")
            cost = place_row.get("place_cost") or {}
            self.assertEqual(cost.get("name"), "stone-furnace")
            self.assertGreaterEqual(int(cost.get("amount") or 0), 1)

            # Filter spot-checks (#271): placeable rows have place_result; gear is hand-craftable.
            placeable_list = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    "arguments": {
                        "filter": "placeable",
                        "query": "stone-",
                        "limit": 20,
                    },
                },
            )["result"]
            self.assertFalse(placeable_list.get("isError", False), placeable_list)
            placeable_obj = json.loads(placeable_list["content"][0]["text"])
            placeable_items = placeable_obj.get("items") or []
            self.assertGreaterEqual(len(placeable_items), 1, placeable_obj)
            for row in placeable_items:
                if isinstance(row, dict):
                    self.assertIsNotNone(row.get("place_result"), row)

            hand = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    "arguments": {
                        "filter": "hand-craftable",
                        "query": "iron-gear",
                    },
                },
            )["result"]
            self.assertFalse(hand.get("isError", False), hand)
            hand_obj = json.loads(hand["content"][0]["text"])
            hand_names = {
                row.get("name")
                for row in (hand_obj.get("items") or [])
                if isinstance(row, dict)
            }
            self.assertIn("iron-gear-wheel", hand_names, hand_obj)

            by_type = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    # 2.1 reclassified 1.1 "tool" items (gun/ammo/armor split);
                    # no prototype carries type "tool" anymore — filter on a
                    # type that still exists (#767).
                    "arguments": {"type": "gun", "limit": 20},
                },
            )["result"]
            self.assertFalse(by_type.get("isError", False), by_type)
            by_type_obj = json.loads(by_type["content"][0]["text"])
            by_type_items = by_type_obj.get("items") or []
            self.assertGreaterEqual(len(by_type_items), 1, by_type_obj)
            for row in by_type_items:
                if isinstance(row, dict):
                    self.assertEqual(row.get("type"), "gun", row)

            # Early locked recipe item: assembler-1 needs automation tech unlock.
            locked = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "assembling-machine-1"}},
            )["result"]
            self.assertFalse(locked.get("isError", False), locked)
            locked_obj = json.loads(locked["content"][0]["text"])
            locked_row = (locked_obj.get("items") or [None])[0]
            self.assertIsInstance(locked_row, dict)
            # Map-tolerant: either locked now, or already unlocked in this save.
            if locked_row.get("locked"):
                paths = []
                for rec in locked_row.get("recipes") or []:
                    if isinstance(rec, dict):
                        paths.extend(rec.get("unlock_path") or [])
                self.assertTrue(paths, locked_row)

            unknown = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "not-a-real-item-xyz"}},
            )["result"]
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown item")

            bad = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {}},
            )["result"]
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "bad arguments")

            # Pre-place orientation (#546): fluids / inserter / belt.
            for iname, expect_key in (
                ("steam-engine", "fluid_ports_by_direction"),
                ("boiler", "fluid_ports_by_direction"),
                ("burner-inserter", "inserter"),
                ("transport-belt", "belt"),
                ("small-electric-pole", "electric_pole"),
            ):
                ori_res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": iname}},
                )["result"]
                self.assertFalse(ori_res.get("isError", False), (iname, ori_res))
                ori_row = (json.loads(ori_res["content"][0]["text"]).get("items") or [None])[0]
                self.assertIsInstance(ori_row, dict, iname)
                orientation = ori_row.get("orientation")
                self.assertIsInstance(orientation, dict, ori_row)
                self.assertEqual(orientation.get("reference_direction"), "north")
                self.assertIs(orientation.get("reference_mirroring"), False)
                self.assertIn(expect_key, orientation, orientation)
                if expect_key == "fluid_ports_by_direction":
                    by_dir = orientation["fluid_ports_by_direction"]
                    self.assertIsInstance(by_dir, dict, by_dir)
                    for cardinal in ("north", "east", "south", "west"):
                        self.assertIn(cardinal, by_dir, by_dir)
                        self.assertIsInstance(by_dir[cardinal], list, by_dir)
                        self.assertGreaterEqual(len(by_dir[cardinal]), 1, (iname, cardinal))
                elif expect_key == "inserter":
                    ins = orientation["inserter"]
                    self.assertIsInstance(ins.get("pickup"), dict, ins)
                    self.assertIsInstance(ins.get("drop"), dict, ins)
                elif expect_key == "belt":
                    self.assertEqual(
                        orientation["belt"].get("items_move"), "place_direction", orientation
                    )
                elif expect_key == "electric_pole":
                    pole = orientation["electric_pole"]
                    self.assertIsInstance(pole.get("supply_area_distance"), (int, float), pole)
                    self.assertIsInstance(pole.get("supply_area_span"), (int, float), pole)
                    self.assertAlmostEqual(
                        float(pole["supply_area_span"]),
                        float(pole["supply_area_distance"]) * 2,
                        places=5,
                    )
                    self.assertIsInstance(pole.get("maximum_wire_distance"), (int, float), pole)
                    self.assertGreater(float(pole["maximum_wire_distance"]), 0, pole)
                    self.assertEqual(
                        pole.get("wire_connects_within"),
                        "min_maximum_wire_distance",
                        pole,
                    )
                    self.assertNotIn("wire_reach", pole)
                    self.assertNotIn("max_wire_distance", pole)

            # Non-orientable placeable omits orientation (or lacks fluid/inserter/belt).
            furnace_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "stone-furnace"}},
            )["result"]
            self.assertFalse(furnace_res.get("isError", False), furnace_res)
            furnace_row = (json.loads(furnace_res["content"][0]["text"]).get("items") or [None])[0]
            furnace_ori = (furnace_row or {}).get("orientation")
            if isinstance(furnace_ori, dict):
                self.assertNotIn("fluid_ports_by_direction", furnace_ori)
                self.assertNotIn("inserter", furnace_ori)
                self.assertNotIn("belt", furnace_ori)

            # Placeable boxes: collision_box / selection_box with left_top / right_bottom.
            for box_name in ("stone-furnace", "assembling-machine-1", "transport-belt"):
                box_res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": box_name}},
                )["result"]
                self.assertFalse(box_res.get("isError", False), (box_name, box_res))
                box_row = (json.loads(box_res["content"][0]["text"]).get("items") or [None])[0]
                self.assertIsInstance(box_row, dict, box_name)
                for key in ("collision_box", "selection_box"):
                    box = box_row.get(key)
                    self.assertIsInstance(box, dict, (box_name, key, box_row))
                    for corner in ("left_top", "right_bottom"):
                        pt = box.get(corner)
                        self.assertIsInstance(pt, dict, (box_name, key, corner))
                        self.assertIsInstance(pt.get("x"), (int, float), pt)
                        self.assertIsInstance(pt.get("y"), (int, float), pt)
                    self.assertLess(box["left_top"]["x"], box["right_bottom"]["x"], box)
                    self.assertLess(box["left_top"]["y"], box["right_bottom"]["y"], box)

            # Fuel energy (#670): wood/coal compare; non-fuel omits; filter=fuel.
            wood_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "wood"}},
            )["result"]
            self.assertFalse(wood_res.get("isError", False), wood_res)
            wood_row = (json.loads(wood_res["content"][0]["text"]).get("items") or [None])[0]
            self.assertIsInstance(wood_row, dict)
            wood_fuel = wood_row.get("fuel")
            self.assertIsInstance(wood_fuel, dict, wood_row)
            self.assertIn("value_j", wood_fuel)
            self.assertIn("value_mj", wood_fuel)
            self.assertGreater(float(wood_fuel["value_j"]), 0)
            self.assertAlmostEqual(
                float(wood_fuel["value_mj"]),
                float(wood_fuel["value_j"]) / 1e6,
                places=5,
            )

            coal_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "coal"}},
            )["result"]
            self.assertFalse(coal_res.get("isError", False), coal_res)
            coal_row = (json.loads(coal_res["content"][0]["text"]).get("items") or [None])[0]
            self.assertIsInstance(coal_row, dict)
            coal_fuel = coal_row.get("fuel")
            self.assertIsInstance(coal_fuel, dict, coal_row)
            self.assertGreaterEqual(
                float(coal_fuel["value_mj"]),
                float(wood_fuel["value_mj"]),
                (coal_fuel, wood_fuel),
            )
            # Vanilla golden pair when present.
            if abs(float(wood_fuel["value_mj"]) - 2.0) < 1e-6:
                self.assertAlmostEqual(float(coal_fuel["value_mj"]), 4.0, places=5)

            plate_res = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"name": "iron-plate"}},
            )["result"]
            self.assertFalse(plate_res.get("isError", False), plate_res)
            plate_row = (json.loads(plate_res["content"][0]["text"]).get("items") or [None])[0]
            self.assertIsInstance(plate_row, dict)
            self.assertNotIn("fuel", plate_row)

            fuel_list = session.request(
                "tools/call",
                {
                    "name": "get_item",
                    "arguments": {"filter": "fuel", "limit": 20},
                },
            )["result"]
            self.assertFalse(fuel_list.get("isError", False), fuel_list)
            fuel_obj = json.loads(fuel_list["content"][0]["text"])
            fuel_items = fuel_obj.get("items") or []
            self.assertGreaterEqual(len(fuel_items), 1, fuel_obj)
            for row in fuel_items:
                if isinstance(row, dict):
                    self.assertIsInstance(row.get("fuel"), dict, row)
                    self.assertIn("value_mj", row["fuel"])

            bad_fuel_filter = session.request(
                "tools/call",
                {"name": "get_item", "arguments": {"filter": "not-a-filter"}},
            )["result"]
            self.assertTrue(bad_fuel_filter.get("isError", False), bad_fuel_filter)
            self.assertEqual(bad_fuel_filter["content"][0]["text"], "bad arguments")

            print("[live] get_item catalog ok")
        finally:
            session.close()

    def test_get_item_search_filter_rework(self) -> None:
        """#731 live gates: query substring, AND filter, mineable/module, batch
        name + missing, entity_type/group/ingredient, compact vs detail=true,
        prefix removal.
        """
        session = self._shared

        def call(arguments):
            return session.request(
                "tools/call", {"name": "get_item", "arguments": arguments}
            )["result"]

        def call_ok(arguments):
            res = call(arguments)
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        try:
            session.initialize()
            session.notify("notifications/initialized")

            # query: case-insensitive plain substring; compact rows default.
            drill = call_ok({"query": "drill"})
            self.assertFalse(drill["detail"])
            drill_names = {row["name"] for row in drill["items"]}
            self.assertIn("burner-mining-drill", drill_names)
            self.assertIn("electric-mining-drill", drill_names)
            for row in drill["items"]:
                self.assertNotIn("orientation", row)
                self.assertNotIn("recipes", row)
                self.assertIn("recipe_count", row)
            upper = call_ok({"query": "DRILL"})
            self.assertEqual(
                {row["name"] for row in upper["items"]}, drill_names
            )

            # AND filter: unlocked AND placeable only (no locked placeables,
            # no non-placeable unlocked intermediates).
            both = call_ok({"filter": ["unlocked", "placeable"]})
            self.assertGreaterEqual(len(both["items"]), 1, both)
            for row in both["items"]:
                self.assertTrue(row.get("unlocked"), row)
                self.assertIsNotNone(row.get("place_result"), row)

            # mineable + module tokens.
            mineable = call_ok({"filter": "mineable"})
            mine_names = {row["name"] for row in mineable["items"]}
            for ore in (
                "iron-ore",
                "copper-ore",
                "coal",
                "stone",
                "uranium-ore",
            ):
                self.assertIn(ore, mine_names)
            module = call_ok({"filter": "module"})
            self.assertGreaterEqual(len(module["items"]), 1, module)
            for row in module["items"]:
                self.assertEqual(row.get("type"), "module", row)

            # Batch name: requested order + missing; full rows by default.
            batch = call_ok(
                {"name": ["iron-ore", "stone-furnace", "nonexistent-xyz"]}
            )
            self.assertTrue(batch["detail"])
            self.assertEqual(batch["missing"], ["nonexistent-xyz"])
            self.assertEqual(
                [row["name"] for row in batch["items"]],
                ["iron-ore", "stone-furnace"],
            )
            for row in batch["items"]:
                self.assertIn("recipes", row)
            # Single-string unknown keeps the old error contract.
            unknown = call({"name": "nonexistent-xyz"})
            self.assertTrue(unknown.get("isError", False), unknown)
            self.assertEqual(unknown["content"][0]["text"], "unknown item")

            # entity_type / group / ingredient selectors (AND with filter).
            drills = call_ok({"entity_type": "mining-drill"})
            self.assertIn(
                "burner-mining-drill", {r["name"] for r in drills["items"]}
            )
            for row in drills["items"]:
                self.assertEqual(
                    row.get("place_result_type"), "mining-drill", row
                )
            logistics = call_ok({"group": "logistics", "filter": "unlocked"})
            self.assertGreaterEqual(len(logistics["items"]), 1, logistics)
            for row in logistics["items"]:
                self.assertEqual(row.get("group"), "logistics", row)
                self.assertTrue(row.get("unlocked"), row)
            gears = call_ok({"ingredient": "iron-plate", "filter": "unlocked"})
            self.assertIn(
                "iron-gear-wheel", {r["name"] for r in gears["items"]}
            )
            for row in gears["items"]:
                self.assertTrue(row.get("unlocked"), row)

            # detail=true browse returns full rows (recipes + boxes).
            full = call_ok({"query": "stone-furnace", "detail": True})
            self.assertTrue(full["detail"])
            full_row = full["items"][0]
            self.assertIn("recipes", full_row)
            self.assertIn("collision_box", full_row)
            self.assertNotIn("missing", full)

            # prefix is gone (consultant decision on #731).
            bad = call({"prefix": "iron"})
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "bad arguments")

            print("[live] get_item search/filter rework ok")
        finally:
            session.close()

    def test_get_item_fluid_catalog(self) -> None:
        """#807 live gates: fluid rows in get_item (plan acceptance).

        petroleum-gas / sulfuric-acid / crude-oil exact lookups, query="oil"
        mixed item+fluid, filter="fluid" only-fluid rows, ingredient reverse
        lookup through a fluid, batch name + missing decode. Vanilla fluids
        carry no fuel_value > 0 — the sparse fuel block is deliberately NOT
        asserted here (#806 lesson: never assert what live data cannot show).
        """
        session = self._shared

        def call(arguments):
            return session.request(
                "tools/call", {"name": "get_item", "arguments": arguments}
            )["result"]

        def call_ok(arguments):
            res = call(arguments)
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        try:
            session.initialize()
            session.notify("notifications/initialized")

            # petroleum-gas: fluid row + producing refinery recipes.
            pgas = call_ok({"name": "petroleum-gas"})
            self.assertTrue(pgas["detail"])
            pgas_row = pgas["items"][0]
            self.assertEqual(pgas_row["name"], "petroleum-gas")
            self.assertEqual(pgas_row["type"], "fluid")
            self.assertFalse(pgas_row["hand_craftable"])
            self.assertIsInstance(
                pgas_row.get("default_temperature"), (int, float)
            )
            pgas_recipes = {
                rec["name"] for rec in pgas_row.get("recipes", [])
            }
            self.assertIn("basic-oil-processing", pgas_recipes)
            self.assertIn("advanced-oil-processing", pgas_recipes)
            for rec in pgas_row.get("recipes", []):
                self.assertIn("energy", rec)
                self.assertIsInstance(rec.get("ingredients"), list)
                self.assertIsInstance(rec.get("products"), list)
                self.assertIsInstance(rec.get("unlock_path"), list)

            # sulfuric-acid: fluid row + its own-name recipe.
            acid = call_ok({"name": "sulfuric-acid"})
            acid_row = acid["items"][0]
            self.assertEqual(acid_row["type"], "fluid")
            self.assertIn(
                "sulfuric-acid",
                {rec["name"] for rec in acid_row.get("recipes", [])},
            )

            # crude-oil: fluid row; no recipe gate (pumpjack fluid), but the
            # #802 mining metadata is unconditional (#807): basic-fluid / 1.0.
            crude = call_ok({"name": "crude-oil"})
            crude_row = crude["items"][0]
            self.assertEqual(crude_row["type"], "fluid")
            mining = crude_row.get("mining")
            self.assertIsInstance(mining, dict)
            self.assertEqual(mining.get("category"), "basic-fluid")
            self.assertEqual(mining.get("mining_time"), 1.0)

            # query="oil": mixed item + fluid rows in one browse.
            oilq = call_ok({"query": "oil", "limit": 100})
            oil_names = {row["name"] for row in oilq["items"]}
            self.assertIn("oil-refinery", oil_names)
            for fluid_name in ("crude-oil", "heavy-oil", "light-oil"):
                self.assertIn(fluid_name, oil_names)
            oil_types = {row["type"] for row in oilq["items"]}
            self.assertIn("fluid", oil_types)

            # filter="fluid": only fluid rows; known fluids present.
            fluids = call_ok({"filter": "fluid", "limit": 100})
            self.assertGreaterEqual(len(fluids["items"]), 1, fluids)
            for row in fluids["items"]:
                self.assertEqual(row.get("type"), "fluid", row)
            fluid_names = {row["name"] for row in fluids["items"]}
            for expected in (
                "water",
                "steam",
                "crude-oil",
                "petroleum-gas",
                "sulfuric-acid",
                "lubricant",
            ):
                self.assertIn(expected, fluid_names)

            # ingredient reverse lookup through a fluid ingredient.
            via_pgas = call_ok({"ingredient": "petroleum-gas"})
            via_names = {row["name"] for row in via_pgas["items"]}
            self.assertIn("plastic-bar", via_names)
            self.assertIn("sulfur", via_names)

            # Batch name decode: fluid row + missing[] for the unknown.
            batch = call_ok(
                {"name": ["petroleum-gas", "nonexistent-fluid-xyz"]}
            )
            self.assertEqual(batch["missing"], ["nonexistent-fluid-xyz"])
            self.assertEqual(
                [row["name"] for row in batch["items"]], ["petroleum-gas"]
            )
            self.assertEqual(batch["items"][0]["type"], "fluid")

            print("[live] get_item fluid catalog ok")
        finally:
            session.close()

    def test_get_item_throughput_module_stats(self) -> None:
        """#728: recipes[].energy + machine_stats / module — exact live units.

        Unit-conversion gates (plan: live adjudicates the constants):
        craft seconds = energy; watts = engine energy/tick * 60;
        belt items/sec = belt_speed * 480.
        """
        session = self._shared
        try:
            session.initialize()

            def row_for(name: str) -> dict:
                res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": name}},
                )["result"]
                self.assertFalse(res.get("isError", False), (name, res))
                rows = json.loads(res["content"][0]["text"]).get("items") or []
                self.assertEqual(len(rows), 1, name)
                return rows[0]

            def recipe_named(row: dict, rname: str) -> dict:
                for rec in row.get("recipes") or []:
                    if isinstance(rec, dict) and rec.get("name") == rname:
                        return rec
                self.fail(f"recipe {rname} missing from {row.get('name')}")

            # (a) exact craft seconds at speed 1 — even while the recipe is
            # locked (fresh world: no research done).
            red = recipe_named(
                row_for("automation-science-pack"), "automation-science-pack"
            )
            self.assertEqual(float(red.get("energy")), 5.0, red)
            green = recipe_named(
                row_for("logistic-science-pack"), "logistic-science-pack"
            )
            self.assertEqual(float(green.get("energy")), 6.0, green)

            # (b) machine stats: crafting speed + watts (energy/tick * 60).
            asm = row_for("assembling-machine-1")
            asm_stats = asm.get("machine_stats")
            self.assertIsInstance(asm_stats, dict, asm)
            self.assertEqual(float(asm_stats.get("crafting_speed")), 0.5, asm_stats)
            self.assertEqual(
                float(asm_stats.get("max_energy_usage_w")), 75000.0, asm_stats
            )
            self.assertIn(
                "crafting", asm_stats.get("crafting_categories") or [], asm_stats
            )
            furnace = row_for("stone-furnace")
            furn_stats = furnace.get("machine_stats")
            self.assertIsInstance(furn_stats, dict, furnace)
            self.assertEqual(float(furn_stats.get("crafting_speed")), 1.0, furn_stats)
            boiler = row_for("boiler")
            boiler_stats = boiler.get("machine_stats")
            self.assertIsInstance(boiler_stats, dict, boiler)
            self.assertEqual(
                float(boiler_stats.get("max_energy_usage_w")), 1800000.0, boiler_stats
            )
            steam = row_for("steam-engine")
            steam_stats = steam.get("machine_stats")
            self.assertIsInstance(steam_stats, dict, steam)
            self.assertEqual(
                float(steam_stats.get("max_energy_production_w")), 900000.0, steam_stats
            )

            # (c) mining drill: mining_speed + module_slots + resource cats.
            drill = row_for("electric-mining-drill")
            drill_stats = drill.get("machine_stats")
            self.assertIsInstance(drill_stats, dict, drill)
            self.assertEqual(float(drill_stats.get("mining_speed")), 0.5, drill_stats)
            self.assertEqual(int(drill_stats.get("module_slots")), 3, drill_stats)
            self.assertTrue(drill_stats.get("resource_categories"), drill_stats)

            # (d) belt: items/sec = belt_speed * 480 (yellow 0.03125 -> 15/s).
            belt = row_for("transport-belt")
            belt_stats = belt.get("machine_stats")
            self.assertIsInstance(belt_stats, dict, belt)
            self.assertEqual(
                float(belt_stats.get("belt_items_per_sec")), 15.0, belt_stats
            )
            self.assertAlmostEqual(
                float(belt_stats.get("belt_speed")), 0.03125, places=6
            )

            # (d2) pipe-to-ground: underground reach WITHOUT belt_speed
            # (independent max_underground_distance section — #790 review).
            pipe = row_for("pipe-to-ground")
            pipe_stats = pipe.get("machine_stats")
            self.assertIsInstance(pipe_stats, dict, pipe)
            self.assertGreater(
                int(pipe_stats.get("max_underground_distance")), 0, pipe_stats
            )
            self.assertNotIn("belt_speed", pipe_stats, pipe_stats)

            # (e) module item specs: effects keep non-nil numeric keys.
            speed_mod = row_for("speed-module")
            self.assertEqual(speed_mod.get("type"), "module", speed_mod)
            mod = speed_mod.get("module")
            self.assertIsInstance(mod, dict, speed_mod)
            effects = mod.get("effects") or {}
            self.assertGreater(float(effects.get("speed")), 0.0, mod)

            # (f) non-machines omit both sparse fields (back-compat).
            for plain in ("iron-plate", "wooden-chest"):
                row = row_for(plain)
                self.assertNotIn("machine_stats", row, plain)
                self.assertNotIn("module", row, plain)

            print("[live] get_item throughput/module stats ok")
        finally:
            session.close()

    def test_get_item_resource_mining_metadata(self) -> None:
        """#802: sparse mining block on mined resource items — live values.

        Acceptance gates (plan): iron-ore mining_time 1.0 + category
        basic-solid and no required_fluid; uranium-ore mining_time 2.0 +
        sulfuric-acid + fluid_amount (the live 2.1 value adjudicates the
        prototype number — do not write unit claims from memory); iron-plate
        omits mining entirely (sparse/additive, #885/#886 no-hardcode).
        """
        session = self._shared
        try:
            session.initialize()

            def row_for(name: str) -> dict:
                res = session.request(
                    "tools/call",
                    {"name": "get_item", "arguments": {"name": name}},
                )["result"]
                self.assertFalse(res.get("isError", False), (name, res))
                rows = json.loads(res["content"][0]["text"]).get("items") or []
                self.assertEqual(len(rows), 1, name)
                return rows[0]

            # (a) iron-ore: fast-path same-name resource entity.
            iron = row_for("iron-ore")
            mining = iron.get("mining")
            self.assertIsInstance(mining, dict, iron)
            self.assertEqual(mining.get("entity"), "iron-ore", mining)
            self.assertEqual(mining.get("category"), "basic-solid", mining)
            self.assertEqual(float(mining.get("mining_time")), 1.0, mining)
            self.assertNotIn("required_fluid", mining, mining)

            # (b) uranium-ore: required_fluid + fluid_amount (live value).
            uranium = row_for("uranium-ore")
            umining = uranium.get("mining")
            self.assertIsInstance(umining, dict, uranium)
            self.assertEqual(umining.get("entity"), "uranium-ore", umining)
            self.assertEqual(float(umining.get("mining_time")), 2.0, umining)
            self.assertEqual(
                umining.get("required_fluid"), "sulfuric-acid", umining
            )
            self.assertIn("fluid_amount", umining, umining)
            self.assertAlmostEqual(
                float(umining["fluid_amount"]), 10.0, places=6
            )

            # (c) non-mined item omits mining (sparse/additive).
            plate = row_for("iron-plate")
            self.assertNotIn("mining", plate, plate)

            print("[live] get_item resource mining metadata ok")
        finally:
            session.close()

    def test_get_item_crafted_in(self) -> None:
        """#842 live gates: crafted_in crafter list on get_item recipe rows.

        Plan acceptance: smelting / crafting / crafting-with-fluid /
        chemistry item gates + the petroleum-gas fluid-row inheritance
        through the shared recipe_payload_rows builder (#807/#902).
        Dead-field assertion (#806 trap): crafted_in must be non-empty
        wherever the gates expect machines.
        """
        session = self._shared

        def call_ok(arguments):
            res = session.request(
                "tools/call", {"name": "get_item", "arguments": arguments}
            )["result"]
            self.assertFalse(res.get("isError", False), res)
            return json.loads(res["content"][0]["text"])

        def recipe_row(item_name, recipe_name):
            payload = call_ok({"name": item_name})
            rows = payload["items"][0].get("recipes", [])
            for rec in rows:
                if rec["name"] == recipe_name:
                    return rec
            self.fail(f"{item_name}: recipe {recipe_name} not in {rows}")

        try:
            session.initialize()
            session.notify("notifications/initialized")

            # (a) smelting: furnaces craft iron-plate; character and
            # assembling-machine-1 must not appear.
            plate = recipe_row("iron-plate", "iron-plate")
            plate_machines = plate.get("crafted_in")
            self.assertIsInstance(plate_machines, list, plate)
            self.assertGreater(len(plate_machines), 0, plate)
            for machine in (
                "stone-furnace",
                "steel-furnace",
                "electric-furnace",
            ):
                self.assertIn(machine, plate_machines, plate)
            self.assertNotIn("character", plate_machines, plate)
            self.assertNotIn("assembling-machine-1", plate_machines, plate)

            # (b) crafting: assemblers craft iron-gear-wheel.
            gear = recipe_row("iron-gear-wheel", "iron-gear-wheel")
            gear_machines = gear.get("crafted_in")
            self.assertIsInstance(gear_machines, list, gear)
            self.assertGreater(len(gear_machines), 0, gear)
            for machine in (
                "assembling-machine-1",
                "assembling-machine-2",
                "assembling-machine-3",
            ):
                self.assertIn(machine, gear_machines, gear)
            self.assertNotIn("character", gear_machines, gear)

            # (c) crafting-with-fluid: machine-2/3 craft processing-unit,
            # machine-1 must not appear.
            unit = recipe_row("processing-unit", "processing-unit")
            unit_machines = unit.get("crafted_in")
            self.assertIsInstance(unit_machines, list, unit)
            self.assertGreater(len(unit_machines), 0, unit)
            self.assertIn("assembling-machine-2", unit_machines, unit)
            self.assertIn("assembling-machine-3", unit_machines, unit)
            self.assertNotIn("assembling-machine-1", unit_machines, unit)

            # (d) chemistry: chemical-plant crafts plastic-bar.
            plastic = recipe_row("plastic-bar", "plastic-bar")
            self.assertIn(
                "chemical-plant", plastic.get("crafted_in") or [], plastic
            )

            # (e) fluid rows inherit the shared builder (#807/#902):
            # petroleum-gas producing recipes carry crafted_in.
            pgas = call_ok({"name": "petroleum-gas"})
            pgas_recipes = pgas["items"][0].get("recipes", [])
            self.assertTrue(pgas_recipes, pgas)
            for rec in pgas_recipes:
                machines = rec.get("crafted_in")
                self.assertIsInstance(machines, list, rec)
                self.assertGreater(len(machines), 0, rec)
            basic = [
                rec
                for rec in pgas_recipes
                if rec["name"] == "basic-oil-processing"
            ]
            if basic:
                self.assertIn("oil-refinery", basic[0]["crafted_in"], basic)

            print("[live] get_item crafted_in ok")
        finally:
            session.close()

    def test_get_entity_electric_pole_network(self) -> None:
        """#984: isolated pole vs 0-load steam vs loaded steam island.

        Live gate: isolated pole max_production_w == 0; 0-load steam
        pole max_production_w > 0 with matching electric_network_id;
        loaded pole transfer_w / satisfaction / producers. Also
        live-check electric_network_id against LuaElectricSubNetwork.id.
        """
        _force_recreate_agent_character()
        session = self._shared
        placed: list[tuple[str, float, float]] = []
        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            state = json.loads(
                session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]["content"][0]["text"]
            )
            agent = state.get("agent") or {}
            pos = agent.get("position") or {"x": 0, "y": 0}
            px = float(pos.get("x") or 0)
            py = float(pos.get("y") or 0)
            _clear_near_spawn_pad(40.0)

            def clear_pad(x: float, y: float, radius: float) -> None:
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "s.request_to_generate_chunks({x=%s,y=%s}, 2);"
                    "s.force_generate_chunk_requests();"
                    "for _,e in pairs(s.find_entities_filtered{"
                    "position={x=%s,y=%s},radius=%s}) do "
                    "if e.valid and e.name~='character' "
                    "and e.type~='tree' and e.type~='resource' then "
                    "e.destroy() end end;"
                    "rcon.print('cleared')"
                ) % (x, y, x, y, radius)
                _rcon_exec("/silent-command " + lua)

            def place_at(name: str, x: float, y: float) -> bool:
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    "s.request_to_generate_chunks({x=%s,y=%s}, 1);"
                    "s.force_generate_chunk_requests();"
                    "local e=s.create_entity{name='%s',"
                    "position={x=%s,y=%s},force=f,raise_built=false};"
                    "rcon.print(e and e.valid and 'ok' or 'fail')"
                ) % (x, y, name, x, y)
                return "ok" in _rcon_exec("/silent-command " + lua)

            def sub_id_at(name: str, x: float, y: float) -> str:
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local ents=s.find_entities_filtered{name='%s',"
                    "position={x=%s,y=%s},radius=1};"
                    "local e=ents[1];"
                    "if not (e and e.valid) then rcon.print('nil');"
                    "return end;"
                    "local sub=e.electric_network;"
                    "rcon.print(tostring(e.electric_network_id)..','"
                    "..tostring(sub and sub.id))"
                ) % (name, x, y)
                return _rcon_exec("/silent-command " + lua).strip()

            def feed_steam(x: float, y: float) -> None:
                lua = (
                    "local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local ents=s.find_entities_filtered{"
                    "name='steam-engine',position={x=%s,y=%s},radius=1};"
                    "local e=ents[1];"
                    "if e and e.valid then "
                    "e.set_fluid(1,{name='steam',amount=200,"
                    "temperature=165}) end;"
                    "rcon.print('fed')"
                ) % (x, y)
                _rcon_exec("/silent-command " + lua)

            def body_of(x: float, y: float, name: str) -> dict:
                _ensure_agent_visible(session, x, y, name)
                res = _get_entity_at(session, x, y, name)
                self.assertFalse(res.get("isError", False), res)
                return json.loads(res["content"][0]["text"])

            # Isolated pole far from the steam island.
            iso_x, iso_y = px + 10.5, py + 10.5
            clear_pad(iso_x, iso_y, 6.0)
            self.assertTrue(
                place_at("small-electric-pole", iso_x, iso_y),
                "isolated pole place failed",
            )
            placed.append(("small-electric-pole", iso_x, iso_y))
            _wait_ticks(session, 4)
            iso = body_of(iso_x, iso_y, "small-electric-pole")
            self.assertIsInstance(iso.get("electric_network_id"), int, iso)
            iso_net = iso.get("electric_network") or {}
            self.assertEqual(iso_net.get("max_production_w"), 0, iso)
            self.assertNotIn("producers", iso_net, iso)
            pair = sub_id_at("small-electric-pole", iso_x, iso_y)
            left, _, right = pair.partition(",")
            self.assertEqual(str(iso["electric_network_id"]), left, pair)
            # Live 2.1.28: LuaEntity.electric_network_id is
            # LuaElectricSubNetwork.id + 1 (same grid still shares eid).
            self.assertEqual(int(left), int(right) + 1, pair)

            # Chest is non-electric: id omitted.
            chest_x, chest_y = px + 10.5, py + 13.5
            if place_at("wooden-chest", chest_x, chest_y):
                placed.append(("wooden-chest", chest_x, chest_y))
                chest = body_of(chest_x, chest_y, "wooden-chest")
                self.assertNotIn("electric_network_id", chest, chest)
                self.assertNotIn("electric_network", chest, chest)

            # 0-load steam island: pole + fueled engine with steam.
            pole_x, pole_y = px - 8.5, py + 8.5
            eng_x, eng_y = pole_x + 2.0, pole_y
            clear_pad(pole_x, pole_y, 8.0)
            self.assertTrue(
                place_at("small-electric-pole", pole_x, pole_y),
                "steam pole place failed",
            )
            placed.append(("small-electric-pole", pole_x, pole_y))
            self.assertTrue(
                place_at("steam-engine", eng_x, eng_y),
                "steam-engine place failed",
            )
            placed.append(("steam-engine", eng_x, eng_y))
            feed_steam(eng_x, eng_y)
            _wait_ticks(session, 8)
            feed_steam(eng_x, eng_y)
            _wait_ticks(session, 4)
            pole0 = body_of(pole_x, pole_y, "small-electric-pole")
            eng = body_of(eng_x, eng_y, "steam-engine")
            self.assertEqual(
                pole0.get("electric_network_id"),
                eng.get("electric_network_id"),
                (pole0, eng),
            )
            net0 = pole0.get("electric_network") or {}
            self.assertGreater(net0.get("max_production_w") or 0, 0, pole0)
            pair = sub_id_at("small-electric-pole", pole_x, pole_y)
            left, _, right = pair.partition(",")
            self.assertEqual(
                str(pole0["electric_network_id"]), left, pair
            )
            self.assertEqual(int(left), int(right) + 1, pair)

            # Loaded: assembling-machine consumer on the same pole.
            am_x, am_y = pole_x, pole_y + 3.0
            self.assertTrue(
                place_at("assembling-machine-1", am_x, am_y),
                "consumer place failed",
            )
            placed.append(("assembling-machine-1", am_x, am_y))
            _rcon_exec(
                "/silent-command local s=game.surfaces['nauvis'] "
                "or game.surfaces[1];"
                "local ents=s.find_entities_filtered{"
                "name='assembling-machine-1',"
                f"position={{x={am_x},y={am_y}}},radius=1}};"
                "local e=ents[1];"
                "if e and e.valid then "
                "e.set_recipe('iron-gear-wheel');"
                "local inv=e.get_inventory("
                "defines.inventory.crafter_input);"
                "if inv then inv.insert{name='iron-plate',count=20} "
                "end end; rcon.print('am')"
            )
            feed_steam(eng_x, eng_y)
            # 5s window needs game time after the consumer draws.
            # Engine fluidbox holds 200 steam — refill while waiting.
            for _ in range(6):
                _wait_ticks(session, 60)
                feed_steam(eng_x, eng_y)
            _wait_ticks(session, 8)
            pole1 = body_of(pole_x, pole_y, "small-electric-pole")
            net1 = pole1.get("electric_network") or {}
            self.assertGreater(net1.get("transfer_w") or 0, 0, pole1)
            self.assertGreater(net1.get("satisfaction") or 0, 0, pole1)
            self.assertGreater(net1.get("production_w") or 0, 0, pole1)
            self.assertGreater(net1.get("consumption_w") or 0, 0, pole1)
            producers = net1.get("producers") or []
            names = [
                row.get("name")
                for row in producers
                if isinstance(row, dict)
            ]
            self.assertIn("steam-engine", names, pole1)
            am = body_of(am_x, am_y, "assembling-machine-1")
            self.assertEqual(
                am.get("electric_network_id"),
                pole1.get("electric_network_id"),
                (am, pole1),
            )
            self.assertNotIn("electric_network", am, am)
            print("[live] #984 electric pole network ok")
        finally:
            for name, x, y in placed:
                try:
                    _destroy_nearby(name, x, y)
                except Exception as exc:  # noqa: BLE001
                    print(f"[live] entity teardown warn {name}: {exc}")
            session.close()

