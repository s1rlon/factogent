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
COMPOSE_ENV_EXAMPLE = ROOT / "factorio-api" / "compose" / ".env.example"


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


def load_factorio_version_pin() -> str:
    """Parse FACTORIO_VERSION from compose/.env.example (engine pin SoT)."""
    for raw in COMPOSE_ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("FACTORIO_VERSION="):
            val = line.split("=", 1)[1].strip().strip("\"'")
            if val:
                return val
    raise ValueError(f"FACTORIO_VERSION missing in {COMPOSE_ENV_EXAMPLE}")


def version_pins() -> dict[str, str]:
    """Shared offline pins: mod, MCP, and Factorio engine (#240 / #673).

    Reads mod from info.json, MCP from mcp_constants.SERVER_INFO, and
    Factorio engine from compose/.env.example. Contract tests should assert
    structure/behavior only; version equality lives in one offline guard,
    not scattered literals.
    """
    if str(MCP_DIR) not in sys.path:
        sys.path.insert(0, str(MCP_DIR))
    import mcp_constants

    return {
        "mod": str(load_mod_info()["version"]),
        "mcp": str(mcp_constants.SERVER_INFO["version"]),
        "factorio": load_factorio_version_pin(),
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
