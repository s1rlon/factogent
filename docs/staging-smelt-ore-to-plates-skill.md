# Staging: ai-memory `decisions/smelt-ore-to-plates-skill.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated decision).  
**Target path:** `decisions/smelt-ore-to-plates-skill.md` in workspace `default` / project `factogent`.  
**Related:** [#182](https://github.com/s1rlon/factogent/issues/182) remainder (smelt/plates consolidation after miner slice #307); how-only [`staging-player-skills-how-only.md`](staging-player-skills-how-only.md).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# One parameterized ore→plates smelting skill

**Decision:** Early furnace smelting ships as **one** OpenCode client skill (`smelt-ore-to-plates`) parameterized by `ore` / `product` (and optional compose of `setup-mining-drill`), not separate `smelt-in-stone-furnace` / `burner-iron-plates` / `burner-copper-plates` skills.

**Why:** Completes the #182 remainder after the parameterized miner slice. Consultant: skills felt too entity/product-specific; iron and copper (and other stone-furnace products) reuse the same how-only surface. Keeps skill-library growth linear with mechanics, not product count.

**Consequences:** Allowlists and callers rename once; remove the three old skill dirs (no permanent wrappers). `steel-and-furnaces` keeps steel / electric / parameterized furnace tiers. How-only — no goals or strategy in the skill body.
