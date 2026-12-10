# Plan: Agent character readable before first write

**GitHub issue:** [#225](https://github.com/s1rlon/factogent/issues/225)
**After merge:** [#244](https://github.com/s1rlon/factogent/pull/244) @ `7f526a9` (`ping` exposes running MCP `SERVER_INFO.version` / #224). Hygiene + QA nominate **#225** (player-feedback character read glitch) as the sole next `play-loop-mcp` `active-plan`. Fold only the spawn-safety slice of [#198](https://github.com/s1rlon/factogent/issues/198) needed for that fix.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#225](https://github.com/s1rlon/factogent/issues/225) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed leftovers). Do **not** make [#198](https://github.com/s1rlon/factogent/issues/198) the active slice, and do **not** implement the rest of #198 in this feature PR.

| Queue | Why separate |
|---|---|
| **#225 (this plan)** | Concrete QA bug: baseline `get_state` / `get_inventory` (and character `observe`) report no agent while `move`/`craft` lazy-spawn a live character — automation that gates on reads wrongly concludes “no agent” |
| #198 (remainder) | Stuck-walk timeout, dead-character `on_tick` spam, stale mine target, `place` reach policy — reliability follow-ups after reads are honest |
| #227 | Craft error taxonomy / red-science craft path — orthogonal contract |
| #229 / #199 | Lab feed + research-write — after packs exist |

## Goal

Make the mod-managed agent character **exist and be visible to read tools** as soon as the world is ready, without requiring a prior write (`move` / `craft` / `place` / `mine`). Done means: on a characterless save or fresh map, `get_state` includes `agent`, `get_inventory` succeeds, and `observe` can match the character **before** any write; read remotes stay find-only (no spawn-inside-read); deliberate mid-session destroy still yields `no agent character` until a write recreates; spawn path uses non-colliding position + one-time starter grant gating (folded from #198.4); docs + offline/live gates prove it. **Agents do not merge.**

## Today on `main` (`7f526a9`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.13** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.11** |
| [`agent.find_agent_character`](../../factorio-api/mod/factogent-api/agent.lua) | Lookup by `storage.agent_character_unit_number` (+ surface); **never** spawns |
| [`agent.ensure_agent_character`](../../factorio-api/mod/factogent-api/agent.lua) | Create-if-missing at `storage.agent_character_position` or **raw `{0,0}`**; always `grant_starter_inventory` on create |
| Writes (`move` / `mine` / `craft` / `place` / insert-take) | Call **`ensure`** |
| Reads (`get_state` / `get_inventory` / `get_craft_queue`; entity-inventory read path) | Call **`find` only** — documented “does not spawn” ([`docs/factorio-api.md`](../factorio-api.md)) |
| Lifecycle ([`control.lua`](../../factorio-api/mod/factogent-api/control.lua)) | `on_init` only nils the unit key; **`on_load` / `on_configuration_changed` do not ensure**; no world-ready bootstrap |
| QA [#225](https://github.com/s1rlon/factogent/issues/225) | Save `.cache/saves/agent.zip` tick ~522273: `get_state` has **no** `agent`, `get_inventory` → `no agent character`, `observe` type=`character` matched **0**; then `move` → `status=moving` + starter inventory; later `get_state` shows `unit_number` 101 |

### Root cause (binding)

This is **lazy write-side spawn**, not a missed entity lookup. Until the first write calls `ensure`, there is often **no** mod-owned `character` entity and no stored unit number — so find-only reads correctly report absence while writes “reveal” a live agent. Architecture already calls the actor **create-if-missing** and visible; baseline play/QA that start with reads therefore disagree with the world they get after the first write.

**Rejected for this slice:** teaching `get_state` / `get_inventory` / `get_craft_queue` to call `ensure` (breaks the shipped #105 / #106 “read never spawns” contract and the live destroy→no-respawn asserts).

## Contract (binding for implementor)

### 1. World-ready bootstrap (primary #225 fix)

Ensure the agent character **once the world can mutate**, independent of MCP reads:

1. **`on_init`:** after storage defaults, if nauvis (or `game.surfaces[1]`) + force `player` exist, call `ensure_agent_character`.
2. **Loaded / characterless saves:** `on_load` must **not** create entities. On the **first** `on_tick` (or a one-shot nth-tick) where surface+force exist and `find_agent_character` returns nil **and** bootstrap has not yet run for this save, call `ensure` once, then set a persisted flag (e.g. `storage.agent_world_bootstrapped = true`).
3. **Mid-session intentional destroy** (live helper clears unit / destroys entity): because bootstrap already ran, **do not** auto-respawn on later ticks. Read tools keep returning `no agent character` / omit `agent` until a **write** calls `ensure` (existing contract).
4. Read remotes (**`get_state`**, **`get_inventory`**, **`get_craft_queue`**, observe) stay on **`find_agent_character` only** — no `ensure` inside those paths (Lua source guards / offline string checks as peers do today).

Prefer a small helper (e.g. `agent.bootstrap_if_needed(surface, force)`) used from `control.lua` / `tick.lua` over duplicating ensure logic. Keep `control.lua` thin.

### 2. Fold from #198 only: safe create + starter gate

When touching `ensure_agent_character`, fix the create path defects that eager bootstrap would otherwise amplify ([#198](https://github.com/s1rlon/factogent/issues/198) item 4 only):

| Change | Why |
|---|---|
| Spawn via `surface.find_non_colliding_position("character", preferred_pos, radius, 1)` (fallback documented if nil) instead of raw `{0,0}` | `(0,0)` can be water/cliff/occupied → create fails; bootstrap must be reliable |
| Gate `grant_starter_inventory` on a persisted one-time flag (e.g. `storage.agent_starters_granted`); set it only after a successful grant | Avoid duplicate freeplay dumps if ensure recreates after death once combat exists; bootstrap + write recreate share one grant policy |
| Live/test recreate helper | [`_force_recreate_agent_character`](../../factorio-mcp/test_live.py) (and any RCON twin) must **clear the starter-grant flag** as well as the unit number so the next ensure still re-grants for tests that depend on #102 starters |

Do **not** change walk stuck detection, dead-character job clearing beyond what bootstrap needs, mine target verification, or `place` reach in this PR.

### 3. Versions / docs

- Mod `info.json`: **0.3.13 → 0.3.14** (behavior change).
- MCP `SERVER_INFO`: **unchanged** unless Python contracts change (they should not).
- Docs: `docs/factorio-api.md` agent / `get_state` paragraphs (v0.3.14): character is **bootstrapped when the world is ready**; read tools still do not spawn; write tools still ensure. Touch `factorio-mcp/README.md` / `player/instructions.md` / `qa/instructions.md` only as needed so baseline reads are expected to see an agent. Cross-link #225; leave #198 open for the remaining tick/mine/place items.
- Offline version pin site (#240) continues to read `info.json` — no new scattered literals.

## In scope

- `factorio-api/mod/factogent-api/agent.lua` — non-colliding spawn + starter-grant flag + optional `bootstrap_if_needed`.
- `control.lua` / `tick.lua` — world-ready bootstrap hooks (thin).
- `info.json` **0.3.14**; docs markers **v0.3.14**.
- Offline: Lua source guards that read paths still call `find_agent_character` / never `ensure`; bootstrap/ensure references stay out of `inventory.lua` / `craft_queue.lua` / `get_state` body.
- Live (`FACTOGENT_LIVE=1`): **no prior write** → `get_state.agent` present + `get_inventory` ok (starters visible); character observable; destroy+clear unit **and** starter flag → `get_inventory` / `get_state` still no agent and unit stays nil across a short wait (no tick auto-respawn); subsequent `move` recreates + re-grants once.
- Why one PR: one mod lifecycle + ensure harden + docs + tests. Target **≪ 300 lines net**; no new MCP tools.

## Out of scope

- #198 items 1–3 and 5 (stuck walk, on_tick spam clearing jobs, stale mine target, place reach / docs policy).
- Changing find-only read contracts into ensure-on-read.
- Uncapping `get_state.agent.inventory` / craft-queue snippets.
- #227 craft taxonomy, #229 lab/research tools, fixture-save starter hygiene (#226) beyond what bootstrap naturally does.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Harden `ensure_agent_character`: non-colliding spawn position; one-time starter grant flag; keep find-after-ensure grant-free when the entity already exists.
3. Add world-ready bootstrap (`on_init` + first-tick/load path with persisted bootstrapped flag). Do not mutate the world in `on_load`.
4. Update live recreate helper(s) to clear the starter-grant flag; extend live coverage for “reads before any write” and “destroy does not tick-respawn”.
5. Offline guards + docs / `info.json` **0.3.14**.
6. Open a small `fix:` PR referencing #225 (note partial #198.4). Different-agent review; consultant merges. Do not merge.
7. After merge, PM leaves #198 open for the remaining lifecycle items (or files a narrowed follow-up Issue) and retargets `active-plan`.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Characterless save / fresh map: **before any write**, `get_state` includes `agent`, `get_inventory` succeeds (starters present on first create), and character can appear in `observe` / counts — reproducing #225 no longer possible on tip.
- [ ] Read remotes still **find-only** (no ensure in those Lua paths); mid-session destroy + cleared storage → reads report absence and **do not** tick-auto-respawn; write `ensure` recreates.
- [ ] Create uses **non-colliding** position; starters granted at most once per grant-flag lifetime; test recreate clears that flag.
- [ ] Mod **0.3.14**; docs state world-ready bootstrap vs find-only reads; #198 remainder explicitly still open.
- [ ] Offline CI green for touched suites; live asserts above map-tolerant; no Cloud Factorio MCP / private RCON leak; feature PR ≪ 500 lines net; conventional commits; agents do not merge.

## Risks / open questions

- **Bootstrap vs destroy tests:** bootstrapped flag must be set even when ensure fails briefly, or retries must be bounded — otherwise a failed first spawn could spin. Prefer: attempt ensure on first tick; set bootstrapped after the attempt; surface ensure errors via log / `agent_last_error` only if already used elsewhere — do not invent a new MCP error surface in this slice.
- **`find_non_colliding_position` nil:** document fallback (widen radius once, then fail create with existing `cannot spawn character`) so bootstrap does not hang.
- **Old saves:** missing new storage keys ⇒ treat as not bootstrapped / starters not granted as appropriate; first load after upgrade may create a character where none existed (intended #225 fix).
- **#198 remainder:** do not let stuck-walk / mine / place creep into the feature PR during review.

## Durable why (staged for PM backport)

- **Decision:** Sole active slice is **#225**. Fix dishonest baseline reads by **world-ready ensure** (lifecycle), not by spawning inside read tools. Fold only #198’s **safe spawn + one-time starter grant** into that ensure path.
- **Why:** QA proved absence-on-read vs presence-on-write on a real fixture; play/QA gate on `get_state` / `get_inventory`. Preserving find-only reads keeps #105/#106 and destroy probes intact.
- **Consequences:** Mod bump 0.3.14; #198 stays open for tick/mine/place reliability; implementor must update recreate test helpers for the grant flag.
