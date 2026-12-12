# Plan: Fix `chat` / RCON args — Lua rejects JSON `\u` escapes

**GitHub issue:** [#601](https://github.com/s1rlon/factogent/issues/601)  
**After merge tip at plan write:** `21e07b9` on `main` (mod **0.3.59** / MCP **0.3.60**; charted remote inventory [#662](https://github.com/s1rlon/factogent/pull/662)).  
**Verify (QA player-feedback rule):** **Real tool bug** — not model misuse. Live repro on tip `main` (Factorio **2.1.25**, seed **284042001**): pure-ASCII short `chat` → `{ok:true}`; any non-ASCII (em dash, smart quote) or long message truncated with `…` → RCON body `Cannot execute command. Error: … invalid escape sequence near '\u'` → MCP `action reply was not JSON`. Still-repro comment on #601 matches the truncate path.

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Active-plan / queue

**Keep [#601](https://github.com/s1rlon/factogent/issues/601) labelled `parallel`.** Do **not** steal sole `active-plan` from [#559](https://github.com/s1rlon/factogent/issues/559) (charted remote `get_entity_inventory` — sequenced play slice). Own plan-signoff Issue; implement after `SIGNOFF` per [`docs/workflow.md`](../workflow.md) Parallel plans. Prefer Issue Status **`Todo`** when Projects Status is writable.

| Queue | Role |
|---|---|
| **#601 (this plan)** | RCON JSON-in-Lua quoting breaks `chat` (and any `\u` / backslash JSON escape) — **parallel** |
| [#559](https://github.com/s1rlon/factogent/issues/559) | Sole `active-plan` — leave pinned |
| [#293](https://github.com/s1rlon/factogent/issues/293) / [#262](https://github.com/s1rlon/factogent/issues/262) | Shipped `chat` / announce — root cause is MCP embed, not missing tool |

## Goal

`factorio_chat` / MCP `chat` must return `{ok:true}` (and print `[Clanker] …`) for normal player/QA messages: long lines that truncate to 120 UTF-8 bytes, and short lines that contain ordinary Unicode (em dash, curly quotes, ellipsis). Done means: shared RCON arg embedding no longer feeds Factorio Lua an invalid escape; offline regression + live chat smoke; docs note the footgun. **Agents do not merge.**

## Why (root cause — verified)

Today on `main` (`21e07b9`):

| Piece | Behavior |
|---|---|
| [`mcp_rcon.remote_call_with_args`](../../factorio-mcp/mcp_rcon.py) | Embeds `args_json` in Lua as `helpers.json_to_table('…')` (single-quoted; apostrophes rejected via `validate_args_json`) |
| Python `json.dumps` (default) | `ensure_ascii=True` → non-ASCII becomes `\uXXXX` in the JSON text |
| Factorio Lua string | `\u` is **not** a valid escape → console error text (not JSON) |
| [`call_chat_tool`](../../factorio-mcp/mcp_actions.py) | Decodes announce reply with `decode_action_result` → `ERR_ACTION_NOT_JSON` |
| [`format_chat_message`](../../factorio-mcp/mcp_chat.py) | Truncates with Unicode ellipsis `…` (U+2026) → **every** >120-byte chat hits `\u2026` |
| [`maybe_announce`](../../factorio-mcp/mcp_announce.py) | Same embed path; failures swallowed — explains write tools “working” while `chat` hard-fails |

```
chat(message with … or —)
  → json.dumps → {"message":"…\u2026…"}
  → /silent-command … json_to_table('…\u2026…')
  → Lua: invalid escape sequence near '\u'
  → RCON body not JSON → action reply was not JSON
```

Live controls (same process): ASCII-only ≤120 bytes → OK; em dash / smart quote / truncated long → fail as above. Escaping each `\` in `args_json` before Lua single-quote embedding (`\` → `\\`) makes `\u2026` survive as two-char JSON escape for `helpers.json_to_table` — verified `{ok:true}` on the same server.

**Not WAI / not misuse:** schema-valid single `message` string; QA still-repro is the truncate path; Unicode in mid-run relays is normal model output.

## Contract (binding)

### 1. Fix embedding once (required)

In [`factorio-mcp/mcp_rcon.py`](../../factorio-mcp/mcp_rcon.py) (or a tiny helper used only there):

1. Before building `helpers.json_to_table('…')`, **Lua-escape backslashes** in the already-serialized JSON: replace `\` with `\\` so JSON escapes (`\u`, `\n`, `\\`, …) are preserved as literal two-character sequences for `helpers.json_to_table`.
2. Keep rejecting `'` via `validate_args_json` (unchanged).
3. Apply in **`remote_call_with_args` only** — every arg-carrying tool benefits (`chat`, announce side-effect, place/mine/…). Do **not** fork a chat-only dumps path.
4. Optional hardening (same PR if tiny): document that `ensure_ascii=True` remains OK **because** of the Lua escape; do **not** rely on `ensure_ascii=False` alone (still leaves `\n` / `\\` Lua footguns without backslash doubling).

### 2. Errors / honesty

- Successful chat still returns compact `{ok:true}` from announce decode.
- Apostrophe-in-message still fail-closed `invalid arguments` (#200) — no RCON.
- Do **not** paper over by mapping the Factorio “invalid escape sequence” console string to a friendlier chat-only error without fixing the embed — that would leave announce / other tools silently broken for Unicode args.

### 3. Versions / docs

- Patch-bump MCP `SERVER_INFO` only (+1 from tip-at-implement). **No mod bump** (Lua `announce` unchanged).
- One-liner in [`factorio-mcp/README.md`](../../factorio-mcp/README.md) and/or [`docs/operations.md`](../operations.md): RCON args are JSON embedded in Lua single quotes; backslashes are Lua-escaped so `\u` / `\n` work; chat ≤120 UTF-8 bytes still applies.
- Optional staging Decision/Why/Consequences for PM backport (`docs/staging-rcon-json-lua-embed.md`).

## In scope

1. **MCP:** Lua-escape JSON before single-quote embed in `remote_call_with_args`; offline unit tests; MCP version bump; short docs.
2. **Offline tests:**  
   - Construct args JSON that contains `\u2026` (truncated chat or explicit Unicode) and assert the emitted `/silent-command` (or helper under test) contains Lua-safe `\\u2026` (not raw `\u`).  
   - `call_chat_tool` with mocked RCON: long message / em dash still calls announce and decodes `{ok:true}` when RCON returns JSON (regression that formatter still emits `…`).  
   - Keep existing apostrophe fail-closed test.
3. **Live / `FACTOGENT_LIVE` (seed `284042001`):** `chat` with (a) short ASCII, (b) em dash or curly quote, (c) >120-byte ASCII body (truncates with `…`) → all `{ok:true}` / not `action reply was not JSON`. Control: apostrophe still `invalid arguments`.
4. **Size:** one `fix:` PR ≪ 200 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- New mod remote / changing `game.print` / MESSAGE_MAX / `[Clanker]` prefix rules.
- Raising the 120-byte chat cap; durable `@Clanker` inbox (#294).
- Reworking Source RCON packet framing; mapping all Factorio console errors to structured MCP codes beyond this footgun.
- Stealing `#559` `active-plan`; implementing before auditor **`SIGNOFF`**.

## Player skills

**N/A —** no gameplay mechanic / how-skill change. Bug is MCP↔RCON embedding; player already told to use `chat` for mid-run relay. Optional one sentence in `player/instructions.md` or MCP tool description that long lines truncate and Unicode is supported after the fix — only if the implementor touches that doc for the version bump; not a `skill-library/` add.

## Steps

1. Add Lua-backslash escape for `args_json` inside `remote_call_with_args` (shared helper OK); keep `validate_args_json` apostrophe / size gates.
2. Offline tests for `\u` / truncate / Unicode path + command-shape guard; bump MCP version; README/ops one-liner.
3. Live chat smoke (ASCII / Unicode / long truncate / apostrophe control).
4. Open feature PR referencing `#601` + plan + signoff Issue; different-agent review; **consultant merges**.

## Done when

- [ ] `remote_call_with_args` Lua-escapes `\` in JSON before single-quote embed (all arg tools).
- [ ] Offline CI green: regression proves `\u2026` (or equivalent) is doubled for Lua; chat formatter truncate still uses `…`; apostrophe fail-closed unchanged.
- [ ] Live: Unicode + truncated long `chat` return `{ok:true}` (not `action reply was not JSON`).
- [ ] MCP patch version bumped; short docs note; **no** unnecessary mod bump.
- [ ] Feature PR ≪ 200 lines; different-agent review; **consultant merges** — agents do not merge.

## Risks / open questions

- **Silent announce:** before the fix, Unicode in `FACTOGENT_ANNOUNCE` lines could fail quietly; after fix they print — acceptable (desired).
- **Other Lua escapes:** doubling `\` is the minimal correct fix for JSON-in-single-quotes; do not invent base64/long-brackets unless audit requires.
- **Original #601 “short ASCII” claim:** tip main pure ASCII succeeds; likely hidden Unicode or truncation in the first filings — still-repro + live Unicode/truncate gates are the acceptance bar.
