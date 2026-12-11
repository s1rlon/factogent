# Staging: mid-walk move retarget path-start unstick

**Source:** Issue [#626](https://github.com/s1rlon/factogent/issues/626); plan [`docs/plans/626-move-mid-walk-retarget-unstick.md`](plans/626-move-mid-walk-retarget-unstick.md); signoff [#629](https://github.com/s1rlon/factogent/issues/629).

**Target ai-memory page (when local/PM can reach memory):** `decisions/move-mid-walk-retarget.md` (create).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Mid-walk move cancel restores a pathable start

**Decision:** mid-walk `move` cancel must restore a pathable character start (bounded micro-unstick ≤2 tiles) before re-`request_path`, so async `unreachable` cannot permanently brick pathing. Shared helper runs on every `request_walk` (standalone `move`, nested `mine.move`, `PATH_TRY_AGAIN`).

**Why:** QA showed cancel-at-stride left every later charted retrace unreachable while sub-1-tile `arrived` still worked — start/collision bookkeeping after walking_state stop, not fog length (#627).

**Consequences:** tiny teleport allowed only as ≤2-tile recovery; travel remains walk-only; #627 stays a separate fog-corridor slice after QA; sync `invalid destination` / async `unreachable` taxonomy unchanged.
