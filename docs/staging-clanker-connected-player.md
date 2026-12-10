# Staging: connected player Clanker (PM → ai-memory)

**SUPERSEDED (product SoT):** consultant decision [#340](https://github.com/s1rlon/factogent/issues/340) (2026-12-10 evening) drops connected-player Clanker — ops cost too high. Replacement: [`staging-clanker-orphan-chart-tag.md`](staging-clanker-orphan-chart-tag.md) / plan [#341](https://github.com/s1rlon/factogent/issues/341). Keep this file as historical staging for the short-lived #133/#324 SoT; PM ingest should mark `decisions/clanker-connected-player.md` superseded.

**Target ai-memory path:** `decisions/clanker-connected-player.md` (and patch `decisions/headless-character-actor.md` to point here / mark superseded on the LuaPlayer deferral).  
**Source:** Issue [#133](https://github.com/s1rlon/factogent/issues/133); consultant pick 2026-12-10 (real connected player **Clanker**, not chart_tag/rendering); plan [`plans/133-clanker-connected-player.md`](plans/133-clanker-connected-player.md).  
**Status:** **superseded** for product SoT by [#340](https://github.com/s1rlon/factogent/issues/340) / [`staging-clanker-orphan-chart-tag.md`](staging-clanker-orphan-chart-tag.md) / implement [#341](https://github.com/s1rlon/factogent/issues/341). Historical ship [#324](https://github.com/s1rlon/factogent/pull/324) actor SoT is reverted.  
**Procedures:** [`memory.md`](memory.md) § Harnesses / PM detect–backport.

When a local/PM session can reach ai-memory MCP, create or **patch** the decision page(s) with the body below (H1 title included). Prefer patching the old headless-actor page’s “LuaPlayer not required” claim over leaving two contradictory pages.

---

# Connected player Clanker (map-visible AI actor)

**Decision:** The AI’s embodiment is a **real connected multiplayer `LuaPlayer` named exactly `Clanker`**. Join-and-watch humans see Clanker on the map/minimap via vanilla **`show_on_map`** / player name — the same affordance as another human. Mod tools drive **only** Clanker’s character. Chart tags, rendering chart text, and orphan `create_entity{name="character"}` are **not** the product path for map identity.

**Why:** Factorio 2.1 cannot create or rename players from Lua (`LuaPlayer.name` is read-only; no `game.create_player`). Orphan characters therefore cannot appear as a named player on the map. Consultant required “same as a human,” which means a client must join with username **Clanker**.

**Consequences:**

- Ops must run a **full Factorio client** (not the headless server binary) with isolated write-data and `service-username: Clanker`, `--mp-connect` to the headless server, same mod version.
- World-ready bootstrap must **not** spawn a second orphan body; missing Clanker is a hard error for writes.
- Headless Cloud / in-VM QA need an explicit Clanker join path (or stay documented-unsupported until a follow-up).
- The earlier “dedicated agent LuaPlayer not required while character LuaControl works” deferral in the headless-character-actor decision is **superseded** for actor identity / map visibility. Player-like hand APIs (`move` / time-gated `mine` / `craft` / inventory) remain; the **owner** of the character is now Clanker.
