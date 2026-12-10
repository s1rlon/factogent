# Staging: intentional MCP chat tool (#293)

**Target ai-memory page:** `decisions/mcp-chat-tool.md`  
**Issue:** [#293](https://github.com/s1rlon/factogent/issues/293)  
**Related:** [#262](https://github.com/s1rlon/factogent/issues/262) announce telemetry; [#294](https://github.com/s1rlon/factogent/issues/294) durable inbox; [#133](https://github.com/s1rlon/factogent/issues/133) Clanker name

## Decision

Expose a player-callable Factorio MCP tool **`chat`** that posts intentional dialogue into the in-game chat console by reusing **`factogent.announce`** (`game.print`), with a stable **`[Clanker]`** prefix. Keep automatic `#262` tool announce as a separate env-gated side effect.

## Why

Co-present humans need AI-authored status/answers, not only `[factogent] mine …` telemetry. Promoting announce itself into `tools/list` would blur telemetry vs dialogue. A thin `chat` tool with a distinct prefix keeps both channels clear and does not depend on `FACTOGENT_ANNOUNCE`.

## Consequences

- Mod: no new remote (reuse announce); no mod version bump required for this slice.
- MCP: `chat` in `tools/list`; dedicated call path (remote name remains `announce`); not in `ANNOUNCE_TOOLS`.
- Failures of intentional chat are tool errors (unlike best-effort announce).
- Inbox / speak-as connected Clanker deferred to #294 / #133 follow-ups.
