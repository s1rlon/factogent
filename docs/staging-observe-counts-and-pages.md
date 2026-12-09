# Staging: observe_counts + paginated observe

Cloud-originated durable *why* for PM backport into ai-memory `decisions/observe-counts-and-pages.md`.

- **Decision:** Split area observation into **`observe_counts`** (aggregates only) and paginated **`observe`** (detail rows). Completeness is **pagination** (`has_more` / `next_offset`), not a higher hard cap or a soft `truncated` hide. Ghosts are first-class via `ghost` + `ghost_name` (and filters), not collapsed name-only tallies.
- **Why:** Consultant: previous top-25 observe was nearly useless for play (place a miner → ores/trees crowd out machines). Cap bumps still hide; truncation-as-hide was rejected; one overloaded tool wastes tokens and repeats tallies on every page. Matches the existing “snippet vs full read” pattern (`get_state` vs `get_craft_queue`).
- **Consequences:** Breaking observe envelope (callers/world-state/smokes updated in #100); new remote → mod **0.3.6**; #135 sequenced after; #96 place verify and #66 FoW remain separate; #136 may deepen machine inspect later without blocking this unlock.

Shipped with feature PR for [#100](https://github.com/s1rlon/factogent/issues/100); plan `docs/plans/100-observe-counts-and-pages.md`; auditor SIGNOFF [#157](https://github.com/s1rlon/factogent/issues/157).
