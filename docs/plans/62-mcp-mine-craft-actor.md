# Plan: Factorio MCP mine/craft + mod-spawned character

**GitHub issue:** #62
**After merge:** #69 @ `11c465a` (world-state v0 + observe resources). Actor direction decided (former #53 closed). Related (out of scope): #66.
**Status:** awaiting-audit

## Goal

Give the player **hand actions** on the Factorio MCP server: a **mod-spawned agent character** with inventory, plus MCP tools **`mine`** and **`craft`**, and **item-cost `place`** that deducts from that character. Mining must deplete **real map resources** that were first located via `observe` → `world-state` selection helpers — never invent or free-spawn ore. The agent character is **create-if-missing**, script-owned, and **never** the connected human observer’s character when `player_count > 0`.

Done means: the mod maintains one stable agent character; `mine` / `craft` are MCP tools with tests + docs; `place` consumes the matching place-result item from the agent inventory (or returns a fixed short error); the find-ore-before-mine path is documented and smokeable; outputs stay bounded; PR stays reviewably small.

## In scope

- **`factorio-api/mod/factogent-api/control.lua`** — agent character + hand actions (mod version **0.3.0**):
  - **Agent character (create-if-missing):** helpers that resolve a single mod-managed `character` entity for force `player` (default), stored under Factorio 2.x `storage` (e.g. unit number / surface + position recovery). On missing/invalid entity, spawn a new `character` on the default surface near map origin (or last known position) and record it. **Never** assign `game.players[n].character` or drive a connected player’s body. Log `[factogent-api]` when creating/recovering (tick + unit number; no payload dumps).
  - **Coexistence:** when `#game.connected_players > 0`, tools still target only the mod-managed agent character. Document and test (offline with mocked paths / live note) that human observer characters are untouched.
  - **`mine(args)`** — same-tick script mine into agent inventory. Args: `x`, `y` (required), optional `name` (resource prototype filter), optional `amount` (items to take; default 1, clamped to a small max e.g. 50), optional `surface`. Mod finds a **real** resource entity at/near that position (small search radius, e.g. ≤ 1 tile); if none (or name mismatch) → `{ok=false, error="no resource"}`. On success: reduce `entity.amount` (destroy when depleted), insert the mined item into the agent character’s main inventory, return `{ok=true, name, amount, position, inventory=…}` with a **capped** inventory summary (top-N stacks). **Refuse** if inventory cannot hold the items (`inventory full`). **Never** create resource entities.
  - **`craft(args)`** — same-tick script craft (not multi-tick crafting queue). Args: `recipe` (required prototype name), optional `count` (default 1, clamped e.g. ≤ 50). Validate recipe; check agent main inventory for ingredients; remove ingredients; insert products (or `{ok=false, error="missing ingredients"}` / `"inventory full"` / `"unknown recipe"`). Return `{ok=true, recipe, count, inventory=…}` capped like mine.
  - **`place` item cost:** before `create_entity`, look up the entity’s place-result / item-to-place, require that item in the **agent** character inventory, remove it, then place. On missing item → `{ok=false, error="missing items"}` (do not create the entity). Keep existing `can_place_entity` / unknown-entity errors. Drop the v0 “no inventory deduction” limitation.
  - Reuse the existing `{ok,…}` / `pcall` / arg-table conventions from #6. Bump `info.json` **0.2.1 → 0.3.0**.
- **`factorio-mcp/server.py`** — expose tools (no new transport):
  - Add `mine` and `craft` to `TOOLS` with real `inputSchema` (`additionalProperties: false`); neither is `readOnlyHint`. Route via existing `_remote_call_with_args` + `_decode_action_result` / injection guards.
  - `tools/list` becomes exactly: `ping`, `get_state`, `observe`, `place`, `mine`, `craft`.
  - Bump server version / instructions string to mention mine/craft. Keep #11/#45 password/host leak guarantees.
