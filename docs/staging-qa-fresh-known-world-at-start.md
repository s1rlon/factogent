# Staging: ai-memory `decisions/qa-fresh-known-world-at-start.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/qa-fresh-known-world-at-start.md` (`default` / `factogent`).  
**Seed:** [`plans/284-qa-fresh-world.md`](plans/284-qa-fresh-world.md) / [#284](https://github.com/s1rlon/factogent/issues/284) / signoff [#287](https://github.com/s1rlon/factogent/issues/287).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# QA fresh known world at start

**Decision:** QA default Start requires a **fresh disposable Factorio save** (stop → delete `agent.zip` (+ autosaves) → recreate via cold `start-server` / `FACTOGENT_FRESH_SAVE=1`, both refusing wipe while RCON is live). QA Start (pre-fixture) probes `get_research` with `researched|current|queued` only, player machines in observe r≤64, and the #102 starter inventory table, and **refuses** dirty worlds unless the mission explicitly opts into a known fixture. Wipe is operator/coordinator-owned; no new MCP reset tool.

**Why:** Resumed saves silently carry research, factories, and inventory, so per-feature adversarial results are not comparable and fixture RCON cannot restore a known map — same start-hygiene class as #266 process/mod drift.

**Consequences:** Cloud/local QA launch recipes gain a wipe step; completion `player` may still resume durable saves; operators must not leave long-lived dirty maps attached to QA; #226-style false phase-0 satisfaction should drop once fresh is mandatory.
