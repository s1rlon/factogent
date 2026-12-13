# Staging: ai-memory `decisions/observe-fow-filter.md`

**Status:** staging for local/PM ingest.  
**Target:** `decisions/observe-fow-filter.md` (`default` / `factogent`).  
**Seed:** [`plans/66-observe-fow-chart-filter.md`](plans/66-observe-fow-chart-filter.md) / [#66](https://github.com/s1rlon/factogent/issues/66) (closes duplicate [#657](https://github.com/s1rlon/factogent/issues/657); aligns [#559](https://github.com/s1rlon/factogent/issues/559)).  
**Procedures:** [`memory.md`](memory.md) § Harnesses.

---

# 3-tier FoW visibility (`uncharted` / `charted` / `visible`) on `observe`, `observe_counts`, and `get_entity_inventory`

**Decision:** Introduce a single canonical, strictly read-only / find-only helper `agent.chunk_visibility(force, surface, chunk[, character]) → "uncharted" | "charted" | "visible"` (backed by `agent.is_chunk_live_visible` checking engine `force.is_chunk_visible` OR Clanker's 5×5 chunk window via `agent.find_agent_character`, falling back to `agent.is_chunk_explored`) and enforce it across `observe`, `observe_counts`, and `get_entity_inventory`.

**Why:** Previously `observe` / `observe_counts` had no FoW filter (leaking uncharted biters/spawners and resources, #657) while `get_entity_inventory` (#559) used binary `agent.is_chunk_explored` (allowing live machine inventory reads through charted map fog). Replicating Factorio's 3-tier human visibility model closes both leaks and gives downstream observe/map slices (#732, #733, #734, #560, #561) one shared visibility primitive without storing historical entity snapshots.

**Consequences:**
- `observe` / `observe_counts` always resolve `chart_force = game.forces["player"]` (fail closed `"unknown force"`; `args.force` stays entity-owner filter), hide `"uncharted"` entities/resources, and on `"charted"` chunks return resources + static entities with `visibility: "charted"` while hiding moving non-player units, ground `item-entity` piles, live `status`, `health_ratio`, `belt_contents`, live fluid `name`/`amount`, and `status_counts` (plus `status=` filter matches).
- `get_entity_inventory` moves from binary `agent.is_chunk_explored` onto `agent.chunk_visibility`: `"uncharted"` → `"uncharted"`, `"charted"` → `"not visible"`, `"visible"` → allow (preserving `#559` no-spawn and no-hand-reach invariants; cross-surface reads still work when visibly illuminated).
- Headless radar illumination (`force.is_chunk_visible`) remains subject to live probe on a Factorio host; Clanker's 5×5 character-window fallback always covers headless play.
