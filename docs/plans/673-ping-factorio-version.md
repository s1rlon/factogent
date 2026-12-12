# Plan: Expose Factorio game version on `ping`

**GitHub issue:** [#673](https://github.com/s1rlon/factogent/issues/673)
**After merge tip at plan author:** tip `main` @ `9e250dd` (post [#671](https://github.com/s1rlon/factogent/pull/671) get_item fuel-energy plan). Consultant ask (FAC-365): factogent **ping** should expose **Factorio game version**.

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#627](https://github.com/s1rlon/factogent/issues/627) | Current sole **`active-plan`** (long fog-corridor `move`). **Do not steal `active-plan`.** |
| **#673 (this plan)** | Ping health identity for the **running Factorio engine**. Label **`parallel`**. May audit / implement after `SIGNOFF` without occupying `active-plan`. |
| #224 / #266 / #335 (shipped) | `mcp_version` / `mod_version` / RCON-down ping success — keep those contracts; this slice only adds game version |

## Goal

Make the **Factorio game (base) version actually running inside the Factorio process** readable through the existing **`ping` tool result**, so QA Start / milestone-run pages can record `factorio_version` (already a placeholder in [`qa/instructions.md`](../../qa/instructions.md) milestone template) and optionally compare it to the checkout / compose pin (`FACTORIO_VERSION`, default **2.1.25**). Done means: successful ping JSON includes `factorio_version` alongside `ok` / `mcp_version` / `mod_version`; docs + offline/live asserts; version bumps. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`9e250dd`) — verification

| Surface | Game version today? |
|---|---|
| Lua [`factogent.ping`](../../factorio-api/mod/factogent-api/control.lua) | JSON `ok` + `mod_version` only — **no** engine/base version |
| MCP [`ping_success_payload`](../../factorio-mcp/mcp_actions.py) / [`decode_ping_result`](../../factorio-mcp/mcp_actions.py) | Merges process `mcp_version`; passes `mod_version`; optional `rcon: "not connected"` (#335). **No** `factorio_version` / `game_version` |
| MCP `initialize.serverInfo` ([`server.py`](../../factorio-mcp/server.py)) | MCP product only: `{"name":"factorio-mcp","version":"<SERVER_INFO>"}` — not Factorio |
| [`version_pins()`](../../factorio-mcp/mcp_test_support.py) | `mod` + `mcp` only |
| Ops pin | Compose / `.cursor/install.sh` **`FACTORIO_VERSION=2.1.25`** ([`factorio-api/compose/.env.example`](../../factorio-api/compose/.env.example)) |
| QA Start | Compares **`mcp_version` + `mod_version`** only; milestone-run template already lists **`factorio_version`** but ping cannot fill it |

**Current successful ping fields (RCON up, current mod):**

```json
{"ok":"pong","mcp_version":"0.3.61","mod_version":"0.3.62"}
```

**RCON down:** `{"ok":"pong","mcp_version":"…","mod_version":null,"rcon":"not connected"}`.

**Root cause:** #224/#266 closed MCP-process and loaded-mod drift; the **engine build** (desktop vs headless pin mismatch, stale Compose image) is still invisible on the health probe.

## Contract (binding for implementor)

### Successful `ping` result shape

Keep **`ping` only** for version identity (consultant/#224: not every tool; not `get_state`).

1. **Lua** `factogent.ping` adds **`factorio_version`** next to existing `ok` / `mod_version`:

```json
{"ok":"pong","mod_version":"0.3.63","factorio_version":"2.1.25"}
```

   - Source of truth: **`script.active_mods["base"]`** (Factorio’s loaded base-mod version string — the running game build). Do **not** re-read `info.json` `factorio_version` (that field is the mod’s declared compatibility major, e.g. `"2.1"`, not the live build).
   - If `base` is missing from `script.active_mods`, return JSON `null` (still success envelope).
   - Field name is **`factorio_version`** (matches QA milestone template). Do **not** invent a second key (`game_version`).

2. **Python** `decode_ping_result` / `ping_success_payload`:
   - Pass through Lua `factorio_version` (string or JSON `null`) into the MCP tool text.
   - Always keep process `mcp_version` (#224) and existing `mod_version` merge (#266).
   - **Backward compat:** plain text `pong` → `factorio_version: null` (same as null `mod_version`).
   - **RCON-down (#335):** keep success with `mcp_version`, `mod_version: null`, `factorio_version: null`, `rcon: "not connected"`.
   - Final compact JSON example (RCON up):

```json
{"ok":"pong","mcp_version":"0.3.62","mod_version":"0.3.63","factorio_version":"2.1.25"}
```

3. **Do not** hard-`isError` `ping` solely because `factorio_version` ≠ checkout `FACTORIO_VERSION`. Liveness stays success; **policy lives in QA Start** (blocking finding + operator rebuild/restart with matching desktop/headless pin). Optional loud compare inside MCP is **out of scope**.

4. Error paths for auth / empty reply stay unchanged short `isError` texts (no version fields on failures).

### Pins / QA / docs

- Optional small extension to `version_pins()` (or a sibling helper): add **`factorio`** from the single SoT pin string used by Compose / install (prefer reading `factorio-api/compose/.env.example` `FACTORIO_VERSION=` or a tiny shared constant — **one site**, no scattered `2.1.25` literals in tests). Live `test_ping_and_get_state` asserts `factorio_version ==` that pin when RCON is up.
- **`qa/instructions.md` Start:** after ping, also parse **`factorio_version`**. When RCON is up: missing/null **or** mismatch vs checkout `FACTORIO_VERSION` pin → **blocking** ops finding (rebuild/restart Factorio / match desktop to host pin). When RCON is down, skip game-version compare (already blocked on Factorio unreachable). Milestone-run page: fill `factorio_version` from ping.
- **`factorio-mcp/README.md`** + [`docs/factorio-api.md`](../factorio-api.md) ping row: document the third identity field; `factorio_version` = running engine (`script.active_mods["base"]`), distinct from mod `info.json`’s `factorio_version` compatibility key.
- Tool description in `mcp_constants.py`: mention `factorio_version`.

### Versions

- Mod `info.json`: tip **0.3.62 → 0.3.63** (ping contract change) — rebase and take next patch if main moved.
- MCP `SERVER_INFO`: tip **0.3.61 → 0.3.62** (ping JSON shape / decode change) — same rebase rule.
- Keep #240 single pin site for mod/MCP; extend carefully for Factorio engine pin.

### Rejected / deferred

| Alternative | Why not |
|---|---|
| Put game version only on `get_state` | Breaks “versions on ping”; Start already calls `ping` first |
| Hard-fail ping on pin mismatch | Diverges from #224/#266 soft/liveness split |
| New `get_factorio_info` tool | Unnecessary surface |
| Use mod `info.json` `factorio_version` (`"2.1"`) | Compatibility declaration, not live build |
| Steal `#627` `active-plan` | Parallel ops/health slice; leave fog-move as sole active-plan |

## In scope

- Lua `ping` + MCP decode/payload + tool description + bumps.
- Offline ping enrich tests (JSON with `factorio_version`; plain-`pong` → null; RCON-down → null).
- Live ping assert when `FACTOGENT_LIVE=1`.
- Docs: README, `docs/factorio-api.md`, QA Start + milestone template (already has the key — wire Start text).
- **Why one PR:** one Lua field + Python pass-through + docs/QA. Expected **≈ 80–200 lines net**.

## Out of scope

- Versions on other tools / `initialize.serverInfo` Factorio fields.
- Auto-download / pin bump of Factorio itself.
- Hard-failing ping on mismatch.
- Stealing `#627` `active-plan` or implementing fog-corridor move.
- Merging (agents do not merge).

## Player skills

**N/A** — health/ops identity on `ping` only; no gameplay / place/move/mine/craft mechanic change. Milestone/QA harness docs cover the field; do not teach players to compare engine builds via skills.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Lua: add `factorio_version = script.active_mods["base"] or nil` to `ping`; bump mod **0.3.63**.
3. Python: pass through in `ping_success_payload` / `decode_ping_result`; bump MCP **0.3.62**; update tool description.
4. Offline + live asserts; optional `version_pins()["factorio"]` from compose `.env.example` SoT.
5. Docs/QA Start updates.
6. Open small `feat:` PR referencing #673. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Successful `tools/call ping` returns compact JSON with `ok`, `mcp_version`, `mod_version`, and `factorio_version` (null on plain-`pong` / RCON-down).
- [ ] Offline CI green; live ping asserts engine pin when RCON up.
- [ ] QA Start documents `factorio_version` compare vs `FACTORIO_VERSION`; README / factorio-api ping rows updated.
- [ ] Mod **0.3.63**, MCP **0.3.62** (or next tip patches after rebase); feature PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **`script.active_mods["base"]` vs other APIs:** base-mod version is the established “what Factorio build is this?” signal for Space Age / 2.1; if live ever returns unexpected shape, fix against compose pin rather than inventing a second source.
- **Desktop vs headless skew:** ops already require desktop == `FACTORIO_VERSION`; this slice only makes the mismatch detectable via ping.
- **Active-plan:** keep #627 as sole `active-plan` unless PM retargets.

### Decision staging (cloud → PM backport)

**Decision:** Running Factorio **game/base version** is exposed only via the **`ping` tool result** as **`factorio_version`** (`script.active_mods["base"]`), alongside existing `mcp_version` / `mod_version`. QA Start may treat mismatch/null (when RCON up) as a blocking ops finding. Ping does not hard-fail on mismatch.

**Why:** MCP and mod identity already ship on ping; engine-build skew (Compose image vs desktop vs QA VM) was still invisible, and the milestone-run template already reserved `factorio_version`.

**Consequences:** Implementors enrich Lua ping + Python pass-through; bump mod/MCP; reviewers check bumps; QA records/compares `factorio_version` after a successful ping.
