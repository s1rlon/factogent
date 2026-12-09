# Plan: No-LLM mine-iron vertical slice (via Factorio MCP)

**GitHub issue:** [#8](https://github.com/s1rlon/factogent/issues/8)
**After merge:** [#85](https://github.com/s1rlon/factogent/pull/85) @ `219f19d` (PM hygiene; #8 nominated `active-plan`). Prerequisites on `main`: mine/craft/character [#76](https://github.com/s1rlon/factogent/pull/76); domain-module split [#84](https://github.com/s1rlon/factogent/pull/84); world-state + observe `resources` [#69](https://github.com/s1rlon/factogent/pull/69).

## Goal

Prove a **repeatable, no-LLM** path that mines **one iron ore** the way the player must act: **Factorio MCP tools over stdio**, with **`world-state` only as an in-process library** over `observe` JSON — never a raw `rcon_client.py` / RCON-CLI bypass.

Done means: an operator (or live CI with Factorio up) can run one documented entrypoint that `ping`/`get_state` → `observe` → `nearest_resource(..., name="iron-ore")` → optional `mine` with `move` → duration `mine` → poll `get_state` until inventory shows `iron-ore` (or mining settles with iron gained); docs/tests name that MCP sequence as the player interface.

## In scope

- **`factorio-mcp/` vertical smoke (new small modules — do not grow `server.py`):**
  - Runnable entrypoint (e.g. `smoke_mine_iron.py`) that:
    1. Spawns `server.py` over **stdio** (reuse `McpSession` from `mcp_test_support.py`; do not open a second RCON client for game actions).
    2. Calls MCP tools by **JSON-RPC `tools/call`** with tool names `ping`, `get_state`, `observe`, `mine` (OpenCode’s `factorio_*` prefix is client-side; the server names stay unprefixed — match existing live tests).
    3. Parses observe text with `world-state` (`observation_from_result` / helpers from `world-state/`).
    4. Selects **`nearest_resource(obs, name="iron-ore")`** (not “any resource”).
    5. Mines with **`duration`** (small clamp, e.g. a few seconds), **`name: "iron-ore"`** (or `patch.name` — same as `test_live.py`, so the mod filter matches world-state selection), and **`move` `{x,y}`** to the patch when out of range; **no teleport**, **no `amount`**.
    6. **Polls `get_state`** for capped `agent.mining` / `agent.moving` / inventory until `iron-ore` appears or the job settles.
    7. Prints a short redacted summary on stdout/stderr (tick, patch coords, status, inventory snippet) — never password, never absolute host paths.
  - Exit codes: `0` on iron gained; non-zero with a **fixed short reason** when MCP fails, no iron observed in the search window, or mine refused (`out of range` / `no resource` / …). Map-gen “no iron nearby” is an explicit failure message, not a silent pass.
- **Iron search (still MCP-only):** start `observe` at `(0,0)` with `radius` 64. If no `iron-ore`, a **small fixed spiral/grid** of additional `observe` centers (few points, still ≤ radius 64 each) within a modest spawn-neighborhood (document the bound). Do **not** invent resources; do **not** widen into unbounded exploration (#10/#12 territory).
- **Offline tests:** assert the smoke’s **call sequence and iron filter** against a fake/session stub (or recorded envelopes) — no Factorio required. Keep existing `test_offline.py` / `test_live.py` green; do **not** replace the general mine/craft/place live smoke — #8 is the **iron-named vertical** path.
- **Live gate:** document `FACTOGENT_LIVE=1` (or the smoke’s own env flag) + `factorio-api/scripts/start-server.sh` (same recipe as [`docs/cursor-cloud.md`](../cursor-cloud.md#live-mcp-tests-e2e)). Prefer a focused live unittest or smoke invocation that **requires iron** when resources include `iron-ore`, rather than only the current map-tolerant “any resource” branch in `test_live.py`.
- **Docs (touch only what the path changes):**
  - `factorio-mcp/README.md` — “Mine-iron vertical (#8)” section: command, MCP tool sequence, world-state in-process rule, “not RCON CLI”.
  - `player/README.md` and/or one line in `player/instructions.md` — point at the smoke as the no-LLM reference path (player still MCP-only; smoke is operator/CI proof).
  - `world-state/README.md` — one-line pointer that #8 consumes `nearest_resource(..., name="iron-ore")`.
  - `docs/architecture.md` — one short note that the first vertical play proof is MCP+world-state mine-iron (#8), not raw RCON.
- **Why one reviewable PR:** ~1–2 new small files + thin tests + short doc edits. Expected **≪ 250 lines net**. No mod changes; no new MCP tool; no megafile growth (`server.py` stays routing-only per [#84](https://github.com/s1rlon/factogent/pull/84) / [`staging-module-shape.md`](../staging-module-shape.md)).

## Out of scope

- **LLM / OpenCode play turn** — that is [#50](https://github.com/s1rlon/factogent/issues/50); this slice is scripted proof of the tool path.
- **Raw RCON CLI as the player interface** (`python3 factorio-api/rcon_client.py …` for observe/mine). Dev `--ping`/`--state` ops smoke stays ops-only.
- **New MCP tools** (`find_and_mine`, auto-explore, inventory-only read). Compose existing tools.
- **Craft / place / burner / red science** — [#10](https://github.com/s1rlon/factogent/issues/10), [#12](https://github.com/s1rlon/factogent/issues/12), [#13](https://github.com/s1rlon/factogent/issues/13).
- **Fog/chart filter** — [#66](https://github.com/s1rlon/factogent/issues/66).
- **Mod / character / mine binding changes** — already shipped in [#76](https://github.com/s1rlon/factogent/pull/76); do not reopen teleport / one-shot deplete / amount loot.
- **Cloud attaching Factorio MCP as a Cloud agent tool**; ai-memory LAN tunnels.
- **Rewriting `test_live.py` into the only vertical** — may share helpers with the new smoke, but keep general regression coverage.

## Steps

1. Branch from `main` after auditor **`Plan signoff: SIGNOFF`**. Add `factorio-mcp/smoke_mine_iron.py` (or equivalent domain module) using `McpSession` + `world-state` iron selection + `mine`/`move`/`get_state` poll. Keep logic out of `server.py`.
2. Add offline tests for sequence + `name="iron-ore"` filter + refusal paths (no inventing patches). Wire a live invocation gated like existing live tests.
3. Run offline suite green. With Factorio: start server → run smoke → confirm inventory/progress shows iron; paste **redacted** output on the PR.
4. Doc touch-ups listed above; scrub any leftover “use rcon_client for the vertical” wording if present.
5. Open a small `feat:` / `test:` PR referencing #8. Different-agent review; consultant merges. Do not implement in the planning session. Do not merge.

## Done when

- [ ] Documented entrypoint mines **iron-ore** via MCP stdio: `observe` → `world-state` (`nearest_resource` + `name="iron-ore"`) → `mine` (optional `move`, duration, **`name`/`patch.name`**) → `get_state` poll.
- [ ] Game actions go through **`tools/call` on `factorio-mcp`**, not raw `rcon_client.py` as the slice interface; world-state is in-process over observe JSON only.
- [ ] Offline tests cover the sequence/filter without Factorio; live/smoke path documented and demonstrated when Factorio is available.
- [ ] No new MCP tool; no mod changes required; `server.py` not turned back into a megafile.
- [ ] Docs (`factorio-mcp` / `player` / `world-state` / architecture) state the MCP sequence explicitly.
- [ ] PR ≪ 500 lines net (target ≪ 250); conventional commits; auditor **`SIGNOFF`** consumed before coding.

## Follow-ups

- [#10](https://github.com/s1rlon/factogent/issues/10) — burner path skills (compose this vertical into skill-shaped procedures).
- [#12](https://github.com/s1rlon/factogent/issues/12) / [#13](https://github.com/s1rlon/factogent/issues/13) — goal-stack/critic and red science.
- [#50](https://github.com/s1rlon/factogent/issues/50) — real local-model play turn over the same MCP tools.
- [#66](https://github.com/s1rlon/factogent/issues/66) — observe chart/fog filter.

## Durable why (staged for PM backport)

No new architecture decision beyond what #8 already states. If the implement PR needs a one-liner for local ingest, treat as a note under existing player-interface decisions (not a new `decisions/` page unless the auditor asks):

- **Decision:** The first no-LLM vertical proof drives **Factorio MCP stdio tools** and uses **`world-state` only as a typed library** over `observe` — it does not bypass via raw RCON CLI.
- **Why:** Matches `player/opencode.jsonc` (`allow factorio_*`) and the north-star harness; keeps one game interface.
- **Consequences:** Smokes/tests must speak MCP JSON-RPC; RCON stays an implementation detail inside `factorio-mcp`; unlocks #10+ skill work on the same path.

## Risks / open questions

- **Map gen without nearby iron.** Mitigate with a small fixed observe spiral and a clear non-zero exit; do not fake ore. Default disposable save should usually have iron in the starting area — call out on the PR if a seed/save assumption is required.
- **Overlap with `test_live.py`.** Share helpers if useful; keep #8 iron-specific and documented so the vertical does not dissolve into a soft “any resource” skip.
- **Issue Status `Todo`.** Label `active-plan` is already on #8. Cloud tokens here lack `read:project` / project Status write — **PM** should set GitHub Project Status to `Todo` if still `Backlog`.
- **Open audit Issues (#58, #27, #28)** are memory/process nits — **not** gates for this slice unless PM says otherwise.
