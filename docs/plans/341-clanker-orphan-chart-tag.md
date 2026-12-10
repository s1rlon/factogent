# Plan: Restore orphan Clanker actor + optional chart-tag blip

**GitHub issue:** [#341](https://github.com/s1rlon/factogent/issues/341)  
**Decision:** [#340](https://github.com/s1rlon/factogent/issues/340) (consultant 2026-12-10 — drop connected-player Clanker as product SoT)  
**After merge tip at plan write:** `927ffde` on `main` (includes [#324](https://github.com/s1rlon/factogent/pull/324) / [#336](https://github.com/s1rlon/factogent/pull/336))

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Goal

Revert the **#324 connected-`LuaPlayer` Clanker requirement** so MCP/mod writes work again on **headless-only** worlds (Cloud QA + LAN Compose without a second full client/license). Restore **orphan `create_entity{name="character"}`** as actor SoT. Keep product name **Clanker**. Add an **optional lighter map indicator** via **`LuaForce.add_chart_tag`** (text `Clanker`) synced to the orphan character — not a vanilla player circle. Unblock unattended QA. **Agents do not merge.**

## Why (binding)

Connected Clanker ops cost is too high: second license, full client process, and **`Clanker not connected`** blocks every write path when no client is joined ([#339](https://github.com/s1rlon/factogent/issues/339) evidence). Consultant drops that SoT ([#340](https://github.com/s1rlon/factogent/issues/340)); follow-ups [#322](https://github.com/s1rlon/factogent/issues/322)/#339 are canceled.

Engine facts (Factorio **2.1** runtime docs):

| Option | Connected client? | Map affordance | Verdict |
|---|---|---|---|
| `LuaPlayer.show_on_map` | **Required** | Vanilla name+circle | **Rejected** (ops) |
| Orphan `character` | No | Visible in-world; **no** player blip | **Actor SoT** |
| `force.add_chart_tag` (icon/text; `position` RW) | No | Force map/minimap tag | **Preferred blip** |
| `rendering.*` + `render_mode="chart"` | No | Chart-view draw; can target entity | Fallback if tags awkward |
| `add_custom_alert(..., show_on_map)` | Observer must be online to see | Ephemeral alert UI | **Reject** continuous blip |
| Custom entity / `map_color` | No | Chart pixel at best; no name | Skip for this slice |
| Spectator / camera notes | N/A | Not a map blip | Out of scope |

Vanilla player name+circle remains **impossible** without a connected `LuaPlayer` (`name` read-only; no `game.create_player`). Chart tags are the lightest named marker that works headless.

## Today on `main` (post-#324)

| Piece | Behavior |
|---|---|
| [`agent.lua`](../../factorio-api/mod/factogent-api/agent.lua) | SoT = `game.get_player("Clanker")` connected+character; `show_on_map`; **no** orphan `create_entity`; ensure → `Clanker not connected` |
| Bootstrap / join hook | Waits for Clanker; destroys legacy orphans on join |
| Ops | `factorio-api/scripts/start-clanker-client.sh`; compose `max_players` floor for Clanker+observer |
| Docs | Architecture “Connected actor (Clanker)”; [`staging-clanker-connected-player.md`](../staging-clanker-connected-player.md) |

## In scope

1. **Mod actor SoT — orphan character again**
   - Restore find/ensure/bootstrap around storage `agent_character_unit_number` + `surface.create_entity{name="character"}` (pre-#324 spirit).
   - Keep create-only freeplay starters (#102) and world-ready bootstrap honesty (#225): spawn orphan on world-ready / ensure; never hijack a connected human observer’s character.
   - Remove hard dependency on connected `Clanker` / `Clanker not connected` as the product write gate.
   - Prefer targeting the mod-owned orphan even if a human (or optional future named client) is also connected.
2. **Optional chart-tag blip (same PR if ≪ size budget)**
   - On ensure/bootstrap (and periodically or on move settle): maintain one force chart tag with **`text = "Clanker"`** (optional icon e.g. signal/`virtual-signal` / item icon if clean) at the character position.
   - Update `tag.position` when the character moves (tick throttle or walk-complete — keep cheap).
   - Destroy/replace stale tags on character recreate; chart chunk if `add_chart_tag` requires charted chunk (API note: chunk must be charted for add; 2.0+ tags can exist independently once placed).
   - If audit rejects tags as UX noise → ship **blip-less** orphan restore only; do not block QA unblock on perfect map chrome.
3. **Ops / scripts**
   - Soft-deprecate `start-clanker-client.sh` as **optional curiosity**, not required for play/QA; update compose/docs so `max_players` need not reserve a Clanker slot.
4. **Docs / staging**
   - Amend [`docs/architecture.md`](../architecture.md) Connected actor section → orphan character + optional chart-tag; name stays Clanker.
   - New staging decision [`docs/staging-clanker-orphan-chart-tag.md`](../staging-clanker-orphan-chart-tag.md); mark [`staging-clanker-connected-player.md`](../staging-clanker-connected-player.md) **superseded**; restore headless-actor map note.
   - Index in [`docs/memory.md`](../memory.md); touch player/qa ops lines that require Clanker connected.
5. **Tests:** offline Lua/string guards (orphan ensure present; no product-path `Clanker not connected` gate); Offline CI green. Live/QA: headless write (`move`/`get_state`) without a second client.
6. **Size:** one reviewable `feat:` PR ≪ 500 lines net (prefer ≪ 400). Split rendering-chart fallback to a follow-up if tags land cleanly.

## Out of scope

- Implementing Cloud/Xvfb Clanker client (#322 — **canceled**).
- Clanker-connected QA precheck (#339 — **canceled**).
- Pixel-matching vanilla multiplayer player circle.
- Fog (#66), combat (#97), speak-as real `LuaPlayer` chat authorship.
- Requiring a connected client for demos (human observer alone is enough).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Restore orphan find/ensure/bootstrap in `agent.lua` (+ control join/bootstrap hooks); drop product connected-Clanker gate; bump `factogent-api` patch.
3. Add chart-tag create/update/destroy helper; wire to ensure + cheap position sync; fail soft (log) if tag cannot be placed — writes must still work.
4. Docs/ops/staging/memory index; soft-deprecate Clanker client script.
5. Offline guards + Offline CI; note live headless smoke.
6. Open small PR referencing #341; different-agent review; consultant merges.

## Done when

- [ ] Headless (no Clanker client): write tools succeed against orphan character (no `Clanker not connected` product error).
- [ ] Tools never drive a connected human observer’s character.
- [ ] Optional: map/minimap shows a **Clanker** chart tag near the AI body for join-and-watch; **or** docs explicitly accept blip-less if tags deferred/rejected.
- [ ] Architecture + staging amended; connected-Clanker staging marked superseded; memory index updated.
- [ ] Clanker client helper not required for QA/play; #322/#339 remain canceled.
- [ ] Offline CI green; PR reviewably small; auditor **`SIGNOFF`** consumed before coding.

## Related

- Decision [#340](https://github.com/s1rlon/factogent/issues/340); historical [#133](https://github.com/s1rlon/factogent/issues/133)/[#324](https://github.com/s1rlon/factogent/pull/324); canceled [#322](https://github.com/s1rlon/factogent/issues/322)/[#339](https://github.com/s1rlon/factogent/issues/339).
- Starters [#102](https://github.com/s1rlon/factogent/issues/102); bootstrap [#225](https://github.com/s1rlon/factogent/issues/225); chat name [#293](https://github.com/s1rlon/factogent/issues/293).

## Durable why (staged for PM backport)

See [`docs/staging-clanker-orphan-chart-tag.md`](../staging-clanker-orphan-chart-tag.md).
