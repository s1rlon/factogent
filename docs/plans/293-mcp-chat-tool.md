# Plan: MCP tool for intentional Factorio chat (AI → game)

**GitHub issue:** [#293](https://github.com/s1rlon/factogent/issues/293)
**After merge:** tip @ `45b8034` ([#314](https://github.com/s1rlon/factogent/pull/314) lab-smoke fixture docs). Prior related ship: in-game tool announce [#262](https://github.com/s1rlon/factogent/issues/262) / [#275](https://github.com/s1rlon/factogent/pull/275) (`factogent.announce` + `FACTOGENT_ANNOUNCE`). Sibling inbox (out of scope): [#294](https://github.com/s1rlon/factogent/issues/294). Design seed (Project store, not SoT): `internal/mcp-chat-inbox.md` Slice A.

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Active-plan / queue

**Keep [#293](https://github.com/s1rlon/factogent/issues/293) labelled `parallel`.** Do **not** claim sole `active-plan` (none open at plan time; do not invent a sequenced steal). Own plan-signoff Issue; implement after `SIGNOFF` per [`docs/workflow.md`](../workflow.md) Parallel plans.

| Queue | Why separate |
|---|---|
| **#293 (this plan)** | Intentional AI→chat outbox MCP tool |
| #294 | Durable `@Clanker` inbox + `poll_inbox` — depends on nothing from this PR for capture, but product loop needs both; **do not fold** |
| #262 | Shipped automatic `[factogent] <tool> …` telemetry — keep separate |
| #133 | Connected player named Clanker — name/prefix alignment only; authorship upgrade later |

## Goal

Expose a first-class Factorio MCP tool **`chat`** so the player harness can deliberately post a short message into the in-game chat console (`game.print`) — status, questions, answers — distinct from the automatic `#262` announce stream. Done means: tool in `tools/list`; calls reuse **`factogent.announce`**; visible line uses **`[Clanker]`** prefix; works with **`FACTOGENT_ANNOUNCE` unset**; length-capped + redacted; player/MCP docs; offline tests; **agents do not merge**.

## Today on `main` (`45b8034`)

| Piece | Behavior |
|---|---|
| Mod `announce.lua` | `factogent.announce` → `game.print`, `{message}` only, 120-char cap |
| MCP `mcp_announce.py` | Best-effort side effect when `FACTOGENT_ANNOUNCE=1` for write tools; **not** in `TOOLS` |
| MCP `TOOLS` / `ACTION_TOOLS` | No player-callable chat/say tool |
| Player docs | No guidance to speak to co-present humans |
| Versions | Mod **0.3.21**; MCP **0.3.18** |

### Root cause (binding)

`#262` deliberately kept announce **off** `tools/list` (opaque telemetry). Co-present humans still cannot get **intentional** AI dialogue. Promoting a player-callable outbox reuses the existing remote without folding dialogue into the announce env toggle.

## Contract (binding for implementor)

### 1. MCP tool `chat`

| Field | Value |
|---|---|
| Name | **`chat`** (not `say`, not `announce`) |
| Args | `{ "message": string }` required; reject unknown keys / empty / non-string → `invalid arguments` / structured err |
| Remote | Call existing **`factogent.announce`** with `{ message: "<prefixed>" }` — **no new Lua**, **no mod version bump** |
| Visible text | Prefix **`[Clanker] `** then the caller message (if caller already starts with `[Clanker]`, do not double-prefix) |
| Cap | Total printed string ≤ **120** chars (same as `MESSAGE_MAX` / announce.lua); truncate with `…` on MCP side before RCON |
| Redact | Reuse announce scrubbing (secret-looking keys in args N/A for plain string; scrub env secret values + absolute-path substrings from the message body) |
| Env | **Independent of `FACTOGENT_ANNOUNCE`.** Tool always attempts the remote when called |
| Auto-announce | Do **not** add `chat` to `ANNOUNCE_TOOLS` (message already visible). Calling `chat` must not emit a second `[factogent] chat …` line |
| Errors | Unlike best-effort `#262` announce: RCON / mod / bad-args failures **are** tool errors (`isError`); success returns compact `{ok:true}` (or equivalent decode of announce’s `ok_result`) |
| Wiring | Dedicated handler (like `get_inventory`) — do **not** map tool name→remote as a generic `ACTION_TOOLS` entry named `chat` (remote is still `announce`) |

### 2. Docs / allowlists / versions

- `player/instructions.md`: when to use `chat` (answer humans, short status); keep messages terse; never secrets / PII / RCON / host paths; note `#294` inbox will drain `@Clanker` later — for now speak when useful without waiting for inbox.
- `factorio-mcp/README.md` + short `SERVER_INSTRUCTIONS` mention of `chat`.
- Optional one line in `docs/architecture.md` or `docs/operations.md` join-and-watch: intentional dialogue via MCP `chat` vs `FACTOGENT_ANNOUNCE` telemetry.
- `player` / `qa` already allow `factorio_*` — no allowlist change required unless docs claim otherwise; verify and document.
- MCP `SERVER_INFO.version`: bump **0.3.18 → 0.3.19**. Mod stays **0.3.21**.
- Staging *why* for PM backport: short `docs/staging-mcp-chat-tool.md` (Decision/Why/Consequences).

### 3. Tests

Offline (`factorio-mcp` unittest discover / Offline CI):

- `chat` appears in `TOOLS` / `tools/list`; `announce` still does **not**.
- Prefix + truncation + redaction unit tests on the chat formatter.
- Handler calls remote **`announce`** (not a fictional `chat` remote) with prefixed message.
- With `FACTOGENT_ANNOUNCE` unset: `chat` still issues announce RCON; write tools still do not.
- With `FACTOGENT_ANNOUNCE=1`: calling `chat` does not also emit `[factogent] chat …` via `maybe_announce`.
- Bad args / empty message → `isError`.

Live / join-and-watch optional only — not a SIGNOFF gate.

## In scope

- MCP `chat` tool + dedicated call path reusing `factogent.announce`.
- Offline tests + MCP patch bump + player/MCP/architecture-or-ops docs + staging page.
- Cross-link `#133` name and `#294` sibling in docs/plan only.
- **Why one PR:** thin MCP surface; expected **≪ 250 lines net**.

## Out of scope

- `#294` durable inbox / `poll_inbox` / `on_console_chat`.
- New `factogent.chat` Lua remote (unless announce reuse proves impossible — prefer reuse).
- Speak-as connected `LuaPlayer` Clanker (`#133` follow-up).
- Whisper / force targeting / custom GUI.
- Changing `#262` announce filter, default-off, or making announce itself a listed tool.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** for this plan. Do not implement in the planning session.
2. Add chat formatter + `call_chat_tool` (prefer extend `mcp_announce.py` or tiny `mcp_chat.py` — avoid growing `server.py` / megafiles); wire `tools/call` branch; add `TOOLS` schema; bump MCP version; update `SERVER_INSTRUCTIONS`.
3. Offline tests for schema / prefix / truncate / redact / env independence / no double-announce; docs + staging.
4. Open feature PR referencing `#293` + plan + signoff Issue; different-agent review; **consultant merges**.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `chat` in `tools/list`; prints human-visible `[Clanker] …` via `factogent.announce` / `game.print`.
- [ ] Works with `FACTOGENT_ANNOUNCE` unset; not in `ANNOUNCE_TOOLS`; no secrets in printed text; ≤120 chars.
- [ ] Offline CI green for new tests; player + MCP docs match.
- [ ] Cross-links `#133` / `#294` in docs or PR body.
- [ ] Different-agent PR Verdict; agents did not merge.

## Risks / open questions

- **Factorio 60-tick identical `game.print` dedupe** — rapid identical status lines may hide; acceptable; vary wording if needed.
- **Prefix vs `#133`:** until Clanker is a real `LuaPlayer`, `[Clanker]` prefix is the authorship stand-in; do not block on `#133`.
- **Message already prefixed:** skip double `[Clanker]`; still enforce total length cap.
- **Cloud:** Factorio MCP still not for completion play; tool is for local / LAN / in-VM QA only (unchanged).
