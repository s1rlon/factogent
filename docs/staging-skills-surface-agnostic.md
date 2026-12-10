# Staging: surface-agnostic shared mechanics (skills)

**Status:** staging for local/PM ingest (cloud-originated).  
**Target path:** `decisions/skills-surface-agnostic-shared-mechanics.md` in workspace `default` / project `factogent`.  
**Related:** [#375](https://github.com/s1rlon/factogent/issues/375) Nauvis-exit how-catalog; [#182](https://github.com/s1rlon/factogent/issues/182); [#193](https://github.com/s1rlon/factogent/issues/193).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

---

# Skills stay surface-agnostic for shared mechanics

**Decision:** Player OpenCode how-skills for **shared** Factorio mechanics (belts, inserters, assemblers, mining, pipes, poles, chests, lab feed patterns, …) must be **one parameterized skill** usable on any surface. Mint **separate** skills only when a planet or platform has **unique properties** (Nauvis water-edge offshore-pump rules inside a steam skill; Vulcanus lava/foundry; Gleba spoilables; Fulgora scrap/lightning; space-platform foundation/hub/asteroids). Do **not** create `nauvis-belt` / `vulcanus-inserter` clones.

**Why:** Space Age multi-surface play would otherwise explode the skill library and fight [#182](https://github.com/s1rlon/factogent/issues/182) parameterization. Surface is a live MCP fact, not a skill-ID namespace for shared behavior.

**Consequences:** Nauvis-exit catalog (#375) and later planet Issues must justify uniqueness before adding a surface-bound skill ID; shared mechanics stay cross-surface; agent topology (#193) remains a separate design question.
