#!/usr/bin/env python3
"""Offline (and optional live) tests for factorio-mcp/server.py."""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "factorio-mcp" / "server.py"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _load_server():
    spec = importlib.util.spec_from_file_location("factorio_mcp_server", SERVER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class McpSession:
    def __init__(self, env: dict[str, str] | None = None) -> None:
        merged = os.environ.copy()
        if env:
            merged.update(env)
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=merged,
            bufsize=1,
        )
        self._next_id = 1
        self.stdout_blob = ""
        self.stderr_blob = ""

    def close(self) -> None:
        if self.proc.stdin and not self.proc.stdin.closed:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
        if self.proc.stdout:
            self.stdout_blob += self.proc.stdout.read() or ""
            self.proc.stdout.close()
        if self.proc.stderr:
            self.stderr_blob += self.proc.stderr.read() or ""
            self.proc.stderr.close()

    def request(self, method: str, params: dict | None = None) -> dict:
        assert self.proc.stdin and self.proc.stdout
        req_id = self._next_id
        self._next_id += 1
        msg: dict = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        self.stdout_blob += line
        if not line:
            raise RuntimeError("server closed stdout without reply")
        return json.loads(line)

    def notify(self, method: str, params: dict | None = None) -> None:
        assert self.proc.stdin
        msg: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def raw_line(self, line: str) -> dict:
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline()
        self.stdout_blob += reply
        return json.loads(reply)

    def initialize(self, version: str = "2025-11-25") -> dict:
        return self.request(
            "initialize",
            {
                "protocolVersion": version,
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        )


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
            # Must be exactly ping, get_state, observe, place, mine, craft (in that order).
            self.assertEqual(
                [t["name"] for t in tools],
                ["ping", "get_state", "observe", "place", "mine", "craft"],
            )
            # readOnly: ping/get_state/observe; place/mine/craft are NOT.
            tool_map = {t["name"]: t for t in tools}
            self.assertTrue(tool_map["ping"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_state"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["observe"]["annotations"]["readOnlyHint"])
            for write_name in ("place", "mine", "craft"):
                self.assertFalse(
                    tool_map[write_name].get("annotations", {}).get("readOnlyHint", False)
                )
            # mine must not advertise an amount/loot knob.
            self.assertNotIn("amount", tool_map["mine"]["inputSchema"]["properties"])
            self.assertEqual(tool_map["mine"]["inputSchema"]["required"], ["x", "y"])
            self.assertEqual(tool_map["craft"]["inputSchema"]["required"], ["recipe"])

            self.assertEqual(session.request("server/discover")["error"]["code"], -32601)
            self.assertEqual(session.raw_line("{not-json")["error"]["code"], -32700)
            self.assertEqual(session.request("ping").get("result"), {})
        finally:
            session.close()

    def test_ping_closed_port_hides_sentinel(self) -> None:
        closed = _free_port()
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

    def test_write_tools_closed_port_hides_sentinel(self) -> None:
        """place/mine/craft with a closed port return isError and never leak the password."""
        closed = _free_port()
        sentinel = "SENTINEL_PASSWORD_SHOULD_NEVER_APPEAR_xyzzy"
        calls = (
            ("place", {"name": "stone-furnace", "x": 0, "y": 0}),
            ("mine", {"x": 0, "y": 0}),
            ("craft", {"recipe": "iron-plate"}),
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
        mod = _load_server()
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
        mod = _load_server()
        # Directly test _validate_args_json.
        self.assertEqual(mod._validate_args_json('{"name":"ok"}'), None)
        self.assertEqual(mod._validate_args_json('{"name":"it\'s bad"}'), mod.ERR_ARGS)
        # Oversize arg.
        big = "x" * (mod._ARG_MAX_BYTES + 1)
        self.assertEqual(mod._validate_args_json(big), mod.ERR_ARGS)

    def test_injection_safe_via_server(self) -> None:
        """Action tools with a single-quote string arg return isError invalid arguments."""
        closed = _free_port()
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
        finally:
            session.close()

    def test_action_result_decoder_unit(self) -> None:
        """Unit-test _decode_action_result for all branches."""
        mod = _load_server()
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

    def test_mine_craft_place_smoke(self) -> None:
        """observe → mine real target; craft queues; place after craft when possible."""
        # Optional world-state helpers for find-ore-before-mine.
        sys.path.insert(0, str(ROOT / "world-state"))
        from parse import observation_from_result  # type: ignore
        from find import nearest_resource  # type: ignore

        session = McpSession()
        try:
            session.initialize()
            # Seed inventory via a one-shot craft path: mine stone/wood first if present.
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
                    mine_result = session.request(
                        "tools/call",
                        {
                            "name": "mine",
                            "arguments": {
                                "x": patch.position.x,
                                "y": patch.position.y,
                                "name": patch.name,
                            },
                        },
                    )
                    mr = mine_result["result"]
                    if not mr.get("isError", False):
                        mined = json.loads(mr["content"][0]["text"])
                        self.assertTrue(mined["ok"])
                        self.assertEqual(mined["name"], patch.name)
                        self.assertIn("inventory", mined)
                        mined_ok = True
                        print(f"[live] mine ok name={mined['name']} inv={mined['inventory']}")
                    else:
                        # Map-tolerant: cannot mine is acceptable when out of reach/full.
                        print(f"[live] mine skipped/failed: {mr['content'][0]['text']}")
            else:
                print("[live] no resources in observe; mine path skipped")

            # craft with missing ingredients → fixed error; with ingredients → queued.
            craft_miss = session.request(
                "tools/call",
                {"name": "craft", "arguments": {"recipe": "electric-engine-unit", "count": 1}},
            )["result"]
            # Either missing ingredients or unknown/disabled recipe depending on tech.
            self.assertTrue(craft_miss.get("isError", False))
            self.assertIn(
                craft_miss["content"][0]["text"],
                {"missing ingredients", "unknown recipe"},
            )

            if mined_ok:
                # Try a cheap early recipe that may be craftable after mining stone/wood/ore.
                for recipe in ("wooden-chest", "stone-furnace", "iron-gear-wheel"):
                    craft_try = session.request(
                        "tools/call",
                        {"name": "craft", "arguments": {"recipe": recipe, "count": 1}},
                    )["result"]
                    if not craft_try.get("isError", False):
                        crafted = json.loads(craft_try["content"][0]["text"])
                        self.assertTrue(crafted["ok"])
                        self.assertEqual(crafted["recipe"], recipe)
                        self.assertGreaterEqual(crafted["queued"], 1)
                        self.assertIn("crafting_queue", crafted)
                        print(f"[live] craft queued recipe={recipe} queued={crafted['queued']}")
                        break
                    print(f"[live] craft {recipe}: {craft_try['content'][0]['text']}")

            # place still requires items when inventory lacks the place-result.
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
                self.assertEqual(placed["name"], "stone-furnace")
                print("[live] place succeeded after inventory had item")

            state = session.request("tools/call", {"name": "get_state", "arguments": {}})
            self.assertFalse(state["result"].get("isError", False))
            state_obj = json.loads(state["result"]["content"][0]["text"])
            if "agent" in state_obj:
                self.assertIn("inventory", state_obj["agent"])
                print(f"[live] get_state agent unit={state_obj['agent'].get('unit_number')}")
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
