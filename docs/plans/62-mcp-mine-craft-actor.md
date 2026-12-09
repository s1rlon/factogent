# Plan: Factorio MCP mine/craft via real agent character

**GitHub issue:** #62
**Status:** done (merged [#76](https://github.com/s1rlon/factogent/pull/76); modularity follow-up [#84](https://github.com/s1rlon/factogent/pull/84))
**After merge (plan-time baseline):** #69 @ `11c465a` (world-state v0 + observe resources). Actor direction refined (former #53): **real character + player-like APIs**, not script cheats. Related: design [#77](https://github.com/s1rlon/factogent/issues/77); implement [#76](https://github.com/s1rlon/factogent/pull/76); staging [#78](https://github.com/s1rlon/factogent/pull/78). Out of scope then: #66.
**Plan amend (historical):** 2026-12-09 — mine/reach/move binding superseded prior text and SIGNOFF [#74](https://github.com/s1rlon/factogent/issues/74); re-SIGNOFF [#82](https://github.com/s1rlon/factogent/issues/82) then implement.

> Historical plan text below (pre-/during-implement). Do not treat “hold #76” / open checkboxes as current board state — #76 merged; #62 closed.

## Goal

Give the player **hand actions** that behave like a **real Factorio character**, not a fake inventory bot. The mod owns one **visible agent `character` entity** (create-if-missing, never the human observer). MCP tools **`mine`** and **`craft`** drive that character through **LuaControl / player-equivalent APIs** so yields, craft time, ingredient removal, and crafting queues match what a human player gets.

**Mine (consultant binding [#77](https://github.com/s1rlon/factogent/issues/77)):** time-gated for a **duration** (seconds/ticks) with progressive **`mining_state`-style** progress; the model **cannot** hold a button and must **poll `get_state`**. **No teleport** for reach. Optional **`move` `{x,y}`** walks via **AAI move-character** path/walk, then mines **if in range**. Mining targets a **real map entity** found via `observe` → `world-state` — never invent ore or choose an arbitrary loot count. **`place`** spends the matching item from that character’s inventory.

Done means: visible agent character exists; `mine` / `craft` use real character APIs (documented); no `amount=` loot knob; mine is duration + progressive (not one-shot deplete-as-done); no teleport; optional AAI `move` then mine-if-in-range; craft uses `begin_crafting`; find-ore-before-mine path is smokeable; outputs stay bounded; PR stays reviewably small (split if needed). **Shipped** via amended [#76](https://github.com/s1rlon/factogent/pull/76).

## Binding design (consultant)

| Do | Don’t |
|---|---|
| Real **visible** `character` entity with real main inventory (and later armor/equipment) | Force-bank-only, invisible, or parallel fake bags as the actor |
| `mine` → **time-gated** duration + progressive **`mining_state`-style**; game decides drops; poll via **`get_state`** | One-shot `mine_entity` deplete-as-done as the primary UX; caller picks how many ore/wood; manual `resource.amount` edit + `insert` |
| Optional `mine.move` `{x,y}` → **AAI move-character** path/walk, then mine **if in range** | **Teleport** the character to the ore (or any target) for reach |
| Without `move`, mine only when already in range (else fixed short error) | Silently warp into range |
| `craft` → `begin_crafting` (time, ingredients, dependency queue) | Same-tick invent products / skip craft time |
| Tools always target the **mod-managed agent** character | Hijack a connected human’s `LuaPlayer.character` |
| Headless OK with script-spawned character | Require a second always-connected agent game client unless an API gap forces it later |

**Why not a connected agent `LuaPlayer`?** Headless runs with `player_count == 0`; you cannot simulate a connected `LuaPlayer`. A mod-spawned **character entity** still exposes `LuaControl` (`mining_state`, `begin_crafting`, inventories). Keep agent ≠ observer when a human joins — and keep the agent **visible** so a joining human can watch it act.

## Relationship to open PRs

- **[#76](https://github.com/s1rlon/factogent/pull/76)** — APPROVED implement of the **pre-amend** plan (teleport-for-reach + preferred one-shot `mine_entity`). **Hold merge.** After this amended plan gets auditor **re-SIGNOFF**, prefer **amending #76** on its branch to match this binding; else open a redesign PR and leave #76 closed/superseded. Craft / create-if-missing visible character / item-cost place intent still stands.
- **[#78](https://github.com/s1rlon/factogent/pull/78)** — staging `docs/staging-headless-character-actor.md` + `memory.md` link for PM → `decisions/headless-character-actor.md`. Coordinate / rebase if both land near the same time; do not duplicate the staging body in this plan PR.
- **[#74](https://github.com/s1rlon/factogent/issues/74)** — prior plan **SIGNOFF** is **invalidated** for implement by this material mine/reach/move change. Auditor must re-check `main` + this amended plan.

## In scope

- **`factorio-api/mod/factogent-api/control.lua`** — agent character + player-like hand actions (mod **0.3.0**):
  - **Agent character (create-if-missing):** resolve one mod-managed **visible** `character` for force `player` (default), stored in Factorio 2.x `storage` (unit number / surface + position recovery). Spawn near map origin (or last known position) when missing. **Never** assign `game.players[n].character` or drive a connected player’s body. **Never** hide the entity / use an invisible stand-in. Log create/recover with tick + unit number (no payload dumps).
  - **Coexistence / visibility:** when `#game.connected_players > 0`, tools still target only the agent character; a human joining on their own character **must see** the AI character acting in-world.
  - **`mine(args)`** — time-gated player-equivalent mine/chop of **one** real target.
    - **Args:** mine target `x`, `y` (required); optional `name` (entity/resource prototype filter); optional `surface`; optional **`move` `{x,y}`**; optional **duration** (seconds or ticks — pick one unit, document it, clamp small). **No `amount` / yield-count argument.**
    - **Reach:** if optional `move` is set, run **AAI move-character**-style path/walk to that point **before** mining (do **not** teleport). Then mine only **if in range**. If `move` omitted and target out of range → `{ok=false, error=…}` (e.g. `"out of range"`). Path blocked / unreachable → fixed short error (no warp).
    - **Mine execution:** start / drive progressive **`mining_state`-style** mining for the requested **duration** (or until the entity is gone / cannot continue). Return promptly with a bounded in-progress or completed status — **do not** block RCON for the full duration; **do not** treat instant one-shot deplete as done. Caller polls **`get_state`** for capped mining progress. Game decides drops; **never** invent loot; **never** create resource entities; **never** set `entity.amount` by hand.
    - Mod finds a real mineable entity at/near the mine target (small radius, e.g. ≤ 1 tile); missing / mismatch → `{ok=false, error="no resource"}` (or `"cannot mine"`). Refuse when the character cannot mine / inventory cannot hold (fixed short errors).
  - **`craft(args)`** — real crafting queue. Args: `recipe` (required), optional `count` (how many crafts to **queue**, default 1, clamped small e.g. ≤ 50 — queue depth, not “spawn N free items”). Call `character.begin_crafting{ recipe=…, count=… }` (or equivalent). Ingredients leave inventory and crafts take **game time** / queue deps as Factorio does. Return `{ok=true, recipe, queued, …}` and/or bounded queue/inventory snapshot; map failures to fixed short errors (`missing ingredients`, `unknown recipe`, …). **Do not** same-tick insert products.
  - **Status surface:** extend **`get_state`** with a **capped** craft-queue / **mining-progress** snippet (`mining_state`-style) so the player can poll while craft/mine runs across ticks. Keep payloads tiny. Mine/craft action results may echo a short status but **polling SoT is `get_state`**.
  - **`place` item cost:** require the place-result item in the **agent character** inventory, remove it, then place (or fail `missing items`). Prefer character-consistent placement checks; keep `can_place_entity` / unknown-entity errors. Drop the v0 free-place limitation.
  - Reuse `{ok,…}` / `pcall` / arg-table conventions. Bump `info.json` **0.2.1 → 0.3.0**.
- **`factorio-mcp/server.py`** — expose `mine` / `craft` (no new transport):
  - Real `inputSchema` including optional `move` / duration fields on `mine`; neither tool is `readOnlyHint`. Route via existing arg remote helpers + injection guards.
  - `tools/list`: `ping`, `get_state`, `observe`, `place`, `mine`, `craft`.
  - Update server version / instructions. Keep #11/#45 leak guarantees.
- **Find-ore-before-mine:** player calls `observe` → `world-state` → `nearest_resource` / `richest_resource` → optional `mine` with `move` near the patch → `mine` duration + `get_state` poll. Mod hard-gates on a real entity + range. No auto-find-and-mine convenience tool in this slice.
- **Tests:** offline schemas/errors/injection (including reject teleport assumptions / out-of-range without `move`); `FACTOGENT_LIVE=1`: ensure **visible** character; observe → world-state → optional walk via `move` → time-gated `mine` → inventory matches **vanilla-like** progressive gain (not a caller-chosen count; not one-shot deplete-as-done); `get_state` shows mining progress; `craft` queues and consumes ingredients; `place` fails without item then succeeds after craft. Map-tolerant when no nearby resources. Note dual-client visibility check when feasible.
- **Docs:** `docs/factorio-api.md` v0.3.0; `factorio-mcp/README.md`; `docs/architecture.md` (time-gated mine, no teleport, optional AAI move, visible observer coexistence); `player/instructions.md` (poll `get_state`; optional `move`); scrub stale “#53 unresolved” / free-place / “same-tick craft” / “v0 may teleport” / prefer-`mine_entity`-one-shot claims; one-line world-state pointer; point durable *why* at staging [#78](https://github.com/s1rlon/factogent/pull/78) / [#77](https://github.com/s1rlon/factogent/issues/77).
- **Size:** target ≪ 500 lines. If over: **(A)** character + time-gated `mine` + optional AAI `move` + get_state mining snippet + docs; **(B)** `craft` + item-cost `place` + queue snippet. Prefer amending open [#76](https://github.com/s1rlon/factogent/pull/76) over a second full stack dump.

## Out of scope

- **#66** observe chart / fog filter (separate).
- **Teleport-for-reach** (rejected; not a v0 shortcut).
- **One-shot `mine_entity` deplete-as-done** as the accepted mine UX (rejected by [#77](https://github.com/s1rlon/factogent/issues/77)).
- **Dedicated always-on agent game client / connected agent `LuaPlayer`** — only reopen if character LuaControl proves insufficient.
- **Armor / equipment UI tools** — character has the slots; dedicated MCP for armor can wait; do not fake a second inventory model.
- **Force-bank-only inventory**, free `create_entity`, free item injection as the actor model.
- **Auto-explore / multi-box ore search**; **#8** vertical slice; cloud MCP / ai-memory tunnels.
- **Full AAI vehicle / zone stack** beyond what `mine` needs for optional character path/walk to `{x,y}`.

## Steps

1. Branch from `main` (or continue amending [#76](https://github.com/s1rlon/factogent/pull/76) after re-SIGNOFF). Character ensure/recover as a **visible** entity; implement **time-gated** `mine` via progressive **`mining_state`-style** APIs (duration arg; no amount knob; no manual resource edits; **no teleport**); optional **`move`** via AAI move-character path/walk then mine-if-in-range; bump mod to `0.3.0`.
2. Cap mining progress on **`get_state`**. Implement `craft` via `begin_crafting`; add capped craft queue on `get_state`. Then item-cost `place`.
3. MCP tools + schemas (including `move` / duration) + offline tests; keep world-state tests green.
4. Live smoke: observe → world-state → optional `move` → duration `mine` + `get_state` poll; craft queue + ingredient removal; place item-cost; note observer **visibility** (dual-client when available). Record redacted output.
5. Docs + scrub #53 / free-place / instant-craft / teleport / one-shot-mine language. Align with staging [#78](https://github.com/s1rlon/factogent/pull/78). Open/update `feat:` PR referencing #62 + #77. Do not implement in the planning session. Do not merge #76 while out of date.

## Done when

- [ ] Mod maintains create-if-missing **visible agent character**; never drives a connected human’s character; joining human can see the AI character.
- [ ] `mine` / `craft` exposed; `tools/list` is exactly `ping`, `get_state`, `observe`, `place`, `mine`, `craft`.
- [ ] `mine` is **time-gated** (duration) with progressive **`mining_state`-style** progress; **no** yield-count argument; **no teleport**; poll via **`get_state`**.
- [ ] Optional `mine.move` `{x,y}` walks via **AAI move-character** then mines **if in range**; out-of-range without `move` fails cleanly.
- [ ] `craft` uses **`begin_crafting`** (real time / ingredients / queue), not same-tick product insert.
- [ ] `place` deducts from agent character inventory; v0 free-place gone.
- [ ] Offline tests pass; live smoke recorded when Factorio is available.
- [ ] Docs match; #66 not swallowed; PR ≪ 500 or split A/B; **[#76](https://github.com/s1rlon/factogent/pull/76) not merged** until this binding is met; auditor **re-SIGNOFF** on this amended plan before implement resumes.

## Follow-ups

- **#66** — observe chart filter.
- **#8** — mine-iron vertical slice composing these tools.
- Optional later: inventory-only read tool; armor/equipment MCP; richer navigation beyond mine’s optional `move`; agent `LuaPlayer` only if forced by API gaps.

## Durable why (staged for PM backport)

Patch ai-memory **`decisions/headless-character-actor.md`** via staging from [#78](https://github.com/s1rlon/factogent/pull/78) (`docs/staging-headless-character-actor.md` + `memory.md` link) when that PR lands (or equivalent):

- **Decision:** #62 uses a mod-owned **visible** character entity and Factorio character APIs for mine/craft; **mine** is duration + `mining_state`-style with `get_state` poll; **no teleport**; optional AAI `move` then mine-if-in-range; place spends that inventory; mine targets observe/world-state coordinates.
- **Why:** same limitations and affordances as a player (reach, walk time, mining duration, yields, craft time, gear later); headless + separate human observer who can **see** the AI act.
- **Consequences:** multi-tick craft/mine need get_state polling; AAI-style walk is in scope when `move` is set; unlocks #8+; #66 remains separate; force-bank / instant craft / teleport reach / one-shot deplete-as-done / invisible actors rejected; hold [#76](https://github.com/s1rlon/factogent/pull/76) until redesign.

## Risks / open questions

- **`mining_state` duration unit.** Seconds vs ticks — pick one, clamp, document; keep RCON non-blocking.
- **AAI move-character dependency.** Confirm how much of AAI Programmable Vehicles / movers must ship with the mod pack vs a minimal in-mod path/walk port of that logic. Prefer smallest surface that walks a character to `{x,y}` without teleport; document the choice in the PR.
- **Multi-tick craft/mine.** Player/MCP must poll `get_state`; keep status capped. Do not block the RCON call for full duration.
- **Amending #76 vs new PR.** Prefer amend-in-place after re-SIGNOFF to avoid two competing implement stacks; PM/consultant choose if #76 is too far from this binding.
- **PR size.** Use A/B split rather than a megadump if walk + mine + craft + place blow the budget.
- **#66 FoW.** Until #66, observe can still peek uncharted; accept for this slice.
- **Observer live verify.** Code must never touch connected players’ characters; dual-client smoke optional but visibility is a **done-when**, not a soft note.
