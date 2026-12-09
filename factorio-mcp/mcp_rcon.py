"""RCON bridge helpers for Factorio MCP tools."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

_API_DIR = Path(__file__).resolve().parent.parent / "factorio-api"
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))
from rcon_client import RconClient, RconError, load_password  # noqa: E402

from mcp_constants import (  # noqa: E402
    ARG_MAX_BYTES,
    ERR_ARGS,
    ERR_AUTH,
    ERR_PASSWORD,
    ERR_RCON,
    ERR_UNREACHABLE,
)

LOG = logging.getLogger("factogent.mcp")


def host_port() -> tuple[str, int]:
    return os.environ.get("FACTOGENT_RCON_HOST", "127.0.0.1"), int(
        os.environ.get("FACTOGENT_RCON_PORT", "27015")
    )


def map_exception(exc: BaseException) -> str:
    """Fixed isError texts (#45): auth by message substring; else see README table."""
    if isinstance(exc, SystemExit):
        return ERR_PASSWORD
    if isinstance(exc, RconError):
        if "authentication" in str(exc).lower():
            return ERR_AUTH
        return ERR_RCON
    # OSError, socket.timeout, ConnectionError, TimeoutError, …
    return ERR_UNREACHABLE


def remote_call(fn: str) -> str:
    """One RCON connection; retry once on empty body (mirrors rcon_client CLI)."""
    password = load_password(None)  # may SystemExit → callers map to isError
    host, port = host_port()
    cmd = f'/silent-command rcon.print(remote.call("factogent", "{fn}"))'
    with RconClient(host, port, password) as client:
        out = client.command(cmd)
        if not out.strip():
            LOG.warning("empty RCON body; retrying once")
            out = client.command(cmd)
    return out


def remote_call_with_args(fn: str, args_json: str) -> str:
    """One RCON connection for argument-carrying calls; retry once on empty body.

    The JSON arg is single-quoted in the console command (JSON only uses double
    quotes), so this is safe as long as the arg contains no single quote.
    Callers must validate that before calling here.
    """
    password = load_password(None)  # may SystemExit → callers map to isError
    host, port = host_port()
    cmd = (
        f"/silent-command rcon.print(remote.call("
        f'"factogent", "{fn}", helpers.json_to_table(\'{args_json}\')))'
    )
    with RconClient(host, port, password) as client:
        out = client.command(cmd)
        if not out.strip():
            LOG.warning("empty RCON body; retrying once")
            out = client.command(cmd)
    return out


def validate_args_json(args_json: str) -> str | None:
    """Return ERR_ARGS if the encoded args are unsafe or too large, else None."""
    if "'" in args_json:
        return ERR_ARGS
    if len(args_json.encode()) > ARG_MAX_BYTES:
        return ERR_ARGS
    return None


# Re-export for callers that need the RCON types.
__all__ = [
    "RconClient",
    "RconError",
    "load_password",
    "host_port",
    "map_exception",
    "remote_call",
    "remote_call_with_args",
    "validate_args_json",
    "LOG",
]
