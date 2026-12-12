# Plan: Sustained-lab science-automation gates — v2 rebuild on `get_production_stats` (green first) + verifier execution

**GitHub issue:** #687
**Revised:** 2026-12-12 @ main c2ad14d — consultant directive (verbatim): "rebuild on get_prod_stats, the current implementation was ass". This file is an **in-place rewrite** of the v1 plan (same issue + slug; one Issue / one plan; v1 preserved in git history via plan PR #715 @ da3c60c). v1 implementation PR #716 was **closed unmerged** (branch `feat/687-sustained-lab-gates` @ 9bf4498 stays in the repo for cherry-pick). Issue #687 keeps `active-plan` / Status `Todo` — no label/status change for the revision.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Why a rebuild (v1 → v2)

v1 measured the research rate as **Δ of cumulative flow-stat output counters across ≥4 samples (60 s window)** plus a documented fallback chain (lab pack-count delta → `research_progress` delta), per-interval movement rules, and restock tolerance. The now-merged **`get_production_stats`** MCP tool (#721/#722, mod 0.3.71) exposes **direct per-item rates** (`consumed_per_sec` over a 5s/1m/10m/1h window) — one read replaces the whole Δ machinery. The consultant rejected the v1 design and ordered the rebuild on the direct-rate tool.

Defects in the closed v1 implementation that this rebuild also fixes:

1. **#719 — lab binding:** v1 `_lab_rows` matched `name == "lab"` only; the consultant's live worlds run research on **biolab** (Gleba lab type) — the gate failed closed ("lab absent in sample 0") on such worlds. v2 binds the **lab family** by role (observe row `type == "lab"`) with a name-tuple fallback.
2. **Lab inventory key:** v1 read pack presence from the lab's `inventories.output` — `get_entity_inventory` **never** returns an `output` key for labs (labs expose `input` only = `defines.inventory.lab_input`; pinned live by `factorio-mcp/test_live.py::test_lab_feed_and_set_research`: `assertIn("input", lab_inv)` / `assertNotIn("output", lab_inv)`). v1's pack-presence conjunct could never see packs via MCP. v2 reads the bound lab's **`input`** key. (The v1-era "never gate on lab input" wording conflated **flow-stat input** — production, stays 0 for labs — with the **inventory key**; corrected in the `decisions/` patch below.)

**#720 is SUBSUMED** by this rebuild: its goal (rate channel via `get_flow_count` / `get_production_stats`) is exactly v2's rate read, and its "shrink window rule if safe" outcome is delivered (2 samples + one direct read). The PR proposes closing **#719** and **#720** as subsumed — consultant decides.

## Goal

`logistic-science-automated` verifies a **working green cell** over the lab family, not slot snapshots: one specific configured assembler + belt + inserter + **that same bound lab-family entity** (`lab` or `biolab`), bound and **powered across a ≥60 s window (2 samples, span ≥60 s)**, with the target pack **present in that lab's `input` inventory** at window end, the **target-pack consumption rate non-zero over the window** — one `get_production_stats{name=<pack>, window="1m"}` read with `consumed_per_sec > 0` (the engine's trailing 1-minute window **is** the 60 s window) — and the **current research being a technology whose `science_cost.ingredients` is non-empty and includes the target pack** (the pack's own unlock tech does not count — it costs red). Critic-check and the QA milestone-run contract must **execute** the shipped verifier (`critic/verify_milestone.py`) instead of reading skill-table prose. `red-science-automated` stays as-is (hand-crafting expected at that stage); chemical deferred to a follow-up slice. Done when: predicate + window helper + verifier land with offline unit tests (fake data), skill/contract lines mirror the predicate exactly and require execution, docs/milestones text updates land, and a post-merge live run demonstrates the new gate passing on a real world (consultant watching).

### Approved-semantics mapping (consultant-approved set → where v2 keeps it)

| Approved clause (decisions/sustained-lab-gate-semantics.md) | v2 landing |
|---|---|
| bind specific lab | one bound lab-family entity, position/unit_number join across samples (#719 fix: family, not `name=="lab"`) |
| target pack present in the lab's inventory | bound lab's `input` inventory (`lab_input` — the only MCP-exposed lab key), checked at window end |
| researching a tech whose `science_cost.ingredients` is NON-EMPTY and includes the target pack; `current_research` non-nil; trigger techs fail closed | `critic/research.py::pack_tech_current` (cherry-pick from #716) |
| powered | bound lab `status != "no_power"` in **every** sample |
| red gate (hand-crafted science) UNCHANGED/exempt | `check_red_science_automated` untouched |
| chemical deferred | `check_chemical_science_automated` untouched; follow-up Issue |
| belt slots unread | unchanged — belt presence-only in the AND part; sustained evidence replaces slot snapshots |
| window: "single lab works continuously 60s + researching target-color tech + rate non-zero over the window" | 2 samples ≥60 s apart (continuity) + one `consumed_per_sec` 1m-window read (rate) — justification below |

## Design

### Window mechanism (2 samples + 1 direct rate read)

- **Sampling:** exactly the sampling the consultant's bar needs, no more. Two snapshots **≥60 s apart** (`samples` list; each `{"t": <epoch s>, "observe": …}`; span ≥60 s enforced; **<2 samples or span <60 s → fail closed**). Both samples must show the **same bound lab-family entity** (position join; `unit_number` corroboration where the `entity_inventories` payload carries it — a mid-window position/unit_number change = entity replaced → fail) and the bound lab **powered** (`status != "no_power"`) in **every** sample.
- **Rate:** ONE `get_production_stats{name="<target pack>", window="1m"}` read at window end (top-level `production_stats` key in the snapshot) → the pack row's `consumed_per_sec` strictly **> 0**. The payload's `window` must be `"1m"` (the 60 s claim depends on the engine's trailing-minute window; other windows → fail closed). **No Δ, no per-interval movement rules, no fallback chain, no restock tolerance** — the direct read replaces them (the ordered simplification). An explicit `name` always returns a row even at zero flow (#717 pinned `EXPLICIT_NAME_INCLUDES_ZERO`) → a missing row = malformed snapshot → fail closed naming the channel gap.
- **Why 2 samples and not a pure single read:** the rate read alone proves consumption during [t−60 s, t] but shows the cell's state at a single instant — it cannot see a mid-window lab replacement or an unpowered start, so it would drop the "single lab works **continuously** 60 s" half of the consultant's bar. Two samples pin the bound lab + powered across the whole window, and the rate read at t0+60 covers exactly [t0, t0+60] between them. Cost: one extra observe pair; wall-clock unchanged (~60 s, already budgeted by milestone-run timing).
- **Pack presence:** target pack count ≥1 in the bound lab's `input` inventory (`entity_inventories[<bound lab name>].inventories.input`) at **window end** (top-level `entity_inventories` = the sample-B reads). Checked once at window end, not at t0 — the approved clause is "target pack present in the lab's inventory"; in-window supply continuity is covered by the non-zero rate.
- **Fail-closed:** every missing/invalid part → `ok=false` with `detail` naming it (samples/span, lab binding, powered-everywhere, pack presence, rate channel/window, target tech). Belt slots stay unread (deliberate resolution of #687's belt-slot question: packs that moved to a belt satisfy the gate only through the bound lab's window evidence).

### Lab binding (#719)

- Lab-family row = observe row with `type == "lab"` (**role bind** — `biolab` carries entity type `"lab"`, same role the mod's own lab gating uses in `entity_inventory.lua`, which serves biolabs today) OR `name ∈ ("lab", "biolab")` (fallback for snapshots without `type`). Ghosts and non-player forces excluded (existing ghost/`_force_ok` rules).
- Bind **one** lab: the first lab-family row in observe's stable `(name, x, y)` order; identity = (position, unit_number-or-None); must match across all samples.
- `entity_inventories` lookup keyed by the **bound lab's name** (biolab world → `"biolab"`); the `observe_counts` fallback counts any of `("lab", "biolab")`.

### Target-pack tech

`critic/research.py::pack_tech_current(research, state, pack)` (cherry-pick from #716) — `current_research` **non-nil** AND the current technology's `science_cost.ingredients` **non-empty and includes** `pack`. 2.1 trigger techs (electronics, steam-power, automation-science-pack — empty ingredients → rate 0 by design) fail closed; the logistic pack's own red-cost unlock tech fails by construction (resolves #687's prose ambiguity). `pack_research_active_or_done` stays for not-yet-migrated colors.

### Structure (unchanged from today's gate)

Configured assembler (`status` not `no_recipe`/`no_power`) + belt (presence-only) + inserter (presence), player force — composed as structure ∧ sustained ∧ target-tech. The old OR-branch slot reads (`lab_packs` / `asm_packs` / `green_research` alternatives) are removed from this gate only.

### Reuse from the closed PR (#716 branch `feat/687-sustained-lab-gates` @ 9bf4498 — stays in the repo; implementor may cherry-pick + adapt)

- **Reuse:** `critic/verify_milestone.py` skeleton (CLI snapshot JSON → `{ok, check, detail}`, exit 0/1, unknown id fail-closed, sys.path self-insert) + add the `production_stats=` passthrough; `critic/research.py::pack_tech_current`; the `evaluate_milestone` `samples=` passthrough pattern (+ `production_stats=`); the verifier-execution contract (`qa/instructions.md` Critic-gate rewrite, narrow shell allows `python3 critic/verify_milestone.py *` + `../` variant in `qa/opencode.jsonc` + `player/opencode.jsonc`, `skill-library/README.md` line); `factorio-mcp/smoke_goal_critic.py` forwarding + `test_smoke_goal_critic.py` synthetic-window fixture pattern.
- **Do NOT reuse (rejected with v1):** the Δ/fallback/restock machinery and `flow_output` per-sample channel in `sustained.py`, `lab_output_pack_count` (output-key bug), `MIN_SAMPLES=4` / `MAX_GAP_S` / `MAX_FLAT_INTERVALS` rules, and `name == "lab"`-only binding.

## Engine API facts (doc citations — Factorio 2.1.27, mod 0.3.71; do not re-derive)

- **`LuaFlowStatistics.get_flow_count{name, category, precision_index, sample_index?, count?}`** — average across the precision window; "All return values are normalized to be per-tick for electric networks and **per-minute** for all other types" (<https://lua-api.factorio.com/latest/classes/LuaFlowStatistics.html>). One-minute precision = 300 samples × 0.2 s = the trailing 60 s. MCP `get_production_stats` maps `window` `5s/1m/10m/1h` → `defines.flow_precision_index` `five_seconds/one_minute/ten_minutes/one_hour` (<https://lua-api.factorio.com/latest/defines.html#defines.flow_precision_index>); engine returns items/min, the mod divides by 60 for per-sec (never `one_second` — removed in 2.1.25).
- **Direction (do not swap):** "The item production GUI shows 'consumption' on the right, thus `output` describes the item consumption numbers" (same LuaFlowStatistics page) → `category="input"` = **produced**, `"output"` = **consumed**; lab science-pack burn ⇒ `consumed_per_sec`. Probed: ai-memory `learnings/flow-statistics-2.1-quirks.md` (default/factogent).
- **MCP contract:** `get_production_stats{name/type/prefix, window, surface, include_zero, offset, limit}` → rows `{name, type, produced_per_sec, consumed_per_sec, produced_total, consumed_total}`; explicit `name` always returns the requested items even at zero flow; unknown name → `unknown item`; force `player`; never spawns (`docs/factorio-api.md` § `factogent.get_production_stats`, `factorio-mcp/README.md`, `factorio-mcp/mcp_constants.py` schema, mod `factorio-api/mod/factogent-api/production_stats.lua`).
- **Science packs are prototype type `"item"` on 2.1** (probed #717 — `type="tool"` matches nothing); the gate binds by explicit name anyway.
- **Lab family:** `lab` (vanilla), `biolab` (Space Age/Gleba — entity type `"lab"`; `LuaEntity.type` = "The entity prototype type of this entity", <https://lua-api.factorio.com/latest/classes/LuaEntity.html>; the mod's insert/get lab gating uses `entity.type == "lab"` and serves biolabs — #719 evidence).
- **Lab inventory:** Factorio 2.1 `defines.inventory.lab_input` — the lab's science-pack inventory; MCP `get_entity_inventory` exposes labs **`input` only** (no `fuel`/`output` keys), pinned live by `factorio-mcp/test_live.py::test_lab_feed_and_set_research`; `insert` `inventory=input` puts packs under that key and research consumes from it (#229 path, working QA practice). Raw-engine `get_output_inventory()` on a lab returns the pack buffer (#687 probe, qa/session1 `learnings/research-rate-derivation-factorio-2.1.md`) — a different read surface; the gate reads the MCP `input` key.
- **`get_research`** (mod remote): `current_research`, `research_progress`, `technologies[].science_cost.ingredients[{name, amount}]`; 2.1 trigger techs have empty ingredients (probed #687).
- **Lab status:** `status != "no_power"` = powered (mod observe `status_name`; existing predicate pattern).

## In scope

- **`critic/sustained.py`** (new, adapted from #716): 2-sample binding window (span ≥60 s, lab-family join, powered-everywhere), pack presence at window end (bound lab `input` key), direct rate read (`consumed_per_sec > 0`, `window == "1m"`, missing row/window fail-closed), fail-closed reasons + `detail`. Parameterized by pack name so follow-up colors reuse it.
- **`critic/research.py`:** `pack_tech_current` (cherry-pick); keep `pack_research_active_or_done` for unmigrated colors.
- **`critic/automation.py`:** rewrite `check_logistic_science_automated` → structure ∧ sustained ∧ target-tech over `samples=` + `production_stats=`; docstring records belt-slot resolution, lab-family binding, rate-direction + `input`-key facts.
- **`critic/predicates.py`:** `evaluate_milestone` passes `samples=` + `production_stats=` through (other ids ignore them).
- **`critic/verify_milestone.py`** (new, cherry-pick): CLI entrypoint; snapshot keys `state, inventory, observe, observe_counts, entity_inventories, research, production_stats, samples`; unknown id fails closed; flat-import safe.
- **Skill + contract mirror-and-execute:** `skill-library/critic-check/SKILL.md` (logistic line mirrors the predicate exactly; workflow step = assemble snapshot + **run** the verifier), `qa/instructions.md` (milestone-run Critic gate = execute the verifier), narrow shell allows in `qa/opencode.jsonc` + `player/opencode.jsonc`, `skill-library/README.md` critic-check line.
- **Docs:** `docs/milestones.md` (shipped-table row 15 + Tier 2 row), `goal-stack/milestones.py` (logistic milestone `summary` text only; id/title/mcp_reads unchanged), `critic/README.md` (predicate row + verifier usage + snapshot keys).
- **Tests** (offline, fake data; no live Factorio in CI): adapted `test_logistic_science_automated` (keep the red-only-tech + hand-craft-inventory rejection cases), new sustained/target-tech/verifier cases incl. **biolab binding** (#719) and a **lab-`input`-key regression** case (v1's output-key bug); `critic/test_verify_milestone.py` (cherry-pick + bad-JSON/unknown-id).
- **`decisions/sustained-lab-gate-semantics.md` patch** (planner files this session; PM adjusts post-implementation if wording shifts): direct 1m rate read replaces the Δ machinery; lab-family binding; `input`-key correction; #720 subsumed.
- Why one PR: ~500–750 net lines across ~17 files (2 new modules, predicate + helper changes, tests, docs/skill lines, two allowlist entries); one concern (gate semantics + execution path). Under the 1000-line CI bound; module shape preserved (no megafiles).

## Out of scope

- **Other science colors** (`chemical-science-automated`, Tier 4b/5 colors): current predicates unchanged. Follow-up slice (PM to open Issue): migrate each color to this mechanism. The `critic-check` chemical line stays as-is until then.
- `red-science-automated` semantics (deliberately unchanged; hand-craft OK).
- New MCP tools / mod changes (observe `unit_number` exposure, `recipe` on observe #136/#505, lab `output`-key exposure) — noted as future tightening, not done here.
- Belt-content reads (`belt_contents` #583) — the belt-slot question is resolved **against** reading belt slots.
- Milestone-run timing/curriculum retargeting beyond the #687 gate itself.
- Closing #719/#720 (proposed in the PR body; consultant decides).

## Player skills

Play-touching slice (critic gate the player/QA executes):

- **Update** `skill-library/critic-check/SKILL.md`: (a) logistic Pass column mirrors the new predicate exactly — "configured assembler + belt + inserter + **same** bound lab-family entity (`lab`/`biolab`, position/unit_number joined) powered across a 2-sample ≥60 s window AND target pack present in that lab's `input` inventory AND `get_production_stats{name=pack, window="1m"}` `consumed_per_sec > 0` AND current research requires the target pack (non-empty `science_cost.ingredients` incl. the pack; the pack's own unlock tech does NOT count — it costs red)"; (b) workflow step: build the snapshot JSON from the listed reads (incl. the single `production_stats` read at window end) and **execute** `python3 critic/verify_milestone.py <id> '<snapshot-json>'` — verdict = the script's `ok` + `detail`; the prose table is the read-list guide only. How-only; surface-agnostic; ships in the same implement PR.
- **Update** `skill-library/README.md` critic-check line (verifier execution) + player shell-allow note.
- **Allowlists:** `qa/opencode.jsonc` + `player/opencode.jsonc` — one narrow entry each (cherry-pick): `python3 critic/verify_milestone.py *` + `python3 ../critic/verify_milestone.py *` (read-only verifier; no world writes). No other allowlist widening.
- `qa/instructions.md` milestone-run Critic-gate section: execution requirement (contract, not skill — same PR; cherry-pick v1 wording).

## Steps

1. `critic/sustained.py` — adapt from the closed branch: drop the Δ/fallback/restock machinery, the `flow_output` channel, and `name=="lab"`-only binding; add lab-family binding (`type == "lab"` OR name ∈ ("lab","biolab")), 2-sample/span rules (≥2 samples, span ≥60 s, bound-lab join, powered-everywhere), pack presence at window end (bound lab `input` key), direct rate read (`consumed_per_sec > 0`, `window == "1m"`, missing row/window fail-closed). Pure helpers over sample dicts; unit-testable without Factorio.
2. `critic/research.py` — cherry-pick `pack_tech_current(research, state, pack)`; keep `pack_research_active_or_done` for not-yet-migrated colors.
3. `critic/automation.py` — rewrite `check_logistic_science_automated(..., samples=…, production_stats=…)` to structure ∧ sustained ∧ target-tech; docstring records belt-slot resolution + engine facts (rate direction, lab `input` key, lab family). `critic/predicates.py` `evaluate_milestone` passes `samples=` + `production_stats=` through (new kwargs; other ids ignore them).
4. `critic/verify_milestone.py` — cherry-pick the CLI; snapshot keys incl. `production_stats`; unknown id fails closed; sys.path self-insert.
5. Tests — `critic/test_critic.py`: adapt `test_logistic_science_automated` (keep the red-only-tech + hand-craft-inventory rejection case, now with a synthetic window on the red tech → still `assertFalse`); add a pass case (2-sample window span ≥60 s, lab-family row, lab `input` packs, `consumed_per_sec > 0` @ `window="1m"`, current = green-cost tech) and fail cases (<2 samples; span <60 s; lab row missing/replaced mid-window; one unpowered sample; pack absent; rate 0; `window != "1m"`; missing `production_stats`; current = empty-ingredients trigger tech; current = pack's own red-cost unlock tech; missing samples → fail closed). Add a **biolab** pass case (#719) and a **lab-`input`-key regression** case (an `output`-keyed lab payload must NOT satisfy pack presence). New `critic/test_verify_milestone.py` (cherry-pick + CLI happy path / unknown id / end-to-end fail-closed / bad JSON). All fake/sample-based — Offline CI green (`python3 -m unittest discover -s critic -v`, already wired in `.github/workflows/ci.yml`).
6. Docs/skills/contracts — cherry-pick + adapt: `skill-library/critic-check/SKILL.md` (mirror + execute workflow), `skill-library/README.md` (critic-check line + player allow note), `qa/instructions.md` (milestone-run Critic gate requires verifier execution; fail closed on unknown id), `qa/opencode.jsonc` + `player/opencode.jsonc` (narrow verifier shell allow), `docs/milestones.md` (rows 15 + Tier 2), `goal-stack/milestones.py` (logistic summary), `critic/README.md` (row + verifier usage + snapshot keys).
7. `factorio-mcp/smoke_goal_critic.py` (+ `test_smoke_goal_critic.py`) — forward `samples` + `production_stats`; full-ladder fixture carries a synthetic passing window (cherry-pick pattern). Live smoke default target red — unchanged.
8. decisions/ patch — `decisions/sustained-lab-gate-semantics.md` (planner files this session; PM adjusts post-impl).
9. Open implement PR (conventional `feat:` commit, references #687; body proposes closing #719/#720 as subsumed), different-agent review, consultant merge.
10. **Post-merge live verification** (below).

## Live-verification step (post-merge; NOT offline CI)

After the implement PR merges, run a **QA `milestone-run`** targeting `logistic-science-automated` (or a coordinator live session) per the `start-factorio-session` skill checklist (server up, MCP/mod version pins ≥ 0.3.71 so `get_production_stats` exists, run-monitor). The worker assembles the 2-sample snapshot + the single `production_stats` read from the live world and **executes** `verify_milestone.py` — the consultant wants to **see** the new gate pass on a real world (join-and-watch / `FACTOGENT_ANNOUNCE=1`). A **biolab** world exercises the #719 fix end-to-end. A live pass is recorded on the run's `milestone-runs/` page (qa scope); a fail is a blocking finding (friction Issue + planner follow-up), not a silent retry. This also unblocks the green milestone-run named as a prerequisite on the pinned `current-target.md` page.

## Done when

- [ ] `logistic-science-automated` passes **only** with: bound cell structure ∧ 2-sample ≥60 s window (same bound lab-family entity, powered every sample) ∧ target pack in the bound lab's `input` inventory ∧ `consumed_per_sec > 0` (@ `window="1m"`) ∧ active target-pack tech (non-empty ingredients). Red-only current tech, empty-ingredient trigger tech, hand-craft inventory, belt-only packs, stalled lab (zero rate), short window, missing samples/`production_stats`, wrong window, and `name=="lab"`-only blindness (biolab world) all fail closed / are covered by tests.
- [ ] `red-science-automated` unchanged (existing tests still pass unmodified for red).
- [ ] `critic/verify_milestone.py` executes any milestone id from a snapshot JSON; unknown id fails closed; exit codes 0/1.
- [ ] Offline CI green (`critic` discover; no live Factorio in CI).
- [ ] `critic-check` SKILL logistic line mirrors the predicate exactly; workflow + `qa/instructions.md` milestone-run gate require **executing** the verifier; narrow shell allows in both `opencode.jsonc` files (no other widening).
- [ ] `docs/milestones.md`, `goal-stack/milestones.py` (summary), `critic/README.md` updated; chemical line untouched (follow-up slice named).
- [ ] `decisions/sustained-lab-gate-semantics.md` patched (direct 1m rate read; lab-family binding; `input`-key correction; #720 subsumed).
- [ ] Post-merge: live QA/player run executes the verifier against a live world; pass observed (consultant watching) and recorded on the `milestone-runs/` page.

## Risks / open questions

- **Stockpile caveat (accepted):** hand-crafted packs / packs on a belt do **not** pass; only the bound lab's window evidence does (deliberate per consultant direction + `docs/milestones.md` design principle 2; the #1/#2 run state — packs on belt — is exactly what the old OR-branch half-accepted and this gate rejects-until-working).
- **Strictness — active tech required:** a completed green tech with nothing queued fails (window must end on an active pack tech). QA queues the next pack tech with `set_research` (an allowed honest-play MCP write on milestone-run).
- **Wall-clock cost:** ~60 s per green-gate verification (2 samples); milestone-run "beat the clock" benchmarks already absorb one extra minute per gate.
- **Rate granularity:** `consumed_per_sec` is force-level (summed across surfaces by default) — a different lab's consumption could in principle satisfy it. Bounded by the other conjuncts: the bound lab must hold the pack, be powered across the window, and research a pack-requiring tech. Same granularity the v1 probes used (force-level flow stats). Per-lab rate would need a mod change (out of scope).
- **Biolab half-speed:** biolab drains packs at ~half speed (wiki) — rate stays > 0, no gate change needed; noted for timing benchmarks.
- **Sampler honesty:** the 2 samples are worker-assembled (t0 / t0+60); the verifier trusts the snapshot like every critic predicate. The span rule + the witnessed live run (consultant watching) are the mitigation.
- **Open:** none blocking. Follow-up slice (PM opens Issue): migrate `chemical-science-automated` (and later colors) to this mechanism; then Tier 4b/5 colors.