# Staging: ai-memory `decisions/goal-stack-critic-opencode-skills.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/goal-stack-critic-opencode-skills.md` (`default` / `factogent`).  
**Seed:** [`plans/12-goal-stack-critic-v0.md`](plans/12-goal-stack-critic-v0.md) / [#12](https://github.com/s1rlon/factogent/issues/12).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Goal-stack + critic v0 via OpenCode client skills

**Decision:** Ship `goal-stack/` + `critic/` as top-level Python packages; player reachability via allowlisted OpenCode skills (`goal-stack`, `critic-check`). Critic uses live Factorio MCP snapshots only. No new MCP tools; no lockdown widening beyond those two skill IDs.

**Why:** Matches #12’s interface constraint; reuses the #10 skills pattern; keeps one game API; preserves deny-`*` player.

**Consequences:** Smokes import packages like `world-state`; #13 extends milestone/predicate tables; optional later MCP wrappers if non-OpenCode clients need them.
