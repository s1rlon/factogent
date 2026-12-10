# Staging: ai-memory `decisions/agent-craft-production-stats.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/agent-craft-production-stats.md` (`default` / `factogent`).  
**Seed:** [`plans/235-craft-stats-research-trigger.md`](plans/235-craft-stats-research-trigger.md) / [#235](https://github.com/s1rlon/factogent/issues/235) / QA `qa-235-smelt-unlock-retest` + `qa-227-craft-taxonomy`.  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Agent craft → production stats (research_trigger)

**Decision:** Mod-owned agent hand-crafts must credit force item production statistics (`on_flow`) when crafts complete, so Factorio 2.1 `research_trigger` `craft-item` unlocks work without a connected agent `LuaPlayer` or recipe-enable cheats.

**Why:** `begin_crafting` on a headless character fills inventory but does not update production stats; `on_player_crafted_item` never fires without a player. QA showed furnace plate triggers work while MCP-crafted `lab` left `get_input_count("lab")==0` and pack stayed locked.

**Consequences:** Implementors watch craft completion in the mod tick path and credit products; smoke/QA assert lab→pack without unlock helpers; architecture stays “character, not LuaPlayer”; lab feed / set_research remain #229.
