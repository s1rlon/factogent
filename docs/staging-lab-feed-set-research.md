# Staging: ai-memory `decisions/lab-feed-set-research.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/lab-feed-set-research.md` (`default` / `factogent`).  
**Seed:** [`plans/229-lab-feed-set-research.md`](plans/229-lab-feed-set-research.md) / [#229](https://github.com/s1rlon/factogent/issues/229) / signoff [#250](https://github.com/s1rlon/factogent/issues/250).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Lab feed + set_research

**Decision:** Lab feeding reuses MCP `insert`/`take`/`get_entity_inventory` with Factorio 2.1 `defines.inventory.lab_input` for `type=="lab"`; research browse uses `get_research` (filters current/queued/locked/researched/available; each tech lists prerequisites + science cost); research starts via `set_research` wrapping `LuaForce.add_research` on force `player`. Compact progress also remains on `get_state`. No `researched=true` cheat on the play path.

**Why:** #229 / #199 — packs and labs are reachable after craft/place unlocks, but research cannot run without a correct lab inventory alias and a queue write; agents also need a filtered tech browser (consultant expand on the feature PR) rather than hardcoding early tech ids. `crafter_input` is the wrong define for labs.

**Consequences:** Implementors fix the alias and add get/set research tools; QA can complete “first red-science research” without silent-command; `set_recipe` / rotate remain later Issues under #199.
