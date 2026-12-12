# Staging: ai-memory `decisions/phase-0-red-science-local-skills.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/phase-0-red-science-local-skills.md` (`default` / `factogent`).  
**Seed:** [`plans/13-phase-0-red-science.md`](plans/13-phase-0-red-science.md) / [#13](https://github.com/s1rlon/factogent/issues/13).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Phase-0 red science via local OpenCode skills

**Decision:** Local phase-0 red-science gate = allowlisted OpenCode client skills (plate path + `make-red-science`) plus `goal-stack/` / `critic/` extensions through `automation-science-held`, proven by a no-LLM MCP smoke. Hand-craft of packs is OK for the gate. Lab feed, research writes, Windows validation, and belt/assembler factory automation are separate Issues.

**Note (post-#182 remainder):** early plate skills consolidated to parameterized `smelt-ore-to-plates` (was `burner-copper-plates` / `burner-iron-plates` / `smelt-in-stone-furnace`).

**Why:** Matches #13’s local-only done-when; reuses #10/#12 lockdown and exposure; keeps one game API; avoids bundling a lab-inventory mod bump into the curriculum gate PR.

**Consequences:** Permissions widen only for the two new skill IDs; `play-loop-mcp` closes on the local packs-held gate, not Windows; follow-ups own lab/research and desktop validation.
