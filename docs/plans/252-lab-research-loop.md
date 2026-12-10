# Plan: First lab research loop (goal-stack / critic / skills)

**GitHub issue:** [#252](https://github.com/s1rlon/factogent/issues/252)
**After merge:** [#251](https://github.com/s1rlon/factogent/pull/251) @ `189631f` (lab `lab_input` feed + MCP `get_research` / `set_research` / #229). Prior unlock path: craft taxonomy [#227](https://github.com/s1rlon/factogent/issues/227) / [#233](https://github.com/s1rlon/factogent/pull/233); craft → production stats [#235](https://github.com/s1rlon/factogent/pull/239). Board: [#199](https://github.com/s1rlon/factogent/issues/199) remainder sequenced as [#253](https://github.com/s1rlon/factogent/issues/253) (`set_recipe`), [#254](https://github.com/s1rlon/factogent/issues/254) (rotate / pickup).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#252](https://github.com/s1rlon/factogent/issues/252) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed [#229](https://github.com/s1rlon/factogent/issues/229)). Do **not** fold `#253` / `#254` / character reliability [#198](https://github.com/s1rlon/factogent/issues/198) into this feature PR.

| Queue | Why separate |
|---|---|
| **#252 (this plan)** | Critical path: teach + verify **researching with a lab** now that MCP primitives exist |
| #253 | `set_recipe` — needed to *automate* science after Automation unlock; not required to complete hand-fed lab research |
| #254 | Rotate / ground pickup — placement recovery; parallel-friendly |
| #199 | Audit umbrella — leave open until remainder Issues advance; not the delivery Issue |

## Goal

Close the **research-with-a-lab** play loop on top of shipped Factorio MCP primitives: after the agent can hold red packs and craft/place a `lab`, it can **power the lab**, **feed packs** (`insert` → `lab_input`), **queue a technology** (`set_research`), and **prove completion** via live `get_research` / `get_state` (never achievements). Done means: `goal-stack/` + `critic/` extend past `automation-science-held`; thin OpenCode skill(s) teach the how-only compose path; a no-LLM smoke exercises place → power → feed → set → verify; docs/skills stop saying “lab deferred.” **Agents do not merge.**

## Today on `main` (`189631f`)

| Piece | Behavior |
|---|---|
| Mod / MCP | **0.3.16** / **0.3.13** — `lab` `input` = `lab_input`; `get_research` + `set_research` shipped (#251) |
| `goal-stack/` / `critic/` | Curriculum ends at **`automation-science-held`**; no lab / research-completed milestones |
| Skills | `make-red-science` / `goal-stack` / `critic-check` still mark lab feed / research writes as **deferred** |
| Smokes | `smoke_red_science.py` stops at pack held (lab *item* craft for 2.1 unlock only — does not place/feed/research) |
| Power | Labs need electricity; unpowered labs leave `research_progress` at 0 even when queued + fed (documented in `docs/factorio-api.md`) |
| Missing MCP for *this* loop | None for the happy path — compose existing `craft` / `place` / `insert` / `get_entity_inventory` / `observe*` / `get_research` / `set_research` / `get_state` |

### Root cause (binding)

Primitives landed; the **player-facing research loop** did not. Curriculum, critic, skills, and smoke still treat “first red-science research” as out of scope, so QA/`player` cannot treat researching with a lab as a reachable gate.

Architecture stays: OpenCode client skills + Python `goal-stack/` / `critic/` packages (same exposure as #12/#13) — **not** new composite MCP tools, **not** `researched=true` cheats.

## Contract (binding for implementor)

### 1. Curriculum + critic (append only)

Append milestones **after** `automation-science-held` (do not renumber past shipped ids):

| ID | Pass when (live MCP only) |
|---|---|
| `lab-placed` | Player-force `lab` entity visible via `observe` / `observe_counts` (ghosts / enemy force do not count) |
| `automation-researched` | Force `player` has technology **`automation`** with `researched=true` via **`get_research`** (`name=automation` and/or `filter=researched`) — never achievements, never memory-as-pass |

Optional intermediate (include if it keeps predicates small and testable; otherwise fold into skill text only):

| ID | Pass when |
|---|---|
| `lab-research-running` | `get_research` / `get_state` shows `current_research` set **and** (`research_progress` > 0 **or** lab `input` holds ≥1 `automation-science-pack` via `get_entity_inventory`) |

Wire `evaluate_milestone` + offline fixture tests for every new id. Refresh `goal-stack` / `critic-check` skill tables. READMEs: local gate after packs = **first lab research** (`automation-researched`); Windows / belt-assembler factory still deferred.

### 2. Skill(s) — how only (preference: skills never choose goals)

Add one thin skill (preferred) or two if a single file would exceed reviewability:

| Skill ID (dir) | When to use | MCP compose (poll live state) |
|---|---|---|
| `lab-research-automation` (name flexible; keep kebab-case) | After ≥1 red pack + ability to craft/place `lab` | Craft/place `lab` → build **minimal steam power** (offshore pump + boiler + steam engine + poles/pipes as needed; fuel boiler; no free-energy cheat) → `insert` `automation-science-pack` into lab `inventory=input` → `get_research` (available / science_cost) → `set_research` `automation` → poll `get_research` / `get_state.forces[]` until `automation` researched (or clear bounded failure: `no_power`, `cannot research`, out of packs). Prefer `get_inventory` / `get_entity_inventory` over capped `get_state` snippets |

YAML `name` + `description`; error handling for `out of range`, `no inventory`, `cannot research`, unpowered lab (`observe` / `status` / progress stuck at 0). Vanilla ids only. **Do not** tell the model *what* milestone to pursue — only *how* to run lab research.

Update `make-red-science` / `goal-stack` / `critic-check` to **remove** “lab deferred” and point at the new skill + end milestone.

Permissions: keep deny-`*`; add allow **only** for the new skill ID(s) in `player/opencode.jsonc` (and `qa/opencode.jsonc` if QA allowlist mirrors player skills for this path).

### 3. No-LLM smoke

- Add `factorio-mcp/smoke_lab_research.py` (domain module beside other smokes; **do not** grow `server.py`).
- Drive MCP stdio: place lab → power → feed → `set_research` `automation` → exit 0 when critic/`get_research` shows `automation` researched.
- **Live time budget:** test-only RCON give of packs / pre-placed steam bits is OK for the smoke (same class as #251 live fixtures). Play path / skill must remain honest craft/place. **Never** set `technologies[…].researched=true` on the assertion path.
- Offline unittest: stub snapshots / tool arg sequences (no Factorio).
- Live: document `FACTOGENT_LIVE=1` beside existing smokes.

### 4. Docs / versions

- Touch: `goal-stack/README.md`, `critic/README.md`, `skill-library/README.md`, `player/instructions.md` (+ README if it lists smokes), `qa/instructions.md` one-liner if it still says lab deferred, `docs/architecture.md` one sentence (curriculum through first lab research / #252), `factorio-mcp/README.md` smoke pointer.
- **Default: no mod / MCP version bump** (no new remotes). Bump only if auditor forces a tiny doc-constant drift fix.
- Staging Decision/Why/Consequences for PM backport (below).

## In scope

- Milestone + critic predicate rows + offline tests.
- New lab-research skill(s) + allowlist + skill copy refresh (remove deferred).
- `smoke_lab_research.py` + offline stubs; live path documented.
- Short docs / architecture / staging *why*.
- **Why one PR:** skills/curriculum/smoke only; expected **≪ 450 lines net**. No new MCP surface.

## Out of scope

- `#253` `set_recipe`; `#254` rotate / pickup; closing `#199` wholesale.
- Assembler / belt / inserter factory automation of red science.
- New MCP tools (`lab_feed`, cancel-research, free power).
- Mod bump / `researched=true` play-path cheats.
- Full tech-tree curriculum beyond first `automation` research.
- Character lifecycle remainder (#198); fixture save hygiene (#226).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Append milestones + critic predicates/tests; refresh `goal-stack` / `critic-check` text.
3. Add skill dir(s) + allowlists; update `make-red-science` / player / qa copy to end “lab deferred.”
4. Add `smoke_lab_research.py` + offline stubs; document live gate.
5. Docs + staging *why*. Offline CI green.
6. Open small `feat:` PR referencing #252. Different-agent review; consultant merges. Do not merge.
7. **After merge:** PM/coordinator dispatches **`qa`** on lab research loop; retarget `active-plan` (likely #253); advance #199 checklist.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `goal-stack/` ordered through **`automation-researched`** (and `lab-placed` / optional running milestone); `critic/` predicates + offline tests cover them; never achievements.
- [ ] Skill(s) teach place → power → feed → `set_research` → verify using only existing MCP tools; allowlisted; how-only.
- [ ] `smoke_lab_research.py` proves the loop via MCP stdio; live path documented; no play-path research cheats.
- [ ] Docs/skills no longer claim lab/research is deferred; architecture names #252 gate.
- [ ] No new MCP tool / default no mod bump; PR ≪ 500 lines net; agents do not merge.
- [ ] Post-merge coordinator-dispatched **`qa`** exercises #252 (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#253](https://github.com/s1rlon/factogent/issues/253) — `set_recipe` (next critical path toward *automated* red science).
2. [#254](https://github.com/s1rlon/factogent/issues/254) — rotate / ground pickup.
3. [#199](https://github.com/s1rlon/factogent/issues/199) — close when remainder Issues land or are explicitly deferred.
4. Optional: cheaper intermediate techs / multi-pack smokes; Windows validation.

## Risks / open questions

- **`automation` costs ~10 red packs:** honest skill loops craft; smoke may RCON-give packs for wall-clock. Do not weaken the critic gate to “queued only” unless live tick budget makes full complete impossible — if so, document and keep `automation-researched` as the curriculum end with a wait helper.
- **Power compose complexity:** keep the skill’s steam island minimal (pump/boiler/engine/poles/pipes + fuel). Prefer detecting `no_power` / stuck progress over inventing energy cheats.
- **Water / pipe reach:** smoke should place near water or fail clearly; never invent fluid.
- **Issue Status:** `#252` sole **`active-plan`**; Status **`Todo`** when Projects write is available (else PM).

## Durable why (staged for PM backport)

**Target page:** `decisions/lab-research-loop-curriculum.md`

**Decision:** After MCP lab feed + get/set research (#229/#251), the next critical-path slice extends **goal-stack / critic / OpenCode skills / smoke** through first lab-consuming research (`automation` researched via live `get_research`), composing existing tools including minimal steam power — no new MCP write tools and no `researched=true` cheats.

**Why:** #199 / #252 — primitives alone do not make researching with a lab a reachable player gate while curriculum and skills still stop at packs held / “lab deferred.”

**Consequences:** Implementors ship curriculum + skill + smoke only; `set_recipe` (#253) and rotate/pickup (#254) stay separate; QA can verify the lab research loop without silent-command.
