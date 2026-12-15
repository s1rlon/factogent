# Staging: ai-memory `decisions/milestone-quest-dag.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/milestone-quest-dag.md` (`default` / `factogent`).  
**Seed:** `plans/813-milestone-quest-dag.md` (plain text — the plan doc lands on `main` with open plan PR [#815](https://github.com/s1rlon/factogent/pull/815), SIGNOFF 2026-12-15; not linked until then) / [#813](https://github.com/s1rlon/factogent/issues/813) / fold-in [#818](https://github.com/s1rlon/factogent/issues/818) / collision disclosure [#235](https://github.com/s1rlon/factogent/issues/235).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Square-1 milestone quest DAG + `get_milestones`

**Decision:** Progression guidance is a **48-quest bite-sized DAG** transcribed from the signed plan table, shipped as a **pure-Python module** (`factorio-mcp/mcp_milestones.py`) evaluated by a **composite read-only MCP tool** `get_milestones`. The tool derives the snapshot request (`{items, entities, surfaces}`) from the DAG, calls the new mod remote `factogent.milestone_snapshot` (read-only: flow statistics + `count_entities_filtered` + `agent.find_agent_character` + `game.finished` under pcall; **never spawns**), and evaluates in Python — **the mod never hardcodes quest names**, so quest-table changes are Python-only. Every automated-science quest requires **produced AND consumed** flow (#818): hand-fed/gifted packs consumed without production cannot complete a science quest, and produced-without-consumed cannot either (pinned both directions in offline tests + live hand-feed rejection fixture). A sticky `recommended` (lowest tier, highest partial progress, DAG order) keeps a partially started quest in focus.

**Why:** The old `docs/milestones.md` ladder gates are consumption-only — a hand-fed lab passes identically (#818 documented weakness) — and nothing told the agent *what to do next* in one call. The square-1 shape (single goal per quest, parallel branches, optional side-quests, scale-up gates before scaled science) is the plan's signed answer; Python-side evaluation keeps the mod surface small and quest iteration cheap.

**Consequences:**
- **#818 stays open until this PR merges AND live-verifies** — the AND-semantics fix is only proven when the live gate (gifted packs in a lab, zero production → quest not satisfied) passes on the fresh dev world.
- **#235 collision (disclosed, not papered over):** shipped `craft_stats.lua` credits agent hand-crafts into the **same** force production stats `milestone_snapshot.lua` reads, so hand-crafted packs are indistinguishable from machine production on this surface. The AND check closes #818's documented hand-feed scenario (zero production fails the produced conjunct); **full crafted-not-produced enforcement is a consultant ruling at #818 closure**.
- Player/QA skills switch to `get_milestones` in the named **#814 follow-up** (plan PR #816); this slice ships `skills=()` on every quest and changes no skill files.
- Quest `surface` (default `nauvis`) scopes **both** the production and placed reads per the signed table; planet production quests annotate their surface (`vulcanus`/`fulgora`/`gleba`/`aquilo`). If a planet-science quest ever stalls because packs are produced off-quest-surface, the fix is a one-line data annotation — no structural change.
- `victory` reads `game.finished` under pcall — **never achievements**; ghost exclusion rides on concrete entity names (ghosts carry `name == "entity-ghost"`), live-verified.