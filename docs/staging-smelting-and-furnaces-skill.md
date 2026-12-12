# Staging: ai-memory `decisions/smelting-and-furnaces-skill.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated decision).  
**Target path:** `decisions/smelting-and-furnaces-skill.md` in workspace `default` / project `factogent`.  
**Related:** [#182](https://github.com/s1rlon/factogent/issues/182) smelt/plates/steel consolidation; how-only [`staging-player-skills-how-only.md`](staging-player-skills-how-only.md); supersedes earlier staging for `smelt-ore-to-plates` alone.  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# One parameterized smelting-and-furnaces skill

**Decision:** Furnace place/power, furnace smelting, and **foundry metallurgy how** ship as **one** OpenCode client skill (`smelting-and-furnaces`) parameterized by machine `name`, `input`, `product`, and foundry `recipe` (optional compose of `setup-mining-drill` for ore; electric power via `power-poles-and-steam`; Vulcanus lava/calcite/acid surface facts stay in `vulcanus-unique-properties`), not separate `smelt-in-stone-furnace` / `burner-*-plates` / `smelt-ore-to-plates` / `steel-and-furnaces` skills.

**Why:** Completes #182 smelting consolidation per consultant: iron/copper plates, steel-plate, brick, furnace tiers, and Vulcanus foundry casting/molten loops reuse one how-only surface. Keeps skill-library growth linear with mechanics, not product or machine-tier count.

**Consequences:** Allowlists and callers rename once; remove the superseded skill dirs (no permanent wrappers). `vulcanus-unique-properties` cross-links foundry how here and keeps lava-shore / calcite / tungsten / acid-steam uniqueness. How-only — no goals or strategy in the skill body.
