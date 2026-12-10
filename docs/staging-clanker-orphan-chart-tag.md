# Staging: orphan Clanker actor + optional chart-tag blip (PM → ai-memory)

**Target ai-memory path:** `decisions/clanker-orphan-chart-tag.md` (and patch/supersede `decisions/clanker-connected-player.md`; restore map note on `decisions/headless-character-actor.md`).  
**Source:** Consultant decision [#340](https://github.com/s1rlon/factogent/issues/340) (2026-12-10); plan [`plans/341-clanker-orphan-chart-tag.md`](plans/341-clanker-orphan-chart-tag.md); Issue [#341](https://github.com/s1rlon/factogent/issues/341).  
**Status:** staging for local/PM ingest (cloud-originated; do not tunnel ai-memory). Supersedes connected-player product SoT from [#133](https://github.com/s1rlon/factogent/issues/133)/[#324](https://github.com/s1rlon/factogent/pull/324).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / PM detect–backport.

When a local/PM session can reach ai-memory MCP, create or **patch** the decision page(s) with the body below (H1 title included). Mark the connected-Clanker decision **superseded** rather than leaving two contradictory product SoTs.

---

# Orphan Clanker actor + optional chart-tag map blip

**Decision:** The AI’s embodiment is again a **mod-owned orphan `character` entity** (create-if-missing on force `player`), not a connected multiplayer `LuaPlayer`. Product name remains **Clanker** (chat prefix, docs, demos). Map/minimap indicator — if present — is an optional **`LuaForce.add_chart_tag`** with text **`Clanker`** synced to the character position, **not** vanilla `LuaPlayer.show_on_map`. Connected-client Clanker is **not** required for play, QA, or join-and-watch.

**Why:** Factorio 2.1 still cannot create or rename `LuaPlayer` from Lua, so a true player blip needs a second full client (license + process). That ops cost blocks unattended Cloud/LAN QA (`Clanker not connected`). Consultant dropped the connected-player SoT. Orphan characters remain fully driveable via player-like hand APIs. Chart tags work without a connected AI client and can show the name **Clanker** on the force map.

**Consequences:**

- Writes work headless again; bootstrap may spawn the orphan character without waiting for a named client.
- Join-and-watch humans see the AI body in-world; map shows a **tag** (or nothing if blip deferred), not a vanilla player circle/name.
- `start-clanker-client.sh` / Cloud Clanker client Issues are obsolete as product requirements ([#322](https://github.com/s1rlon/factogent/issues/322)/[#339](https://github.com/s1rlon/factogent/issues/339) canceled).
- [`staging-clanker-connected-player.md`](staging-clanker-connected-player.md) is **superseded** for product SoT; headless-character-actor “LuaPlayer not required” claim is **restored** for map identity.
