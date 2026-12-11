# Staging: tree mine selects the intended entity

**Source:** Issue [#632](https://github.com/s1rlon/factogent/issues/632); Cloud live repro on tip `5949712` (Factorio 2.1.25, seed 284042001, mod 0.3.59); plan [`docs/plans/632-tree-mine-selection-progress.md`](plans/632-tree-mine-selection-progress.md). Related shipped: [#390](https://github.com/s1rlon/factogent/issues/390) / [#474](https://github.com/s1rlon/factogent/issues/474) (duration/quiet deplete — different). Distinct from [#556](https://github.com/s1rlon/factogent/issues/556) (nested move shim).

**Target ai-memory page (when local/PM can reach memory):** `decisions/tree-mine-selection.md` (create).

When a local/PM session can reach ai-memory MCP, create that page with the body below (H1 title included). This file may then be marked ingested or removed in a follow-up docs PR if it would only duplicate the memory page.

---

# Mine must assign `character.selected` to the resolved target entity

**Decision:** Factorio MCP/mod progressive `mine` must drive mining against the **resolved job target entity**, by assigning **`character.selected = target`** (not only `update_selected_entity(position)`). Position-based selection is unsafe in dense tree stands: the engine can select a **neighbor** tree while the job still tracks `dry-hairy-tree` (or another named prototype), leaving `character_mining_progress` at 0 and the intended tree unfelled for the full duration gate. Tree/rock hand-mine reach stays vanilla **`resource_reach_distance` ≈2.7** (collision-box), documented in skills — not `reach_distance` 10.

**Why:** QA #632 and tip live repro showed `mine` accepting in range with coal still working, while dense `dry-hairy-tree` jobs produced no wood and no HP change. Probes found `update_selected_entity(center)` selecting `tree-04`/`tree-05` neighbors; the same stand fell the hairy tree in ~1s after `character.selected = target`. Teaching ≈10 tile tree reach was a separate docs bug that made agents stand too far, but zero progress **inside** `can_reach_entity` is a real selection bug.

**Consequences:** Implement #632 as a small mod selection fix + skill/docs reach correction. Do not reopen #390/#474 duration design. Keep #556 nested-move no-op as a separate slice. Do not use observe `health_ratio` as mine-progress SoT (often 1 until fell even when healthy).
