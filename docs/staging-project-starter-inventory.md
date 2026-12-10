# Staging: ai-memory `decisions/project-starter-inventory.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/project-starter-inventory.md` (`default` / `factogent`).  
**Seed:** [`plans/338-project-starter-inventory.md`](plans/338-project-starter-inventory.md) / [#338](https://github.com/s1rlon/factogent/issues/338).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Project baseline AI starter inventory

**Decision:** AI orphan create-time starters are the **project baseline** (wood×1, burner-mining-drill×1, stone-furnace×1, pistol×1, firearm-magazine×2) — **not** vanilla freeplay `created_items`. Do not prefer freeplay `get_created_items` for this grant. Keep create-only `agent_starters_granted` and gun/ammo/main slot routing from #102/#225.

**Why:** Freeplay iron plates and a full magazine stack shortcut honest early milestones and teach the wrong clean-start baseline for QA, demos, and `player` (#338; shortcut noted in #226). Consultant preference supersedes #102’s freeplay-equivalence as the **product** grant table.

**Consequences:** `factogent-api` grant table + docs/QA fresh-world probe flip; offline/live starter asserts retarget; existing flagged saves keep old loot until wipe; `#253` `set_recipe` remains the next MCP automation write after this honesty slice.