- **Find-ore-before-mine contract (player + docs, hard gate in mod):**
  - Player / skills call `observe` → parse with `world-state` → `nearest_resource` / `richest_resource` → pass that patch’s `x`/`y` (and optional `name`) into `mine`.
  - Mod is the hard gate: no resource entity at the coordinates → error. MCP does **not** invent coordinates. No free resources.
  - Do **not** add a convenience “auto-find-and-mine” MCP tool in this slice (keeps one concern; #8 can compose later).
- **`factorio-mcp/test_server.py`** — offline:
  - `tools/list` set includes `mine`/`craft`; schemas present; injection-safe args; closed-port leak tests extended; decoder cases for new short errors (`no resource`, `missing ingredients`, `missing items`, …).
  - `FACTOGENT_LIVE=1`: ensure character exists (implicit via mine); `observe` → parse resources with `world-state` when present → `mine` a real patch → assert inventory gained / resource amount dropped; `craft` a basic recipe when ingredients allow (or seed via mine); `place` fails without item then succeeds after craft/mine as appropriate. Ore presence remains map-tolerant (skip hard ore-name asserts when `resources` empty; still assert character + error paths).
- **Docs (match behavior, in this PR):**
  - `docs/factorio-api.md` — remote API **v0.3.0**: agent character, `mine` / `craft`, item-cost `place`; retire stale “#53 unresolved” wording.
  - `factorio-mcp/README.md` — tools table + args + fixed errors + find-ore-before-mine note.
  - `docs/architecture.md` — mark mine/craft/item-cost place as landed on the mod-spawned character; keep observer coexistence.
  - `player/instructions.md` — list `mine`/`craft`; require observe → world-state → mine; place consumes agent inventory.
  - `world-state/README.md` — one line that #62 `mine` consumes selected `ResourcePatch` coordinates (package code unchanged unless a tiny cross-link helps).
- **Why one reviewable PR:** ~6–8 files, additive on the #6/#7 patterns. Rough size: `control.lua` +~180–220, `info.json` 1, `server.py` +~80–100, tests +~150–180, docs +~60–80 → **≈ 470–580 lines**. Target ≪ 500; if the implementor crosses ~500 before docs, **split**: (A) character + `mine` + docs for find-ore path; (B) `craft` + item-cost `place`. Prefer one PR when it stays reviewable.

## Out of scope

- **#66 — observe chart / fog filter.** Charted-chunk filtering of `observe` (no god-view peek into uncharted chunks) stays a **separate** Issue. Do not fold FoW filtering into this PR unless a one-line call is literally required for mine to compile (it is not). Mention #66 as related follow-up only.
- **Pathfinding / walking / reach simulation.** v0 may teleport or act at the resource tile for same-tick mine; no navigation stack.
- **Multi-tick crafting queue / crafting progress polls.** Same-tick script craft only; tick-accurate `begin_crafting` is a later Issue if needed.
- **Force-bank-only inventory** or free `create_entity` / free item injection as the actor model (rejected; former #53).
- **Auto-explore / multi-box ore search** beyond a single `observe` box (future; #8 may compose).
- **New MCP tool for inventory-only read** (inventory summary rides on mine/craft/place results). Optional later.
- **Cloud MCP / ai-memory tunnels.** Factorio MCP stays local-only.
- **#8 mine-iron vertical slice**, burner skills, goal-stack/critic — consumers of this surface, not this PR.

## Steps

1. Branch from `main` (post-#69). In `control.lua`, add agent-character ensure/recover (storage-backed, never hijack connected players), then `mine` and `craft`, then item-cost on `place`. Bump `info.json` to `0.3.0`.
2. In `server.py`, register `mine` / `craft` tools and routes; update version/instructions; keep arg validation and fixed error mapping.
3. Extend `test_server.py` offline coverage; run `python3 -m unittest discover -s factorio-mcp -v` and `python3 -m unittest discover -s world-state -v` (world-state unchanged but still green).
4. Live smoke (`FACTOGENT_LIVE=1`) with Factorio + updated mod: observe → world-state select (when resources present) → mine → craft/place item-cost paths; record redacted output + byte sizes on the PR. Confirm `player_count > 0` coexistence at least by code inspection + a short manual note if a second client is available (do not block on a second client if unavailable — document the verify gap).
5. Update `docs/factorio-api.md`, `factorio-mcp/README.md`, `docs/architecture.md`, `player/instructions.md`, and the one-line world-state pointer. Scrub stale “#53 unresolved / place does not consume items” claims.
6. Open a `feat:` PR referencing #62. Different-agent review; consultant merges. **Do not implement in the planning session.**

## Done when

- [ ] Mod maintains a create-if-missing **agent character** (storage-backed); tools never drive a connected human’s character.
- [ ] `factorio-mcp` exposes `mine` and `craft`; `tools/list` is exactly `ping`, `get_state`, `observe`, `place`, `mine`, `craft`.
- [ ] `mine` only depletes a **real** resource entity at/near the given coordinates (mod hard gate); no resource creation; find-ore-before-mine path documented (`observe` → `world-state` → `mine`).
- [ ] `craft` is same-tick script craft from agent inventory with fixed short errors.
- [ ] `place` deducts the place-result item from the **agent** inventory (or `missing items`); v0 free-place limitation removed.
- [ ] Offline unit tests pass without Factorio; live smoke recorded on the PR when Factorio is available.
- [ ] Docs match (`docs/factorio-api.md` v0.3.0, MCP README, architecture, player instructions); #66 explicitly not swallowed.
- [ ] PR ≪ 500 lines net (or split A/B as above); conventional commits; references #62. Auditor **`Plan signoff: SIGNOFF`** precedes implementation.

## Follow-ups (deferred, name the Issues)

- **#66 — `fix: observe respects force charting`** — filter observe/resources to charted chunks (related FoW correctness; separate plan/PR).
- **#8 — mine-iron vertical slice** — compose observe → world-state → mine (and later craft/place) without new bridge primitives once #62 lands.
- **Optional later:** inventory-only MCP read tool; tick-accurate crafting queue; pathfinding / reach without teleport.

## Durable why (staged for PM backport)

Target ai-memory page: already filed as **`decisions/headless-character-actor.md`** (local). This plan stages git-side consequences only — no new decision page required unless implementor discovers a binding API choice (e.g. teleport-vs-reach) worth recording.

- **Decision:** #62 implements create-if-missing mod-spawned agent character + same-tick `mine`/`craft` + item-cost `place` on that character’s inventory; mine targets coordinates from observe/world-state and the mod refuses absent resources.
- **Why:** hand actions and Space Age flows need a character; human observers must not be hijacked; world-state already supplies typed ore targets so mine must not invent resources.
- **Consequences:** unlocks #8+ play-loop slices; #66 remains separate FoW work; force-bank-only stays rejected.

## Risks / open questions

- **PR size.** Character + mine + craft + place-cost can nudge past ~500 lines — use the A/B split in In scope rather than shipping a megadump.
- **Same-tick craft vs Factorio crafting queue.** Instant script craft is intentional for one-shot MCP calls; call it out in docs so auditors do not demand `begin_crafting` polling.
- **Teleport / reach.** Headless mine without pathfinding may teleport the agent character to the resource; document as v0 embodiment detail, not a navigation skill.
- **Ore / recipe map dependence.** Live smoke must tolerate maps with no nearby resources (assert error path + character ensure); when resources exist, assert deplete + inventory gain.
- **Stale docs citing #53.** `docs/factorio-api.md` still says actor unresolved — this PR must fix that (also related to closed audit nit #67).
- **#66 FoW cheat.** Until #66, `observe` can still return uncharted resources; mine could deplete god-view ore. Accept for this slice; do not expand scope — track on #66.
- **Observer live verify.** Full two-client smoke may be unavailable; code-level guarantee (never touch `connected_players` characters) is the merge bar; note any skipped live dual-client check on the PR.
