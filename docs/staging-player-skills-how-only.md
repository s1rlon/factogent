# Staging: ai-memory `decisions/player-skills-how-only.md`

**Status:** staging for local/PM ingest (not yet written to ai-memory from this cloud-originated decision).  
**Target path:** `decisions/player-skills-how-only.md` in workspace `default` / project `factogent`.  
**Related:** [#182](https://github.com/s1rlon/factogent/issues/182) (parameterized skill consolidation — skills stay how-only when rewritten).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Player skills answer how only, never what

**Decision:** Player / OpenCode skills under `skill-library/` must answer **how** only — Factorio mechanics and procedures, like a human tutorial. They must never answer **what** (goals, next steps, strategy, curriculum choice). Goal selection and “what to do” belong to learning / SI via the **ai-memory providers** path (`player` / `session1`), not to skills.

**Why:** Skills are reusable mechanical know-how; mixing strategy into them bakes brittle “next steps” into markdown procedures and fights SI/learning continuity. Separating how (skills) from what (memory/SI) keeps the skill surface tutorial-shaped and lets goal choice improve without rewriting every `SKILL.md`.

**Consequences:**

- New and revised skills document procedures, constraints, and MCP tool sequences — not milestones, priority, or “do this next.”
- Curriculum / goal selection / resume strategy stay with learning/SI (ai-memory), not how-skill bodies. `goal-stack` and `critic-check` are **SI-only** skills (explicitly not how-skills); how-catalog coherence excludes them ([#451](https://github.com/s1rlon/factogent/issues/451)). See also [#182](https://github.com/s1rlon/factogent/issues/182) parameterization — still how-only for mechanic skills.
- Critic and live game facts remain Factorio MCP only; this decision does not change that split.
- Docs one-liner: [`skill-library/README.md`](../skill-library/README.md); player harness points at the same rule.
