# Staging: capability-gated play milestone ladder

**Status:** staging for local/PM ingest (cloud-originated).  
**Target path:** `decisions/play-milestone-ladder.md` in workspace `default` / project `factogent`.  
**Related:** [#459](https://github.com/s1rlon/factogent/issues/459), [#461](https://github.com/s1rlon/factogent/issues/461), [#462](https://github.com/s1rlon/factogent/issues/462), [#464](https://github.com/s1rlon/factogent/issues/464), [#463](https://github.com/s1rlon/factogent/issues/463), [`docs/milestones.md`](milestones.md), [#451](https://github.com/s1rlon/factogent/issues/451).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Play milestones shift from item-held bootstrap to capability-gated automation checks

**Decision:** Structure player progression past `assembling-machine-placed` (#290) as a **5-tier capability-gated milestone ladder** ([`docs/milestones.md`](milestones.md)) from steam power and automated red science through Nauvis exit and Space Age victory, delivered in small `goal-stack/` + `critic/` slices (starting with #459: `steam-power-online` → `assembler-producing` → `red-science-automated`). Post-bootstrap critic predicates must verify **live machine topology, recipe configuration, logistics, and research activity** rather than static "character holds ≥1 item" checks.

**Why:** Static inventory milestones encourage LLMs to hand-craft single items instead of building working factories, directly contradicting `player/instructions.md`. Meanwhile, `goal-stack/` stopped at `assembling-machine-placed` while `skill-library/` already covers Nauvis exit and Space Age surfaces (#375). Grouping milestones by capability gate keeps each slice reviewably small (≪ 500 lines net) and explicitly surfaces MCP gaps (#96, #97, #193, launch/platform verbs) before later tiers are planned.

**Consequences:**

- New milestones append after `assembling-machine-placed` without renumbering shipped v0 IDs.
- Critic checks remain live-MCP-only (never achievements, never memory-as-pass) and include negative tests rejecting hand-craft-only and ghost snapshots.
- `skill-library/` stays strictly how-only (#451); curriculum and milestone ladders live in `docs/milestones.md`, `goal-stack/`, and `critic/`, not in how-skill bodies.
- Live delivery sequencing remains on GitHub Issues (`docs/roadmap.md`), not in `docs/milestones.md`.
