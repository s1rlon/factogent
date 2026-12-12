# Plan: Sustained-lab science-automation gates (green first) + verifier execution

**GitHub issue:** #687
**After merge:** #714 @ da3c60c (main HEAD at plan time)

> **Amended 2026-12-12 (consultant-directed):** the sustained-window evidence rule now requires lab pack presence **and** a non-zero research rate (flow-stat output-counter delta) — probe-grounded; see Measurement design + "Engine-surface facts". Everything else (red gate, chemical deferral, belt slots unread, verifier execution, live verification) unchanged.

## Goal

Make `logistic-science-automated` (and the mechanism future colors reuse) verify a **working green cell**, not slot snapshots: one specific configured assembler + belt + inserter + **that same powered lab**, with the lab **sustaining continuous operation for 60 s** (sampled window: the correct science packs are in the lab **and** the research rate is non-zero — flow-stat output-counter delta — across the window) and the **active research being a technology whose `science_cost.ingredients` is non-empty and includes the target pack** (the pack's own unlock tech does not count — it costs red). Critic-check and the QA milestone-run contract must **execute** the canonical predicate (via a shipped verifier script) instead of reading skill-table prose. `red-science-automated` stays as-is (hand-crafting expected at that stage). Done when: predicate + sustained helper + verifier land with offline unit tests (fake samples), skill/contract lines mirror the predicate exactly and require execution, docs/milestones text updates land, and a post-merge live run demonstrates the new gate passing on a real world (consultant watching).

## In scope

- **General mechanism** (new `critic/sustained.py`): window-sampling evaluation over per-sample snapshots — span/sample-count/gap rules, powered-throughout, lab-output pack presence, rate-non-zero evidence via flow-stat output-counter delta (documented fallback chain: lab pack-count delta → `research_progress` delta) with restock tolerance. Parameterized by pack name so follow-up colors reuse it.
- **Target-pack active-research helper** (`critic/research.py`): `pack_tech_current(research, state, pack)` — current tech (get_research `current_research` or player force) whose `science_cost.ingredients` contains `pack`. By construction the pack's own unlock tech (red-cost) never satisfies it.
- **`logistic-science-automated` rewrite** (`critic/automation.py`): new semantics (structure AND sustained AND target-tech) over a `samples=` window; docstring documents the belt-slot resolution (deliberate: sustained flow replaces slot snapshots; packs that moved to a belt still pass only via sustained lab evidence, belt stays presence-only in the AND part). Old OR-branch slot reads removed from this gate only.
- **Verifier entrypoint** (new `critic/verify_milestone.py`): `python3 critic/verify_milestone.py <milestone-id> '<snapshot-json>'` → prints `{ok, check, detail}`, exit 0/1. Snapshot keys: `state`, `inventory`, `observe`, `observe_counts`, `entity_inventories`, `research`, `samples` (each sample carries the `flow_output` rate channel — measurement design). Flat-import safe (inserts own dir on `sys.path`). Unknown id → fail closed.
- **Skill + contract mirror-and-execute**: `skill-library/critic-check/SKILL.md` — logistic line mirrors the predicate exactly (no ambiguous "green-pack tech" phrasing); workflow requires assembling the snapshot and **running the verifier** for the gate verdict. `qa/instructions.md` — milestone-run Critic gate line requires executing the verifier (prose table is documentation, not the gate). Narrow shell allow for the verifier in `qa/opencode.jsonc` (`python3 ../critic/verify_milestone.py *`) and `player/opencode.jsonc` (`python3 ../critic/verify_milestone.py *`); `skill-library/README.md` critic-check line updated to mention execution.
- **Docs**: `docs/milestones.md` (shipped-table row 15 + Tier 2 row), `goal-stack/milestones.py` (logistic milestone `summary` text only; id/title/mcp_reads unchanged), `critic/README.md` (predicate table row + verifier usage).
- **Tests** (offline, fake/sample-based; no live Factorio in CI): adapted `test_logistic_science_automated` + new sustained/target-tech/verifier cases in `critic/test_critic.py` (+ `critic/test_verify_milestone.py`).
- **decisions/ backport**: `decisions/sustained-lab-gate-semantics.md` (Decision/Why/Consequences: sustained window replaces belt-slot OR-branch; target-color-tech by science-cost construction; rate evidence = flow-stat output delta — probe-established: no engine rate field exists, lab consumption counts as output; red stays hand-craft-OK) — filed by planner this session; PM patches after implementation if wording shifts.

Why one PR: ~450–650 net lines across 10 files (one new module, one new entrypoint, predicate + helper changes, tests, docs/skill lines, two allowlist entries); all one concern (gate semantics + execution path).

## Out of scope

- **Other science colors** (`chemical-science-automated`, Tier 4b/5 colors): keep their current predicates in this slice. Follow-up slice (PM to open Issue): migrate each to the sustained mechanism (same pattern, one PR per color or a small batch). The `critic-check` table line for chemical stays as-is until then.
- `red-science-automated` semantics (deliberately unchanged).
- New MCP tools / mod changes (observe `unit_number` exposure, `recipe` on observe #136/#505) — noted as future tightening, not done here.
- Belt-content reads (`belt_contents` #583) — the belt-slot question is resolved **against** reading belt slots, not by adding them.
- Milestone-run timing/curriculum retargeting beyond the #687 gate itself.

## Player skills

Play-touching slice (critic gate the player/QA executes):

- **Update** `skill-library/critic-check/SKILL.md`: (a) logistic Pass column mirrors the new predicate exactly — "configured assembler + belt + inserter + **same** powered lab (position/unit_number bound) **AND** that lab sustains ≥60 s continuous operation (≥4 samples, span ≥60 s: target pack present in the lab's pack inventory **AND** non-zero research rate — flow-stat output-counter Δ>0 across the window, per-interval movement preferred with one-sample restock tolerance — powered throughout) **AND** current research requires the target pack (non-empty `science_cost.ingredients` incl. the pack; the pack's own unlock tech does NOT count — it costs red)"; (b) workflow step: build the snapshot JSON from the listed reads and **execute** `python3 critic/verify_milestone.py <id> '<json>'` — verdict comes from the script's `ok`, prose table is the read-list guide only. How-only; surface-agnostic; ships in the same implement PR.
- **Update** `skill-library/README.md` critic-check line (verifier execution) + player shell-allow note (second narrow allow).
- **Allowlists**: `qa/opencode.jsonc` + `player/opencode.jsonc` — one narrow entry each: `python3 ../critic/verify_milestone.py *` (read-only verifier; no world writes). No other allowlist widening.
- `qa/instructions.md` milestone-run Critic-gate section: execution requirement (contract, not skill — same PR).

## Measurement design (concrete — implement exactly this)

**Window & samples.** 60-second wall-clock window. **≥4 samples**, first-to-last **span ≥60 s**, max gap between consecutive samples **≤20 s** (polling-jitter tolerance; canonical cadence t0/+20 s/+40 s/+60 s). Each sample: `{"t": <epoch s>, "observe": …, "entity_inventories": …, "research": …, "flow_output": {"<target pack>": <n>}}` (bounded reads: filtered observe for the cell, `get_entity_inventory` for bound assembler + lab, `get_research`, and the flow-statistics **output** counter `stats.get_output_count("<target pack>")` for the bound lab's pack — the rate channel, see "Engine-surface facts"). `flow_output` is the target pack's cumulative output count at sample time; the gate reads the **delta** between samples.

**Binding.** The cell = one configured assembler (`status` not `no_recipe`/`no_power`) + belt (presence-only) + inserter (presence) + one powered lab (`status != "no_power"`). Assembler and lab are bound by **position** (observe rows carry position; `get_entity_inventory` resolves position+name and returns `position` + `unit_number`). Engine limit: observe has no `unit_number`, so position is the cross-sample join key and the payload `unit_number` corroborates identity where present — a mid-window `unit_number` change for the bound lab fails (entity replaced).

**Sustained operation (bound lab, over the window) — consultant amendment 2026-12-12.** All four hold (evidence is now **packs in the lab + non-zero research rate**, probe-grounded — see "Engine-surface facts" below; the old progress-growth rule is subsumed by the rate rule, the probe cross-validated the channels as equivalent up to constant scale):
1. **Correct science packs in the lab.** Target pack present in the bound lab's pack inventory at the window samples — read the lab's **output** side (`lab:get_output_inventory()`; the probe found the packs there, and consumption decrements it stepwise). Do **not** gate on lab `input` / `get_input_count` — lab consumption counts as OUTPUT and input stays 0 (probe-confirmed). Restock tolerance kept: at most **one** sample may lack pack presence (brief starvation between deliveries does not fail).
2. **Rate non-zero across the window** (the consultant's "research rate non-zero for the last 60 s"). Δ `stats.get_output_count("<target pack>")` strictly **> 0** between t0 and t0+60. Preferred shape: **per-consecutive-sample non-zero movement** (each interval shows Δ > 0), with the existing restock tolerance (at most one flat interval tolerated while the window Δ stays > 0). Fallback chain if the flow-stat channel is missing/unreadable in a sample, each documented in the predicate docstring + `detail`: **(a)** lab output-inventory pack-count delta (per-lab, same packs/min semantics) → **(b)** `force.research_progress` delta (progress/min = packs/min × pack energy ÷ tech total energy; scale depends on tech cost). An idle lab (window Δ = 0, no fallback movement) fails. Mid-window tech switches need no special rule: consumption only continues while the current tech requires the target pack; a switch to a non-pack tech zeroes the rate → fails closed.
3. **Target-color tech gate** — see next section: non-empty `science_cost.ingredients` including the target pack at window end; `current_research` non-nil.
4. **Powered lab every sample** (unchanged) — lab present and not `no_power` in **every** sample.

**Target-color tech (final sample).** `current_research` is **non-nil**, and the **current** research is a technology whose `science_cost.ingredients` is **non-empty and includes the target pack**. Non-empty matters: 2.1 trigger techs (electronics, steam-power, automation-science-pack) have **empty** ingredients → rate 0 by design (probe-confirmed), so an empty-ingredient current tech fails even with packs in the lab. `logistic-science-pack`'s own unlock tech costs red only → fails by construction (resolves #687's prose ambiguity). Mid-window transitions are covered by the rate rule (item 2); the window must **end** on an active pack-requiring tech (fail closed otherwise — the cell must be running green research now).

**Fail-closed.** Missing `samples`, span <60 s, or <4 samples → `ok=false` with `detail` naming the missing part. Window rate Δ = 0 (no fallback movement) → fail. Missing `flow_output` channel with no usable fallback (lab pack-count delta, then progress delta) → fail, `detail` naming the channel gap. Belt-slot OR-branch removed: packs that moved to a belt no longer satisfy the gate directly; they satisfy it only through sustained lab evidence (this is the deliberate resolution of #687's belt-slot question — recorded in the predicate docstring + `decisions/` page).

**Consumers.** Verifier script passes `samples` through `evaluate_milestone`; QA/player assemble the snapshot from the skill's read list and execute the script; verdict = script's `ok` + `detail`.

**Engine-surface facts (probed 2026-12-12 — Factorio 2.1.27, mod 0.3.69; do not re-derive).** Source: QA per-feature probe, memory page `learnings/research-rate-derivation-factorio-2.1.md` (workspace `qa`, project `session1`).

- **No direct engine rate field exists.** LuaForce/LuaTechnology rate-like guesses (`research_rate`, `science_per_minute`, …) all strict-key error; the UI "Science per minute" is reachable only via derivable channels — hence the flow-stat rate rule above.
- **Output-counter surprise:** lab pack consumption increments the flow-statistics **output** count (`stats.get_output_count("<pack>")`); `get_input_count` stays 0 for labs — never gate on input. Unknown item name errors "Unknown item name" (validates the pack-name binding).
- **Dot-calls required** for `stats.get_input_count` / `stats.get_output_count` and entity `damage` / `destroy` / `mine` — colon-call → "bad self" / arg-count errors (self is not auto-bound).
- **Structured reads:** inside `/silent-command` (factogent-api mod) use `remote.call("factogent","get_research",{...})` — JSON args to `factogent.*` RCON methods get mangled by Factorio command parsing. **`error(msg)` is the only way to get text back** from RCON Lua (`game.print` invisible).

## Steps

1. `critic/sustained.py` — window rules (span/count/gap, powered-throughout, lab-output pack presence, rate-non-zero via output-count delta with documented fallback chain + restock tolerance) as pure helpers over sample dicts; unit-testable without Factorio.
2. `critic/research.py` — add `pack_tech_current(research, state, pack)`; keep `pack_research_active_or_done` for not-yet-migrated colors.
3. `critic/automation.py` — rewrite `check_logistic_science_automated(..., samples=...)` to structure ∧ sustained ∧ target-tech; docstring records belt-slot resolution; `critic/predicates.py` `evaluate_milestone` passes `samples` through (new kwarg; other ids ignore it).
4. `critic/verify_milestone.py` — CLI entrypoint (snapshot JSON argv → CheckResult JSON; exit 0/1; unknown id fail-closed; sys.path self-insert; sample payload carries the `flow_output` rate channel).
5. Tests — `critic/test_critic.py`: adapt `test_logistic_science_automated` (keep the red-only-tech + hand-craft-inventory rejection case, now with a synthetic window on the red tech → still `assertFalse`); add pass case (synthetic 4-sample window: `flow_output` counters moving, powered, target pack present in lab output) and fail cases (span <60 s; <4 samples; window rate Δ=0; flat intervals beyond the restock tolerance; one unpowered sample; current = empty-ingredients trigger tech; current = pack's own red-cost unlock tech; missing samples → fail closed; fallback-channel use surfaced in `detail`). Fake samples now include the flow-stat `flow_output` counter channel. New `critic/test_verify_milestone.py`: CLI happy path + unknown id + sustained gate end-to-end via `evaluate_milestone`. All fake/sample-based — offline CI (`python3 -m unittest discover -s critic -v`, already wired in `.github/workflows/ci.yml`).
6. Docs/skills/contracts — `skill-library/critic-check/SKILL.md` (mirror + execute workflow), `skill-library/README.md` (critic-check line + player allow note), `qa/instructions.md` (milestone-run Critic gate requires verifier execution; fail closed on unknown id), `qa/opencode.jsonc` + `player/opencode.jsonc` (narrow verifier shell allow), `docs/milestones.md` (rows 15 + Tier 2), `goal-stack/milestones.py` (logistic summary), `critic/README.md` (row + verifier usage).
7. decisions/ backport — file/patch `decisions/sustained-lab-gate-semantics.md` (planner files; PM adjusts post-impl).
8. Open implement PR (conventional `feat:` commit), different-agent review, consultant merge.
9. **Post-merge live verification** (below).

## Live-verification step (post-merge; NOT offline CI)

After the implement PR merges, run a **QA `milestone-run`** targeting `logistic-science-automated` (or a coordinator live session) per the `start-factorio-session` skill checklist (server up, MCP/mod version pins, run-monitor). The worker assembles the sampling snapshot from the live world and **executes** `verify_milestone.py` — the consultant wants to **see** the new gate pass on a real world (join-and-watch / `FACTOGENT_ANNOUNCE=1`). This also unblocks the green milestone-run named as a prerequisite on the pinned `current-target.md` page. A live pass is recorded on the run's `milestone-runs/` page (qa scope); a fail is a blocking finding (friction Issue + planner follow-up), not a silent retry.

## Done when

- [ ] `logistic-science-automated` passes **only** with: bound cell structure ∧ ≥60 s sustained window (packs in lab output ∧ non-zero rate ∧ powered every sample) ∧ active target-pack tech (non-empty ingredients); red-only current tech, empty-ingredient trigger tech, hand-craft inventory, belt-only packs, stalled lab (zero rate), short window, and missing samples all fail closed.
- [ ] `red-science-automated` unchanged (existing tests still pass unmodified for red).
- [ ] `critic/verify_milestone.py` executes any milestone id from a snapshot JSON; unknown id fails closed; exit codes 0/1.
- [ ] Offline CI green (`critic` discover; no live Factorio in CI).
- [ ] `critic-check` SKILL logistic line mirrors the predicate exactly; workflow + `qa/instructions.md` milestone-run gate require **executing** the verifier; narrow shell allows in both `opencode.jsonc` files (no other widening).
- [ ] `docs/milestones.md`, `goal-stack/milestones.py` (summary), `critic/README.md` updated; chemical line untouched (follow-up slice named).
- [ ] `decisions/sustained-lab-gate-semantics.md` filed (Decision/Why/Consequences incl. belt-slot resolution + flow-stat rate channel).
- [ ] Post-merge: live QA/player run executes the verifier against a live world; pass observed (consultant watching) and recorded on the `milestone-runs/` page.

## Risks / open questions

- **Stockpile caveat (accepted):** a stockpile of green packs — hand-crafted or sitting on a belt — does **not** pass; only sustained lab operation does. Deliberate per consultant direction and `docs/milestones.md` design principle 2 (anti-hand-craft / capability gates); the #1/#2 run state (packs on belt) is exactly what the old OR-branch half-accepted and the new gate rejects-until-working.
- **Strictness — active tech required:** a completed green tech with nothing queued fails (window must end on an active pack tech). Accepted per "the **active** research … is a technology"; QA queues the next pack tech with `set_research` (an allowed honest-play MCP write on milestone-run).
- **Wall-clock cost:** every green-gate verification now costs ≥60 s of sampling; milestone-run "beat the clock" benchmarks absorb one extra minute per gate. Accepted.
- **Sampling granularity:** Factorio labs consume in bursts/stepwise (probe: visible at 30-tick sampling); a lab fed at least once per 20 s interval shows output-counter movement. A lab starved for the whole window correctly fails (window Δ = 0). If live runs show bursty false-negatives, widen the restock tolerance (more flat intervals tolerated / ≥2→≥1 presence sample) in a follow-up — not now.
- **Binding limits:** observe lacks `unit_number`; position-join + payload corroboration is the best current engine surface. If the mod later exposes `unit_number` on observe rows, tighten binding (future slice).
- **Verifier argv size:** snapshot must stay bounded (filtered observe + 2 entity inventories + research + 4 samples); skill guidance keeps reads minimal. If quoting proves brittle in the shell scanner, fall back to a `--stdin` mode (still allowlisted) — implementor's call within this shape.
- **Open:** none blocking. Follow-up slice (PM opens Issue): migrate `chemical-science-automated` (and later colors) to the sustained mechanism; then Tier 4b/5 colors.