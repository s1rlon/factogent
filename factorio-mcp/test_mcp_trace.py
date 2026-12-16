"""Offline unit tests for opt-in redacted JSONL MCP tool trace log (#482)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

MCP_DIR = Path(__file__).resolve().parent
if str(MCP_DIR) not in sys.path:
    sys.path.insert(0, str(MCP_DIR))

from mcp_test_support import ROOT, load_server  # noqa: E402
import mcp_trace  # noqa: E402

_ISO_MS_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def _tool_result(text: str, *, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


class TestMcpTrace(unittest.TestCase):
    def test_disabled_by_default_and_zero_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_default = Path(tmp) / "mcp-events.jsonl"
            with mock.patch.object(mcp_trace, "DEFAULT_TRACE_PATH", fake_default):
                for val in (None, "", "   ", "0"):
                    with mock.patch.dict(os.environ, {}, clear=False):
                        if val is None:
                            os.environ.pop(mcp_trace.ENV_TRACE_LOG, None)
                        else:
                            os.environ[mcp_trace.ENV_TRACE_LOG] = val
                        self.assertIsNone(mcp_trace.trace_path())
                        mcp_trace.record_tool_call("ping", {}, _tool_result('{"ok":"pong"}'), 3)
            self.assertFalse(fake_default.exists())

    def test_path_resolution_shorthand_and_explicit(self) -> None:
        expected_default = ROOT / ".cache" / "mcp-events.jsonl"
        with mock.patch.dict(os.environ, {mcp_trace.ENV_TRACE_LOG: "1"}, clear=False):
            with mock.patch.object(Path, "cwd", return_value=ROOT / "qa"):
                self.assertEqual(mcp_trace.trace_path(), expected_default)

        with tempfile.TemporaryDirectory() as tmp:
            abs_target = Path(tmp) / "nested" / "trace.jsonl"
            with mock.patch.dict(os.environ, {mcp_trace.ENV_TRACE_LOG: str(abs_target)}, clear=False):
                self.assertEqual(mcp_trace.trace_path(), abs_target)
                mcp_trace.record_tool_call("ping", {}, _tool_result('{"ok":"pong"}'), 5)
            lines = abs_target.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["tool"], "ping")

            with mock.patch.dict(os.environ, {mcp_trace.ENV_TRACE_LOG: "sub/events.jsonl"}, clear=False):
                with mock.patch.object(Path, "cwd", return_value=Path(tmp)):
                    self.assertEqual(mcp_trace.trace_path(), Path(tmp) / "sub" / "events.jsonl")

    def test_redaction_in_args_and_error_hint(self) -> None:
        env = {
            "FACTOGENT_RCON_PASSWORD": "s3cr3t-rcon-pass",
            "FACTOGENT_RCON_HOST": "10.99.88.77",
            "FACTOGENT_RCON_PORT": "27999",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            args = {
                "name": "stone-furnace",
                "password": "my-password",
                "api_token": "tok-123",
                "secret": "top-secret",
                "path": "/home/operator/private.txt",
                "win": r"C:\Users\operator\secret.ini",
                "message": "connecting 10.99.88.77:27999 with s3cr3t-rcon-pass at /var/lib/factorio/save.zip",
                "nested": [{"secret_key": "xyz", "note": "see /etc/hosts and s3cr3t-rcon-pass"}],
            }
            err_result = _tool_result(
                "failed on 10.99.88.77:27999 with s3cr3t-rcon-pass at /home/operator/f", is_error=True
            )
            ev = mcp_trace.build_trace_event("chat", args, err_result, 12)
            blob = json.dumps(ev, ensure_ascii=False)
            for forbidden in (
                "my-password", "tok-123", "top-secret", "xyz",
                "s3cr3t-rcon-pass", "10.99.88.77", "27999",
                "/home/operator", "/var/lib/factorio", "/etc/hosts", r"C:\Users\operator",
            ):
                self.assertNotIn(forbidden, blob)
            for key in ("password", "api_token", "secret", "path", "win"):
                self.assertEqual(ev["args"][key], "<redacted>")
            self.assertEqual(ev["args"]["name"], "stone-furnace")
            self.assertIn("<redacted>", ev["error_hint"])

    def test_truncation_args_and_error_hint(self) -> None:
        with mock.patch.dict(os.environ, {"FACTOGENT_RCON_PASSWORD": "ultra-secret-pw"}, clear=False):
            big_args = {"message": "pw=ultra-secret-pw path=/home/operator/key " + ("a" * 700)}
            long_err = "line one\r\nline two\n" + ("e" * 300)
            ev = mcp_trace.build_trace_event("chat", big_args, _tool_result(long_err, is_error=True), 7)
            self.assertTrue(ev["args"].get("_truncated"))
            preview = ev["args"]["preview"]
            self.assertTrue(preview.endswith("…"))
            self.assertNotIn("ultra-secret-pw", preview)
            self.assertNotIn("/home/operator/key", preview)
            encoded_args = json.dumps(ev["args"], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            self.assertLessEqual(len(encoded_args), mcp_trace.ARGS_MAX_BYTES)

            hint = ev["error_hint"]
            self.assertNotIn("\n", hint)
            self.assertNotIn("\r", hint)
            self.assertLessEqual(len(hint), mcp_trace.ERROR_HINT_MAX)
            self.assertTrue(hint.endswith("…"))
            self.assertTrue(hint.startswith("line one line two "))

    def test_ok_is_error_and_schema_fields(self) -> None:
        ev_ok = mcp_trace.build_trace_event("get_state", {}, _tool_result('{"tick":42}'), 15)
        self.assertRegex(ev_ok["ts"], _ISO_MS_UTC_RE)
        self.assertEqual((ev_ok["tool"], ev_ok["ok"], ev_ok["is_error"], ev_ok["duration_ms"]), ("get_state", True, False, 15))
        self.assertNotIn("error_hint", ev_ok)

        ev_payload_fail = mcp_trace.build_trace_event(
            "place",
            {"name": "stone-furnace", "x": 12.5, "y": -4.5},
            _tool_result('{"ok":false,"error":"cannot place"}', is_error=False),
            42,
        )
        self.assertEqual((ev_payload_fail["ok"], ev_payload_fail["is_error"], ev_payload_fail["error_hint"]), (False, False, "cannot place"))

        ev_is_err = mcp_trace.build_trace_event("place", {}, _tool_result("rcon unreachable", is_error=True), -5)
        self.assertEqual((ev_is_err["ok"], ev_is_err["is_error"], ev_is_err["duration_ms"], ev_is_err["error_hint"]), (False, True, 0, "rcon unreachable"))

        ev_unknown = mcp_trace.build_trace_event(None, None, _tool_result("ok"), 0)
        self.assertEqual((ev_unknown["tool"], ev_unknown["args"]), ("<unknown>", {}))

    def test_non_dict_arguments_defensive(self) -> None:
        for bad_args in (None, "not-a-dict", [1, 2], 123):
            self.assertEqual(mcp_trace.build_trace_event("chat", bad_args, _tool_result("ok"), 1)["args"], {})

        mod = load_server()
        with tempfile.TemporaryDirectory() as tmp:
            trace_file = Path(tmp) / "events.jsonl"
            with mock.patch.dict(os.environ, {mcp_trace.ENV_TRACE_LOG: str(trace_file)}, clear=False):
                reply = mod.handle_request(
                    {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "chat", "arguments": "malformed"}}
                )
            self.assertEqual(reply["id"], 9)
            self.assertTrue(reply["result"]["isError"])
            ev = json.loads(trace_file.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual((ev["tool"], ev["args"], ev["ok"], ev["is_error"]), ("chat", {}, False, True))

    def test_best_effort_isolation_unwritable_path(self) -> None:
        mod = load_server()
        with tempfile.TemporaryDirectory() as tmp:
            # Passing an existing directory forces IsADirectoryError on open("a").
            expected = _tool_result('{"ok":true}')
            with mock.patch.dict(os.environ, {mcp_trace.ENV_TRACE_LOG: tmp}, clear=False):
                with mock.patch.object(mod, "call_action_tool", return_value=expected):
                    with mock.patch.object(mcp_trace.LOG, "warning") as warn_mock:
                        reply = mod.handle_request(
                            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "move", "arguments": {"x": 1, "y": 2}}}
                        )
            self.assertEqual(reply, {"jsonrpc": "2.0", "id": 2, "result": expected})
            warn_mock.assert_called_once()
            self.assertNotIn(tmp, " ".join(str(a) for a in warn_mock.call_args.args))

    def test_server_handle_request_integration_and_opencode_configs(self) -> None:
        mod = load_server()
        # Reserved-name sentinel (#482): "trace" in a tool name is reserved
        # for the trace_network family — #785 Slice 1 ships ``trace_network``;
        # #786 belt/underground tracing is planned but NOT yet implemented, so
        # a new trace-named tool must be added to this set only when it ships
        # (the guard still catches an unimplemented trace tool leaking in).
        implemented_trace_tools = {"trace_network"}
        self.assertFalse(
            any(
                "trace" in t["name"]
                and t["name"] not in implemented_trace_tools
                for t in mod.TOOLS
            )
        )

        with tempfile.TemporaryDirectory() as tmp:
            trace_file = Path(tmp) / "trace.jsonl"
            with mock.patch.dict(os.environ, {mcp_trace.ENV_TRACE_LOG: str(trace_file)}, clear=False):
                mod.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
                mod.handle_request({"jsonrpc": "2.0", "id": 2, "method": "ping"})
                mod.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
                self.assertFalse(trace_file.exists())

                expected = _tool_result('{"ok":true,"name":"stone-furnace"}')
                with mock.patch.object(mod, "call_action_tool", return_value=expected):
                    reply = mod.handle_request(
                        {
                            "jsonrpc": "2.0",
                            "id": 4,
                            "method": "tools/call",
                            "params": {"name": "place", "arguments": {"name": "stone-furnace", "x": 1, "y": 2}},
                        }
                    )
            self.assertEqual(reply, {"jsonrpc": "2.0", "id": 4, "result": expected})
            lines = trace_file.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            ev = json.loads(lines[0])
            self.assertEqual(set(ev.keys()), {"ts", "tool", "args", "ok", "is_error", "duration_ms"})
            self.assertEqual((ev["tool"], ev["args"], ev["ok"], ev["is_error"]), ("place", {"name": "stone-furnace", "x": 1, "y": 2}, True, False))
            self.assertIsInstance(ev["duration_ms"], int)
            self.assertGreaterEqual(ev["duration_ms"], 0)

        for cfg in (ROOT / "opencode.jsonc", ROOT / "qa" / "opencode.jsonc", ROOT / "player" / "opencode.jsonc"):
            self.assertIn('"FACTOGENT_TRACE_LOG": "1"', cfg.read_text(encoding="utf-8"), msg=str(cfg))


if __name__ == "__main__":
    unittest.main()
