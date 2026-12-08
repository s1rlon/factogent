# Plan: Factorio MCP mine/craft via real agent character

**GitHub issue:** #62
**After merge:** #69 @ `11c465a` (world-state v0 + observe resources). Actor direction refined (former #53): **real character + player-like APIs**, not script cheats. Related (out of scope): #66.
**Status:** awaiting-audit

## Goal

Give the player **hand actions** that behave like a **real Factorio character**, not a fake inventory bot. The mod owns one **agent `character` entity** (create-if-missing, never the human observer). MCP tools **`mine`** and **`craft`** drive that character through **LuaControl / player-equivalent APIs** so yields, craft time, ingredient removal, and crafting queues match what a human player gets. Mining must target a **real map entity** first found via `observe` → `world-state` — never invent ore or choose an arbitrary loot count. **`place`** spends the matching item from that character’s inventory.

Done means: agent character exists; `mine` / `craft` use real character APIs (documented); no `amount=` loot knob; craft uses `begin_crafting` (real time / queue / ingredients); find-ore-before-mine path is smokeable; outputs stay bounded; PR stays reviewably small (split if needed).

## Binding design (consultant)

| Do | Don’t |
|---|---|
| Real `character` entity with real main inventory (and later armor/equipment) | Force-bank-only or parallel fake bags as the actor |
| `mine` / chop → character mine APIs (`mine_entity` and/or `mining_state`); game decides drop | Caller picks how many ore/wood; manual `resource.amount` edit + `insert` |
| `craft` → `begin_crafting` (time, ingredients, dependency queue) | Same-tick invent products / skip craft time |
| Tools always target the **mod-managed agent** character | Hijack a connected human’s `LuaPlayer.character` |
| Headless OK with script-spawned character | Require a second always-connected agent game client unless an API gap forces it later |

**Why not a connected agent `LuaPlayer`?** Headless runs with `player_count == 0`; you cannot simulate a connected `LuaPlayer`. A mod-spawned **character entity** still exposes `LuaControl` (`mine_entity`, `begin_crafting`, inventories). Keep agent ≠ observer when a human joins.

## In scope

- **`factorio-api/mod/factogent-api/control.lua`** — agent character + player-like hand actions (mod **0.3.0**):
  - **Agent character (create-if-missing):** resolve one mod-managed `character` for force `player` (default), stored in Factorio 2.x `storage` (unit number / surface + position recovery). Spawn near map origin (or last known position) when missing. **Never** assign `game.players[n].character` or drive a connected player’s body. Log create/recover with tick + unit number (no payload dumps).
  - **Coexistence:** when `#game.connected_players > 0`, tools still target only the agent character.
  - **`mine(args)`** — player-equivalent mine/chop of **one** real target. Args: `x`, `y` (required), optional `name` (entity/resource prototype filter), optional `surface`. **No `amount` argument.** Mod finds a real mineable entity at/near that position (small radius, e.g. ≤ 1 tile); missing / mismatch → `{ok=false, error="no resource"}` (or `"cannot mine"`). On success call the character API that matches vanilla mining (prefer `character.mine_entity(entity)` so drops/events match a player mine; if progressive `mining_state` is required for correct ore/tree behavior on this Factorio version, start mining and return a bounded in-progress status — do **not** invent loot). Return a compact `{ok=true, name, position, …}` plus a **capped** inventory summary. Refuse when the character cannot mine / inventory cannot hold (fixed short errors). **Never** create resource entities; **never** set `entity.amount` by hand.
  - **`craft(args)`** — real crafting queue. Args: `recipe` (required), optional `count` (how many crafts to **queue**, default 1, clamped small e.g. ≤ 50 — this is queue depth, not “spawn N free items”). Call `character.begin_crafting{ recipe=…, count=… }` (or equivalent). Ingredients leave inventory and crafts take **game time** / queue deps as Factorio does. Return `{ok=true, recipe, queued, …}` and/or bounded queue/inventory snapshot; map failures to fixed short errors (`missing ingredients`, `unknown recipe`, …). **Do not** same-tick insert products.
  - **Status surface (minimal):** extend `get_state` (or mine/craft results) with a **capped** craft-queue / mining-progress snippet so the player can poll while craft/mine runs across ticks. Keep payloads tiny.
  - **`place` item cost:** require the place-result item in the **agent character** inventory, remove it, then place (or fail `missing items`). Prefer character-consistent placement checks; keep `can_place_entity` / unknown-entity errors. Drop the v0 free-place limitation.
  - Reuse `{ok,…}` / `pcall` / arg-table conventions. Bump `info.json` **0.2.1 → 0.3.0**.
