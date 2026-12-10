# Plan: Expose loaded mod version on `ping` (Factorio process drift)

**GitHub issue:** [#266](https://github.com/s1rlon/factogent/issues/266)
**After merge:** [#277](https://github.com/s1rlon/factogent/pull/277) @ `40c67c4` (MCP chat announce / #262). Prior related slice [#224](https://github.com/s1rlon/factogent/issues/224) shipped `ping.mcp_version` for **Python MCP process** drift only. This slice closes the complementary gap: **loaded `factogent-api` mod version inside a long-lived Factorio process**.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#266](https://github.com/s1rlon/factogent/issues/266) the sole `active-plan`.** Board currently has **no** open Issue labelled `active-plan` (verified at plan time). Clear `active-plan` from any other Issue if one appears before merge. Do **not** fold [#198](https://github.com/s1rlon/factogent/issues/198) / [#253](https://github.com/s1rlon/factogent/issues/253) into this feature PR.

| Queue | Why separate |
|---|---|
| **#266 (this plan)** | Stale Factorio process (mod not hot-reloaded) silently invalidates QA; start sequence only checks `mcp_version` today |
| [#198](https://github.com/s1rlon/factogent/issues/198) | P1 audit reliability bundle (stuck walk / dead-character tick spam / mine target / place reach). Spawn non-collide + starter gate already landed under agent character work; **remaining items need their own plan** after #266 — do not steal this `active-plan` slot |
| [#253](https://github.com/s1rlon/factogent/issues/253) | `set_recipe` — next automation primitive after drift detection ships |
| #224 (shipped) | MCP **process** version on `ping` only — not a dup; keep that contract |

## Goal

Make the **mod version actually loaded inside Factorio** readable through the existing **`ping` tool result**, so coordinator-dispatched **`qa`** (and any play harness) can compare it to checkout `factorio-api/mod/factogent-api/info.json` / `version_pins()["mod"]` and stop treating environment staleness as product bugs. Secondary: map “remote method not registered / Lua throw before JSON” on action tools to a short, stable `isError` that names the missing method instead of opaque `action reply was not JSON`. Done means: successful `ping` JSON includes both `mcp_version` and `mod_version`; QA Start compares both; offline + live asserts; docs/review checklist updated. **Agents do not merge.**

## Today on `main` (`40c67c4`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.19** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.16** |
| Lua [`factogent.ping`](../../factorio-api/mod/factogent-api/control.lua) | Plain text **`pong`** — no version |
| MCP [`decode_ping_result`](../../factorio-mcp/mcp_actions.py) / [`ping_success_payload`](../../factorio-mcp/mcp_actions.py) | On exact `pong` → JSON `{"ok":"pong","mcp_version":"<SERVER_INFO>"}` (#224) |
| `get_state` | Game/mod agent snapshot — **no** `factogent-api` version field |
| Offline pins ([`version_pins`](../../factorio-mcp/mcp_test_support.py) / #240) | `mod` ← `info.json`, `mcp` ← `SERVER_INFO` |
| QA ([`qa/instructions.md`](../../qa/instructions.md)) | Start: compare **`mcp_version` only** vs checkout |
| Review ([`review/AGENTS.md`](../../review/AGENTS.md)) | Checklist bumps **`SERVER_INFO`** for MCP-affecting PRs; no parallel “must bump `info.json` / verify mod reload” for Factorio-process drift |
| Missing remotes | Unknown `factogent.<fn>` → non-JSON / empty RCON body → `action reply was not JSON` or empty — QA filed false blockers for research/craft on a pre-#251 process |

### Root cause (binding)

Factorio **does not hot-reload mods**. A process started before a checkout/`mods/` update keeps the old Lua interface while `ping.mcp_version` can still match a **fresh** MCP Python process. #224 solved MCP-process drift only. Without a **loaded-mod** identity on a tool result, start-sequence cannot fail closed, and missing remotes look like opaque decode errors.

## Contract (binding for implementor)

### Successful `ping` result shape

Keep **`ping` only** for version identity (consultant/#224: not every tool; not `get_state`).

1. **Lua** `factogent.ping` returns a **JSON string** (via `util.json_encode` / `helpers.table_to_json`), not bare `pong`:

```json
{"ok":"pong","mod_version":"0.3.20"}
```

   - `ok` must be the string `"pong"` (liveness; same token as #224).
   - `mod_version` must equal `script.active_mods["factogent-api"]` (Factorio’s loaded-mod table) — **not** a re-read of on-disk `info.json` from Python, not `SERVER_INFO`.
   - If the active-mods entry is missing, return `mod_version` as JSON `null` (still success envelope) so MCP can surface “mod not loaded”.

2. **Python** `decode_ping_result` / `ping_success_payload`:
   - Parse Lua JSON when present; require `ok == "pong"`.
   - Always attach process-imported `mcp_version` from `SERVER_INFO["version"]` (unchanged #224 rule).
   - Pass through Lua `mod_version` into the MCP tool text.
   - **Backward compat:** if the body is still exact plain `pong` (pre-this-slice mod), treat as success with `ok=pong`, `mcp_version` set, and **`mod_version` omitted or JSON `null`**. QA treats missing/null `mod_version` as a **blocking drift finding** (loaded mod too old to report version) — same severity as mismatch.
   - Final compact JSON example:

```json
{"ok":"pong","mcp_version":"0.3.17","mod_version":"0.3.20"}
```

3. **Do not** hard-`isError` `ping` solely because `mod_version !=` checkout `info.json`. Match #224: liveness stays success; **policy lives in QA Start** (blocking finding + operator restart Factorio / re-copy mod). Optional loud compare inside MCP is **out of scope**.
4. Error paths for unreachable RCON / auth / empty reply stay unchanged short `isError` texts (no version fields on failures).

### Missing remote → clear error

For **argument-carrying** (and zero-arg JSON) remotes that go through `remote_call` / `remote_call_with_args` + `decode_action_result`:

1. Wrap the Factorio console call so a Lua failure from `remote.call` still prints a JSON `{ok:false,error:"…"}` via `pcall` (preferred) **or** map well-known non-JSON Factorio remote-error text to a stable short string.
2. When the failure indicates the interface method is absent / unknown, `isError` text must be exactly:

   `loaded mod too old — missing <fn>`

   where `<fn>` is the remote name requested (e.g. `get_research`). Cap length like other fixed errors (≤120).
3. Keep `ERR_ACTION_NOT_JSON` for truly garbage bodies that are not remote-missing.
4. Do **not** invent per-tool version gates beyond this mapping + ping identity.

### Versions

- Mod `info.json`: **0.3.19 → 0.3.20** (ping contract change).
- MCP `SERVER_INFO`: **0.3.16 → 0.3.17** (ping JSON shape / decode change).
- Keep #240 single pin site (`version_pins`) — no new scattered version literals in tests.

### Drift detection (docs / QA / review)

- **`qa/instructions.md` Start:** after `ping`, parse **both** `mcp_version` and `mod_version`. Compare to checkout pins (`version_pins()["mcp"]` / `["mod"]`, or the same files). Mismatch **or** missing/null `mod_version` → **blocking** finding before trusting other results. MCP mismatch → reload/relaunch MCP; mod mismatch → restart Factorio (and ensure `mods/` matches checkout / Release zip). Do not invent a new MCP tool.
- **`review/AGENTS.md`:** keep MCP `SERVER_INFO` bump bullet; add one bullet — PRs that change `factorio-api/mod/factogent-api/` remotes or behavior **must** bump `info.json` (or justify why not), and reviewers/QA should remember Factorio must be **restarted** for the new mod to load (no hot reload).
- **`factorio-mcp/README.md`** + short [`docs/factorio-api.md`](../factorio-api.md) ping row: document JSON shape; `mcp_version` = running Python process; `mod_version` = loaded Lua mod.

### Rejected / deferred

| Alternative | Why not |
|---|---|
| Put mod version only on `get_state` | Breaks #224 “versions on ping”; start sequence already calls `ping` first |
| Hard-fail `ping` on checkout mismatch | Diverges from #224 soft/liveness split; operators need a successful probe + explicit finding |
| New `get_mod_info` tool | Unnecessary surface |
| Auto-restart Factorio / file-watch mod reload | Ops complexity; out of slice |
| Implementing remaining #198 tick/mine/place items here | Separate reliability plan |

## In scope

- [`factorio-api/mod/factogent-api/control.lua`](../../factorio-api/mod/factogent-api/control.lua): `ping` returns JSON with `ok` + `mod_version` from `script.active_mods`.
- [`info.json`](../../factorio-api/mod/factogent-api/info.json): bump **0.3.20**.
- [`factorio-mcp/mcp_actions.py`](../../factorio-mcp/mcp_actions.py): decode/merge path; `ping_ok` still requires `ok == "pong"`.
- [`factorio-mcp/mcp_rcon.py`](../../factorio-mcp/mcp_rcon.py) and/or decode helpers: missing-remote → `loaded mod too old — missing <fn>`.
- [`factorio-mcp/mcp_constants.py`](../../factorio-mcp/mcp_constants.py): bump MCP **0.3.17**; update `ping` tool description for `mod_version`.
- Tests:
  - **Offline:** ping enrich unit tests (JSON from mod + plain-`pong` compat); missing-remote mapping unit test; version pins still single-site; closed-port no password leak unchanged.
  - **Live (`FACTOGENT_LIVE=1`):** `test_ping_and_get_state` asserts `mod_version == version_pins()["mod"]` and existing `mcp_version` assert.
- Docs: README, `docs/factorio-api.md` ping row, QA Start, review checklist.
- **Why one PR:** one Lua ping change + Python enrich/error map + bumps + docs/QA. Expected **≈ 100–250 lines net**.

## Out of scope

- Putting versions on `get_state` or other tools.
- Hard-failing `ping` on version mismatch.
- Auto-reload / restart of Factorio or MCP.
- Remaining [#198](https://github.com/s1rlon/factogent/issues/198) character/tick/mine/place items (plan separately after this ships).
- [#253](https://github.com/s1rlon/factogent/issues/253) `set_recipe`.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Change Lua `ping` per Contract; bump mod **0.3.20**.
3. Update Python ping decode + tool description; bump MCP **0.3.17**; add missing-remote error mapping.
4. Offline + live asserts; keep `version_pins` as SoT.
5. Docs/QA/review updates.
6. Open small `feat:` PR referencing #266. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Successful `tools/call ping` returns compact JSON with `ok: "pong"`, process `mcp_version`, and loaded `mod_version` (plain-`pong` compat documented).
- [ ] Missing unknown `factogent.<fn>` surfaces `loaded mod too old — missing <fn>` (not only `action reply was not JSON`).
- [ ] Offline CI green; live ping asserts both pins.
- [ ] `qa/instructions.md` Start compares **both** versions (missing/null `mod_version` = blocking finding); review checklist covers `info.json` bump + Factorio restart reminder.
- [ ] Mod **0.3.20**, MCP **0.3.17**; feature PR reviewable (≪ 500 lines net); agents do not merge.

## Risks / open questions

- **Smoke / `ping_ok` clients:** already JSON-aware from #224; confirm they tolerate the extra `mod_version` key (they should — check `ok` only).
- **Plain-`pong` window:** until Factorio restarts onto 0.3.20, new MCP + old mod yields null/omitted `mod_version` → intentional blocking QA finding (forces restart).
- **#198 sequencing:** after #266 ships, PM should nominate a **split** plan for remaining #198 items (do not revive the whole audit megabundle as one PR).
- **Issue Status `Todo`:** Cloud tokens often lack Projects write — **PM/consultant** set GitHub Project Status to `Todo` if the UI still shows Backlog. Labels: `#266` is sole **`active-plan`**.

## Durable why (staged for PM backport)

**Target page:** `decisions/ping-exposes-loaded-mod-version.md`

**Decision:** The loaded `factogent-api` mod version is exposed only via the **`ping` tool result** (`mod_version` from `script.active_mods`), alongside existing `mcp_version`. QA Start compares both to checkout pins. Missing remotes map to `loaded mod too old — missing <fn>`. Ping does not hard-fail on mismatch.

**Why:** Factorio does not hot-reload mods; MCP-process identity (#224) cannot detect a stale game process. Opaque `action reply was not JSON` turned environment staleness into false product findings (research/craft) on a cheatless QA run.

**Consequences:** Implementors bump `info.json` when mod remotes/behavior change and bump `SERVER_INFO` when MCP ping/decode changes; operators restart Factorio after mod updates; `qa` treats mod/MCP pin mismatch (or missing `mod_version`) as blocking before trusting other tools. Auto-reload and `get_state` version fields stay future/out of scope.
