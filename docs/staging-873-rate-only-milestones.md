# Staging: #873 rate-only milestones + `peak_1m` rate latching

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/rate-only-milestones-peak-latch.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #874 SIGNOFF; implemented per plan)

1. **21 throughput/scaled-science milestones after Tier 0 are rate-only.**
   The `OR total` fallback is dropped (`min_total=0`) on `iron-smelt-line`,
   `copper-smelt-line`, `steel-smelting` (old total-20 → **0.2/s**, steel is
   furnace-only), `green-circuits`, `red-science-scaled`,
   `green-science-scaled`, `scale-iron`, `scale-copper`, `red-circuits`,
   `blue-science-scaled`, `scale-iron-2`, `scale-copper-2`, `scale-steel`,
   `blue-circuits`, `purple-science-scaled`, `yellow-science-scaled`,
   `space-science`, `metallurgic-science`, `electromagnetic-science`,
   `agricultural-science`, `cryogenic-science`. Exact new thresholds follow
   the signed table in `docs/plans/873-rate-only-milestones-peak-latch.md`
   (source of truth: `factorio-mcp/mcp_milestones.py`).
2. **`circuit-mall` stays total-only.** It is a belt-mall-style bootstrap
   island (#875: ≥4 assemblers + ≥4 chests + ≥6 inserters placed AND ≥50
   electronic-circuit lifetime total) — no rate leg, no rate-only assertion.
3. **Thresholds are strictly above hand-craft + 1 factory (#235 credit).**
   Agent hand-crafts credit the same force production stats the snapshot
   reads, so a threshold reachable by hand-craft + a single assembling
   machine would make the quest trivial; every switched rate sits above that
   budget.
4. **`peak_1m` latching (quest-agnostic).** `get_milestones` reads the live
   1-minute rolling window; a backed-up belt (research finishing between
   techs) would drop the rate to 0/s and un-complete a finished milestone.
   The mod now latches monotonic per-`(surface, item)` high-water marks
   (`storage.milestone_peak_1m`, incl. a summed `"all"` surface), recorded
   from the last watched `{items, surfaces}` (`storage.milestone_watch`) on
   every `milestone_snapshot.get` **and** every 10s
   (`tick.lua` `script.on_nth_tick(600)` pcall-guarded sampler). The
   evaluator reads `effective = max(live, peak)` **per direction**, so the
   #818 produced-AND-consumed rule survives; `missing[]` gains a
   display-only `(peak …/s)` suffix when the latch exceeds live.
   `get_production_stats` stays a pure live-window readout (no `peak_*`).
5. **Version pins bumped (rule 9):** mod `info.json` 0.3.86 → 0.3.87 (mod
   Lua genuinely changes: `milestone_snapshot.lua` + `tick.lua`) and MCP
   `mcp_constants.SERVER_INFO` 0.3.91 → 0.3.92, sequentially.
6. **#886 closed:** the hardcoded "48" quest count is dropped from
   `docs/architecture.md`, `docs/milestones.md`, and `factorio-mcp/README.md`
   — all three now point at `factorio-mcp/mcp_milestones.py` as the SoT.

## Why

- QA loop context: the loop was **PAUSED at `oil-processing`** (runs #19/#20
  fail-closed) because the old rate-OR-total gates let lifetime totals
  complete quests without any sustained throughput, and a backed-up belt
  could un-complete finished milestones mid-run. Rate-only thresholds above
  hand-craft + 1 factory make every future run's quest gate a real
  throughput gate; `peak_1m` latching makes them stable across research
  gaps. The loop resumes radar-first after this lands.
- Hand-craft credit (#235) made "total" quests completable with zero
  automation for the smallest thresholds; rate-only + the +1-factory budget
  forces real build-outs.

## Compatibility with prior decisions

- **`decisions/milestone-quest-dag.md` (#813/#818) remains in force:** the
  square-1 DAG shape, sticky `recommended`, composite read-only
  `get_milestones` over `milestone_snapshot`, and the produced-AND-consumed
  rule are unchanged — #873 only retimes the switched gates and adds the
  latch.
- **`decisions/live-test-speedup.md` (#831/#832) remains in force:** the new
  live peak_1m test uses the shared session + `_poll` cadence.

## Verification

- Offline: `TestMilestoneQuestDag.test_873_rate_only_and_peak_latching`
  (contract derived from `mcp_milestones` exports — zero hardcoded counts,
  #885 lesson), static Lua guards (`milestone_peak_1m` / `milestone_watch` /
  `sample_peaks` / `on_nth_tick(600` in `tick.lua`), updated #813/#818
  fixtures.
- Live (fresh local save): `test_milestone_snapshot_peak_1m_latching` —
  fields present on per-surface + `"all"` rows, seeded flow latches, latch
  monotonic while the live window decays.
- Known pre-existing red: `test_get_milestones_dag_readonly_and_818` asserts
  48 on main with 49 quests (#885, deferred — do not fix here).