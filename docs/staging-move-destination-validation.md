# Staging: early reject invalid `move` destinations

**Source:** Consultant request 2026-12-10; Issue [#321](https://github.com/s1rlon/factogent/issues/321); plan [`docs/plans/321-move-destination-validation.md`](plans/321-move-destination-validation.md). Related: arrival-tolerance note on [#319](https://github.com/s1rlon/factogent/issues/319); stuck walks [#198](https://github.com/s1rlon/factogent/issues/198).

**Target ai-memory page (when local/PM can reach memory):** `decisions/move-destination-validation.md` (create or patch).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Move rejects invalid destinations before pathing

**Decision:** Factorio MCP/mod `move` must **validate that the goal is a standable character location before accepting the command**. Invalid goals (water, cliff, out of map / ungenerated, permanently non-colliding for the character footprint within path arrival radius) return a **sync** short error (`invalid destination`) and do **not** start `request_path` / return `status=moving`. Async `unreachable` / `stuck` remain for goals that pass the local check but cannot be pathed or walked.

**Why:** Returning `ok` + `moving` for impossible tiles forces the player/qa loop to poll `get_state.last_error` and obscures bad coordinates (opaque path failure / no-op arrivals). Early fail-closed matches other hand tools (`cannot place`, `out of range`).

**Consequences:** Shared validation on standalone `move` and nested `mine.move`; docs list the new sync error beside async walk errors; #321 stays **`parallel`** so it does not displace sequenced `active-plan` work (e.g. #133). Arrival-tolerance retunes stay out of scope unless required to define standable-within-radius.
