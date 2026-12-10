# Staging: ai-memory `decisions/assembler-craft-place-before-set-recipe.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/assembler-craft-place-before-set-recipe.md` (`default` / `factogent`).  
**Seed:** [`plans/290-assembler-craft-place.md`](plans/290-assembler-craft-place.md) / [#290](https://github.com/s1rlon/factogent/issues/290).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Assembler craft+place before set_recipe

**Decision:** Ship **craft + place `assembling-machine-1`** as a curriculum/smoke gate **before** MCP `set_recipe`, exposed via **one parameterized** OpenCode skill `craft-place-crafting-machine` (`name=` entity id; assembler-1 / later tiers) — **no machine-type one-off skills** — reusing existing `craft`/`place`/`get_item` on fixed-seed QA world `284042001`. Same consolidation shape as parameterized miner/drill ([#182](https://github.com/s1rlon/factogent/issues/182)); how-only.

**Why:** Consultant: a run must reach building/placing an assembler before recipe configuration, and skills must not proliferate one-entity / one-tier variants (parallel to consolidating burner-miner-specific skills). #253 alone would add recipe writes without a player-facing proof that an assembler can be obtained and stamped on the map.

**Consequences:** Implementors ship curriculum + one parameterized craft-place skill + smoke only; later assembler tiers reuse `name=`; #253 remains the next MCP write; QA can verify assembler place without `set_recipe`; miner `setup-drill` consolidation stays on #182 (do not fold into #290).
