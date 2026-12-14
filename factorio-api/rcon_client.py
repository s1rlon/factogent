#!/usr/bin/env python3
"""Minimal Source-RCON client for Factorio (stdlib only)."""

from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import struct
import sys
from pathlib import Path

SERVERDATA_AUTH = 3
SERVERDATA_AUTH_RESPONSE = 2
SERVERDATA_EXECCOMMAND = 2
SERVERDATA_RESPONSE_VALUE = 0

# Source-RCON packets cap near 4 KiB; a response only spills into
# continuation packets when the first chunk is near that ceiling. Factorio
# sends no trailing empty SERVERDATA_RESPONSE_VALUE, so draining
# unconditionally stalls EVERY call for the drain timeout (#831: ~0.2 s ×
# ~1,000 calls dominated the live-suite runtime). Gate on the ceiling and
# keep the fallback drain short on loopback.
CONTINUATION_THRESHOLD = 3800
DRAIN_TIMEOUT = 0.02

LOG = logging.getLogger("factogent.rcon")


class RconError(RuntimeError):
    pass


class RconClient:
    def __init__(self, host: str, port: int, password: str, timeout: float = 10.0):
        self._host = host
        self._port = port
        self._timeout = timeout
        self._req_id = 1
        LOG.info("connecting to %s:%s (timeout=%ss)", host, port, timeout)
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._authenticate(password)
        LOG.info("authenticated to %s:%s", host, port)

    def close(self) -> None:
        LOG.debug("closing connection to %s:%s", self._host, self._port)
        try:
            self._sock.close()
        except OSError as exc:
            LOG.debug("close error (ignored): %s", exc)

    def __enter__(self) -> "RconClient":
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def command(self, body: str) -> str:
        LOG.debug("exec command (%d chars): %s", len(body), _preview(body))
        req_id = self._send(SERVERDATA_EXECCOMMAND, body)
        chunks: list[str] = []
        # First packet: block until Factorio answers.
        while True:
            resp_id, resp_type, payload = self._recv()
            if resp_id == -1:
                raise RconError("RCON command rejected")
            if resp_id != req_id:
                LOG.debug("skip packet id=%s type=%s (want id=%s)", resp_id, resp_type, req_id)
                continue
            if resp_type != SERVERDATA_RESPONSE_VALUE:
                LOG.debug("skip packet id=%s type=%s (want RESPONSE_VALUE)", resp_id, resp_type)
                continue
            chunks.append(payload)
            break
        # Drain continuation packets ONLY when the first chunk is near the
        # 4 KiB Source-RCON packet ceiling (large observe / get_research /
        # get_entity payloads). Smaller responses are complete after the
        # first packet — Factorio sends no trailing empty packet, so an
        # unconditional drain would stall every call (#831). The drain
        # still ends on the empty end-of-response sentinel, an id/type
        # mismatch, or the (short) fallback timeout.
        if len(chunks[0].encode("utf-8")) >= CONTINUATION_THRESHOLD:
            self._sock.settimeout(DRAIN_TIMEOUT)
            try:
                while True:
                    resp_id, resp_type, payload = self._recv()
                    if resp_id != req_id or resp_type != SERVERDATA_RESPONSE_VALUE:
                        LOG.debug("stop drain on id=%s type=%s", resp_id, resp_type)
                        break
                    if payload == "":
                        break
                    chunks.append(payload)
            except socket.timeout:
                pass
            finally:
                self._sock.settimeout(self._timeout)
        out = "".join(chunks)
        LOG.debug("command ok id=%s response (%d chars): %s", req_id, len(out), _preview(out))
        return out

    def _authenticate(self, password: str) -> None:
        # Never log the password or its length in a way that echoes secrets into shared logs.
        LOG.debug("sending auth packet")
        req_id = self._send(SERVERDATA_AUTH, password)
        # Auth is followed by an empty RESPONSE_VALUE then AUTH_RESPONSE.
        while True:
            resp_id, resp_type, _payload = self._recv()
            LOG.debug("auth recv id=%s type=%s", resp_id, resp_type)
            if resp_type == SERVERDATA_AUTH_RESPONSE:
                if resp_id == -1:
                    raise RconError("RCON authentication failed")
                if resp_id != req_id:
                    raise RconError(f"unexpected auth response id {resp_id}")
                return

    def _send(self, req_type: int, body: str) -> int:
        req_id = self._req_id
        self._req_id += 1
        # For AUTH packets, body is the password — do not log it.
        if req_type == SERVERDATA_AUTH:
            LOG.debug("send id=%s type=AUTH (password redacted)", req_id)
        else:
            LOG.debug("send id=%s type=%s bytes=%s", req_id, req_type, len(body.encode("utf-8")))
        payload = body.encode("utf-8") + b"\x00\x00"
        packet = struct.pack("<ii", req_id, req_type) + payload
        self._sock.sendall(struct.pack("<i", len(packet)) + packet)
        return req_id

    def _recv(self) -> tuple[int, int, str]:
        length = struct.unpack("<i", self._read_exact(4))[0]
        data = self._read_exact(length)
        req_id, req_type = struct.unpack("<ii", data[:8])
        body = data[8:-2].decode("utf-8", errors="replace")
        LOG.debug("recv id=%s type=%s len=%s", req_id, req_type, length)
        return req_id, req_type, body

    def _read_exact(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self._sock.recv(n - len(buf))
            if not chunk:
                raise RconError("RCON connection closed")
            buf += chunk
        return buf


def _preview(text: str, limit: int = 200) -> str:
    flat = text.replace("\n", "\\n")
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3] + "..."


