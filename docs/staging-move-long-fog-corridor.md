# Staging: move long-fog corridor generation

**Source:** Issue [#627](https://github.com/s1rlon/factogent/issues/627); plan [`docs/plans/627-move-long-fog-corridor.md`](plans/627-move-long-fog-corridor.md); signoff [#672](https://github.com/s1rlon/factogent/issues/672).

**Target ai-memory page (when local/PM can reach memory):** `decisions/move-long-fog-corridor.md` (create).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Move generates a start→goal chunk corridor before pathing

**Decision:** `move` must **generate a start→goal chunk corridor** before `request_path`, while leaving FoW/explored bookkeeping to walk vision / radar. Shared helper runs on every `request_walk` (standalone `move`, nested `mine.move`, `PATH_TRY_AGAIN`). Geometry = Bresenham chunk-line + lateral **0–1**; soft-fail; **no** corridor `force.chart` / explored mark.

**Why:** #604 only ensured the goal chunk; Factorio cannot path ungenerated middles, so mission-scale fog legs accept then async-`unreachable` with zero displacement.

**Consequences:** long single-call exploration works without hop scripting; charted-only tools stay honest; #642 speed and #630 cliff escape stay separate.
