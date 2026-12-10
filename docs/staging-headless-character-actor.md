# Staging: headless character actor (PM → ai-memory)

**Target ai-memory path:** `decisions/headless-character-actor.md`  
**Source:** Issue [#62](https://github.com/s1rlon/factogent/issues/62); consultant mine redesign [#77](https://github.com/s1rlon/factogent/issues/77); implement [#76](https://github.com/s1rlon/factogent/pull/76) (**merged**, binding met after re-SIGNOFF [#82](https://github.com/s1rlon/factogent/issues/82)); standalone move amend [#89](https://github.com/s1rlon/factogent/issues/89) (plan SIGNOFF [#91](https://github.com/s1rlon/factogent/issues/91)).  
**Status:** staging for local/PM ingest (cloud-originated; do not tunnel ai-memory). Code shipped; memory page still pending local ingest.  
**Procedures:** [`memory.md`](memory.md) § Harnesses / PM detect–backport.

When a local/PM session can reach ai-memory MCP, create or **patch** `decisions/headless-character-actor.md` with the body below (H1 title included). Prefer patching over a second overlapping page. This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Headless character actor (player-like MCP hand actions)

**Decision:** Factorio MCP hand actions use a **mod-owned, visible `character` entity** (create-if-missing on force `player`) and Factorio **player-like** APIs — not force-bank-only inventory, not an invisible actor, and never hijacking a connected human observer’s character. Character locomotion is a **first-class Factorio MCP tool** `move`, not only an optional field on `mine`.

**Mine (binding, consultant 2026-12-09):**

1. **Time-gated on the MCP/mod side.** The model cannot hold down a button. `mine` runs for a **duration** (seconds or ticks), progressive **`mining_state`-style** mining — not one-shot loot / instant `mine_entity` deplete-as-done. Caller polls progress via **`get_state`** (capped mining snippet).
2. **Do not teleport** the agent character to the ore (or any target) for reach.
3. **Optional nested `move` param** with `x`,`y`: before mining, use **AAI move-character** logic (path / walking) to walk there, then mine **if in range**. Without nested `move`, mine only when already in range (else fixed short error). Durable UX: call standalone MCP **`move`**, then `mine` when in range; nested `mine.move` is a compatibility shim over shared walk.
4. **Visibility:** a human who joins the server on their own character must **see** the AI-controlled character acting in-world. Reinforce: real spawned `character` entity; **no** invisible / force-bank-only actor.

**Move (amend, consultant 2026-12-09 / #89):** first-class MCP/mod `move` for explore and positioning; verify via **`get_state.agent.position`**; compose with `place`/`mine`; one shared path/walk implementation.

**Craft / place (unchanged intent):** `begin_crafting` (real time / ingredients / queue); `place` spends agent character inventory (compose `move` then `place`). Mine targets come from `observe` → `world-state` (real map entities only).

**Why:** Same limitations and affordances as a human player (reach, walk time, mining duration, yields, craft time, gear later). Exploration and many hand actions need walk without mining; one path/walk should be reused. Observer coexistence requires a **visible** separate body so the consultant can watch the AI act. Rejected: teleport-for-reach, one-shot loot knobs / instant deplete-as-done as the primary mine UX, invisible force-bank actors.

**Map identity (restored, [#340](https://github.com/s1rlon/factogent/issues/340) / [#341](https://github.com/s1rlon/factogent/issues/341)):** a connected agent `LuaPlayer` is **not** required. Actor SoT returns to the **orphan mod-owned `character`**; optional map marker is a chart tag named **Clanker** — see [`staging-clanker-orphan-chart-tag.md`](staging-clanker-orphan-chart-tag.md). The short-lived connected-Clanker SoT ([#133](https://github.com/s1rlon/factogent/issues/133)/[`staging-clanker-connected-player.md`](staging-clanker-connected-player.md)) is **superseded**. Player-like hand APIs (`move` / time-gated `mine` / `craft` / inventory) remain.

**Consequences:**

- Multi-tick craft/mine/move need `get_state` polling (`agent.position`, capped `agent.crafting_queue` / mining / moving progress).
- `tools/list` includes standalone `move`; nested `mine.move` remains a shim over shared walk.
- [#76](https://github.com/s1rlon/factogent/pull/76) shipped time-gated `mining_state` + optional in-mod path/walk nested `move` (no teleport; no AAI mod dependency). [#89] promotes walk to first-class MCP `move`. Prior teleport + one-shot `mine_entity` UX remains rejected.
- Unlocks [#8](https://github.com/s1rlon/factogent/issues/8)+ vertical slices; [#66](https://github.com/s1rlon/factogent/issues/66) fog/chart filter stays separate.
- Force-bank-only inventory, free place, same-tick invent-craft products, teleport reach, and invisible actors remain rejected.