def default_password_path() -> Path:
    return Path(__file__).resolve().parents[1] / ".cache" / "rcon.password"


def load_password(path: Path | None) -> str:
    if env := os.environ.get("FACTOGENT_RCON_PASSWORD"):
        LOG.debug("password source: FACTOGENT_RCON_PASSWORD env")
        return env
    if env_file := os.environ.get("FACTOGENT_RCON_PASSWORD_FILE", "").strip():
        path = Path(env_file)
    elif path is None:
        path = default_password_path()
    if not path.is_file():
        raise SystemExit(f"missing RCON password file: {path}")
    LOG.debug("password source: file %s", path)
    return path.read_text(encoding="utf-8").strip()


def configure_logging(verbose: int) -> None:
    env_level = os.environ.get("FACTOGENT_LOG_LEVEL", "").upper()
    if verbose >= 2:
        level = logging.DEBUG
    elif verbose == 1:
        level = logging.INFO
    elif env_level in {"DEBUG", "INFO", "WARNING", "ERROR"}:
        level = getattr(logging, env_level)
    else:
        level = logging.WARNING

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )
    LOG.debug("logging configured level=%s", logging.getLevelName(level))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", help="raw RCON command (default: factogent ping)")
    parser.add_argument("--host", default=os.environ.get("FACTOGENT_RCON_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("FACTOGENT_RCON_PORT", "27015")))
    parser.add_argument("--password-file", type=Path, default=None)
    parser.add_argument("--ping", action="store_true", help="call remote factogent.ping")
    parser.add_argument("--state", action="store_true", help="call remote factogent.get_state")
    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="log to stderr (-v INFO, -vv DEBUG); or set FACTOGENT_LOG_LEVEL",
    )
    args = parser.parse_args()
    configure_logging(args.verbose)

    password = load_password(args.password_file)

    if args.ping:
        cmd = '/silent-command rcon.print(remote.call("factogent", "ping"))'
    elif args.state:
        cmd = '/silent-command rcon.print(remote.call("factogent", "get_state"))'
    elif args.command:
        cmd = args.command
    else:
        cmd = '/silent-command rcon.print(remote.call("factogent", "ping"))'

    expect_body = args.ping or args.state or not args.command
    LOG.info("running against %s:%s", args.host, args.port)
    try:
        with RconClient(args.host, args.port, password) as client:
            out = client.command(cmd)
            # Factorio often swallows the first Lua console reply on a save (achievements
            # warning). Retry once so smoke helpers do not exit 0 on empty output.
            if expect_body and not out.strip():
                LOG.warning("empty RCON body; retrying once (common on first Lua command)")
                out = client.command(cmd)
    except (OSError, RconError) as exc:
        LOG.error("rcon failed: %s", exc)
        return 1

    if expect_body and not out.strip():
        LOG.error("empty RCON response after retry — is factogent-api loaded?")
        return 2

    if args.state:
        try:
            print(json.dumps(json.loads(out), indent=2))
        except json.JSONDecodeError:
            LOG.error("get_state response was not JSON: %s", _preview(out))
            return 2
    else:
        print(out, end="" if out.endswith("\n") else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
