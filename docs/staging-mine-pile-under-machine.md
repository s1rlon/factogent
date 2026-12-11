# Staging: mine pile under machine + observe pile stack

**Source:** Issue [#575](https://github.com/s1rlon/factogent/issues/575); Cloud QA live repro (Factorio 2.1.25, seed 284042001, mod 0.3.48); plan [`docs/plans/575-mine-pile-under-machine.md`](plans/575-mine-pile-under-machine.md). Related closed: [#470](https://github.com/s1rlon/factogent/issues/470) (under-drill, `not_planned`), [#319](https://github.com/s1rlon/factogent/issues/319) (nil identity — cover-reject was OOS).

**Target ai-memory page (when local/PM can reach memory):** `decisions/mine-pile-under-machine.md` (create).

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Mine rejects pile/resource under covering buildings; observe exposes pile stacks

**Decision:** When MCP/mod `mine` finds an **`item-entity` (item-on-ground) or `resource`** whose position sits inside another **player-force building’s** world collision, the command returns a stable sync **`blocked by entity`** and does **not** start progressive `mining_state`. Intentional building pickup remains the existing path: optional `name=<building prototype>` (or an aim that selects the building). Separately, `observe` detail rows for ground piles expose **`stack: {name, count}`** (optional quality) so agents can attribute loot **before** mining. `take` / `get_entity_inventory` stay machine-inventory-only.

**Why:** Live #575 showed sync `mine` honestly naming `item-on-ground` while Factorio selection at the pile position also hand-mined the covering `assembling-machine-1`, mixing pile packs with the machine place-result in character inventory and voiding machine output without a clean pickup. Observe omitted pile stacks, so QA inferred “the pile held AM1 + packs” from post-mine inventory — a **vision/attribution** failure on top of the selection hazard. Skills already warned about mining under **drills**; assembler footprints were the same engine footgun. Cover-reject at sync time is clearer than teaching agents to reverse-engineer opaque loot. Stack on observe is high leverage for any conservation / rearrange loop.

**Consequences:** #575 delivers both halves in one reviewable PR; #470/#319 stay closed. Rotate “double-commit” remains unproven and out of this decision. Skills teach pile-under-any-machine checks and the new error; no new pickup MCP verb.
