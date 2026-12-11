# Staging: ai-memory `decisions/place-cannot-place-reasons.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/place-cannot-place-reasons.md` (`default` / `factogent`).  
**Seed:** [`plans/506-place-cannot-place-reasons.md`](plans/506-place-cannot-place-reasons.md) / [#506](https://github.com/s1rlon/factogent/issues/506).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# Place: actionable cannot-place reasons

**Decision:** When MCP/mod `place` fails `can_place_entity` / `create_entity` (manual build check), return short stable errors that distinguish **character on footprint**, **occupied by \<entity\>**, and **terrain** (prefer **water** / **cliff**), with bare **`cannot place`** only as the unclassified fallback. Classification is a **deterministic local heuristic** after the engine boolean reject — Factorio does not expose failed-check reasons. Optional: reuse the same helper for charted single-point `place_preview` `reason` fields; fog stays reason-less.

**Why:** Bare `cannot place` makes character-on-pad, coast/water, and occupied tiles indistinguishable. Agents cannot choose the next action (step off / re-aim land / clear blocker) and compound with preview chart gates. Live #506 showed pad vs coast vs occupied all collapsing to one string.

**Consequences:** Implementors add a shared diagnose helper in the mod; skills teach the taxonomy; fluid-mix / offshore-edge / other opaque engine rejects stay fallback; do not pretend the engine API gained a reason enum.
