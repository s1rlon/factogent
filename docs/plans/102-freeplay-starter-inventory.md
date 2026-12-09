# Plan: Freeplay starter inventory on AI character create

**GitHub issue:** [#102](https://github.com/s1rlon/factogent/issues/102)
**After merge:** [#98](https://github.com/s1rlon/factogent/pull/98) @ `eac771f` (join-watch demos); hygiene [#101](https://github.com/s1rlon/factogent/pull/101) @ `cebb397` on `main`. Character actor already on tree ([#76](https://github.com/s1rlon/factogent/pull/76) / [#62](https://github.com/s1rlon/factogent/issues/62)). **Precedes** [#10](https://github.com/s1rlon/factogent/issues/10) burner path skills.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

On **first create** of the mod-owned AI character only, grant the **same starter inventory as vanilla freeplay** so `place` can spend `burner-mining-drill` / `stone-furnace` without a prior craft/mine loop. Inventory must ride the existing character entity across save/restart (re-find via `storage.agent_character_unit_number`); the mod must **not** wipe or re-grant on load / ensure-after-find.

Done means: create-time grant matches freeplay names/counts (or live freeplay remote when present); healthy load leaves inventory unchanged; docs and offline/live coverage state create-only; feature PR stays reviewably small. **Agents do not merge.**

## Persistence (already on `main` — do not redesign)

| Mechanism | Behavior |
|---|---|
| `storage.agent_character_unit_number` | Set once in `agent.ensure_agent_character` when `create_entity` succeeds ([`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua)); initialized in `on_init` ([`control.lua`](../../factorio-api/mod/factogent-api/control.lua)) |
| `agent.find_agent_character` | Lookup by stored `unit_number` (+ surface); returns live entity or `nil` — **never** spawns |
| `agent.ensure_agent_character` | Returns existing if found; **only** `create_entity` when missing |
| Factorio save | Character entity + inventories are map-persisted; mod `storage` is save-persisted |

**Implication:** save → load re-finds the same character; inventory survives. Re-grant must run **only** on the create path, not on every `ensure` after find.

**Stale `unit_number` edge case:** if `find` returns `nil` (entity gone) and `ensure` spawns a **new** character, treat that as create and grant once. Do **not** double-grant on healthy load where `find` succeeds.

## Target inventory

Match vanilla freeplay `created_items` (same names/counts humans get on player create):

| Item | Count |
|---|---|
| `iron-plate` | 8 |
| `wood` | 1 |
| `pistol` | 1 |
| `firearm-magazine` | 10 |
| `burner-mining-drill` | 1 |
| `stone-furnace` | 1 |

Prefer `remote.call("freeplay", "get_created_items")` (pcall / interface present) when freeplay is loaded; use the table above as **fallback** when freeplay is absent (headless / custom scenarios). Insert into correct character inventories (main vs gun/ammo) in the spirit of freeplay `util.insert_safe` — **not** force-bank dumps. Prefer `character.insert` / inventory-typed inserts; never invent a parallel inventory store.

**Consultant binding (pistol):** after grant, the **`pistol` must be equipped in the character weapon/gun slot** (`defines.inventory.character_guns` / equivalent), not left only in main inventory. Magazines belong in ammo inventory as freeplay does. Leaving the pistol solely in main fails Done when.

## In scope

- **`factorio-api/mod/factogent-api/agent.lua`** (primary): after successful `create_entity` in `ensure_agent_character` only, resolve created-items (freeplay remote → fallback table) and insert safely; **equip `pistol` into the weapon/gun slot** (not main-only). Keep find / ensure-after-find paths grant-free. Small helper OK in `agent.lua` or a tiny sibling module if it keeps `agent.lua` readable — do not grow `control.lua` / `server.py`.
- **Mod version:** bump `factorio-api/mod/factogent-api/info.json` **0.3.2 → 0.3.3** (create-time grant is a shipped mod behavior change).
- **Docs:** `docs/factorio-api.md` (Remote API / agent notes **v0.3.3**), `factorio-mcp/README.md`, and `player/instructions.md` as needed — state create-time freeplay-equivalent grant + persistence (no re-grant on load). Point at [#102](https://github.com/s1rlon/factogent/issues/102); do not claim burner skills ([#10](https://github.com/s1rlon/factogent/issues/10)) are done.
- **Tests:**
  - **Offline:** thin coverage that documents / guards the create-only contract where practical (e.g. extend live-script expectations or a small pure helper test if item-table resolution is extracted to Python — prefer not inventing a Lua test harness). At minimum, update any live/offline assumption that `place` of `stone-furnace` always fails `missing items` on a fresh character ([`factorio-mcp/test_live.py`](../../factorio-mcp/test_live.py) `test_place_requires_items` today assumes empty inventory).
  - **Live (`FACTOGENT_LIVE=1`):** after first ensure (via `move` / `mine` / `place` / `craft`), `get_state.agent.inventory` shows starters (at least burner + furnace + iron-plate); **pistol is in the gun/weapon slot** (live assertion via mod/RCON inventory inspect or documented check — main-inventory-only summary may omit it); a second ensure-after-find does **not** increase those counts; after spending one starter via `place`, reload/re-ensure must not restore the spent item. Map-tolerant. Never Cloud Factorio MCP / private RCON leak.
- **Why one reviewable PR:** one mod grant path + `info.json` bump + docs + test tweaks. Expected **≪ 250 lines net**; no new MCP tools; no persistence redesign.

## Out of scope

- Burner drill / furnace / fuel / plate **skills** ([#10](https://github.com/s1rlon/factogent/issues/10)) — this slice only unblocks them.
- Changing character persistence keys or inventing a parallel inventory / force-bank actor.
- Free `place` or skipping item cost.
- Re-grant on every `get_state`, every tool call, or every save load.
- Join-and-watch **build** demo gate (file later when place/build milestone wants observer packaging; #93 pattern already exists).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add create-only grant in `agent.ensure_agent_character` (post-`create_entity`): freeplay remote when present, else fallback table; insert_safe spirit into character inventories; **equip `pistol` in the weapon/gun slot**; put magazines in ammo; log create + grant at info level (tick + unit; no item dump spam).
3. Bump `info.json` **0.3.2 → 0.3.3**.
4. Confirm find / ensure-after-find paths unchanged (no wipe, no second grant). Stale-unit recreate = one grant (including pistol equip).
5. Update docs (`docs/factorio-api.md` Remote API / agent notes to **v0.3.3**, MCP README, player instructions as needed) — state pistol is equipped on create.
6. Fix/extend live (and any offline) tests for create grant + gun-slot pistol + no re-grant; adjust `test_place_requires_items` so “missing items” still proves item-cost place (e.g. place an entity **not** in the starter set, or deplete then place).
7. Open a small `feat:` PR referencing #102. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] On **first** `ensure_agent_character` create only: insert freeplay-equivalent starters (table above / freeplay remote when present).
- [ ] **`pistol` is equipped in the character weapon/gun slot** (not left only in main inventory); magazines in ammo inventory.
- [ ] `info.json` is **0.3.3**; `docs/factorio-api.md` Remote API / agent notes say **v0.3.3**.
- [ ] Save → load / restart: character re-found via `storage.agent_character_unit_number`; inventory **unchanged** (no wipe, no second freeplay dump); gun-slot pistol survives load.
- [ ] Stale-unit recreate grants once (including pistol equip); healthy ensure-after-find never re-grants.
- [ ] `get_state.agent.inventory` shows starters after first create; `place` can spend `burner-mining-drill` / `stone-furnace` without prior craft.
- [ ] Docs state create-time grant + pistol equip + persistence; #10 explicitly still open.
- [ ] Offline/live coverage for create grant + gun-slot pistol + no re-grant; no Cloud Factorio MCP / RCON leak; feature PR ≪ 500 lines net (target ≪ 250); conventional commits; agents do not merge.

## Follow-ups

- [#10](https://github.com/s1rlon/factogent/issues/10) — burner path skills (next play-loop step after starters exist).
- Optional later: join-and-watch **place/build** demo Issue using the #93 pattern once place with starters is routine.

## Durable why (staged for PM backport)

- **Decision:** Grant vanilla freeplay-equivalent starter items **only when the mod creates** the AI character entity, and **equip the pistol in the weapon/gun slot** (consultant). Persistence remains the character entity + `storage.agent_character_unit_number` already on `main`. Prefer live freeplay `get_created_items` when available; fallback to the known freeplay table. Do not re-grant on load or ensure-after-find.
- **Why:** Bare create blocks the natural burner/furnace first place (`missing items`), which gates [#10](https://github.com/s1rlon/factogent/issues/10). Matching freeplay keeps the AI on the same early-game footing as a human — including a ready weapon — without inventing a second inventory model or free place.
- **Consequences:** Live tests that assumed an empty fresh character must be updated; implementor must assert gun-slot equip (main-inventory insert alone is insufficient); burner skills stay a separate Issue; create-only grant is the contract auditors/reviewers check.

## Risks / open questions

- **`test_place_requires_items`:** today expects `stone-furnace` place → `missing items` on a fresh world; after this slice that item is in starters — rewrite the assertion target.
- **Gun-slot equip API:** `character.insert` alone may leave the pistol in main — Done when requires an explicit gun-inventory put / equip step; live smoke must prove the weapon slot, not only main summary.
- **Freeplay remote absent:** headless default may lack freeplay interface — fallback table is required, not optional.
- **Issue Status `Todo`:** label `active-plan` on #102 (sole). Cloud/project tokens often lack Status write — **PM/consultant** set Status to `Todo` if needed.
- **Ordering vs #10:** #102 precedes #10; do not smuggle burner skills into this PR.
