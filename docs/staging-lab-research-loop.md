# Staging: ai-memory `decisions/lab-research-loop-curriculum.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/lab-research-loop-curriculum.md` (`default` / `factogent`).  
**Seed:** [`plans/252-lab-research-loop.md`](plans/252-lab-research-loop.md) / [#252](https://github.com/s1rlon/factogent/issues/252).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Lab research loop curriculum

**Decision:** After MCP lab feed + get/set research (#229/#251), the next critical-path slice extends **goal-stack / critic / OpenCode skills / smoke** through first lab-consuming research (`automation` researched via live `get_research`), composing existing tools including minimal steam power — no new MCP write tools and no `researched=true` cheats.

**Why:** #199 / #252 — primitives alone do not make researching with a lab a reachable player gate while curriculum and skills still stop at packs held / “lab deferred.”

**Consequences:** Implementors ship curriculum + skill + smoke only; `set_recipe` (#253) and rotate/pickup (#254) stay separate; QA can verify the lab research loop without silent-command.
