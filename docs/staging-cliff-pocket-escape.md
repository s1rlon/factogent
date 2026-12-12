# Staging: cliff-pocket pathfinder escape

**Source:** Issue [#630](https://github.com/s1rlon/factogent/issues/630); plan [`docs/plans/630-cliff-pocket-escape.md`](plans/630-cliff-pocket-escape.md) (visibility half shipped [#637](https://github.com/s1rlon/factogent/pull/637)).

**Target ai-memory page (when local/PM can reach memory):** `decisions/cliff-pocket-escape.md` (create).

When a local/PM session can reach ai-memory MCP, create or patch that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Cliff-pocket path failure names cliffs and attempts one walk escape

**Decision:** When `request_path` fails and cliff entities are near the character, `last_error` must be **`unreachable (cliffs)`** (not bare `unreachable`), and `move` must attempt **one bounded walk escape** to a standable tile outside the local cliff cluster. Teleport-as-travel remains forbidden; #626 ≤2-tile path-start unstick stays separate.

**Why:** Cliff visibility (#637) prevents blind entry but does not recover an agent already inside a pocket. QA (#630) needed RCON teleport after all-direction async `unreachable` on grass underfoot.

**Consequences:** Completion/QA can diagnose enclosure and often walk out; true total enclosure stays an honest named failure; huge-rock (#603) and fog (#627/#642) stay separate tracks.
