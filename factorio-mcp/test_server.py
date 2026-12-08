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
            # Must be exactly ping, get_state, observe, place (in that order).
            self.assertEqual(
                [t["name"] for t in tools], ["ping", "get_state", "observe", "place"]
            )
            # ping and get_state are readOnly; observe is readOnly; place is NOT.
            tool_map = {t["name"]: t for t in tools}
            self.assertTrue(tool_map["ping"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["get_state"]["annotations"]["readOnlyHint"])
            self.assertTrue(tool_map["observe"]["annotations"]["readOnlyHint"])
            self.assertFalse(tool_map["place"].get("annotations", {}).get("readOnlyHint", False))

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

    def test_place_closed_port_hides_sentinel(self) -> None:
        """place with a closed port returns isError and never leaks the sentinel password."""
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
            result = session.request(
                "tools/call",
                {"name": "place", "arguments": {"name": "stone-furnace", "x": 0, "y": 0}},
            )["result"]
            self.assertTrue(result["isError"])
            self.assertEqual(result["content"][0]["text"], "rcon unreachable")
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
        """observe/place call with a single-quote string arg returns isError invalid arguments."""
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

    def test_place_then_observe_round_trip(self) -> None:
        """Place a stone-furnace then observe the same point; entity must appear in counts."""
        session = McpSession()
        try:
            session.initialize()
            # Place a base-game entity at a tile unlikely to be occupied.
            place_result = session.request(
                "tools/call",
                {
                    "name": "place",
                    "arguments": {"name": "stone-furnace", "x": 100, "y": 100},
                },
            )
            pr = place_result["result"]
            self.assertFalse(pr.get("isError", False), f"place failed: {pr}")
            placed = json.loads(pr["content"][0]["text"])
            self.assertTrue(placed["ok"])
            self.assertEqual(placed["name"], "stone-furnace")

            # Observe the placed position.
            obs_result = session.request(
                "tools/call",
                {
                    "name": "observe",
                    "arguments": {
                        "x": placed["position"]["x"],
                        "y": placed["position"]["y"],
                        "radius": 2,
                    },
                },
            )
            obs = obs_result["result"]
            self.assertFalse(obs.get("isError", False), f"observe failed: {obs}")
            obs_data = json.loads(obs["content"][0]["text"])
            self.assertTrue(obs_data["ok"])
            self.assertIn("stone-furnace", obs_data["counts"])
            byte_size = len(obs["content"][0]["text"])
            print(f"\n[live] observe byte size: {byte_size}")
            self.assertLess(byte_size, 50_000, "observe output unexpectedly large")
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
