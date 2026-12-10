"""Intentional AI→game chat via factogent.announce (#293).

Player-callable MCP tool `chat` posts a human-visible console line with a
stable `[Clanker]` prefix. Reuses the announce remote; independent of
FACTOGENT_ANNOUNCE. Failures surface as tool errors (unlike best-effort #262).
"""

from __future__ import annotations

from mcp_announce import MESSAGE_MAX, scrub_message_secrets

CHAT_PREFIX = "[Clanker] "


def format_chat_message(message: str) -> str:
    """Build `[Clanker] …` truncated to MESSAGE_MAX; scrub secrets/paths."""
    body = message
    if not body.startswith("[Clanker]"):
        body = f"{CHAT_PREFIX}{body}"
    body = scrub_message_secrets(body)
    if len(body) <= MESSAGE_MAX:
        return body
    return body[: MESSAGE_MAX - 1] + "…"


__all__ = [
    "CHAT_PREFIX",
    "MESSAGE_MAX",
    "format_chat_message",
]
