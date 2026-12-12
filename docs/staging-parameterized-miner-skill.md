# Staging: ai-memory `decisions/parameterized-miner-skill.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated decision).  
**Target path:** `decisions/parameterized-miner-skill.md` in workspace `default` / project `factogent`.  
**Related:** [#182](https://github.com/s1rlon/factogent/issues/182) (slice 1 — parameterized miner); plan [`plans/182-parameterized-miner-skill.md`](plans/182-parameterized-miner-skill.md); signoff [#303](https://github.com/s1rlon/factogent/issues/303).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Parameterized mining-drill skill

**Decision:** Mining-drill setup ships as **one** OpenCode client skill (`setup-mining-drill`) parameterized by entity/resource (and fuel/power notes), not per-type burner/electric skills.

**Why:** Consultant (#182): skills felt too entity-specific; electric and later drills should reuse the same how-only surface. Keeps skill-library growth linear with mechanics, not entity count.

**Consequences:** Allowlists and callers must rename once; plate path composes `setup-mining-drill` with `entity=burner-mining-drill` via `smelt-ore-to-plates` (#182 remainder); electric use still needs real power in-world (no cheat). Ground-dump stall + belt/chest (not furnace) cover guidance from #263 stays in the skill body.
