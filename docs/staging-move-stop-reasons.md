# Staging: honest move stop reasons

**Source:** Issue [#642](https://github.com/s1rlon/factogent/issues/642); plan [`docs/plans/642-move-stop-reasons.md`](plans/642-move-stop-reasons.md). Related [#603](https://github.com/s1rlon/factogent/issues/603). Cliff escape baseline [#682](https://github.com/s1rlon/factogent/pull/682) / [#630](https://github.com/s1rlon/factogent/issues/630).

**Target ai-memory page (when local/PM can reach memory):** `decisions/move-stop-reasons.md` (create).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Walk stuck names nearby trees/rocks/cliffs; speed is not the bug

**Decision:** When `move` ends on the walk stuck gate, `last_error` must be a stable named string (`stuck (tree)`, `stuck (rock)`, `stuck (cliffs)`, or `stuck (<prototype>)`) when a colliding entity is nearby — not bare `stuck`. Do **not** treat #642 as a `running_speed` / walk-multiplier bug. Cliff path-fail `unreachable (cliffs)` + one walk escape remain the shipped #682 baseline (distinct from stuck naming).

**Why:** Tip verify showed open-leg walk near documented ~0.15 tiles/tick; QA “15–30× slow” and tree-pocket stalls were collision friction plus opaque `last_error`. Agents burned turns diagnosing silent crawl.

**Consequences:** Completion/QA can fell a tree or pick a rock detour from the error alone; pathfinder rock routing (#603) stays separate; cliff escape is already available on tip.
