"""Intentional AI→game chat via factogent.announce (#293).

Player-callable MCP tool `chat` posts a human-visible console line with a
stable `[Clanker]` prefix. Reuses the announce remote; independent of
FACTOGENT_ANNOUNCE. Failures surface as tool errors (unlike best-effort #262).
"""

from __future__ import annotations

from mcp_announce import MESSAGE_MAX, scrub_message_secrets

CHAT_PREFIX = "[Clanker] "
_ELLIPSIS = "…"


def _truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    """Truncate to ≤ max_bytes UTF-8 (matches Lua # / string.sub on announce)."""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    ell_b = _ELLIPSIS.encode("utf-8")
    keep = max(0, max_bytes - len(ell_b))
    cut = raw[:keep]
    while cut:
        try:
            return cut.decode("utf-8") + _ELLIPSIS
        except UnicodeDecodeError:
            cut = cut[:-1]
    return _ELLIPSIS.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")


def format_chat_message(message: str) -> str:
    """Build `[Clanker] …` truncated to MESSAGE_MAX UTF-8 bytes; scrub secrets/paths."""
    body = message
    if not body.startswith("[Clanker]"):
        body = f"{CHAT_PREFIX}{body}"
    body = scrub_message_secrets(body)
    return _truncate_utf8_bytes(body, MESSAGE_MAX)


__all__ = [
    "CHAT_PREFIX",
    "MESSAGE_MAX",
    "format_chat_message",
]
