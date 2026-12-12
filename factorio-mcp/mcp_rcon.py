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
    err_mod_too_old,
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


def _missing_remote_json(fn: str) -> str:
    """Lua expression that prints {ok:false,error:loaded mod too old — missing <fn>}."""
    # fn comes from our tool allowlist / known remotes — not user free text.
    err = err_mod_too_old(fn).replace("\\", "\\\\").replace('"', '\\"')
    return f'helpers.table_to_json({{ok=false,error="{err}"}})'


def _remote_call_cmd(fn: str, args_expr: str | None = None) -> str:
    """silent-command: missing factogent.<fn> → JSON error; else remote.call.

    Interface check is precise (avoids labeling unrelated Lua throws as mod-too-old).
    pcall still wraps the call so a missing-remote race / throw prints JSON instead of
    an empty RCON body; non-missing errors are re-printed as text for existing decoders.
    """
    if args_expr is None:
        call_expr = f'remote.call("factogent","{fn}")'
    else:
        call_expr = f'remote.call("factogent","{fn}",{args_expr})'
    missing = _missing_remote_json(fn)
    return (
        "/silent-command "
        f'local i=remote.interfaces["factogent"];'
        f'if not i or not i["{fn}"] then rcon.print({missing}) else '
        f"local ok,r=pcall(function() return {call_expr} end);"
        "if ok then rcon.print(r) else "
        "local e=string.lower(tostring(r));"
        'if string.find(e,"no such function",1,true) or '
        'string.find(e,"unknown interface",1,true) then '
        f"rcon.print({missing}) else rcon.print(tostring(r)) end end end"
    )


def remote_call(fn: str) -> str:
    """One RCON connection; retry once on empty body (mirrors rcon_client CLI)."""
    password = load_password(None)  # may SystemExit → callers map to isError
    host, port = host_port()
    cmd = _remote_call_cmd(fn)
    with RconClient(host, port, password) as client:
        out = client.command(cmd)
        if not out.strip():
            LOG.warning("empty RCON body; retrying once")
            out = client.command(cmd)
    return out


def _lua_escape_json_for_single_quotes(args_json: str) -> str:
    """Double backslashes so JSON escapes survive Lua single-quoted strings (#601).

    ``json.dumps`` (default ``ensure_ascii=True``) emits ``\\uXXXX`` / ``\\n`` /
    ``\\\\``. Factorio Lua rejects ``\\u`` as an invalid escape; doubling each
    ``\\`` keeps those as two-character sequences for ``helpers.json_to_table``.
    ``ensure_ascii=False`` alone is not enough (``\\n`` / ``\\\\`` still break).
    Callers still reject ``'`` via ``validate_args_json``.
    """
    return args_json.replace("\\", "\\\\")


def remote_call_with_args(fn: str, args_json: str) -> str:
    """One RCON connection for argument-carrying calls; retry once on empty body.

    The JSON arg is single-quoted in the console command (JSON only uses double
    quotes), so this is safe as long as the arg contains no single quote.
    Callers must validate that before calling here. Backslashes are Lua-escaped
    so ``\\u`` / ``\\n`` JSON escapes reach ``helpers.json_to_table`` intact.
    """
    password = load_password(None)  # may SystemExit → callers map to isError
    host, port = host_port()
    safe_json = _lua_escape_json_for_single_quotes(args_json)
    args_expr = f"helpers.json_to_table('{safe_json}')"
    cmd = _remote_call_cmd(fn, args_expr)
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
    "_lua_escape_json_for_single_quotes",
    "_remote_call_cmd",
    "LOG",
]
