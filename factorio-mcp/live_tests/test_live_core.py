#!/usr/bin/env python3
"""Live RCON tests: core domain (#832 split).

ping/get_state/ticks, starter inventory, chat, production stats. Pure move from the ``factorio-mcp/test_live.py``
monolith: assertions and fixtures unchanged; shared fixtures +
``LiveTestCase`` live in ``live_tests/support.py``. Run standalone:
``cd factorio-mcp && FACTOGENT_LIVE=1 python3 -m unittest live_tests.test_live_core``.
"""

from __future__ import annotations

import json
import os
import time
import unittest
from typing import Any

from live_tests.support import (
    LiveTestCase, _DISTINCT_FIXTURE_ITEMS, _agent_resolve_prelude,
    _agent_unit_still_nil, _clear_character_main,
    _clear_near_spawn_pad,
    _destroy_nearby, _force_recreate_agent_character, _gun_ammo_counts,
    _insert_distinct_main_items, _insert_main_items, _inv_count, _poll,
    _rcon_exec, _rcon_main_item_counts, _remove_main_items,
    _restore_baseline_starters, _seed_production_input_count,
    _set_technologies_researched, _teleport_agent_to_spawn,
    _cancel_all_crafting, _drop_main_items, _find_clear_pad, _fixture_pad,
    _insert_items, _recipe_enabled, _set_game_speed, _set_recipe_enabled,
    _teleport_agent_near,
)
from mcp_milestones import MILESTONES
from mcp_test_support import ROOT, version_pins


def _held_main_items(session: Any) -> list[dict[str, Any]]:
    """Character main rows via get_inventory — #810: get_state.agent.inventory
    is a compact slot summary, so held-item verification reads get_inventory."""
    res = session.request(
        "tools/call", {"name": "get_inventory", "arguments": {}}
    )
    assert not res["result"].get("isError", False), res
    payload = json.loads(res["result"]["content"][0]["text"])
    main = (payload.get("inventories") or {}).get("main") or {}
    items = main.get("items")
    return items if isinstance(items, list) else []


