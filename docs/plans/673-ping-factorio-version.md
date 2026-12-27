# Plan: Expose Factorio game version on `ping`

**GitHub issue:** [#673](https://github.com/s1rlon/factogent/issues/673)  
**After merge:** [#956](https://github.com/s1rlon/factogent/pull/956) @ `b669f6d` (mod **0.3.108** / MCP **0.3.115**). Prior plan PR [#674](https://github.com/s1rlon/factogent/pull/674) merged 2026-12-12; implement never shipped. Auditor **REQUEST CHANGES** on [#674](https://github.com/s1rlon/factogent/pull/674#pullrequestreview-6506758314) and blocking finding [#960](https://github.com/s1rlon/factogent/issues/960): revise this file against current `main` before implement. Consultant ask (FAC-365): factogent **ping** should expose **Factorio game version**.

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff on the plan PR.)

This revision **supersedes** the 2026-12-12 plan text. Implementors must not start from that text.

## Queue / parallel note

| Queue | Role |
|---|---|
| **#673 (this plan)** | Ping health identity for the **running Factorio engine**. Label **`parallel`**. May audit / implement after `SIGNOFF` without occupying `active-plan`. |
| `active-plan` | **None** at plan-revision time (`gh issue list --label active-plan` empty). Do **not** take `active-plan`. |
| #224 / #266 / #335 / #703 / #800 (shipped) | Keep `mcp_version` / `mod_version` / RCON-down success / `seed`+`seed_source` / `tick`. This slice **adds** game version only. |
| [#960](https://github.com/s1rlon/factogent/issues/960) | Blocking plan finding this revision addresses. Implement waits for a new auditor `Plan signoff: SIGNOFF` on **this** plan PR. |
| [#957](https://github.com/s1rlon/factogent/issues/957)–[#959](https://github.com/s1rlon/factogent/issues/959) | Separate tree findings from the same audit. **Out of scope** here. |

Issue **#673** body still cites Factorio **2.1.25**; this plan and the tree pin are **2.1.28**. Status was **Backlog** at revision time — PM should set **Todo** (lifecycle) without adding `active-plan`.

## Goal

Make the **Factorio game (base) version actually running inside the Factorio process** readable through the existing **`ping` tool result**, so QA Start / milestone-run pages can record `factorio_version` (already a placeholder in [`qa/instructions.md`](../../qa/instructions.md) milestone template) and compare it to the checkout / compose pin (`FACTORIO_VERSION`, default **2.1.28**). Done means: successful ping JSON includes `factorio_version` **without dropping** today’s `ok` / `mcp_version` / `mod_version` / `seed` / `seed_source` / `tick` (when forwarded) / optional `rcon`; docs + offline/live asserts; version bumps from current pins. **No implement until auditor `Plan signoff: SIGNOFF` on this plan PR. Agents do not merge.**

## Today on `main` (`b669f6d`) — verification

| Surface | Game version today? |
|---|---|
| Lua [`factogent.ping`](../../factorio-api/mod/factogent-api/control.lua) | JSON `ok` + `mod_version` + `tick` — **no** engine/base version |
| MCP [`ping_success_payload`](../../factorio-mcp/mcp_actions.py) / [`decode_ping_result`](../../factorio-mcp/mcp_actions.py) | Merges process `mcp_version`; passes `mod_version`; always adds `seed` + `seed_source` (#703); forwards int `tick` when present (#800); optional `rcon: "not connected"` (#335). **No** `factorio_version` / `game_version` |
| MCP `initialize.serverInfo` ([`server.py`](../../factorio-mcp/server.py)) | MCP product only: `{"name":"factorio-mcp","version":"<SERVER_INFO>"}` — not Factorio |
| [`version_pins()`](../../factorio-mcp/mcp_test_support.py) | `mod` + `mcp` only |
| Ops pin | Compose / `.cursor/install.sh` **`FACTORIO_VERSION=2.1.28`** ([`factorio-api/compose/.env.example`](../../factorio-api/compose/.env.example); [`.cursor/install.sh`](../../.cursor/install.sh); [`docs/operations.md`](../operations.md)) |
| Pins | mod [`info.json`](../../factorio-api/mod/factogent-api/info.json) **0.3.108**; MCP [`SERVER_INFO`](../../factorio-mcp/mcp_constants.py) **0.3.115** |
| Mod `info.json` `factorio_version` | Compatibility major **`"2.1"`** — **not** the live engine build |
| QA Start | Compares **`mcp_version` + `mod_version`** only; milestone-run template already lists **`factorio_version`** but ping cannot fill it |

**Current Lua ping (RCON up, current mod):**

```json
{"ok":"pong","mod_version":"0.3.108","tick":<game.tick>}
```

**Current successful MCP ping (RCON up):** `ok`, `mcp_version` (`0.3.115`), `mod_version`, `seed`, `seed_source`, and `tick` when the mod JSON carried an int. Example shape (sidecar absent; `tick` illustrative):

```json
{"ok":"pong","mcp_version":"0.3.115","mod_version":"0.3.108","seed":null,"seed_source":null,"tick":777}
```

**RCON down:** same identity keys with `mod_version: null`, `rcon: "not connected"`; **`tick` omitted**. **Plain `pong`:** `mod_version: null`; **`tick` omitted**. Both still carry `seed` / `seed_source`.

**Root cause:** #224/#266 closed MCP-process and loaded-mod drift; #703/#800 added seed provenance and game tick. The **engine build** (desktop vs headless pin mismatch, stale Compose image) is still invisible on the health probe.

## Factorio 2.1 Lua API verification

Official Factorio **2.1.28** runtime API ([`LuaBootstrap.active_mods`](https://lua-api.factorio.com/2.1.28/classes/LuaBootstrap.html); also `runtime-api.json` `application_version` **2.1.28**):

- **`script.active_mods` :: Read `dictionary[string → string]`** — “A dictionary listing the names of all currently active mods and mapping them to their version.”
- **`script.active_mods["base"]`** is therefore the loaded **base** mod version string — the running game build. Same table already used for `factogent-api` → `mod_version` (#266).
- Do **not** read mod `info.json` `factorio_version` (`"2.1"`): that is the mod’s declared compatibility major, not the live build.
- Dot-index only; missing key on this dictionary is the existing `#266` pattern (`script.active_mods["factogent-api"] or nil`).

## Contract (binding for implementor)

### Successful `ping` result shape

Keep **`ping` only** for version identity (consultant/#224: not every tool; not `get_state`). **Preserve** every shipped ping key. Adding `factorio_version` is additive.

1. **Lua** `factogent.ping` adds **`factorio_version`** next to existing `ok` / `mod_version` / `tick`:

```json
{"ok":"pong","mod_version":"0.3.109","factorio_version":"2.1.28","tick":777}
```

   - Source of truth: **`script.active_mods["base"]`**.
   - If `base` is missing from `script.active_mods`, return JSON `null` (still success envelope).
   - Keep **`tick = game.tick`** (#800). Do not drop `mod_version`.
   - Field name is **`factorio_version`** (matches QA milestone template). Do **not** invent a second key (`game_version`).

2. **Python** `decode_ping_result` / `ping_success_payload`:
   - Pass through Lua `factorio_version` (string or JSON `null`) into the MCP tool text.
   - Always keep process `mcp_version` (#224), existing `mod_version` merge (#266), `seed` / `seed_source` (#703), and int `tick` forwarding (#800).
   - **Backward compat:** plain text `pong` → `factorio_version: null` (same as null `mod_version`); **omit** `tick`.
   - **RCON-down (#335):** keep success with `mcp_version`, `mod_version: null`, `factorio_version: null`, `rcon: "not connected"`; **omit** `tick`. Seed fields stay as today.
   - Non-string Lua `factorio_version` → treat as `null` (same defensive pattern as `mod_version`).
   - Final compact JSON example (RCON up; sidecar absent; `tick` illustrative):

```json
{"ok":"pong","mcp_version":"0.3.116","mod_version":"0.3.109","factorio_version":"2.1.28","seed":null,"seed_source":null,"tick":777}
```

   - RCON-down example:

```json
{"ok":"pong","mcp_version":"0.3.116","mod_version":null,"factorio_version":null,"seed":null,"seed_source":null,"rcon":"not connected"}
```

3. **Do not** hard-`isError` `ping` solely because `factorio_version` ≠ checkout `FACTORIO_VERSION`. Liveness stays success; **policy lives in QA Start** (blocking finding + operator rebuild/restart with matching desktop/headless pin). Optional loud compare inside MCP is **out of scope**.

4. Error paths for auth / empty reply stay unchanged short `isError` texts (no version fields on failures).

5. **Offline full-dict ping asserts** (`test_offline.py` RCON-down / plain-`pong` / JSON-pong cases) must be **updated** to include `factorio_version` (null on those compat paths) and must **still** assert `seed` / `seed_source` and `tick` omit/forward rules. Do not rewrite those tests to the stale 2026-12-12 examples that omitted `seed`/`tick`.

### Pins / QA / docs

- Extend `version_pins()` (or a sibling helper) with **`factorio`** from the **single SoT** pin string: read `FACTORIO_VERSION=` from [`factorio-api/compose/.env.example`](../../factorio-api/compose/.env.example). **One site** — no scattered `2.1.28` literals in tests. Live `test_ping_and_get_state` asserts `factorio_version ==` that pin when RCON is up. If compose pin and [`.cursor/install.sh`](../../.cursor/install.sh) default ever diverge, fail the plan’s “one site” rule rather than inventing a second test literal.
- **`qa/instructions.md` Start:** after ping, also parse **`factorio_version`**. When RCON is up: missing/null **or** mismatch vs the compose / checkout `FACTORIO_VERSION` pin → **blocking** ops finding (rebuild/restart Factorio / match desktop to host pin). When RCON is down, skip game-version compare (already blocked on Factorio unreachable). Milestone-run page: fill `factorio_version` from ping.
- **`factorio-mcp/README.md`** ping row + [`docs/factorio-api.md`](../factorio-api.md) ping row: document the engine identity field; `factorio_version` = running engine (`script.active_mods["base"]`), distinct from mod `info.json`’s `factorio_version` compatibility key. Keep documenting `tick`, `seed`, and `seed_source` on those rows.
- Tool description in `mcp_constants.py`: mention `factorio_version` alongside existing ping identity / seed / RCON-down sentences.

### Versions

- Mod `info.json`: tip **0.3.108 → 0.3.109** (ping contract change) — **re-read pins at implement time**; if `main` moved, take the next patch after the then-current tip (open pin-claim PRs, if any, stay distinct).
- MCP `SERVER_INFO`: tip **0.3.115 → 0.3.116** (ping JSON shape / decode change) — same rebase rule.
- Keep #240 single pin site for mod/MCP; extend carefully for Factorio engine pin from compose `.env.example`.

### Rejected / deferred

| Alternative | Why not |
|---|---|
| Put game version only on `get_state` | Breaks “versions on ping”; Start already calls `ping` first |
| Hard-fail ping on pin mismatch | Diverges from #224/#266 soft/liveness split |
| New `get_factorio_info` tool | Unnecessary surface |
| Use mod `info.json` `factorio_version` (`"2.1"`) | Compatibility declaration, not live build |
| Drop or rewrite `tick` / `seed` / `seed_source` | Shipped contracts (#800 / #703); additive field only |
| Steal `active-plan` | Parallel ops/health slice; board currently has no `active-plan` |
| Implement from the 2026-12-12 plan | Stale vs current ping + pins (#960) |

## In scope

- Lua `ping` + MCP decode/payload + tool description + bumps.
- Offline ping enrich tests (JSON with `factorio_version`; plain-`pong` → null; RCON-down → null) **and** keep seed/tick asserts green.
- Live ping assert when `FACTOGENT_LIVE=1`: `factorio_version` equals `version_pins()["factorio"]` (compose SoT).
- Docs: README, `docs/factorio-api.md`, QA Start + milestone template (already has the key — wire Start text).
- **Why one PR:** one Lua field + Python pass-through + docs/QA. Expected **≈ 80–200 lines net**.

## Out of scope

- Versions on other tools / `initialize.serverInfo` Factorio fields.
- Auto-download / pin bump of Factorio itself.
- Hard-failing ping on mismatch.
- Tree findings #957 / #958 / #959.
- `run-monitor` displaying `factorio_version` (additive ping key; monitor may ignore unknown keys).
- Merging (agents do not merge).

## Player skills

**N/A** — health/ops identity on `ping` only; no gameplay / place/move/mine/craft mechanic change. Milestone/QA harness docs cover the field; do not teach players to compare engine builds via skills.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on **this** revised plan PR. Do not implement in the planning session. Do not implement from the 2026-12-12 plan.
2. Re-read tip pins (`info.json`, `SERVER_INFO`, compose `FACTORIO_VERSION`). Lua: add `factorio_version = script.active_mods["base"] or nil` to `ping` **without removing** `mod_version` or `tick`; bump mod to next patch after tip (plan-time target **0.3.109**).
3. Python: pass through in `ping_success_payload` / `decode_ping_result`; keep `seed` / `seed_source` / `tick`; bump MCP to next patch after tip (plan-time target **0.3.116**); update tool description.
4. Offline + live asserts; `version_pins()["factorio"]` from compose `.env.example` SoT; update full-dict ping fixtures to include `factorio_version` without dropping seed/tick.
5. Docs/QA Start updates.
6. Open small `feat:` PR referencing #673. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** on the **revised** plan PR consumed before coding.
- [ ] Successful `tools/call ping` returns compact JSON with `ok`, `mcp_version`, `mod_version`, `factorio_version`, `seed`, `seed_source`, and (when RCON-up JSON pong) `tick`. `factorio_version` is null on plain-`pong` / RCON-down. Existing seed/tick/rcon behavior unchanged.
- [ ] Offline CI green; live ping asserts `factorio_version` equals the compose `FACTORIO_VERSION` SoT when RCON up (tree default **2.1.28** at this revision).
- [ ] QA Start documents `factorio_version` compare vs `FACTORIO_VERSION`; README / factorio-api ping rows updated and still describe `tick` + `seed`/`seed_source`.
- [ ] Mod **0.3.109**, MCP **0.3.116** (or next tip patches after rebase); feature PR ≪ 500 lines net; agents do not merge.

## Risks / open questions

- **`script.active_mods["base"]` vs other APIs:** base-mod version is the established “what Factorio build is this?” signal for Space Age / 2.1; official 2.1.28 `active_mods` is still `dictionary[string → string]`. If live ever returns unexpected shape, fix against compose pin rather than inventing a second source.
- **Desktop vs headless skew:** ops already require desktop == `FACTORIO_VERSION`; this slice only makes the mismatch detectable via ping.
- **#673 Issue body** still names Factorio 2.1.25 — PM hygiene; implementors follow **this** plan and the compose SoT, not the stale Issue sketch.
- **Active-plan:** leave the sequenced slot empty unless PM retargets; keep #673 `parallel`.

### Decision staging (cloud → PM backport)

**Decision:** Running Factorio **game/base version** is exposed only via the **`ping` tool result** as **`factorio_version`** (`script.active_mods["base"]`), alongside existing `mcp_version` / `mod_version` / `seed` / `seed_source` / `tick`. QA Start may treat mismatch/null (when RCON up) as a blocking ops finding. Ping does not hard-fail on mismatch.

**Why:** MCP and mod identity already ship on ping; engine-build skew (Compose image vs desktop vs QA VM) was still invisible, and the milestone-run template already reserved `factorio_version`. The 2026-12-12 plan drifted from later ping keys and pins (#960).

**Consequences:** Implementors enrich Lua ping + Python pass-through without dropping shipped ping fields; bump mod/MCP from current tip; reviewers check bumps and full-dict tests; QA records/compares `factorio_version` after a successful ping.
