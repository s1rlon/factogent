#!/usr/bin/env python3
"""Offline tests for factorio-mcp (no Factorio required)."""

from __future__ import annotations

import json
import unittest

from mcp_test_support import ROOT, McpSession, free_port, load_server


class TestServer(unittest.TestCase):
    def test_handshake_tools_errors(self) -> None:
        session = McpSession()
        try:
            reply = session.initialize("2025-06-18")
            self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
            self.assertEqual(reply["result"]["capabilities"], {"tools": {}})
            self.assertEqual(reply["result"]["serverInfo"]["name"], "factorio-mcp")

            fallback = McpSession()
            try:
                self.assertEqual(
                    fallback.initialize("2099-01-01")["result"]["protocolVersion"],
                    "2025-11-25",
                )
            finally:
                fallback.close()

            session.notify("notifications/initialized")
            tools = session.request("tools/list")["result"]["tools"]
            # Must be exactly ping, get_state, observe, place, mine, craft, move,
            # get_craft_queue (in that order).
            self.assertEqual(
                [t["name"] for t in tools],
                [
                    "ping",
                    "get_state",
                    "observe",
                    "place",
                    "mine",
                    "craft",
                    "move",
                    "get_craft_queue",
                ],
            )
            # readOnly: ping/get_state/observe/get_craft_queue; place/mine/craft/move are NOT.
            tool_map = {t["name"]: t for t in tools}
            self.assertTrue(tool_map["ping"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_state"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["observe"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_craft_queue"]["annotations"]["readOnlyHint"])
            cq_schema = tool_map["get_craft_queue"]["inputSchema"]
            self.assertEqual(cq_schema.get("properties"), {})
            self.assertFalse(cq_schema.get("additionalProperties", True))
            for write_name in ("place", "mine", "craft", "move"):
                self.assertFalse(
                    tool_map[write_name].get("annotations", {}).get("readOnlyHint", False)
                )
            # mine: duration + optional move; no amount/loot knob; no teleport field.
            mine_props = tool_map["mine"]["inputSchema"]["properties"]
            self.assertNotIn("amount", mine_props)
            self.assertNotIn("teleport", mine_props)
            self.assertIn("duration", mine_props)
            self.assertIn("move", mine_props)
            self.assertEqual(mine_props["move"]["required"], ["x", "y"])
            self.assertEqual(tool_map["mine"]["inputSchema"]["required"], ["x", "y"])
            self.assertEqual(tool_map["craft"]["inputSchema"]["required"], ["recipe"])
            # standalone move: x,y required; optional surface; no teleport.
            move_schema = tool_map["move"]["inputSchema"]
            self.assertEqual(move_schema["required"], ["x", "y"])
            self.assertIn("surface", move_schema["properties"])
            self.assertNotIn("teleport", move_schema["properties"])
            self.assertNotIn("amount", move_schema["properties"])

            self.assertEqual(session.request("server/discover")["error"]["code"], -32601)
            self.assertEqual(session.raw_line("{not-json")["error"]["code"], -32700)
            self.assertEqual(session.request("ping").get("result"), {})
        finally:
            session.close()

    def test_ping_closed_port_hides_sentinel(self) -> None:
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": sentinel,
            }
        )
        try:
            session.initialize()
            result = session.request("tools/call", {"name": "ping", "arguments": {}})["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "rcon unreachable")
        finally:
            session.close()
        self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_get_craft_queue_closed_port_hides_sentinel(self) -> None:
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": sentinel,
            }
        )
        try:
            session.initialize()
            result = session.request(
                "tools/call", {"name": "get_craft_queue", "arguments": {}}
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "rcon unreachable")
        finally:
            session.close()
        self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_write_tools_closed_port_hides_sentinel(self) -> None:
        """place/mine/craft/move with a closed port return isError and never leak the password."""
        closed = free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        calls = (
            ("place", {"name": "stone-furnace", "x": 0, "y": 0}),
            ("mine", {"x": 0, "y": 0}),
            ("craft", {"recipe": "iron-plate"}),
            ("move", {"x": 1, "y": 1}),
        )
        for tool_name, arguments in calls:
            session = McpSession(
                env={
                    "FACTOGENT_RCON_HOST": "127.0.0.1",
                    "FACTOGENT_RCON_PORT": str(closed),
                    "FACTOGENT_RCON_PASSWORD": sentinel,
                }
            )
            try:
                session.initialize()
                result = session.request(
                    "tools/call",
                    {"name": tool_name, "arguments": arguments},
                )["result"]
                self.assertTrue(result["isError"], tool_name)
                self.assertEqual(result["content"][0]["text"], "rcon unreachable", tool_name)
            finally:
                session.close()
            self.assertNotIn(sentinel, session.stdout_blob + session.stderr_blob)

    def test_error_mapping_unit(self) -> None:
        mod = load_server()
        self.assertEqual(mod._map_exception(SystemExit("missing")), mod.ERR_PASSWORD)
        self.assertEqual(mod._map_exception(ConnectionRefusedError()), mod.ERR_UNREACHABLE)
        self.assertEqual(
            mod._map_exception(mod.RconError("RCON authentication failed")),
            mod.ERR_AUTH,
        )
        self.assertEqual(mod._map_exception(mod.RconError("RCON command rejected")), mod.ERR_RCON)
        self.assertEqual(mod._map_exception(mod.RconError("RCON connection closed")), mod.ERR_RCON)

    def test_injection_safe_args(self) -> None:
        """Args with single quotes return ERR_ARGS and never reach RCON."""
        mod = load_server()
        # Directly test _validate_args_json.
        self.assertEqual(mod._validate_args_json('{"name":"ok"}'), None)
        self.assertEqual(mod._validate_args_json('{"name":"it\'s bad"}'), mod.ERR_ARGS)
        # Oversize arg.
        big = "x" * (mod._ARG_MAX_BYTES + 1)
        self.assertEqual(mod._validate_args_json(big), mod.ERR_ARGS)

    def test_injection_safe_via_server(self) -> None:
        """Action tools with a single-quote string arg return isError invalid arguments."""
        closed = free_port()
        session = McpSession(
            env={
                "FACTOGENT_RCON_HOST": "127.0.0.1",
                "FACTOGENT_RCON_PORT": str(closed),
                "FACTOGENT_RCON_PASSWORD": "dummy",
            }
        )
        try:
            session.initialize()
            # observe with a surface name containing a single quote.
            result = session.request(
                "tools/call",
                {"name": "observe", "arguments": {"x": 0, "y": 0, "surface": "nau'vis"}},
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "invalid arguments")
            # place with a name containing a single quote.
            result2 = session.request(
                "tools/call",
                {"name": "place", "arguments": {"name": "stone'-furnace", "x": 0, "y": 0}},
            )["result"]
            self.assertTrue(result2["isError"])
            self.assertEqual(result2["content"][0]["text"], "invalid arguments")
            # mine / craft injection guards.
            result3 = session.request(
                "tools/call",
                {"name": "mine", "arguments": {"x": 0, "y": 0, "name": "iron'-ore"}},
            )["result"]
            self.assertTrue(result3["isError"])
            self.assertEqual(result3["content"][0]["text"], "invalid arguments")
            result4 = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "iron'-plate"}},
            )["result"]
            self.assertTrue(result4["isError"])
            self.assertEqual(result4["content"][0]["text"], "invalid arguments")
            result5 = session.request(
                "tools/call",
                {"name": "move", "arguments": {"x": 0, "y": 0, "surface": "nau'vis"}},
            )["result"]
            self.assertTrue(result5["isError"])
            self.assertEqual(result5["content"][0]["text"], "invalid arguments")
        finally:
            session.close()

    def test_action_result_decoder_unit(self) -> None:
        """Unit-test _decode_action_result for all branches."""
        mod = load_server()
        # ok=true case.
        ok_raw = json.dumps({"ok": True, "name": "stone-furnace", "position": {"x": 0, "y": 0}})
        result = mod._decode_action_result(ok_raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["name"], "stone-furnace")

        # ok=false with short error.
        err_raw = json.dumps({"ok": False, "error": "cannot place"})
        result2 = mod._decode_action_result(err_raw)
        self.assertTrue(result2["isError"])
        self.assertEqual(result2["content"][0]["text"], "cannot place")

        # Non-JSON body.
        result3 = mod._decode_action_result("not json at all")
        self.assertTrue(result3["isError"])
        self.assertEqual(result3["content"][0]["text"], mod.ERR_ACTION_NOT_JSON)

        # JSON but not an object with 'ok'.
        result4 = mod._decode_action_result('"just a string"')
        self.assertTrue(result4["isError"])
        self.assertEqual(result4["content"][0]["text"], mod.ERR_ACTION_NOT_JSON)

        # Empty body.
        result5 = mod._decode_action_result("   ")
        self.assertTrue(result5["isError"])
        self.assertEqual(result5["content"][0]["text"], mod.ERR_EMPTY)

    def test_create_only_starter_contract_in_agent_lua(self) -> None:
        """Offline guard for #102: create-path grant + gun slot + no re-grant wording."""
        agent_lua = (ROOT / "factorio-api" / "mod" / "factogent-api" / "agent.lua").read_text(
            encoding="utf-8"
        )
        info = json.loads(
            (ROOT / "factorio-api" / "mod" / "factogent-api" / "info.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(info["version"], "0.3.4")
        self.assertIn("FALLBACK_CREATED_ITEMS", agent_lua)
        self.assertIn('["burner-mining-drill"] = 1', agent_lua)
        self.assertIn('["stone-furnace"] = 1', agent_lua)
        self.assertIn('["pistol"] = 1', agent_lua)
        self.assertIn("get_created_items", agent_lua)
        self.assertIn("character_guns", agent_lua)
        self.assertIn("character_ammo", agent_lua)
        self.assertIn("starters granted", agent_lua)
        # Grant call sits on the create path after create_entity; find never grants.
        ensure_fn = agent_lua.find("function agent.ensure_agent_character")
        find_fn = agent_lua.find("function agent.find_agent_character")
        self.assertGreater(ensure_fn, 0)
        self.assertGreater(find_fn, 0)
        ensure_body = agent_lua[ensure_fn:]
        create_idx = ensure_body.find("create_entity")
        grant_call_idx = ensure_body.find("grant_starter_inventory(character)")
        self.assertGreater(create_idx, 0)
        self.assertGreater(grant_call_idx, create_idx)
        self.assertNotIn("grant_starter_inventory", agent_lua[find_fn:ensure_fn])

    def test_craft_queue_decoder_unit(self) -> None:
        """decode_craft_queue_result: full payload, truncate reject, empty {}, missing char."""
        mod = load_server()
        # 25-entry full payload — proves no MCP-side QUEUE_CAP / first-N.
        items_25 = [
            {
                "index": i + 1,
                "recipe": "iron-gear-wheel" if i % 2 == 0 else "pipe",
                "count": 1,
                "prerequisite": False,
            }
            for i in range(25)
        ]
        ok_raw = json.dumps(
            {
                "ok": True,
                "entries": 25,
                "size": 25,
                "progress": 0.0,
                "total_count": 25,
                "items": items_25,
            }
        )
        result = mod._decode_craft_queue_result(ok_raw)
        self.assertFalse(result.get("isError", False))
        parsed = json.loads(result["content"][0]["text"])
        self.assertEqual(len(parsed["items"]), 25)
        self.assertEqual(parsed["entries"], 25)

        # Truncated: entries claims 25 but only 10 items.
        trunc = json.dumps(
            {
                "ok": True,
                "entries": 25,
                "size": 25,
                "progress": 0.0,
                "total_count": 10,
                "items": items_25[:10],
            }
        )
        result2 = mod._decode_craft_queue_result(trunc)
        self.assertTrue(result2["isError"])
        self.assertEqual(result2["content"][0]["text"], mod.ERR_QUEUE_INCOMPLETE)

        # Missing items / entries.
        missing_items = json.dumps(
            {"ok": True, "entries": 1, "size": 1, "progress": 0, "total_count": 1}
        )
        result3 = mod._decode_craft_queue_result(missing_items)
        self.assertTrue(result3["isError"])
        self.assertEqual(result3["content"][0]["text"], mod.ERR_QUEUE_INCOMPLETE)

        missing_entries = json.dumps(
            {"ok": True, "size": 0, "progress": 0, "total_count": 0, "items": []}
        )
        result4 = mod._decode_craft_queue_result(missing_entries)
        self.assertTrue(result4["isError"])
        self.assertEqual(result4["content"][0]["text"], mod.ERR_QUEUE_INCOMPLETE)

        # Empty queue: Lua helpers.table_to_json encodes {} for empty items.
        empty_obj = json.dumps(
            {
                "ok": True,
                "entries": 0,
                "size": 0,
                "progress": 0,
                "total_count": 0,
                "items": {},
            }
        )
        result5 = mod._decode_craft_queue_result(empty_obj)
        self.assertFalse(result5.get("isError", False))
        empty_parsed = json.loads(result5["content"][0]["text"])
        self.assertEqual(empty_parsed["items"], [])
        self.assertEqual(empty_parsed["entries"], 0)

        # Missing character.
        no_char = json.dumps({"ok": False, "error": "no agent character"})
        result6 = mod._decode_craft_queue_result(no_char)
        self.assertTrue(result6["isError"])
        self.assertEqual(result6["content"][0]["text"], "no agent character")

    def test_craft_queue_lua_contract(self) -> None:
        """Static guard: uncapped craft_queue.lua + control registration; no spawn."""
        cq_lua = (ROOT / "factorio-api" / "mod" / "factogent-api" / "craft_queue.lua").read_text(
            encoding="utf-8"
        )
        control_lua = (
            ROOT / "factorio-api" / "mod" / "factogent-api" / "control.lua"
        ).read_text(encoding="utf-8")
        self.assertNotIn("QUEUE_CAP", cq_lua)
        self.assertIn("find_agent_character", cq_lua)
        self.assertNotIn("ensure_agent_character", cq_lua)
        self.assertIn("get_craft_queue", control_lua)
        self.assertIn('require("craft_queue")', control_lua)


if __name__ == "__main__":
    unittest.main()
