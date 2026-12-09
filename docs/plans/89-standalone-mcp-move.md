# Plan: Standalone Factorio MCP `move` tool

**GitHub issue:** [#89](https://github.com/s1rlon/factogent/issues/89)
**After merge:** [#88](https://github.com/s1rlon/factogent/pull/88) @ `6d8842e` (mine-iron vertical; nested optional `mine.move` + Factorio 2.1 `request_path` fix on `main`). Prerequisites: character + time-gated mine [#76](https://github.com/s1rlon/factogent/pull/76); module split [#84](https://github.com/s1rlon/factogent/pull/84). Design parent: [#77](https://github.com/s1rlon/factogent/issues/77) (nested `mine.move`); this Issue **amends** the long-term shape — **new plan**, do not silently rewrite `docs/plans/62-*.md` or `docs/plans/8-*.md`.

## Goal

Expose **`move` as a first-class Factorio MCP action/tool** (plus matching `factogent.move` remote) so the model can **explore the planet** by walking without calling `mine`, and so **`mine` / `place` / later actions compose with the same path/walk**. Walking stays **AAI-style path + `walking_state`** (**no teleport**). Verify position via existing **`get_state.agent.position`** `{x,y}` (and optional `agent.moving`).

Done means: `tools/list` includes `move`; the player can `move` → poll `get_state` until `agent.position` approaches the goal; `mine`’s optional nested `move` **reuses** that walk (shim/delegate, not a second pathfinder); docs/`player` allowlist describe standalone explore; offline + live/smoke cover walk-without-mine; PR stays reviewably small.

## In scope

- **`factorio-api/mod/factogent-api/`** (bump mod **0.3.1 → 0.3.2**):
  - New domain module (prefer **`move.lua`**) owning path/walk: extract/reuse today’s `mine.request_walk` + pending-walk / `storage.agent_walk` / tick driver hooks already in `mine.lua` + `tick.lua`. Keep Factorio 2.1 path shape (origin-centered box, layers, `entity_to_ignore`, `PATH_TRY_AGAIN_MAX`).
  - Remote **`factogent.move(args)`** → `{ok=true, status="moving"|…, move={x,y}, …}` or `{ok=false, error}` (`bad arguments`, `unreachable`, …). Args: required `x`,`y`; optional `surface`. **No teleport.** Ensure visible agent character (same `agent.ensure_agent_character` as mine). Cancel/replace prior walk/mine jobs the same way `mine` does today when issuing a fresh command (document interaction: a new `move` cancels in-flight mine; a new `mine` may still nest walk).
  - Wire in `control.lua` `remote.add_interface` next to `mine`/`place`/`craft`. Keep `control.lua` thin.
  - **`mine` optional `move`:** keep the nested field for backward compatibility with [#8](https://github.com/s1rlon/factogent/issues/8) / `smoke_mine_iron.py`, but implement it by **calling the shared move/walk API** (delegate), not a fork of pathfinding. Document that durable UX is standalone MCP `move` then `mine` when already in range (or nested shim).
  - **`place`:** no nested `move` field required in this slice — player **composes** `move` then `place`. One-line docs note is enough.
  - Polling SoT remains **`get_state`**: `agent.position`, optional `agent.moving` (`goal`, pathing), `agent.last_error`. Do not invent a second location tool.
- **`factorio-mcp/`**:
  - Add MCP tool **`move`** with real `inputSchema` (`x`,`y` required; optional `surface`); not `readOnlyHint`. Add to `ACTION_TOOLS` / `TOOLS` in `mcp_constants.py`; route via existing arg remote helpers (`mcp_actions.py` / `server.py` stay thin — domain constants + call path only).
  - `tools/list` becomes exactly: `ping`, `get_state`, `observe`, `place`, `mine`, `craft`, **`move`**.
  - Update server instructions / version bump as needed (MCP server version string).
  - Offline tests: schema presence; injection/arg guards; tools/list set includes `move`.
  - Live / small smoke: spawn character (via any ensure path, e.g. a prior tool or `move` itself) → record `get_state.agent.position` → `move` to a nearby offset → poll until position changes toward goal or `moving` clears / `last_error`. Map-tolerant; **must not require mining**. Optional: assert nested `mine.move` still works (regression) without rewriting #8 smoke beyond docs if needed.
- **Docs / player:**
  - `docs/factorio-api.md` — document `factogent.move`; note `get_state.agent.position` for verify; nested `mine.move` = shim over shared walk.
  - `factorio-mcp/README.md`, `docs/architecture.md` — standalone explore tool; compose with mine/place.
  - `player/instructions.md` — prefer `move` for exploration/positioning; poll `get_state`; nested `mine.move` still valid short-term.
  - `player/opencode.jsonc` already `allow factorio_*` — no change required unless a tighter allowlist appears (do not tighten in this PR).
- **Size:** one reviewable PR. Target **≪ 400 lines net** (extract + wire + tests + docs). New `move.lua` preferred over growing `mine.lua`. No megafile growth in `server.py` / `control.lua`.

## Out of scope

- **Rewriting merged plans** (`docs/plans/62-*.md`, `docs/plans/8-*.md`) as if standalone `move` had always been the binding — historical text stays; this file is SoT for #89.
- **Removing nested `mine.move` in this slice** — may deprecate later; must keep working via shared walk.
- **Teleport**, vehicle/AAI full stack, auto-explore loops, goal-stack navigation ([#12](https://github.com/s1rlon/factogent/issues/12)), burner/red-science ([#10](https://github.com/s1rlon/factogent/issues/10)/[#13](https://github.com/s1rlon/factogent/issues/13)).
- **Fog/chart filter** ([#66](https://github.com/s1rlon/factogent/issues/66)); **LLM play turn** ([#50](https://github.com/s1rlon/factogent/issues/50)).
- **Nested `place.move` helper** — compose tools instead.
- Cloud Factorio MCP exposure; ai-memory LAN tunnels.

## Steps

1. Branch from `main` after auditor **`Plan signoff: SIGNOFF`**. Extract shared walk into `move.lua` (or equivalent); add `factogent.move`; point `mine`’s optional `move` at the shared API; bump mod to **0.3.2**.
2. Expose MCP `move` in `mcp_constants` / action routing; extend offline tests for tools/list + schema; add a small live/smoke walk-without-mine path polling `get_state.agent.position`.
3. Docs + `player/instructions.md` updates listed above; keep #8 smoke green (nested shim).
4. Open small `feat:` PR referencing #89. Different-agent review; consultant merges. **Do not implement in the planning session. Do not merge.**

## Done when

- [ ] Factorio MCP exposes **`move`** as a real tool (`inputSchema` + `tools/list`); mod remote **`factogent.move`** backs path/walk (**no teleport**).
- [ ] Model can walk / **explore without calling `mine`**; verify via **`get_state.agent.position`** (and optional `agent.moving` / `last_error`).
- [ ] `mine`’s optional nested `move` **delegates** to the shared walk; #8 / existing mine+move paths still work.
- [ ] Docs state compose pattern for `place` (`move` then `place`); `player/instructions.md` updated.
- [ ] Offline tests green; live/smoke demonstrates position change without mining when Factorio is available.
- [ ] PR ≪ 500 lines net (target ≪ 400); conventional commits; auditor **`SIGNOFF`** consumed before coding.
- [ ] No silent rewrite of merged #62/#8 plan files.

## Follow-ups

- Later deprecate nested `mine.move` once player skills always compose standalone `move`.
- [#10](https://github.com/s1rlon/factogent/issues/10) / [#12](https://github.com/s1rlon/factogent/issues/12) — skills / goal-stack that call `move` for explore.
- [#66](https://github.com/s1rlon/factogent/issues/66) — chart/fog so explore observations match vision.

## Durable why (staged for PM backport)

Amend / extend staging for headless character actor (or a short new staging note) for local PM → ai-memory:

- **Decision:** Character locomotion is a **first-class Factorio MCP tool** `move`, not only an optional field on `mine`.
- **Why:** Exploration and many hand actions need walk without mining; one path/walk implementation should be reused.
- **Consequences:** `tools/list` grows by `move`; nested `mine.move` becomes a compatibility shim over shared walk; position SoT stays `get_state.agent.position`.

## Risks / open questions

- **Job cancellation interactions** (move vs in-flight mine). Mitigate by matching today’s “new mine cancels prior walk/mine” behavior and documenting it on `move`.
- **Extract vs copy:** prefer extract into `move.lua` so pathfinder bugfixes stay single-sourced; if extract threatens size, ship thin `move.run` that calls shared helpers still living next to tick — but do not leave two `request_path` call sites.
- **Issue Status `Todo`:** set `active-plan` on #89; clear it from #8 (shipped via #88). Cloud tokens may lack GitHub Project Status write — **PM** sets Project Status → `Todo` if needed.
- Open audit nits (#58, #27, #28) are **not** gates unless PM says otherwise.
