"""Shared helpers for factorio-mcp offline and live tests."""

from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "factorio-mcp" / "server.py"
MCP_DIR = ROOT / "factorio-mcp"
FACTOGENT_API_MOD_DIR = ROOT / "factorio-api" / "mod" / "factogent-api"
FACTOGENT_API_INFO_JSON = FACTOGENT_API_MOD_DIR / "info.json"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def load_server():
    if str(MCP_DIR) not in sys.path:
        sys.path.insert(0, str(MCP_DIR))
    spec = importlib.util.spec_from_file_location("factorio_mcp_server", SERVER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_mod_info() -> dict:
    """Parse factogent-api info.json (mod version source of truth)."""
    return json.loads(FACTOGENT_API_INFO_JSON.read_text(encoding="utf-8"))


def compose_factorio_version() -> str:
    """Single SoT pin for the Factorio engine build (#673).

    Reads ``FACTORIO_VERSION=`` from ``factorio-api/compose/.env.example`` —
    the one committed pin site. Tests must not carry their own ``2.1.x``
    literal; if this and the ``.cursor/install.sh`` default diverge, the
    offline pin guard fails (plan #673 "one site" rule) rather than
    inventing a second literal.
    """
    env_example = ROOT / "factorio-api" / "compose" / ".env.example"
    for line in env_example.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("FACTORIO_VERSION="):
            value = line.split("=", 1)[1].strip()
            if value:
                return value
    raise ValueError(
        f"no FACTORIO_VERSION= pin in {env_example} (single SoT for #673)"
    )


def version_pins() -> dict[str, str]:
    """Shared offline pins: mod from info.json, MCP from
    mcp_constants.SERVER_INFO, Factorio engine from the compose .env.example
    SoT (#673).

    Contract tests should assert structure/behavior only. Version equality against
    these product sources lives in one offline guard (#240), not scattered literals.
    """
    if str(MCP_DIR) not in sys.path:
        sys.path.insert(0, str(MCP_DIR))
    import mcp_constants

    return {
        "mod": str(load_mod_info()["version"]),
        "mcp": str(mcp_constants.SERVER_INFO["version"]),
        "factorio": compose_factorio_version(),
    }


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
