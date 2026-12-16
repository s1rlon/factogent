# Staging: #882 working-setup milestones + `nuclear-power` leaf

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/working-setup-milestones-nuclear-leaf.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan PR #883 SIGNOFF; implemented per plan)

1. **9 of the 11 placement-only milestones now verify a working setup.**
   `steam-power`, `defense`, `power-expansion`, `oil-processing`,
   `vulcanus-foundry`, `fulgora-em-plant`, `gleba-biochamber`,
   `aquilo-cryo-plant`, `fusion-power` each gained a working-setup conjunct:
   `placed_connected` (wired into an electric network), `placed_armed`
   (live turret), and/or a total-only `fluid_produced` conjunct (a machine
   actually ran). Exact gates/hints follow the signed plan
   `docs/plans/882-tighten-placement-milestones-and-nuclear.md` (source of
   truth: `factorio-mcp/mcp_milestones.py`).
2. **`scale-mining` stays placement-only on purpose.** The belt-fed drill
   proof is follow-up #889; the belt-fed drill/boiler halves stay OPEN
   #866/#870 — no `belt_fed` fiction in this slice.
3. **Three quest-agnostic snapshot primitives** (`milestone_snapshot.lua`,
   request keys derived DAG-side by `snapshot_request_args`):
   - `fluid_production` — per-surface + summed `"all"` fluid rows via
     `force.get_fluid_production_statistics(surface)` (same dot-call
     family, no quality tables, `prototypes.fluid` guard for base-only
     saves). **Total-only, no `peak_1m` latch** — every fluid check in this
     slice is a bootstrap/working proof.
   - `placed_connected` — `is_connected_to_electric_network()` under pcall
     per entity.
   - `placed_armed` — type dispatch: ammo-turret `turret_ammo` inventory
     non-empty; electric-turret network-connected + buffer energy > 0;
     fluid-turret `get_fluid_contents()` non-empty with any amount > 0
     (`get_fluid_count() > 0` fallback).
4. **Fluid turret reads the real 2.1 API (audit blocker 1).** Factorio 2.0
   removed `LuaEntity.fluidbox` / `LuaFluidBox`; a pcall around the removed
   2.0 shape would silently report every flamethrower turret unarmed
   (defense-gate false-negative). The static contract test bans `fluidbox`
   / `LuaFluidBox` in `milestone_snapshot.lua` code (comments explaining
   the ban are stripped first).
5. **`nuclear-power` optional leaf joins the DAG** (tier 4, prereq
   `blue-science-scaled`, appended at the end of the Tier 4 block): placed
   reactor + heat exchanger + wired steam turbine, produced uranium-fuel-
   cell ≥1, produced steam ≥100. Lightweight nuclear proof — it does NOT
   absorb the fuller uranium chain / stricter working-reactor proof of
   OPEN #857. Optional + `recommended_milestone()` prefers non-optional, so
   the paused milestone-run loop's recommendation order is unaffected.
6. **Aquilo gate proves the cryo plant itself.** `fluid_produced_all`
   fluoroketone-hot (the plant's exclusive recipe output); ammonia is an
   INPUT — proving ammonia would prove the wrong machine (ammoniacal
   solution separation). The hint carries the full ammonia route.
7. **Version pins bumped (rule 9):** mod `info.json` 0.3.87 → 0.3.88 (mod
   Lua genuinely changes: `milestone_snapshot.lua`) and MCP
   `mcp_constants.SERVER_INFO` 0.3.92 → 0.3.93, sequentially.
8. **Honest counts (#885 lesson):** the "49" literals dropped from
   `README.md` + `run-monitor/README.md`; `run-monitor` test derives the
   catalog size from `len(mcp_milestones.MILESTONES)`. Zero new hardcoded
   counts anywhere.
9. **#888 fold-in (row-scoped):** the Fluidboxes URL-map row in
   `docs/factorio-lua-api.md` now points at `LuaEntity.html` (runtime
   fluidbox reads/writes) — the dead `LuaFluidBox.html` link is gone. The
   map-wide dead-link sweep stays OPEN #888.

## Why

- The placement-only gates let a quest "complete" with machines that don't
  work (unwired engines, unpowered/unloaded turrets, unrefined oil). The
  north star is a *working* factory; working-setup gates make every future
  run's gate a real capability gate.
- QA-loop context: the loop was **PAUSED at `oil-processing`** and resumes
  **radar-first**; the 9 tightened gates + the nuclear node shape the
  gates future runs are measured against.
- The fluidbox ban is a defense-gate correctness fix, not style: the
  removed 2.0 API under pcall is a silent false-negative factory.

## Compatibility with prior decisions

- **`decisions/milestone-quest-dag.md` (#813/#818) remains in force:** the
  mod never hardcodes quest names (Python-side evaluation is SoT); the
  square-1 DAG shape, sticky `recommended`, and produced-AND-consumed rule
  are unchanged.
- **#873 rate-only + `peak_1m` latching remains in force:** none of the 9
  tightened quests is rate-only, and fluid rows intentionally carry no
  latch (total-only checks); item rows keep `max(live, peak)`.
- **#885 (OPEN) stays red, untouched:** the existing live test's hardcoded
  48/46 literals are reported, not fixed; zero new hardcoded counts.
- **#857 (OPEN) not absorbed:** `nuclear-power` is a lightweight leaf; the
  stricter working-reactor proof stays there.

## Verification

- Offline: `TestMilestoneQuestDag.test_882_working_setup_tightening`
  (bare placement fails with named `missing[]`, working snapshots complete,
  nuclear metadata, scale-mining boundary), extended
  `test_milestone_snapshot_lua_contract` (new keys/guards/dot-calls/pcall +
  fluidbox ban), `snapshot_request_args` coverage incl. the new routing
  lists, run-monitor derived count.
- Live (fresh local base-only save):
  `test_milestone_snapshot_882_working_primitives` — fluid rows present +
  molten-iron zero via the `prototypes.fluid` guard; gun-turret armed 0→1
  with firearm-magazine; flamethrower-turret armed 0→1 with crude-oil in
  its fluidbox (the real 2.1 shape); steam-engine connected 0→1 beside a
  small-electric-pole.
- Known pre-existing red: `test_get_milestones_dag_readonly_and_818`
  asserts 48/46 with the DAG at 50 quests (#885, deferred — do not fix
  here).