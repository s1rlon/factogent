# Plan: In-game chat visibility of agent MCP commands

**GitHub issue:** [#262](https://github.com/s1rlon/factogent/issues/262)
**After merge:** [#272](https://github.com/s1rlon/factogent/pull/272) @ `df1840d` (plan #271 on `main`). Feature peer still open: [#271](https://github.com/s1rlon/factogent/issues/271) (`get_item` 2.1 categories hotfix — **current sole `active-plan`**, auditor [SIGNOFF #273](https://github.com/s1rlon/factogent/issues/273)). Consultant lean on #262: **Factorio chat messages** ([comment](https://github.com/s1rlon/factogent/issues/262#issuecomment-7589414159)).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Board does not allow sole `active-plan` for #262 while [#271](https://github.com/s1rlon/factogent/issues/271) holds it** (P1 live-break hotfix, plan on `main`, `SIGNOFF`). Do **not** clear `active-plan` from #271 in this planning session.

| Queue | Why |
|---|---|
| **#271 (current sole `active-plan`)** | Live `get_item` totally broken on Factorio 2.1 — unblock catalog first |
| **#262 (this plan)** | Next sequenced play-loop UX after #271 ships: co-present humans see MCP tool stream in chat |
| Custom GUI / HUD / telemetry store | Deferred — chat is the cheap “good enough” path |

**When #271 closes:** PM makes **#262 the sole `active-plan`**, sets Issue Status to `Todo`, removes the **`investigation`** label (this plan promotes #262 from research-only to a delivery slice). Do **not** label #262 `parallel` — it is sequenced play UX, not standing infra.

## Goal

Give a **co-present human** (Direct-connect / join-and-watch on the same Factorio server) a readable stream of **which Factorio MCP tools** the agent is calling, by printing short messages into the **in-game chat console** (`game.print`), without reading OpenCode/MCP client logs. Done means: announce hook on the MCP→RCON path, spam filter for high-frequency reads, no secrets in printed text, no hijack of the human’s character, offline tests for formatting/filter/toggle, docs for operators, and a short Issue comment that closes the original investigation questions. **Agents do not merge.**

## Investigation conclusions (binding)

Answers to [#262](https://github.com/s1rlon/factogent/issues/262) so a separate “write-up only” pass is not required:

| Question | Conclusion |
|---|---|
| Viable surfaces | **`game.print` → chat console for all players** (Factorio 2.1 `LuaGameScript.print` — “Print text to the chat console all players”). Flying text / alerts are noisier and camera-local. Custom GUI is higher effort. RCON/`rcon.print` returns to the RCON client only — **not** visible to a joined human. External overlays are out of “in-game” scope. |
| Preferred path | **Chat via `game.print`** (consultant lean). No hard blocker found. |
| Hook | **`factorio-mcp` choke point** on every `tools/call` that hits RCON (`call_tool` / `call_action_tool` / inventory / craft-queue helpers — ideally one shared helper). Mod adds a tiny **`factogent.announce`** remote that only prints. Do **not** rely on OpenCode skill wrappers (misses smokes/demos/QA scripts). |
| Spam | **Default: announce action/write tools + selected rare reads; silence high-frequency polls** (`observe`, `observe_counts`, `get_state`, `ping`). Optional env to enable/disable or widen. |
| Multiplayer safety | Announce is print-only; still targets **mod-managed agent character** only for real actions. Never print RCON password, host paths, tokens, or full huge arg dumps. |
| Cloud | Unchanged: Cloud delivery agents do not attach Factorio MCP for completion play; this is **local / LAN / in-VM QA** only. |
| Effort vs value | Thin chat announce ≪ custom HUD. **Recommend: build thin chat.** Defer GUI / last-N panel. |

## Today on `main` (`df1840d`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.17** — remotes for play tools; **no** `announce` / chat helper |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | **0.3.14** — `tools/call` → RCON only; no human-visible side channel |
| Choke points | [`server.py`](../../factorio-mcp/server.py) `tools/call` branches; [`mcp_actions.py`](../../factorio-mcp/mcp_actions.py) `call_*`; [`mcp_rcon.py`](../../factorio-mcp/mcp_rcon.py) `remote_call*` |
| Human join | Character is visible; tool names live only in MCP client logs ([`architecture.md`](../architecture.md) join-and-watch) |
| Secrets | Password via `.cache/rcon.password` / env — must never enter announce text |

### Root cause (binding)

Co-present observers can see the **character act** but not the **MCP tool stream**. There is no announce side effect on the RCON bridge today.

## Contract (binding for implementor)

### 1. Surface: Factorio chat console

- Mod remote **`factogent.announce`** (prefer small [`announce.lua`](../../factorio-api/mod/factogent-api/announce.lua) required from `control.lua` — do not grow megafiles).
- Implementation: `game.print(message)` (optionally with a stable prefix like `[factogent]`). This is the Factorio **chat console** API for all players — matches consultant “chat messages”.
- Args: `{ message = "<string>" }` only. Reject unknown keys → `bad arguments`. Cap message length in mod (e.g. **120** chars) after MCP already truncated.
- Return tiny JSON `{ok:true}` (or plain ok) so MCP can ignore failures without breaking the primary tool. **Announce must never fail the primary tool call** — best-effort; log/skip on announce RCON errors.
- Do **not** invent a new MCP tool exposed in `tools/list` solely for visibility (operators do not call announce; the server does).

### 2. When to announce (filter)

| Class | Examples | Default |
|---|---|---|
| **Silent** | `ping`, `get_state`, `observe`, `observe_counts` | Never announce |
| **Silent (heavy reads)** | `get_inventory`, `get_craft_queue`, `get_entity_inventory`, `get_research`, `get_item` | Never announce by default (poll noise) |
| **Announce** | `move`, `mine`, `place`, `craft`, `insert`, `take`, `set_research` | Always (when feature enabled) |

- **Enable flag:** env **`FACTOGENT_ANNOUNCE=1`** turns feature on; unset/`0` → no announce RCON (default **off** so Offline CI / headless smokes stay quiet). Document the flag in MCP README + operations join-and-watch notes.
- Optional later: `FACTOGENT_ANNOUNCE=all` to include silent reads — **out of scope** unless free; do not require for SIGNOFF.

### 3. Message format (MCP-side)

- Shape: `[factogent] <tool> <compact-args>` e.g. `[factogent] mine {"x":12.5,"y":-3,"name":"iron-ore"}`.
- Compact JSON args with separators; **truncate** total message to ≤100–120 chars (tool name + args); if truncated, end with `…`.
- **Redact:** never include password env values, absolute host paths, `FACTOGENT_RCON_*`, tokens, or full oversized payloads. Args already validated (`validate_args_json`); still strip any key whose name looks like `password` / `token` / `secret` if present.
- Announce **before** or **immediately after** starting the real remote call — prefer **before** so a hung action still shows intent. Same RCON connection **may** send announce then action as two commands, or a separate short connection; keep it simple (two `command`s on one client is fine). Do **not** fold announce into every domain remote’s Lua (avoids touching mine/place/…).

### 4. Versions / docs

- Mod `info.json`: **0.3.17 → 0.3.18** (or **0.3.19** if #271 already shipped **0.3.18** — bump one patch past whatever is on `main` at implement time).
- MCP `SERVER_INFO`: bump one patch in lockstep with mod when this lands.
- Docs: [`factorio-mcp/README.md`](../../factorio-mcp/README.md), short note in [`docs/architecture.md`](../architecture.md) or [`docs/operations.md`](../operations.md) join-and-watch: set `FACTOGENT_ANNOUNCE=1` to see agent tools in chat.
- Staging *why* (cloud): optional one-paragraph Decision/Why/Consequences in the PR body or Issue comment for PM backport (`decisions/mcp-command-chat-visibility` or similar) — chat over GUI; announce at MCP choke point; default off.

### 5. Investigation Issue hygiene

- On implement PR or plan handoff: comment on [#262](https://github.com/s1rlon/factogent/issues/262) summarizing the table above (**recommend: thin chat**; defer GUI) so the Issue’s original “Done when” investigation outcome is on the thread.
- Remove **`investigation`** when #262 becomes `active-plan` (PM). Keep **`enhancement`**.

## In scope

- Mod `announce` remote + MCP shared announce helper + env toggle + filter allowlist.
- Offline unit tests: message formatting/truncation/redaction; filter membership; announce skipped when env off; announce failure does not flip primary tool `isError`.
- Docs + version bumps.
- One reviewable feature PR (expected ≪ 400 lines; mostly new small module + tests).

## Out of scope

- Custom GUI / last-N command HUD / flying text / alerts as primary UX.
- New MCP tool in `tools/list` for humans to toggle visibility.
- OpenCode-only wrappers; replay/telemetry stores; Cloud MCP exposure.
- Changing actor/character ownership or join-and-watch compose stack.
- Announcing every read tool by default.
- Folding [#271](https://github.com/s1rlon/factogent/issues/271) / [#253](https://github.com/s1rlon/factogent/issues/253) / [#254](https://github.com/s1rlon/factogent/issues/254) into this PR.

## Steps

1. Add `announce.lua` + `factogent.announce` remote (`game.print`, length cap, `{ok:true}`).
2. Add MCP helper: build message → optional `remote_call_with_args("announce", …)` when env on and tool is in the announce set; wire into all RCON-backed `call_*` paths (or a single wrapper used by them).
3. Offline tests for filter/format/toggle/non-fatal announce; bump versions; docs for `FACTOGENT_ANNOUNCE`.
4. Optional live/join-and-watch note: with a connected observer and env on, `move`/`mine` lines appear in chat; `observe` does not.
5. Comment investigation conclusions on #262; open feature PR after auditor `SIGNOFF`; different-agent review; **consultant merges**.

## Done when

- [ ] Auditor `Plan signoff: SIGNOFF` on this plan (implementor waits; **after** #271 unless PM explicitly parallelizes).
- [ ] With `FACTOGENT_ANNOUNCE=1`, announce-class tools produce a `[factogent] …` chat console line for connected players; silent-class tools do not.
- [ ] Env unset → no announce RCON traffic; primary tools unchanged.
- [ ] Announce errors never mark the primary MCP tool as `isError`.
- [ ] No secrets/paths in announce text; offline tests cover format/filter/toggle.
- [ ] Mod/MCP patch versions bumped past whatever #271 left on `main`; docs mention the env flag.
- [ ] #262 Issue comment records recommend **thin chat** / defer GUI (investigation closed).
- [ ] Different-agent PR Verdict; agents did not merge.

## Risks / open questions

- **Duplicate suppression:** Factorio suppresses identical `game.print` within 60 ticks — rapid identical `move` polls might hide repeats; acceptable; include a differentiating arg snippet when present.
- **Extra RCON round-trip:** one announce command per action adds latency; keep message tiny; do not announce on hot reads.
- **Default off:** observers must set the env — document clearly on join-and-watch demos; if consultant later wants default on for compose demos only, follow-up Issue.
- **Issue Status / labels:** Cloud often cannot write Projects Status — **PM/consultant** set #262 to `Todo` and sole `active-plan` when #271 is done; drop `investigation`.
- **Version clash with #271:** implementor must rebase on post-#271 `main` and bump from the then-current mod/MCP versions (do not hard-code 0.3.18 if #271 already used it).
