# Staging: headless character actor (PM → ai-memory)

**Target ai-memory path:** `decisions/headless-character-actor.md`  
**Source:** Issue [#62](https://github.com/s1rlon/factogent/issues/62); consultant mine redesign [#77](https://github.com/s1rlon/factogent/issues/77); implement PR [#76](https://github.com/s1rlon/factogent/pull/76) (open — hold merge until redesign).  
**Status:** staging for local/PM ingest (cloud-originated; do not tunnel ai-memory).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / PM detect–backport.

When a local/PM session can reach ai-memory MCP, create or **patch** `decisions/headless-character-actor.md` with the body below (H1 title included). Prefer patching over a second overlapping page. This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Headless character actor (player-like MCP hand actions)

**Decision:** Factorio MCP hand actions use a **mod-owned, visible `character` entity** (create-if-missing on force `player`) and Factorio **player-like** APIs — not force-bank-only inventory, not an invisible actor, and never hijacking a connected human observer’s character.

**Mine (binding, consultant 2026-12-09):**

1. **Time-gated on the MCP/mod side.** The model cannot hold down a button. `mine` runs for a **duration** (seconds or ticks), progressive **`mining_state`-style** mining — not one-shot loot / instant `mine_entity` deplete-as-done. Caller polls progress via **`get_state`** (capped mining snippet).
2. **Do not teleport** the agent character to the ore (or any target) for reach.
3. **Optional `move` param** with `x`,`y`: before mining, use **AAI move-character** logic (path / walking) to walk there, then mine **if in range**. Without `move`, mine only when already in range (else fixed short error).
4. **Visibility:** a human who joins the server on their own character must **see** the AI-controlled character acting in-world. Reinforce: real spawned `character` entity; **no** invisible / force-bank-only actor.

**Craft / place (unchanged intent):** `begin_crafting` (real time / ingredients / queue); `place` spends agent character inventory. Mine targets come from `observe` → `world-state` (real map entities only).

**Why:** Same limitations and affordances as a human player (reach, walk time, mining duration, yields, craft time, gear later). Headless servers have `player_count == 0`, so a connected agent `LuaPlayer` is not required while character `LuaControl` works. Observer coexistence requires a **visible** separate body so the consultant can watch the AI act. Rejected: teleport-for-reach, one-shot loot knobs / instant deplete-as-done as the primary mine UX, invisible force-bank actors.

**Consequences:**

- Multi-tick craft/mine need `get_state` polling (capped `agent.crafting_queue` / mining progress).
- Path / walking (AAI-style move-character) is **in scope for mine redesign** when optional `move` is set — not deferred forever behind teleport.
- [#76](https://github.com/s1rlon/factogent/pull/76) implements v0 teleport + `mine_entity` one-shot; **do not merge as the accepted mine design** — hold for redesign Issue [#77](https://github.com/s1rlon/factogent/issues/77) (or amend #76 before merge). Character / craft / item-cost place intent may still land once mine matches this binding.
- Unlocks [#8](https://github.com/s1rlon/factogent/issues/8)+ vertical slices; [#66](https://github.com/s1rlon/factogent/issues/66) fog/chart filter stays separate.
- Force-bank-only inventory, free place, same-tick invent-craft products, teleport reach, and invisible actors remain rejected.