- **`factorio-mcp/server.py`** — expose `mine` / `craft` (no new transport):
  - Real `inputSchema`; neither is `readOnlyHint`. Route via existing arg remote helpers + injection guards.
  - `tools/list`: `ping`, `get_state`, `observe`, `place`, `mine`, `craft`.
  - Update server version / instructions. Keep #11/#45 leak guarantees.
- **Find-ore-before-mine:** player calls `observe` → `world-state` → `nearest_resource` / `richest_resource` → `mine` with those coordinates. Mod hard-gates on a real entity. No auto-find-and-mine convenience tool in this slice.
- **Tests:** offline schemas/errors/injection; `FACTOGENT_LIVE=1`: ensure character; observe → world-state → `mine` real target → inventory matches **vanilla-like** gain (not a caller-chosen count); `craft` queues and consumes ingredients (assert queue / missing-ingredients / later completion via get_state or wait); `place` fails without item then succeeds after craft. Map-tolerant when no nearby resources.
- **Docs:** `docs/factorio-api.md` v0.3.0; `factorio-mcp/README.md`; `docs/architecture.md` (player-like character APIs + observer coexistence); `player/instructions.md`; scrub stale “#53 unresolved” / free-place / “same-tick craft” claims; one-line world-state pointer.
- **Size:** target ≪ 500 lines. If over: **(A)** character + `mine` + get_state mining snippet + docs; **(B)** `craft` + item-cost `place` + queue snippet.

## Out of scope

- **#66** observe chart / fog filter (separate).
- **Pathfinding / walking / reach** — v0 may move the character to the target tile for mine range; no navigation skill stack.
- **Dedicated always-on agent game client / connected agent `LuaPlayer`** — only reopen if character LuaControl proves insufficient.
- **Armor / equipment UI tools** — character has the slots; dedicated MCP for armor can wait; do not fake a second inventory model.
- **Force-bank-only inventory**, free `create_entity`, free item injection as the actor model.
- **Auto-explore / multi-box ore search**; **#8** vertical slice; cloud MCP / ai-memory tunnels.

## Steps

1. Branch from `main`. Character ensure/recover; implement `mine` via character mine APIs (no amount knob; no manual resource edits); bump mod to `0.3.0`.
2. Implement `craft` via `begin_crafting`; add capped queue/progress on `get_state` (or action results). Then item-cost `place`.
3. MCP tools + offline tests; keep world-state tests green.
4. Live smoke: observe → world-state → mine; craft queue + ingredient removal; place item-cost. Record redacted output. Note any dual-client observer check gap.
5. Docs + scrub #53 / free-place / instant-craft language. Open `feat:` PR referencing #62. Do not implement in the planning session.

## Done when

- [ ] Mod maintains create-if-missing **agent character**; never drives a connected human’s character.
- [ ] `mine` / `craft` exposed; `tools/list` is exactly `ping`, `get_state`, `observe`, `place`, `mine`, `craft`.
- [ ] `mine` has **no yield-count argument**; depletes/mines only a real entity via character APIs; find-ore-before-mine documented.
- [ ] `craft` uses **`begin_crafting`** (real time / ingredients / queue), not same-tick product insert.
- [ ] `place` deducts from agent character inventory; v0 free-place gone.
- [ ] Offline tests pass; live smoke recorded when Factorio is available.
- [ ] Docs match; #66 not swallowed; PR ≪ 500 or split A/B; auditor **`SIGNOFF`** before implement.

## Follow-ups

- **#66** — observe chart filter.
- **#8** — mine-iron vertical slice composing these tools.
- Optional later: inventory-only read tool; armor/equipment MCP; pathfinding/reach without teleport; agent `LuaPlayer` only if forced by API gaps.

## Durable why (staged for PM backport)

Update ai-memory **`decisions/headless-character-actor.md`**: real mod-spawned character + **player-like** `mine_entity` / `begin_crafting` / inventories — not script loot cheats.

- **Decision:** #62 uses a mod-owned character entity and Factorio character APIs for mine/craft; place spends that inventory; mine targets observe/world-state coordinates.
- **Why:** same limitations and affordances as a player (yields, craft time, gear later); headless + separate human observer.
- **Consequences:** multi-tick craft/mine may need get_state polling; unlocks #8+; #66 remains separate; force-bank / instant craft rejected.

## Risks / open questions

- **`mine_entity` vs `mining_state`.** Implementor must verify on installed Factorio which call matches vanilla ore/tree behavior (one dig vs progressive). Prefer the API that yields player-equivalent results; document the choice in the PR.
- **Multi-tick craft.** Player/MCP must poll; keep status capped. Do not block the RCON call for full craft duration.
- **Reach / teleport.** Document v0 movement-to-target if needed for mine range.
- **PR size.** Use A/B split rather than a megadump.
- **#66 FoW.** Until #66, observe can still peek uncharted; accept for this slice.
- **Observer live verify.** Code must never touch connected players’ characters; dual-client smoke optional note on PR.
