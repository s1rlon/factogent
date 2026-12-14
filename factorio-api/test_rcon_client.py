"""Offline unit tests for rcon_client.py password loading (#752) and
continuation-drain behavior (#831: single-packet fast path, multi-packet
continuation, empty end-of-response sentinel)."""

from __future__ import annotations

import os
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

_API_DIR = Path(__file__).resolve().parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

import rcon_client  # noqa: E402


class _FakeRconServer:
    """Minimal Source-RCON server (stdlib sockets) for offline command() tests.

    Speaks just enough of the protocol: auth handshake, then replies to each
    EXECCOMMAND with ``exec_reply`` — a list of RESPONSE_VALUE payload chunks
    (one = single packet; several near the 4 KiB ceiling = continuation).
    """

    def __init__(self) -> None:
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(1)
        self.port = self._srv.getsockname()[1]
        self.exec_reply: list[str] = []
        self._running = True
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> "_FakeRconServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._running = False
        try:
            self._srv.close()
        except OSError:
            pass

    def _serve(self) -> None:
        while self._running:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    @staticmethod
    def _read_exact(conn: socket.socket, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise OSError("closed")
            buf += chunk
        return buf

    @staticmethod
    def _send(conn: socket.socket, req_id: int, resp_type: int, body: str) -> None:
        packet = (
            struct.pack("<ii", req_id, resp_type) + body.encode("utf-8") + b"\x00\x00"
        )
        conn.sendall(struct.pack("<i", len(packet)) + packet)

    def _handle(self, conn: socket.socket) -> None:
        try:
            # Nagle can hold a small second segment until the ACK for the
            # first (delayed-ACK timer up to ~40ms) — that would exercise
            # scheduling noise, not the drain logic. Loopback test peer:
            # flush every send immediately.
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            while self._running:
                (length,) = struct.unpack("<i", self._read_exact(conn, 4))
                data = self._read_exact(conn, length)
                req_id, req_type = struct.unpack("<ii", data[:8])
                if req_type == rcon_client.SERVERDATA_AUTH:
                    self._send(conn, req_id, rcon_client.SERVERDATA_RESPONSE_VALUE, "")
                    self._send(conn, req_id, rcon_client.SERVERDATA_AUTH_RESPONSE, "")
                elif req_type == rcon_client.SERVERDATA_EXECCOMMAND:
                    for chunk in self.exec_reply:
                        self._send(
                            conn, req_id, rcon_client.SERVERDATA_RESPONSE_VALUE, chunk
                        )
        except (OSError, struct.error):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass


class TestLoadPassword(unittest.TestCase):
    def test_precedence_env_over_file_env_over_arg_over_default(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            env_file = Path(td) / "env.password"
            arg_file = Path(td) / "arg.password"
            default_file = Path(td) / "default.password"
            env_file.write_text("from-file-env\n", encoding="utf-8")
            arg_file.write_text("from-arg\n", encoding="utf-8")
            default_file.write_text("from-default\n", encoding="utf-8")

            with mock.patch.object(
                rcon_client, "default_password_path", return_value=default_file
            ):
                # 1. FACTOGENT_RCON_PASSWORD wins over everything.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "from-env",
                        "FACTOGENT_RCON_PASSWORD_FILE": str(env_file),
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(arg_file), "from-env"
                    )

                # 2. FACTOGENT_RCON_PASSWORD_FILE wins over explicit path arg.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "",
                        "FACTOGENT_RCON_PASSWORD_FILE": f"  {env_file}  ",
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(arg_file), "from-file-env"
                    )

                # 3. Explicit path arg wins over default when envs are blank.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "",
                        "FACTOGENT_RCON_PASSWORD_FILE": "   ",
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(arg_file), "from-arg"
                    )

                # 4. Default path when path arg is None and envs are unset.
                with mock.patch.dict(
                    os.environ,
                    {
                        "FACTOGENT_RCON_PASSWORD": "",
                        "FACTOGENT_RCON_PASSWORD_FILE": "",
                    },
                    clear=False,
                ):
                    self.assertEqual(
                        rcon_client.load_password(None), "from-default"
                    )

    def test_missing_password_file_env_raises_system_exit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "no-such-password"
            arg_file = Path(td) / "arg.password"
            arg_file.write_text("unused\n", encoding="utf-8")
            with mock.patch.dict(
                os.environ,
                {
                    "FACTOGENT_RCON_PASSWORD": "",
                    "FACTOGENT_RCON_PASSWORD_FILE": str(missing),
                },
                clear=False,
            ):
                with self.assertRaises(SystemExit) as ctx:
                    rcon_client.load_password(arg_file)
            self.assertIn("missing RCON password file", str(ctx.exception))


class TestCommandContinuation(unittest.TestCase):
    """#831: drain only near the 4 KiB ceiling; multi-packet still joins."""

    def _client(self) -> tuple[rcon_client.RconClient, _FakeRconServer]:
        server = _FakeRconServer().start()
        self.addCleanup(server.stop)
        client = rcon_client.RconClient("127.0.0.1", server.port, "pw")
        self.addCleanup(client.close)
        return client, server

    def test_single_packet_fast_path_no_drain(self) -> None:
        """Small response returns after ONE recv — no 0.2s drain stall."""
        client, server = self._client()
        server.exec_reply = ["hello"]
        recvs = {"n": 0}
        orig_recv = client._recv

        def counting_recv():
            recvs["n"] += 1
            return orig_recv()

        client._recv = counting_recv  # type: ignore[method-assign]
        start = time.monotonic()
        out = client.command("/silent-command rcon.print('hello')")
        elapsed = time.monotonic() - start
        self.assertEqual(out, "hello")
        self.assertEqual(
            recvs["n"], 1, "single small packet must not trigger a drain recv"
        )
        # Old unconditional-drain code always paid >= 0.2s here; the fast
        # path is milliseconds (generous bound, still far below 0.2s).
        self.assertLess(elapsed, 0.15)

    def test_multi_packet_continuation_joined(self) -> None:
        """Near-ceiling first chunk enters the drain; chunks join in order."""
        client, server = self._client()
        big = "x" * (rcon_client.CONTINUATION_THRESHOLD + 100)
        tail = "tail-chunk"
        server.exec_reply = [big, tail]
        out = client.command("cmd")
        self.assertEqual(out, big + tail)

    def test_empty_sentinel_ends_continuation(self) -> None:
        """Empty RESPONSE_VALUE ends the drain (end-of-response sentinel)."""
        client, server = self._client()
        big = "y" * (rcon_client.CONTINUATION_THRESHOLD + 100)
        server.exec_reply = [big, ""]
        start = time.monotonic()
        out = client.command("cmd")
        elapsed = time.monotonic() - start
        self.assertEqual(out, big)
        # Sentinel break beats the 0.02s fallback timeout by a wide margin.
        self.assertLess(elapsed, 0.5)

    def test_sub_threshold_second_chunk_not_truncated(self) -> None:
        """A sub-threshold continuation chunk is still collected (not lost)."""
        client, server = self._client()
        first = "z" * (rcon_client.CONTINUATION_THRESHOLD + 50)
        server.exec_reply = [first, "short"]
        out = client.command("cmd")
        self.assertEqual(out, first + "short")


if __name__ == "__main__":
    unittest.main()