@unittest.skipUnless(os.environ.get("FACTOGENT_LIVE") == "1", "set FACTOGENT_LIVE=1 for live RCON")
class TestCore(LiveTestCase):
    def test_ping_and_get_state(self) -> None:
        session = self._shared
        try:
            session.initialize()
            ping = session.request("tools/call", {"name": "ping", "arguments": {}})
            self.assertFalse(ping["result"].get("isError", False))
            ping_body = json.loads(ping["result"]["content"][0]["text"])
            pins = version_pins()
            self.assertEqual(ping_body["ok"], "pong")
            self.assertEqual(ping_body["mcp_version"], pins["mcp"])
            self.assertEqual(ping_body["mod_version"], pins["mod"])
            self.assertEqual(ping_body["factorio_version"], pins["factorio"])
            # Seed sidecar fields (#703): present on every success path; types
            # int|null / str|null; consistent with the configured sidecar when
            # present. Read-only — no console command (achievements).
            self.assertIn("seed", ping_body)
            self.assertIn("seed_source", ping_body)
            seed = ping_body["seed"]
            self.assertTrue(seed is None or isinstance(seed, int), ping_body)
            self.assertEqual(
                ping_body["seed_source"],
                "launcher-recorded" if seed is not None else None,
            )
            seed_file = os.environ.get("FACTOGENT_SEED_FILE", "").strip()
            if not seed_file:
                cache = os.environ.get("FACTOGENT_CACHE", "").strip()
                base = cache or os.path.join(str(ROOT), ".cache")
                seed_file = os.path.join(base, "map-seed")
            try:
                with open(seed_file, encoding="utf-8") as fh:
                    recorded = int(fh.read().strip())
            except (OSError, ValueError):
                recorded = None
            self.assertEqual(seed, recorded, "ping seed disagrees with sidecar file")
            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError", False))
            self.assertIsInstance(json.loads(state["result"]["content"][0]["text"])["tick"], int)
        finally:
            session.close()

    def test_tick_on_ok_replies(self) -> None:
        """ping / observe_counts / get_inventory all carry int tick >= 0 (#800).

        Monotonic across consecutive calls: game time only advances. Read-only.
        """
        session = self._shared
        try:
            session.initialize()
            state = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )
            self.assertFalse(state["result"].get("isError", False))
            state_obj = json.loads(state["result"]["content"][0]["text"])
            agent = state_obj.get("agent") or {}
            pos = agent.get("position") or {"x": 0, "y": 0}
            ticks: list[int] = []
            calls = (
                ("ping", {}),
                ("observe_counts", {"x": pos["x"], "y": pos["y"]}),
                ("get_inventory", {}),
            )
            for name, args in calls:
                result = session.request(
                    "tools/call", {"name": name, "arguments": args}
                )
                self.assertFalse(
                    result["result"].get("isError", False), f"{name}: {result}"
                )
                body = json.loads(result["result"]["content"][0]["text"])
                self.assertIn("tick", body, f"{name} ok reply missing tick")
                tick = body["tick"]
                self.assertIsInstance(tick, int)
                self.assertGreaterEqual(tick, 0)
                ticks.append(tick)
            for prev, nxt in zip(ticks, ticks[1:]):
                self.assertLessEqual(
                    prev, nxt, "tick went backwards between calls"
                )
        finally:
            session.close()

    def test_get_state_agent_stats(self) -> None:
        """#805: live effective character stats on get_state.agent.stats.

        Orphan-character reads (unattached LuaEntity): the ≈10 reach /
        ≈2.7 resource-reach live expectations are the real acceptance gate —
        a detached character's max-uint / max-double sentinel must not pass
        as success (pcall + prototype fallback cannot catch a positive
        sentinel, #805 audit). Stacking probe: known character + force
        modifiers written on the live entities via RCON must compose
        additively in the effective values before the formula is documented
        (#805 plan §1 gate; the force side alone is documented in
        runtime-api.json — never write stacking semantics from memory).
        """
        session = self._shared
        try:
            session.initialize()

            # World-ready bootstrap gives the agent; poll for it (fresh world).
            agent_payload = None
            for _ in range(20):
                time.sleep(_poll(0.25))
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                self.assertFalse(state.get("isError", False), state)
                agent_payload = json.loads(state["content"][0]["text"]).get("agent")
                if agent_payload:
                    break
            self.assertIsInstance(
                agent_payload, dict, "expected get_state.agent after bootstrap"
            )
            stats = agent_payload.get("stats")
            self.assertIsInstance(stats, dict, f"expected agent.stats: {agent_payload}")
            for field in (
                "mining_speed",
                "crafting_speed",
                "running_speed_tiles_per_sec",
                "reach_distance",
                "resource_reach_distance",
            ):
                self.assertIn(field, stats, f"agent.stats missing {field}: {stats}")

            # Baseline (zero modifiers): vanilla character mining 0.5 /
            # crafting 1.0; running > 0 (≈9 tiles/s on grass — the live
            # character_running_speed must work on an unattached entity);
            # reach ≈10 / resource-reach ≈2.7 (sentinel gate).
            self.assertAlmostEqual(stats["mining_speed"], 0.5, places=3)
            self.assertAlmostEqual(stats["crafting_speed"], 1.0, places=3)
            running = stats["running_speed_tiles_per_sec"]
            self.assertGreater(running, 0.0)
            self.assertLess(running, 100.0, f"implausible running speed: {running}")
            self.assertAlmostEqual(running, 9.0, delta=2.0, msg=stats)
            self.assertAlmostEqual(stats["reach_distance"], 10.0, delta=0.5)
            self.assertAlmostEqual(stats["resource_reach_distance"], 2.7, delta=0.5)
            print(f"[live] #805 baseline stats: {stats}")

            # Live-field proof: the helper's running_speed_tiles_per_sec is
            # the raw LuaControl.character_running_speed * 60 (not the
            # prototype fallback) — read the raw value on the orphan entity.
            unit = agent_payload.get("unit_number")
            raw = _rcon_exec(
                "/silent-command "
                + _agent_resolve_prelude()
                + "local target=nil;"
                "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
                "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then target=e; break end end;"
                "if not target then rcon.print('no-character') "
                "else rcon.print(target.character_running_speed) end"
            )
            try:
                raw_speed = float(raw.strip())
            except (ValueError, AttributeError):
                self.fail(
                    "character_running_speed not readable on the orphan "
                    f"entity (helper would fall back to prototype): {raw!r}"
                )
            self.assertAlmostEqual(
                raw_speed * 60, running, places=6, msg=f"raw={raw!r} stats={stats}"
            )

            # Stacking probe (#805 plan §1): set known modifiers on the live
            # entities, compare the effective values, restore. Character-only
            # and force-only each scale by (1 + 0.5); both together compose
            # additively (1 + 0.5 + 0.5) — the hypothesis the docs may carry
            # only after this probe passes.
            def _set_mods(char_mining, char_craft, force_mining, force_craft):
                lua = (
                    _agent_resolve_prelude()
                    + "if not (surf and force) then rcon.print('no-surface') return end;"
                    "local target=nil;"
                    "for _,e in pairs(surf.find_entities_filtered{name='character',force=force}) do "
                    "if e.valid and ((unit and e.unit_number==unit) or (not unit)) then target=e; break end end;"
                    "if not target then rcon.print('no-character') return end;"
                    f"target.character_mining_speed_modifier = {char_mining};"
                    f"target.character_crafting_speed_modifier = {char_craft};"
                    f"force.manual_mining_speed_modifier = {force_mining};"
                    f"force.manual_crafting_speed_modifier = {force_craft};"
                    "rcon.print('ok')"
                )
                out = _rcon_exec(f"/silent-command {lua}")
                self.assertIn("ok", out, f"modifier set failed: {out!r}")

            def _read_stats():
                state = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                self.assertFalse(state.get("isError", False), state)
                return json.loads(state["content"][0]["text"]).get("agent", {}).get("stats")

            try:
                _set_mods(0.5, 0.5, 0.0, 0.0)
                s = _read_stats()
                self.assertAlmostEqual(s["mining_speed"], 0.75, places=3)
                self.assertAlmostEqual(s["crafting_speed"], 1.5, places=3)

                _set_mods(0.0, 0.0, 0.5, 0.5)
                s = _read_stats()
                self.assertAlmostEqual(s["mining_speed"], 0.75, places=3)
                self.assertAlmostEqual(s["crafting_speed"], 1.5, places=3)

                _set_mods(0.5, 0.5, 0.5, 0.5)
                s = _read_stats()
                self.assertAlmostEqual(s["mining_speed"], 1.0, places=3)
                self.assertAlmostEqual(s["crafting_speed"], 2.0, places=3)
                print("[live] #805 stacking probe: additive (1 + char_mod + force_mod) confirmed")
            finally:
                _set_mods(0.0, 0.0, 0.0, 0.0)
            s = _read_stats()
            self.assertAlmostEqual(s["mining_speed"], 0.5, places=3)
            self.assertAlmostEqual(s["crafting_speed"], 1.0, places=3)

            # No-spawn invariant: with the character destroyed, get_state
            # stays agent-less (hence stats-less) and never spawns; a write
            # ensure recreates the body (#225 pattern — restore the baseline
            # starters for downstream tests).
            _force_recreate_agent_character()
            for _ in range(6):
                time.sleep(_poll(0.25))
                state_miss = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                self.assertFalse(state_miss.get("isError", False), state_miss)
                self.assertNotIn("agent", json.loads(state_miss["content"][0]["text"]))
                self.assertTrue(
                    _agent_unit_still_nil(),
                    "tick must not auto-respawn after destroy",
                )
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            state_after = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            agent_after = json.loads(state_after["content"][0]["text"]).get("agent")
            self.assertIsInstance(agent_after, dict, "write ensure must recreate agent")
            self.assertIsInstance(agent_after.get("stats"), dict)
            _restore_baseline_starters()
            print("[live] #805 agent.stats ok (baseline + stacking + no-spawn)")
        finally:
            session.close()

    def test_character_readable_before_write_and_no_tick_respawn(self) -> None:
        """World-ready bootstrap: reads see agent before write; destroy does not tick-respawn (#225).

        Seed/version-agnostic (#767): the mod bootstraps at world init and
        grants baseline starters **once per save** (``agent_starters_granted``
        in mod storage — console cannot re-trigger it, #248/#310), so part 1
        reads that ready state with zero MCP writes on the fresh-world
        contract. The destroy cycle then proves no tick auto-respawn, and the
        write-ensure recreate restores the baseline fixture for downstream
        tests (the recreated body is legitimately empty).
        """
        import time

        session = self._shared
        try:
            session.initialize()
            # World-ready: reads see the agent with no MCP write (init bootstrap).
            agent_payload = None
            for _ in range(20):
                time.sleep(_poll(0.25))
                state = session.request("tools/call", {"name": "get_state", "arguments": {}})[
                    "result"
                ]
                self.assertFalse(state.get("isError", False), state)
                agent_payload = json.loads(state["content"][0]["text"]).get("agent")
                if agent_payload:
                    break
            self.assertIsInstance(agent_payload, dict, "expected get_state.agent after bootstrap")
            self.assertIn("unit_number", agent_payload)

            inv = session.request("tools/call", {"name": "get_inventory", "arguments": {}})[
                "result"
            ]
            self.assertFalse(inv.get("isError", False), inv)
            inv_obj = json.loads(inv["content"][0]["text"])
            self.assertTrue(inv_obj["ok"])
            main_items = inv_obj["inventories"]["main"]["items"]
            for name in ("burner-mining-drill", "stone-furnace", "wood"):
                self.assertEqual(
                    _inv_count(main_items, name),
                    1,
                    f"expected starter {name} after bootstrap: {main_items}",
                )
            self.assertEqual(
                _inv_count(main_items, "iron-plate"),
                0,
                f"project starters must not grant iron-plate: {main_items}",
            )
            pos = agent_payload.get("position") or {"x": 0, "y": 0}
            observe = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": float(pos.get("x") or 0),
                        "y": float(pos.get("y") or 0),
                        "type": "character",
                        "radius": 8,
                    },
                },
            )["result"]
            self.assertFalse(observe.get("isError", False), observe)
            obs_obj = json.loads(observe["content"][0]["text"])
            self.assertGreaterEqual(
                int(obs_obj.get("matched") or 0),
                1,
                f"expected observable character after bootstrap: {obs_obj}",
            )
            print(
                f"[live] #225 bootstrap reads-before-write unit={agent_payload.get('unit_number')}"
            )

            # Destroy the body; bootstrapped flag stays set → no tick respawn.
            _force_recreate_agent_character()
            for _ in range(6):
                time.sleep(_poll(0.25))
                missing = session.request(
                    "tools/call", {"name": "get_inventory", "arguments": {}}
                )["result"]
                self.assertTrue(missing.get("isError", False), missing)
                self.assertEqual(missing["content"][0]["text"], "no agent character")
                state_miss = session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]
                self.assertFalse(state_miss.get("isError", False), state_miss)
                self.assertNotIn("agent", json.loads(state_miss["content"][0]["text"]))
                self.assertTrue(_agent_unit_still_nil(), "tick must not auto-respawn after destroy")

            # Write ensure recreates the body. The grant is once-per-save
            # (#338 gate in mod storage), so the recreated body is empty —
            # restore the baseline fixture for downstream tests.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            state_after = session.request(
                "tools/call", {"name": "get_state", "arguments": {}}
            )["result"]
            self.assertFalse(state_after.get("isError", False), state_after)
            agent_after = json.loads(state_after["content"][0]["text"]).get("agent")
            self.assertIsInstance(agent_after, dict, "write ensure must recreate agent")
            self.assertIn("unit_number", agent_after)
            _restore_baseline_starters()
            print("[live] #225 destroy no-respawn + write recreate + baseline restore ok")
        finally:
            session.close()

    def test_project_starter_inventory(self) -> None:
        """Create grants project baseline starters + gun-slot pistol; no re-grant (#338).

        Seed/version-agnostic (#767): the mod grants baseline starters **once
        per save** (mod storage — console cannot re-trigger), so this test
        fixture-clears main, restores the #338 baseline exactly
        (``_restore_baseline_starters``), then asserts the still-valid
        regressions: re-ensure must not double-grant, pistol/magazines live in
        the gun/ammo slots, and spending a starter is never restored. The
        fresh-grant-on-create semantics are covered by #225 part 1 on the
        fresh-world contract.
        """
        session = self._shared
        try:
            session.initialize()
            # Ensure the body exists, then fixture the baseline exactly.
            move1 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 1, "y": 0}},
            )["result"]
            self.assertFalse(move1.get("isError", False), f"move failed: {move1}")
            # #810: write tools no longer echo character inventory.
            self.assertNotIn(
                "inventory", json.loads(move1["content"][0]["text"])
            )
            _clear_character_main()
            _restore_baseline_starters()

            state1 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state1["result"].get("isError", False))
            agent1 = json.loads(state1["result"]["content"][0]["text"]).get("agent") or {}
            inv1 = agent1.get("inventory")
            # #810: compact slot summary — dict shape + capacity invariants.
            self.assertIsInstance(inv1, dict)
            self.assertGreater(inv1.get("slots", 0), 0)
            self.assertGreaterEqual(inv1.get("free_slots", -1), 0)
            self.assertLessEqual(
                inv1.get("free_slots", 0), inv1.get("slots", 0)
            )
            self.assertGreaterEqual(inv1.get("distinct", -1), 0)
            main1 = _held_main_items(session)
            self.assertEqual(inv1.get("distinct"), len(main1))
            print(f"\n[live] starters after baseline fixture inv={inv1}")
            print(f"[live] main={main1}")
            for name in ("burner-mining-drill", "stone-furnace", "wood"):
                self.assertEqual(
                    _inv_count(main1, name),
                    1,
                    f"expected starter {name} after create: {main1}",
                )
            self.assertEqual(
                _inv_count(main1, "iron-plate"),
                0,
                f"project starters must not grant iron-plate: {main1}",
            )
            furnace_before = _inv_count(main1, "stone-furnace")
            drill_before = _inv_count(main1, "burner-mining-drill")
            wood_before = _inv_count(main1, "wood")

            guns = _gun_ammo_counts()
            print(f"[live] gun/ammo slots={guns}")
            self.assertEqual(guns.get("pistol", 0), 1, f"pistol not in gun slot: {guns}")
            self.assertEqual(
                guns.get("magazine", 0), 2, f"expected firearm-magazine×2 in ammo: {guns}"
            )

            # Second ensure-after-find must not double-grant.
            move2 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 2, "y": 0}},
            )["result"]
            self.assertFalse(move2.get("isError", False), f"move2 failed: {move2}")
            state2 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            body2 = json.loads(state2["result"]["content"][0]["text"])
            agent2 = body2.get("agent") or {}
            self.assertIsInstance(agent2.get("inventory"), dict)
            main2 = _held_main_items(session)
            self.assertEqual(_inv_count(main2, "stone-furnace"), furnace_before)
            self.assertEqual(
                _inv_count(main2, "burner-mining-drill"), drill_before
            )
            self.assertEqual(_inv_count(main2, "wood"), wood_before)
            guns2 = _gun_ammo_counts()
            self.assertEqual(guns2.get("pistol"), guns.get("pistol"))
            self.assertEqual(guns2.get("magazine"), guns.get("magazine"))

            # Spend one starter; re-ensure must not restore it.
            place = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 4, "y": 0},
                },
            )["result"]
            if place.get("isError", False):
                # Map-tolerant: cannot place at that tile — still prove no re-grant below.
                print(f"[live] place stone-furnace skipped: {place['content'][0]['text']}")
                spent = False
            else:
                spent = True
                place_obj = json.loads(place["content"][0]["text"])
                self.assertTrue(place_obj["ok"])
                # #810: place no longer echoes character inventory.
                self.assertNotIn("inventory", place_obj)

            move3 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 3, "y": 0}},
            )["result"]
            self.assertFalse(move3.get("isError", False), f"move3 failed: {move3}")
            state3 = session.request("tools/call", {"name": "get_state", "arguments": {}})
            body3 = json.loads(state3["result"]["content"][0]["text"])
            agent3 = body3.get("agent") or {}
            self.assertIsInstance(agent3.get("inventory"), dict)
            main3 = _held_main_items(session)
            if spent:
                self.assertEqual(
                    _inv_count(main3, "stone-furnace"),
                    furnace_before - 1,
                    f"re-grant after spend: {main3}",
                )
            else:
                self.assertEqual(
                    _inv_count(main3, "stone-furnace"), furnace_before
                )
            print(
                f"[live] after ensure-after-spend "
                f"inv={agent3.get('inventory')} spent={spent}"
            )
        finally:
            session.close()

    def test_get_inventory_starters_beyond_cap_and_no_spawn(self) -> None:
        """get_inventory: starters by slot; >20 distinct; missing char no spawn (#105)."""
        _force_recreate_agent_character()
        session = self._shared
        inserted: list[str] = []
        try:
            session.initialize()

            # Missing character → isError; unit_number stays nil (no spawn).
            missing = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertTrue(missing.get("isError", False), missing)
            self.assertEqual(missing["content"][0]["text"], "no agent character")
            self.assertTrue(_agent_unit_still_nil(), "get_inventory must not spawn")

            # Create via move; fixture the once-per-save baseline (#767: the
            # recreated body is legitimately empty), then assert slot placement.
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            _restore_baseline_starters()

            inv_result = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(inv_result.get("isError", False), inv_result)
            inv_obj = json.loads(inv_result["content"][0]["text"])
            self.assertTrue(inv_obj["ok"])
            inventories = inv_obj["inventories"]
            for key in ("main", "guns", "ammo", "armor", "trash"):
                self.assertIn(key, inventories, inventories)
                self.assertIsInstance(inventories[key]["items"], list)

            main_items = inventories["main"]["items"]
            for name in ("burner-mining-drill", "stone-furnace", "wood"):
                self.assertEqual(
                    _inv_count(main_items, name),
                    1,
                    f"expected starter {name} in main: {main_items}",
                )
            self.assertEqual(
                _inv_count(main_items, "iron-plate"),
                0,
                f"project starters must not grant iron-plate: {main_items}",
            )
            self.assertEqual(
                _inv_count(inventories["guns"]["items"], "pistol"),
                1,
                inventories["guns"],
            )
            self.assertEqual(
                _inv_count(inventories["ammo"]["items"], "firearm-magazine"),
                2,
                inventories["ammo"],
            )
            guns = _gun_ammo_counts()
            self.assertEqual(guns.get("pistol", 0), 1, guns)
            self.assertEqual(guns.get("magazine", 0), 2, guns)
            print(
                f"[live] get_inventory starters main_distinct="
                f"{inventories['main']['distinct']} guns={guns}"
            )

            # >20 distinct: insert 25 common items; all must round-trip with exact counts.
            inserted = _insert_distinct_main_items(_DISTINCT_FIXTURE_ITEMS)
            self.assertGreaterEqual(len(inserted), 25, inserted)
            beyond = session.request(
                "tools/call", {"name": "get_inventory", "arguments": {}}
            )["result"]
            self.assertFalse(beyond.get("isError", False), beyond)
            beyond_obj = json.loads(beyond["content"][0]["text"])
            main = beyond_obj["inventories"]["main"]
            self.assertGreater(main["distinct"], 20, main)
            names_returned = {row["name"] for row in main["items"]}
            for name in inserted:
                self.assertIn(name, names_returned, main["items"])

            rcon_counts = _rcon_main_item_counts(inserted)
            per = rcon_counts.get("per") or {}
            for name in inserted:
                self.assertEqual(
                    _inv_count(main["items"], name),
                    int(per.get(name) or 0),
                    f"count mismatch for {name}",
                )
            self.assertEqual(main["count"], int(rcon_counts.get("total") or 0))
            print(
                f"[live] get_inventory beyond_cap distinct={main['distinct']} "
                f"count={main['count']} inserted={len(inserted)}"
            )
        finally:
            try:
                _remove_main_items(inserted)
            except Exception as exc:  # noqa: BLE001 — teardown best-effort
                print(f"[live] inventory fixture teardown warn: {exc}")
            session.close()

    def test_chat_unicode_and_truncate(self) -> None:
        """chat ASCII / Unicode / truncate → {ok:true}; apostrophe still invalid (#601)."""
        session = self._shared
        try:
            session.initialize()

            def call_chat(message: str) -> dict:
                return session.request(
                    "tools/call",
                    {"name": "chat", "arguments": {"message": message}},
                )["result"]

            ascii_ok = call_chat("live ascii smoke")
            self.assertFalse(ascii_ok.get("isError", False), ascii_ok)
            self.assertTrue(json.loads(ascii_ok["content"][0]["text"]).get("ok"))

            unicode_ok = call_chat("status — continue")
            self.assertFalse(unicode_ok.get("isError", False), unicode_ok)
            self.assertTrue(json.loads(unicode_ok["content"][0]["text"]).get("ok"))
            self.assertNotEqual(
                unicode_ok["content"][0]["text"],
                "action reply was not JSON",
            )

            long_ok = call_chat("x" * 200)
            self.assertFalse(long_ok.get("isError", False), long_ok)
            self.assertTrue(json.loads(long_ok["content"][0]["text"]).get("ok"))
            self.assertNotEqual(
                long_ok["content"][0]["text"],
                "action reply was not JSON",
            )

            bad = call_chat("don't")
            self.assertTrue(bad.get("isError", False), bad)
            self.assertEqual(bad["content"][0]["text"], "invalid arguments")
            print("[live] chat ascii/unicode/truncate/apostrophe control ok")
        finally:
            session.close()

    def test_get_production_stats(self) -> None:
        """#717: read-only flow stats — rates, totals, filters, error paths."""
        session = self._shared
        try:
            session.initialize()

            def call_ok(args: dict) -> dict:
                res = session.request(
                    "tools/call",
                    {"name": "get_production_stats", "arguments": args},
                )["result"]
                self.assertFalse(res.get("isError", False), res)
                return json.loads(res["content"][0]["text"])

            def call_err(args: dict, want: str) -> None:
                res = session.request(
                    "tools/call",
                    {"name": "get_production_stats", "arguments": args},
                )["result"]
                self.assertTrue(res.get("isError", False), (args, res))
                self.assertEqual(res["content"][0]["text"], want)

            # Seed known flows so produced_total is non-zero (test fixture;
            # same on_flow credit path as craft_stats #235).
            _seed_production_input_count("iron-gear-wheel", 7)
            _seed_production_input_count("automation-science-pack", 5)

            # Envelope defaults: window 1m, surface all, every surface listed.
            body = call_ok({"window": "1m"})
            self.assertTrue(body["ok"])
            self.assertEqual(body["window"], "1m")
            self.assertEqual(body["surface"], "all")
            self.assertIsInstance(body["surfaces"], list)
            self.assertGreaterEqual(len(body["surfaces"]), 1)
            self.assertEqual(body["offset"], 0)
            self.assertFalse(body["has_more"])
            names = [row["name"] for row in body["items"]]
            self.assertEqual(names, sorted(names))
            for row in body["items"]:
                for key in (
                    "name",
                    "produced_per_sec",
                    "consumed_per_sec",
                    "produced_total",
                    "consumed_total",
                ):
                    self.assertIn(key, row)

            # type="item" (Factorio 2.1 engine probe #717: science packs are
            # prototype type "item", NOT "tool"): seeded science pack shows
            # up with its total.
            body = call_ok({"type": "item"})
            pack_row = next(
                (
                    row
                    for row in body["items"]
                    if row["name"] == "automation-science-pack"
                ),
                None,
            )
            self.assertIsNotNone(pack_row, "seeded item row missing")
            self.assertGreaterEqual(pack_row["produced_total"], 5)
            self.assertEqual(pack_row.get("type"), "item")

            # Explicit name: seeded item present with non-zero produced_total;
            # requested items always return even at zero flow (pinned #717
            # include_zero decision — presence is the deterministic part).
            body = call_ok({"name": "iron-gear-wheel"})
            row = next(
                r for r in body["items"] if r["name"] == "iron-gear-wheel"
            )
            self.assertGreaterEqual(row["produced_total"], 7)
            body = call_ok({"name": "wood"})
            self.assertEqual(len(body["items"]), 1)
            self.assertEqual(body["items"][0]["name"], "wood")

            # #721 review fix: include_zero=true + filter scans prototypes —
            # zero-flow items are returned too (matched at least the
            # history-only call; every row is type "item").
            body_hist = call_ok({"type": "item"})
            body_zero = call_ok({"type": "item", "include_zero": True})
            self.assertGreaterEqual(body_zero["matched"], body_hist["matched"])
            for row in body_zero["items"]:
                self.assertEqual(row.get("type"), "item")

            # #721 review nit: type/prefix ANDs with explicit name (wood is
            # not type=tool → empty result).
            body = call_ok({"name": "wood", "type": "tool"})
            self.assertEqual(body["items"], [])

            # Error paths per plan.
            call_err({"window": "2s"}, "bad arguments")
            call_err({"surface": "no-such-surface"}, "unknown surface")
            call_err({"name": "not-a-real-item"}, "unknown item")
            call_err({"include_zero": True}, "bad arguments")

            print("[live] get_production_stats ok")
        finally:
            session.close()

    def test_get_milestones_dag_readonly_and_818(self) -> None:
        """#813 live gates: read-only DAG, ghost exclusion, victory pcall,
        #818 hand-feed rejection, never-spawn (plan PR #815 gates a/b/c).

        (a) an ``entity-ghost`` of stone-furnace does NOT increment the
        placed-furnace count; (b) ``game.finished`` under pcall is false on
        an active save without raising; (c) gifted packs fed into a lab with
        zero production/consumption flow do not satisfy red-science-start
        (#818 produced AND consumed). Fixture cleaned up afterward (#767).
        """
        import time

        session = self._shared
        try:
            session.initialize()

            def call(name: str, arguments: dict):
                res = session.request(
                    "tools/call", {"name": name, "arguments": arguments}
                )["result"]
                self.assertFalse(res.get("isError", False), (name, arguments, res))
                return json.loads(res["content"][0]["text"])

            # Order-independent start (#767): spawn-relative fixtures.
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            state = call("get_state", {})
            agent = state.get("agent") or {}
            pos = agent.get("position") or {"x": 0, "y": 0}
            px, py = float(pos.get("x") or 0), float(pos.get("y") or 0)

            # --- structural: browse default + summary + recommended --------
            # #885: derive expected counts from the Python DAG definition
            # (mcp_milestones.MILESTONES — single source of truth) so the
            # test cannot drift on DAG additions; comparing against the live
            # server response keeps cross-side (checkout vs running process)
            # agreement — a literal pin would re-create the drift trap.
            expected_total = len(MILESTONES)
            expected_non_optional = sum(
                1 for ms in MILESTONES if not ms.optional
            )
            body = call("get_milestones", {})
            self.assertTrue(body["ok"])
            self.assertIsInstance(body["tick"], int)
            summary = body["summary"]
            self.assertEqual(summary["total"], expected_total)
            self.assertEqual(
                summary["done"] + summary["available"] + summary["locked"],
                summary["total"],
            )
            available_ids = {row["id"] for row in body["milestones"]}
            self.assertTrue(body["recommended"], body)
            self.assertIn(body["recommended"], available_ids)
            for row in body["milestones"]:
                self.assertEqual(row["status"], "available")
                self.assertIn("progress", row)
                self.assertIn("missing", row)
            all_body = call("get_milestones", {"filter": "all"})
            all_rows = {row["id"]: row for row in all_body["milestones"]}
            self.assertEqual(len(all_rows), expected_total)
            # Parallel mining branches: present as available-or-done (the
            # core production-stats test seeds no ore, so available).
            for qid in ("mine-iron", "mine-copper", "mine-coal", "mine-stone"):
                self.assertIn(all_rows[qid]["status"], ("available", "done"))
            # Optional side-quests drop out with include_optional=false.
            nopt = call("get_milestones", {"filter": "all", "include_optional": False})
            opt_ids = {row["id"] for row in nopt["milestones"]}
            self.assertNotIn("defense", opt_ids)
            self.assertNotIn("robotics", opt_ids)
            self.assertEqual(len(opt_ids), expected_non_optional)

            # --- path_to + id modes + error paths --------------------------
            path = call("get_milestones", {"path_to": "blue-science-scaled"})
            self.assertEqual(path["path_to"], "blue-science-scaled")
            self.assertFalse(path["already_done"])
            chain_ids = [row["id"] for row in path["milestones"]]
            self.assertEqual(chain_ids[-1], "blue-science-scaled")
            self.assertIn("iron-smelt-line", chain_ids)
            self.assertIn("scale-iron", chain_ids)

            det = call("get_milestones", {"id": "steam-power"})
            row = det["milestones"][0]
            self.assertEqual(row["id"], "steam-power")
            self.assertNotEqual(row["status"], "done")
            self.assertTrue(any("placed:" in m for m in row["missing"]), row)

            for args, want in (
                ({"id": "no-such-quest"}, "unknown milestone"),
                ({"id": "spawn", "filter": "all"}, "bad arguments"),
                ({"path_to": "spawn", "filter": "all"}, "bad arguments"),
                ({"filter": "bogus"}, "bad arguments"),
            ):
                res = session.request(
                    "tools/call", {"name": "get_milestones", "arguments": args}
                )["result"]
                self.assertTrue(res.get("isError", False), (args, res))
                self.assertEqual(res["content"][0]["text"], want, args)

            # --- (a) ghost exclusion: placed counts ignore entity-ghost ----
            def _furnace_gap(milestone_row: dict) -> str:
                for line in milestone_row.get("missing") or []:
                    if line.startswith("placed:furnaces "):
                        return line
                return ""

            before = call("get_milestones", {"id": "iron-smelt-line"})[
                "milestones"
            ][0]
            gap_before = _furnace_gap(before)
            self.assertTrue(gap_before, before)
            ghost_pos = None
            for ox, oy in (
                (2, 2), (3, 3), (-2, 2), (-3, 3), (2, -3), (-2, -3),
                (4, 4), (-4, 4), (5, 0), (-5, 0), (0, 5), (0, -5),
            ):
                gx, gy = px + ox, py + oy
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"local e=s and f and s.create_entity{{name='entity-ghost',"
                    f"inner_name='stone-furnace',force=f,position={{x={gx},y={gy}}}}};"
                    "rcon.print(e and e.unit_number or 'nil')"
                )
                if "nil" not in out:
                    ghost_pos = (gx, gy)
                    break
            if ghost_pos is None:
                self.skipTest("could not place entity-ghost near spawn (map-tolerant)")
            try:
                after = call("get_milestones", {"id": "iron-smelt-line"})[
                    "milestones"
                ][0]
                self.assertEqual(
                    _furnace_gap(after),
                    gap_before,
                    f"ghost leaked into placed count: {gap_before!r} -> "
                    f"{_furnace_gap(after)!r}",
                )
            finally:
                _destroy_nearby("entity-ghost", ghost_pos[0], ghost_pos[1])

            # --- (b) victory: pcall false on active save, never raises -----
            vic = call("get_milestones", {"id": "victory"})["milestones"][0]
            self.assertNotEqual(vic["status"], "done")
            self.assertTrue(any("victory" in m for m in vic["missing"]), vic)

            # --- (c) #818 hand-feed rejection (fixture cleaned up) ---------
            _set_technologies_researched(["automation-science-pack"], researched=True)
            self.assertGreater(_insert_main_items("lab", 1), 0)
            self.assertGreater(_insert_main_items("automation-science-pack", 10), 0)
            lab_pos = None
            for ox, oy in ((2, 0), (3, 0), (2, 1), (-2, 0), (0, 2), (4, 0), (-3, 0), (0, -2)):
                res = session.request(
                    "tools/call",
                    {"name": "place", "arguments": {"name": "lab", "x": px + ox, "y": py + oy}},
                )["result"]
                if not res.get("isError", False):
                    obj = json.loads(res["content"][0]["text"])
                    lab_pos = (obj["position"]["x"], obj["position"]["y"])
                    break
            if lab_pos is None:
                _set_technologies_researched(["automation-science-pack"], researched=False)
                self.skipTest("could not place lab (map-tolerant)")
            lx, ly = lab_pos
            # The lab occupies its own tile — stand on an adjacent one
            # (insert reaches across the 1-tile gap).
            moved = False
            for ox, oy in ((2, 0), (-2, 0), (0, 2), (0, -2), (2, 2),
                           (-2, -2), (2, -2), (-2, 2), (3, 0), (-3, 0),
                           (0, 3), (0, -3)):
                mv = session.request(
                    "tools/call",
                    {"name": "move", "arguments": {"x": lx + ox, "y": ly + oy}},
                )["result"]
                if not mv.get("isError", False):
                    moved = True
                    break
            if not moved:
                _destroy_nearby("lab", lx, ly)
                _set_technologies_researched(
                    ["automation-science-pack"], researched=False
                )
                self.skipTest("could not stand next to lab (map-tolerant)")
            try:
                for _ in range(16):
                    time.sleep(_poll(0.4))
                    st = json.loads(
                        session.request(
                            "tools/call", {"name": "get_state", "arguments": {}}
                        )["result"]["content"][0]["text"]
                    )
                    if not (st.get("agent") or {}).get("moving"):
                        break
                feed = session.request(
                    "tools/call",
                    {
                        "name": "insert",
                        "arguments": {
                            "x": lx, "y": ly, "name": "lab",
                            "item": "automation-science-pack",
                            "inventory": "input", "count": 10,
                        },
                    },
                )["result"]
                self.assertFalse(feed.get("isError", False), feed)
                # Gifted packs sit in the lab with zero produced/consumed
                # flow: red-science-start stays incomplete, both #818 gaps
                # named (test_get_production_stats seeded produced=5 < 10).
                rss = call("get_milestones", {"id": "red-science-start"})[
                    "milestones"
                ][0]
                self.assertNotEqual(rss["status"], "done")
                self.assertTrue(
                    any("produced:automation-science-pack" in m for m in rss["missing"]),
                    rss,
                )
                self.assertTrue(
                    any("consumed:automation-science-pack" in m for m in rss["missing"]),
                    rss,
                )
                rss2 = call("get_milestones", {"id": "red-science-scaled"})[
                    "milestones"
                ][0]
                self.assertNotEqual(rss2["status"], "done")
            finally:
                _destroy_nearby("lab", lx, ly)
                _set_technologies_researched(["automation-science-pack"], researched=False)

            # --- never-spawn: reads see the dead world, nothing respawns ---
            _force_recreate_agent_character()
            st2 = {}
            for _ in range(6):
                time.sleep(_poll(0.25))
                st2 = json.loads(
                    session.request(
                        "tools/call", {"name": "get_state", "arguments": {}}
                    )["result"]["content"][0]["text"]
                )
                if "agent" not in st2:
                    break
            self.assertNotIn("agent", st2, "tick must not auto-respawn after destroy")
            dead = call("get_milestones", {})
            spawn_rows = [r for r in dead["milestones"] if r["id"] == "spawn"]
            self.assertTrue(spawn_rows, dead)
            self.assertEqual(
                spawn_rows[0]["status"], "available", "spawn quest must be undone"
            )
            self.assertTrue(_agent_unit_still_nil())
            # Read-only proof: a second call after ticks changes nothing.
            time.sleep(_poll(1.0))
            call("get_milestones", {})
            st3 = json.loads(
                session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]["content"][0]["text"]
            )
            self.assertNotIn("agent", st3)
            self.assertTrue(_agent_unit_still_nil())
            # Write ensure recreates the body; restore baseline (#791 pairing).
            move = session.request(
                "tools/call", {"name": "move", "arguments": {"x": 1, "y": 0}}
            )["result"]
            self.assertFalse(move.get("isError", False), move)
            _restore_baseline_starters()
            print("[live] #813 milestones: dag+ghost+victory+818-handfeed+no-spawn ok")
        finally:
            session.close()

    def test_milestone_snapshot_peak_1m_latching(self) -> None:
        """#873 live gate: peak_1m fields present + monotonic latch.

        ``milestone_snapshot`` emits ``peak_produced_per_sec`` /
        ``peak_consumed_per_sec`` alongside the live 1m rates (quest-agnostic
        high-water marks in mod storage, #873 plan). Seeds an iron-plate flow
        credit (the #235 ``on_flow`` path), latches the peak via the snapshot
        read, then proves the latch is monotonic while the live 1m window
        decays — a backed-up belt never un-completes a latched milestone.
        """
        import time

        def snapshot_iron_plate() -> dict:
            lua = (
                "local raw=remote.call('factogent','milestone_snapshot',"
                "{items={'iron-plate'},entities={},surfaces={'nauvis'}});"
                "if type(raw)=='string' then rcon.print(raw) "
                "else rcon.print(helpers.table_to_json(raw)) end"
            )
            return json.loads(_rcon_exec("/silent-command " + lua))

        session = self._shared
        try:
            session.initialize()
            # Fields present on per-surface AND summed "all" rows; peak is
            # the high-water mark, never below the live rate.
            snap = snapshot_iron_plate()
            self.assertTrue(snap.get("ok"), snap)
            for scope in ("nauvis", "all"):
                row = (snap.get("production") or {}).get(scope, {}).get(
                    "iron-plate"
                )
                self.assertIsInstance(row, dict, f"missing {scope} row")
                for key in ("peak_produced_per_sec", "peak_consumed_per_sec"):
                    self.assertIsInstance(row.get(key), (int, float), row)
                self.assertGreaterEqual(
                    row["peak_produced_per_sec"], row["produced_per_sec"]
                )

            # Seed a flow credit so the live 1m rate is > 0, then latch.
            _seed_production_input_count("iron-plate", 600)
            latched = snapshot_iron_plate()
            row = latched["production"]["nauvis"]["iron-plate"]
            all_row = latched["production"]["all"]["iron-plate"]
            self.assertGreater(row["produced_per_sec"], 0, row)
            self.assertGreater(row["peak_produced_per_sec"], 0, row)
            self.assertGreater(all_row["peak_produced_per_sec"], 0, all_row)

            # Poll until the 1m window decays below the latched peak (bounded;
            # at FACTOGENT_LIVE_SPEED=1 the window may not decay in budget —
            # the monotonic assertions hold either way).
            after = latched
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline:
                time.sleep(_poll(0.5))
                after = snapshot_iron_plate()
                if (
                    after["production"]["nauvis"]["iron-plate"][
                        "produced_per_sec"
                    ]
                    < row["peak_produced_per_sec"]
                ):
                    break

            # Monotonic non-decreasing across subsequent calls, and the latch
            # survives the live drop (per-surface + summed "all").
            self.assertGreaterEqual(
                after["production"]["nauvis"]["iron-plate"][
                    "peak_produced_per_sec"
                ],
                row["peak_produced_per_sec"],
            )
            self.assertGreaterEqual(
                after["production"]["all"]["iron-plate"][
                    "peak_produced_per_sec"
                ],
                all_row["peak_produced_per_sec"],
            )
            again = snapshot_iron_plate()
            self.assertGreaterEqual(
                again["production"]["nauvis"]["iron-plate"][
                    "peak_produced_per_sec"
                ],
                after["production"]["nauvis"]["iron-plate"][
                    "peak_produced_per_sec"
                ],
            )
            print(
                "[live] #873 peak_1m: fields+seed+latch-monotonic ok "
                f"(latched={row['peak_produced_per_sec']:.3f}/s "
                f"after={after['production']['nauvis']['iron-plate']['peak_produced_per_sec']:.3f}/s)"
            )
        finally:
            session.close()

    def test_milestone_snapshot_882_working_primitives(self) -> None:
        """#882 live gate: fluid_production / placed_connected / placed_armed.

        (a) ``fluids={"steam","petroleum-gas","molten-iron"}`` reads cleanly
        on a base-only save — molten-iron is a Space Age prototype, so the
        ``prototypes.fluid`` guard must return zero rows instead of raising
        (base-only ``.cache`` world has no space-age data); (b) a gun-turret
        flips armed 0 -> 1 when its ``turret_ammo`` inventory takes a
        firearm-magazine; (c) a flamethrower-turret flips armed 0 -> 1 when
        its fluidbox holds crude-oil — the real 2.1 ``get_fluid_contents``
        shape (the removed 2.0 ``fluidbox`` would silently read unarmed, the
        #882 audit false-negative); (d) a steam-engine flips connected 0 -> 1
        beside a small-electric-pole (supply area 2.5, engine at distance 2).
        Fixtures cleaned up afterward (#767).
        """
        import time

        def snapshot() -> dict:
            lua = (
                "local raw=remote.call('factogent','milestone_snapshot',"
                "{items={},entities={},"
                "fluids={'steam','petroleum-gas','molten-iron'},"
                "connected_entities={'steam-engine'},"
                "armed_turrets={'gun-turret','flamethrower-turret'},"
                "surfaces={'nauvis'}});"
                "if type(raw)=='string' then rcon.print(raw) "
                "else rcon.print(helpers.table_to_json(raw)) end"
            )
            return json.loads(_rcon_exec("/silent-command " + lua))

        session = self._shared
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
            px, py = float(pos.get("x") or 0), float(pos.get("y") or 0)
            _clear_near_spawn_pad(8.0)

            # --- (a) fluid rows present; molten-iron zero via guard -------
            base = snapshot()
            self.assertTrue(base.get("ok"), base)
            for scope in ("nauvis", "all"):
                rows = (base.get("fluid_production") or {}).get(scope)
                self.assertIsInstance(rows, dict, scope)
                for fluid in ("steam", "petroleum-gas", "molten-iron"):
                    row = rows.get(fluid)
                    self.assertIsInstance(row, dict, f"{scope}/{fluid}")
                    self.assertIsInstance(
                        row.get("produced_total"), (int, float), row
                    )
                    self.assertGreaterEqual(row["produced_total"], 0, row)
                self.assertEqual(
                    rows["molten-iron"]["produced_total"], 0,
                    "molten-iron must read zero on a base-only save",
                )
            armed0 = (base.get("placed_armed") or {}).get("nauvis") or {}
            conn0 = (base.get("placed_connected") or {}).get("nauvis") or {}

            # --- (b) gun-turret armed 0 -> 1 with firearm-magazine --------
            gun_pos = None
            for ox, oy in ((3, 0), (-3, 0), (0, 3), (0, -3), (3, 3),
                           (-3, -3), (4, 0), (0, 4), (-4, 0), (0, -4)):
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"local e=s and f and s.create_entity{{name='gun-turret',"
                    f"force=f,position={{x={px + ox},y={py + oy}}}}};"
                    "rcon.print(e and e.unit_number or 'nil')"
                )
                if "nil" not in out:
                    gun_pos = (px + ox, py + oy)
                    break
            if gun_pos is None:
                self.skipTest("could not place gun-turret near spawn (map-tolerant)")
            try:
                mid = snapshot()
                self.assertEqual(
                    (mid.get("placed_armed") or {}).get("nauvis", {}).get(
                        "gun-turret", 0),
                    armed0.get("gun-turret", 0),
                    "an unloaded gun-turret must not count as armed",
                )
                inserted = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local ents=s.find_entities_filtered{{name='gun-turret',"
                    f"position={{x={gun_pos[0]},y={gun_pos[1]}}},radius=1}};"
                    "local n=0;"
                    "for _,e in pairs(ents) do "
                    "local inv=e.get_inventory(defines.inventory.turret_ammo);"
                    "if inv then n=inv.insert({name='firearm-magazine',count=10}) end;"
                    "break end;"
                    "rcon.print(tostring(n))"
                )
                self.assertGreater(int(inserted.strip()), 0, inserted)
                after = snapshot()
                self.assertEqual(
                    (after.get("placed_armed") or {}).get("nauvis", {}).get(
                        "gun-turret", 0),
                    armed0.get("gun-turret", 0) + 1,
                    after,
                )
            finally:
                _destroy_nearby("gun-turret", gun_pos[0], gun_pos[1])

            # --- (c) flamethrower-turret armed 0 -> 1 with fluid ----------
            flame_pos = None
            for ox, oy in ((3, 0), (-3, 0), (0, 3), (0, -3), (3, 3),
                           (-3, -3), (4, 0), (0, 4), (-4, 0), (0, -4)):
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"local e=s and f and s.create_entity{{name='flamethrower-turret',"
                    f"force=f,position={{x={px + ox},y={py + oy}}}}};"
                    "rcon.print(e and e.unit_number or 'nil')"
                )
                if "nil" not in out:
                    flame_pos = (px + ox, py + oy)
                    break
            if flame_pos is None:
                self.skipTest(
                    "could not place flamethrower-turret near spawn (map-tolerant)"
                )
            try:
                mid = snapshot()
                self.assertEqual(
                    (mid.get("placed_armed") or {}).get("nauvis", {}).get(
                        "flamethrower-turret", 0),
                    armed0.get("flamethrower-turret", 0),
                    "an empty flamethrower-turret must not count as armed",
                )
                inserted = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    f"local ents=s.find_entities_filtered{{name='flamethrower-turret',"
                    f"position={{x={flame_pos[0]},y={flame_pos[1]}}},radius=1}};"
                    "local n=0;"
                    "for _,e in pairs(ents) do "
                    "n=e.insert_fluid({name='crude-oil',amount=50}) or 0;"
                    "break end;"
                    "rcon.print(tostring(n))"
                )
                self.assertGreater(float(inserted.strip()), 0, inserted)
                after = snapshot()
                self.assertEqual(
                    (after.get("placed_armed") or {}).get("nauvis", {}).get(
                        "flamethrower-turret", 0),
                    armed0.get("flamethrower-turret", 0) + 1,
                    after,
                )
            finally:
                _destroy_nearby("flamethrower-turret", flame_pos[0], flame_pos[1])

            # --- (d) steam-engine connected 0 -> 1 beside a pole ----------
            pair_pos = None
            for ox, oy in ((4, 0), (-4, 0), (0, 4), (0, -4), (4, 4),
                           (-4, -4), (5, 0), (0, 5), (-5, 0), (0, -5)):
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"local p=s.create_entity{{name='small-electric-pole',"
                    f"force=f,position={{x={px + ox},y={py + oy}}}}};"
                    "if not (p and p.valid) then rcon.print('no-pole'); return end;"
                    f"local e=s.create_entity{{name='steam-engine',force=f,"
                    f"position={{x={px + ox + 2},y={py + oy}}}}};"
                    "if not (e and e.valid) then p.destroy();"
                    "rcon.print('no-engine'); return end;"
                    "rcon.print('ok')"
                )
                if out.strip() == "ok":
                    pair_pos = (px + ox, py + oy)
                    break
            if pair_pos is None:
                self.skipTest(
                    "could not place pole+steam-engine near spawn (map-tolerant)"
                )
            try:
                after = snapshot()
                self.assertEqual(
                    (after.get("placed_connected") or {}).get("nauvis", {}).get(
                        "steam-engine", 0),
                    conn0.get("steam-engine", 0) + 1,
                    after,
                )
            finally:
                _destroy_nearby("steam-engine", pair_pos[0] + 2, pair_pos[1])
                _destroy_nearby("small-electric-pole", pair_pos[0], pair_pos[1])
            print("[live] #882 working primitives: fluid-guard + armed gun/flame + connected engine ok")
        finally:
            session.close()

    def test_866_milestone_snapshot_belt_fed_drills(self) -> None:
        """#866 live probe: bare drill=0, belt+dead pole=0, belt+live power=1."""
        def snapshot() -> dict:
            lua = (
                "local raw=remote.call('factogent','milestone_snapshot',{"
                "items={},entities={},fluids={},connected_entities={},"
                "armed_turrets={},"
                "belt_fed_entities={'electric-mining-drill','big-mining-drill'},"
                "surfaces={'nauvis'}});"
                "if type(raw)=='string' then rcon.print(raw) "
                "else rcon.print(helpers.table_to_json(raw)) end"
            )
            return json.loads(_rcon_exec("/silent-command " + lua))

        session = self._shared
        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            state = json.loads(
                session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]["content"][0]["text"]
            )
            pos = (state.get("agent") or {}).get("position") or {"x": 0, "y": 0}
            px, py = float(pos.get("x") or 0), float(pos.get("y") or 0)
            _clear_near_spawn_pad(8.0)

            base = snapshot()
            self.assertTrue(base.get("ok"), base)
            belt0 = (base.get("placed_to_belt") or {}).get("nauvis") or {}
            self.assertEqual(
                belt0.get("big-mining-drill", 0), 0,
                "big-mining-drill must read 0 via prototypes.entity guard",
            )
            base_n = belt0.get("electric-mining-drill", 0)

            # Seed an iron-ore tile + place bare electric-mining-drill.
            drill_pos = None
            drop_pos = None
            for ox, oy in ((4.5, 0.5), (-4.5, 0.5), (0.5, 4.5), (0.5, -4.5)):
                tx, ty = px + ox, py + oy
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"s.create_entity{{name='iron-ore',amount=1000,"
                    f"position={{x={tx},y={ty}}}}};"
                    f"local d=s.create_entity{{name='electric-mining-drill',"
                    f"force=f,position={{x={tx},y={ty}}}}};"
                    "if d and d.valid then "
                    "local dp=d.drop_position;"
                    "rcon.print(string.format('ok %.2f %.2f',dp.x,dp.y)) "
                    "else rcon.print('fail') end"
                )
                parts = out.strip().split()
                if len(parts) == 3 and parts[0] == "ok":
                    drill_pos = (tx, ty)
                    drop_pos = (float(parts[1]), float(parts[2]))
                    break
            if drill_pos is None or drop_pos is None:
                self.skipTest("could not place test drill near spawn")

            pole_pos = (drill_pos[0] + 2.5, drill_pos[1])
            eei_pos = (drill_pos[0] + 4.5, drill_pos[1])
            try:
                # 1. Bare drill -> 0.
                s1 = snapshot()
                self.assertEqual(
                    (s1.get("placed_to_belt") or {}).get("nauvis", {}).get(
                        "electric-mining-drill", 0),
                    base_n,
                    "bare drill must not count",
                )
                # 2. Belt at drop_position + disconnected pole -> still 0.
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"s.create_entity{{name='transport-belt',force=f,"
                    f"position={{x={drop_pos[0]},y={drop_pos[1]}}}}};"
                    f"s.create_entity{{name='small-electric-pole',force=f,"
                    f"position={{x={pole_pos[0]},y={pole_pos[1]}}}}}"
                )
                time.sleep(_poll(0.3))
                s2 = snapshot()
                self.assertEqual(
                    (s2.get("placed_to_belt") or {}).get("nauvis", {}).get(
                        "electric-mining-drill", 0),
                    base_n,
                    "drill with belt + dead pole must not count",
                )
                # 3. Power the pole with electric-energy-interface -> +1.
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"s.create_entity{{name='electric-energy-interface',force=f,"
                    f"position={{x={eei_pos[0]},y={eei_pos[1]}}}}}"
                )
                time.sleep(_poll(0.5))
                s3 = snapshot()
                self.assertEqual(
                    (s3.get("placed_to_belt") or {}).get("nauvis", {}).get(
                        "electric-mining-drill", 0),
                    base_n + 1,
                    s3,
                )
            finally:
                _destroy_nearby("electric-energy-interface", eei_pos[0], eei_pos[1])
                _destroy_nearby("small-electric-pole", pole_pos[0], pole_pos[1])
                _destroy_nearby("transport-belt", drop_pos[0], drop_pos[1])
                _destroy_nearby("electric-mining-drill", drill_pos[0], drill_pos[1])
                _destroy_nearby("iron-ore", drill_pos[0], drill_pos[1])
            print("[live] #866 placed_to_belt: bare=0, dead-pole=0, live-powered+belt=+1 ok")
        finally:
            session.close()

    def test_870_milestone_snapshot_belt_inserter_fed_boilers(self) -> None:
        """#870 live probe: bare boiler=0, +inserter=0, +belt at pickup=+1."""
        def snapshot() -> dict:
            lua = (
                "local raw=remote.call('factogent','milestone_snapshot',{"
                "items={},entities={},fluids={},connected_entities={},"
                "armed_turrets={},belt_fed_entities={},"
                "belt_inserter_fed_entities={'boiler'},"
                "surfaces={'nauvis'}});"
                "if type(raw)=='string' then rcon.print(raw) "
                "else rcon.print(helpers.table_to_json(raw)) end"
            )
            return json.loads(_rcon_exec("/silent-command " + lua))

        session = self._shared
        try:
            session.initialize()
            _teleport_agent_to_spawn()
            time.sleep(_poll(0.3))
            state = json.loads(
                session.request(
                    "tools/call", {"name": "get_state", "arguments": {}}
                )["result"]["content"][0]["text"]
            )
            pos = (state.get("agent") or {}).get("position") or {"x": 0, "y": 0}
            px, py = float(pos.get("x") or 0), float(pos.get("y") or 0)
            _clear_near_spawn_pad(8.0)

            base = snapshot()
            self.assertTrue(base.get("ok"), base)
            base_n = (base.get("placed_from_belt_inserter") or {}).get(
                "nauvis", {}
            ).get("boiler", 0)

            boiler_pos = None
            for ox, oy in ((4.5, 0.0), (-4.5, 0.0), (0.5, 4.0), (0.5, -4.0)):
                tx, ty = px + ox, py + oy
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"local b=s.create_entity{{name='boiler',force=f,"
                    f"position={{x={tx},y={ty}}},direction=defines.direction.north}};"
                    "rcon.print(b and b.valid and 'ok' or 'fail')"
                )
                if out.strip() == "ok":
                    boiler_pos = (tx, ty)
                    break
            if boiler_pos is None:
                self.skipTest("could not place test boiler near spawn")

            ins_pos = (boiler_pos[0], boiler_pos[1] + 1.5)
            belt_pos = (boiler_pos[0], boiler_pos[1] + 2.5)
            try:
                # 1. Bare boiler -> 0.
                s1 = snapshot()
                self.assertEqual(
                    (s1.get("placed_from_belt_inserter") or {}).get(
                        "nauvis", {}
                    ).get("boiler", 0),
                    base_n,
                    "bare boiler must not count",
                )
                # 2. Burner inserter dropping north into boiler, no belt -> 0.
                out = _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"local i=s.create_entity{{name='burner-inserter',force=f,"
                    f"position={{x={ins_pos[0]},y={ins_pos[1]}}},"
                    "direction=defines.direction.south};"
                    "if i and i.valid then "
                    "local pp=i.pickup_position;"
                    "rcon.print(string.format('ok %.2f %.2f',pp.x,pp.y)) "
                    "else rcon.print('fail') end"
                )
                parts = out.strip().split()
                if len(parts) == 3 and parts[0] == "ok":
                    belt_pos = (float(parts[1]), float(parts[2]))
                else:
                    self.skipTest("could not place burner-inserter beside boiler")
                s2 = snapshot()
                self.assertEqual(
                    (s2.get("placed_from_belt_inserter") or {}).get(
                        "nauvis", {}
                    ).get("boiler", 0),
                    base_n,
                    "boiler + inserter without belt must not count",
                )
                # 3. Place transport-belt at inserter pickup_position -> +1.
                _rcon_exec(
                    "/silent-command local s=game.surfaces['nauvis'] or game.surfaces[1];"
                    "local f=game.forces['player'];"
                    f"s.create_entity{{name='transport-belt',force=f,"
                    f"position={{x={belt_pos[0]},y={belt_pos[1]}}}}}"
                )
                s3 = snapshot()
                self.assertEqual(
                    (s3.get("placed_from_belt_inserter") or {}).get(
                        "nauvis", {}
                    ).get("boiler", 0),
                    base_n + 1,
                    s3,
                )
            finally:
                _destroy_nearby("transport-belt", belt_pos[0], belt_pos[1])
                _destroy_nearby("burner-inserter", ins_pos[0], ins_pos[1])
                _destroy_nearby("boiler", boiler_pos[0], boiler_pos[1])
            print("[live] #870 placed_from_belt_inserter: bare=0, +ins=0, +belt=+1 ok")
        finally:
            session.close()

    def test_wait_settles_move_mine_craft(self) -> None:
        """#981: wait blocks on live get_state until each job settles."""
        session = self._shared

        def call(tool: str, /, **args: Any) -> dict[str, Any]:
            res = session.request(
                "tools/call", {"name": tool, "arguments": args}
            )["result"]
            self.assertFalse(res.get("isError", False), f"{tool}: {res}")
            return json.loads(res["content"][0]["text"])

        def settle(until: str) -> dict[str, Any]:
            out = call("wait", until=until, timeout_s=20)
            self.assertEqual(out["reason"], "completed", out)
            self.assertGreater(out["polls"], 1, out)
            self.assertGreater(out["ticks_elapsed"], 0, out)
            print(f"[live] #981 wait {until}: polls={out['polls']} "
                  f"waited_s={out['waited_s']} "
                  f"ticks_elapsed={out['ticks_elapsed']}")
            return out["agent"]

        session.initialize()
        half = 6
        pad = _find_clear_pad(half)
        self.assertIsNotNone(pad, "no clear pad within 64 tiles")
        px, py = pad
        if _agent_unit_still_nil():
            call("move", x=px, y=py)
            call("wait", until="move")
            _restore_baseline_starters()
        items = ["iron-ore", "iron-plate", "iron-gear-wheel"]
        before = _rcon_main_item_counts(items)["per"]
        gear_was = _recipe_enabled("iron-gear-wheel")
        # Real time, so each job spans several 0.25 s polls.
        _set_game_speed(1.0)
        try:
            _cancel_all_crafting()
            self.assertTrue(_teleport_agent_near(px - 5, py, radius=1))

            timer = call("wait", until="seconds", seconds=0.5)
            self.assertEqual(timer["reason"], "completed", timer)
            self.assertEqual(timer["polls"], 2, timer)
            self.assertGreater(timer["ticks_elapsed"], 0, timer)

            goal = {"x": px + 5, "y": py}
            self.assertEqual(call("move", **goal)["status"], "moving")
            agent = settle("move")
            self.assertNotIn("moving", agent)
            pos = agent["position"]
            dist = ((pos["x"] - goal["x"]) ** 2
                    + (pos["y"] - goal["y"]) ** 2) ** 0.5
            self.assertLessEqual(dist, 1.0, agent)

            # Nested mine.move: walk back across the pad, then mine.
            _fixture_pad(px, py, half, [("iron-ore", -4.5, 0.5)])
            mined = call("mine", x=px - 4.5, y=py + 0.5, name="iron-ore",
                         duration=1, move={"x": px - 3.5, "y": py + 0.5})
            self.assertEqual(mined["status"], "moving", mined)
            agent = settle("mine")
            self.assertNotIn("moving", agent)
            self.assertNotIn("mining", agent)

            _set_recipe_enabled("iron-gear-wheel", True)
            _insert_items({"iron-plate": 4})
            call("craft", recipe="iron-gear-wheel", count=2)
            agent = settle("craft")
            self.assertFalse(agent["crafting_queue"]["items"], agent)
            after = _rcon_main_item_counts(items)["per"]
            self.assertEqual(after["iron-gear-wheel"],
                             before["iron-gear-wheel"] + 2)
        finally:
            _set_game_speed(self._speed)
            _cancel_all_crafting()
            _fixture_pad(px, py, half, [])
            _set_recipe_enabled("iron-gear-wheel", gear_was)
            now = _rcon_main_item_counts(items)["per"]
            extra = {n: now[n] - before[n] for n in items
                     if now[n] > before[n]}
            if extra:
                _drop_main_items(extra)
            _teleport_agent_to_spawn()
            session.close()
