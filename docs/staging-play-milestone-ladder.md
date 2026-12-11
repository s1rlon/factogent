# Staging: capability-gated play milestone ladder

**Status:** staging for local/PM ingest (cloud-originated).  
**Target path:** `decisions/play-milestone-ladder.md` in workspace `default` / project `factogent`.  
**Related:** [#459](https://github.com/s1rlon/factogent/issues/459), [#461](https://github.com/s1rlon/factogent/issues/461), [#462](https://github.com/s1rlon/factogent/issues/462), [#464](https://github.com/s1rlon/factogent/issues/464), [#514](https://github.com/s1rlon/factogent/issues/514), [#509](https://github.com/s1rlon/factogent/issues/509), [#510](https://github.com/s1rlon/factogent/issues/510), [#511](https://github.com/s1rlon/factogent/issues/511), [#512](https://github.com/s1rlon/factogent/issues/512), [#463](https://github.com/s1rlon/factogent/issues/463), [`docs/milestones.md`](milestones.md), [#451](https://github.com/s1rlon/factogent/issues/451).  
**Procedures:** [`memory.md`](memory.md) § Harnesses / Staging convention.

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Play milestones shift from item-held bootstrap to capability-gated automation checks

**Decision:** Structure player progression past `assembling-machine-placed` (#290) as a **5-tier capability-gated milestone ladder** ([`docs/milestones.md`](milestones.md)) from steam power and automated red science through Nauvis exit and Space Age victory, delivered in small `goal-stack/` + `critic/` slices. Post-Nauvis Tier 5 splits into one slice per planet (5a Vulcanus #509, 5b Fulgora #510, 5c Gleba #511, 5d Aquilo #512) using a consistent **Planet Crafter → Planet End Resource → Planet Science Pack** pattern, followed by 5e Endgame (#463: `fusion-power-online` → `victory`). Post-bootstrap critic predicates must verify **live machine topology, recipe configuration, logistics, and research activity** rather than static "character holds ≥1 item" checks.

**Why:** Static inventory milestones encourage LLMs to hand-craft single items instead of building working factories, directly contradicting `player/instructions.md`. Meanwhile, bundling all inner planets into one coarse milestone hides the distinct planetary crafters (`foundry`, `electromagnetic-plant`, `biochamber`, `cryogenic-plant`), signature end resources (`tungsten-plate`/`tungsten-carbide`, `superconductor`/`supercapacitor`, `carbon-fiber`, `quantum-processor`), and individual planetary science packs. Grouping milestones by capability gate keeps each slice reviewably small (≪ 500 lines net) and explicitly surfaces MCP gaps (#96, #97, #193, launch/platform/tile verbs) before later tiers are implemented.

**Consequences:**

- New milestones append after shipped gates without renumbering prior IDs.
- Critic checks remain live-MCP-only (never achievements, never memory-as-pass) and include negative tests rejecting hand-craft-only and ghost snapshots.
- `skill-library/` mechanical skills stay strictly how-only (#451 / #465); SI `critic-check` / `goal-stack` mirror shipped predicates; curriculum and milestone ladders live in `docs/milestones.md`, `goal-stack/`, and `critic/`.
- Live delivery sequencing remains on GitHub Issues (`docs/roadmap.md`), not in `docs/milestones.md`.
