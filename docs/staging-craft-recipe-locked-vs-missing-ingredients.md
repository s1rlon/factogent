# Staging: ai-memory `decisions/craft-recipe-locked-vs-missing-ingredients.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/craft-recipe-locked-vs-missing-ingredients.md` (`default` / `factogent`).  
**Seed:** [`plans/227-craft-opaque-missing-ingredients.md`](plans/227-craft-opaque-missing-ingredients.md) / [#227](https://github.com/s1rlon/factogent/issues/227) / signoff [#232](https://github.com/s1rlon/factogent/issues/232).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Craft: recipe locked vs missing ingredients

**Decision:** Factorio MCP `craft` must distinguish **`recipe locked`**, **`not hand-craftable`**, and **`missing ingredients`**. Phase-0 red science on Factorio 2.1 follows research_trigger unlocks (electronics → craft lab → unlock pack recipe), not the 1.1 “plates+gear ⇒ pack” assumption. Unlocked pack craft from plates-only relies on engine intermediate crafting (`allow_intermediates`).

**Why:** `get_craftable_count` returns 0 for disabled recipes; collapsing that into `missing ingredients` makes agents gather forever and blocks `automation-science-held`. Space Age/2.1 data gates the pack recipe behind crafting a lab. Smelting recipes are never hand-craftable and must not look like ingredient shortages.

**Consequences:** Implementors classify in `craft.lua`; skills/smokes teach the trigger chain and plates-only intermediate autocraft; coordinator-dispatched `qa` verifies Q1–Q3 after merge; full craftable listing stays #134; lab feed / set_research stay #229.
