# Plan: Craft + place assembling-machine-1 (before set_recipe)

**GitHub issue:** [#290](https://github.com/s1rlon/factogent/issues/290)
**After merge:** [#288](https://github.com/s1rlon/factogent/pull/288) @ `2e49ca1` (QA fresh world + fixed map-gen seed `284042001` / #284). Prior curriculum end: first lab research [#252](https://github.com/s1rlon/factogent/issues/252) / [#257](https://github.com/s1rlon/factogent/pull/257) → `automation-researched`. Board: [#253](https://github.com/s1rlon/factogent/issues/253) (`set_recipe`) stays **after** this gate; [#254](https://github.com/s1rlon/factogent/issues/254) rotate/pickup parallel.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#290](https://github.com/s1rlon/factogent/issues/290) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed [#284](https://github.com/s1rlon/factogent/issues/284)). Do **not** fold `#253` / `#254` / `#261` into this feature PR.

| Queue | Why separate |
|---|---|
| **#290 (this plan)** | Critical path: teach + verify **craft + place** assembler once Automation unlocks it |
| #253 | `set_recipe` — configure/clear recipe on a *placed* machine; not required to prove craft+place |
| #254 | Rotate / ground pickup — placement recovery; parallel-friendly |
| #261 | Lab smoke RCON-give vs 2.1 pack-tech prereq — smoke hygiene; do not re-litigate here |

## Goal

Close the **first assembling-machine** play loop on top of shipped Factorio MCP primitives: after the agent researches **`automation`**, it can **discover** the `assembling-machine-1` unlock/cost (`get_item` / `get_research`), **hand-craft** the item (circuits / gears / plates as needed), **`place`** a player-force assembler on the fixed-seed QA world (`284042001`), and **prove** the entity via live `observe` / `observe_counts` (never achievements). Done means: `goal-stack/` + `critic/` extend past `automation-researched`; thin OpenCode skill teaches the how-only compose path; a no-LLM smoke exercises craft → place → verify; docs stop treating assemblers as deferred-only-for-factory-lines. **Placed assemblers may have no recipe** — that is intentional. **Agents do not merge.**

## Today on `main` (`2e49ca1`)

| Piece | Behavior |
|---|---|
| Mod / MCP | Craft + item-cost `place` (incl. multi-tile `can_place_entity`); `get_item` returns unlock_path + recipes for `assembling-machine-1`; **no** `set_recipe` |
| `goal-stack/` / `critic/` | Curriculum ends at **`automation-researched`**; no assembler held/placed milestones |
| Skills | `lab-research-automation` OOS “assembler/belt factory lines”; no craft+place-assembler skill |
| Smokes | Through `smoke_lab_research.py`; no assembler craft/place vertical |
| QA world | Fresh wipe + seed **`284042001`** (#284/#288) — stable coords for scripted smoke / bug reports |
| Missing MCP for *this* loop | **None** for happy-path craft+place — compose existing tools |

### Root cause (binding)

`set_recipe` (#253) was queued as the next primitive after lab research, but consultant gate is **building/placing** an assembler first. Primitives for craft+place already exist; curriculum, critic, skills, and smoke never target that gate, so QA/`player` cannot treat “assembler on the map” as a reachable milestone before recipe config.

Architecture stays: OpenCode client skills + Python `goal-stack/` / `critic/` packages (same exposure as #12/#13/#252) — **not** new composite MCP tools, **not** free `create_entity` cheats.

## Contract (binding for implementor)

### 1. Curriculum + critic (append only)

Append milestones **after** `automation-researched` (do not renumber past shipped ids):

| ID | Pass when (live MCP only) |
|---|---|
| `assembling-machine-held` | Character main holds ≥1 `assembling-machine-1` via `get_inventory` |
| `assembling-machine-placed` | Player-force `assembling-machine-1` entity visible via `observe` / `observe_counts` (ghosts / enemy force do not count) |

Wire `evaluate_milestone` + offline fixture tests for both ids. Refresh `goal-stack` / `critic-check` skill tables. READMEs: local gate after Automation = **assembler crafted + placed**; recipe config / belt factory still deferred to #253+.

### 2. Skill — how only

Add one thin skill (preferred name `craft-place-assembler`; kebab-case dir under `skill-library/`):

| When | MCP compose (poll live state) |
|---|---|
| After `automation` researched (or when caller already needs an assembler item/entity) | `get_item` `name=assembling-machine-1` (confirm unlocked / ingredients / `place_result`) → ensure plates + `iron-gear-wheel` + `electronic-circuit` (compose burner / `make-red-science` intermediates; never invent) → `craft` `assembling-machine-1` → poll `get_craft_queue` / `get_inventory` → `observe` / `move` to a **clear 3×3** footprint within build distance → `place` `assembling-machine-1` → confirm via `observe` / `observe_counts`. Optional: `critic-check` → `assembling-machine-placed` |

YAML `name` + `description`; errors: `recipe locked` (Automation not done), `missing ingredients`, `cannot place` / `out of range`, `missing items`. Vanilla ids only. **Do not** call or invent `set_recipe`. **Do not** tell the model *what* milestone to pursue — only *how* to craft and place.

Update `goal-stack` / `critic-check` / `lab-research-automation` OOS lines so “assembler factory lines” stay deferred but **craft+place** points at the new skill.

Permissions: deny-`*`; allow **only** the new skill ID in `player/opencode.jsonc` and `qa/opencode.jsonc`.

### 3. No-LLM smoke

- Add `factorio-mcp/smoke_assembler_place.py` (domain module; **do not** grow `server.py`).
- Drive MCP stdio on disposable world seed **`284042001`**: after Automation is available (test-only RCON unlock / pre-research **or** honest compose from prior smokes — document which), craft → place → exit 0 when critic/observe shows player-force `assembling-machine-1`.
- **Live time budget:** test-only give of plates/circuits/gears OK for the smoke; play path / skill must remain honest gather/craft. Prefer documenting fixed coords only when seed-stable. **Never** `set_recipe` / never free `create_entity` on the assertion path.
- Offline unittest: stub snapshots / tool arg sequences (no Factorio).
- Live: `FACTOGENT_LIVE=1` beside existing smokes; call out #261 if the smoke bootstraps via lab research with RCON packs (must unlock `automation-science-pack` tech honestly or via explicit test-only tech unlock — not silent give-only).

### 4. Docs / versions

- Touch: `goal-stack/README.md`, `critic/README.md`, `skill-library/README.md`, `player/instructions.md` (+ README smoke list), `docs/architecture.md` one sentence (curriculum through assembler placed / #290), `factorio-mcp/README.md` smoke pointer, optional `qa/instructions.md` one-liner.
- **Default: no mod / MCP version bump** (no new remotes).
- Staging Decision/Why/Consequences for PM backport (below).

## In scope

- Milestone + critic predicate rows + offline tests.
- New craft+place-assembler skill + allowlists + skill copy refresh.
- `smoke_assembler_place.py` + offline stubs; live path documented against seed `284042001`.
- Short docs / architecture / staging *why*.
- **Why one PR:** skills/curriculum/smoke only; expected **≪ 450 lines net**. No new MCP surface.

## Out of scope

- `#253` `set_recipe` (configure/clear recipe; next after this gate).
- `#254` rotate / ground pickup.
- Belt / inserter / factory automation of science packs.
- New MCP tools; module slots (#163); `#134` live craftable counts.
- Fixing `#261` in this PR (reference only if smoke bootstrap touches lab path).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Append milestones + critic predicates/tests; refresh `goal-stack` / `critic-check` text.
3. Add skill dir + allowlists; update OOS pointers on lab/red-science skills.
4. Add `smoke_assembler_place.py` + offline stubs; document live gate + seed.
5. Docs + staging *why*. Offline CI green.
6. Open small `feat:` PR referencing #290. Different-agent review; consultant merges. Do not merge.
7. **After merge:** PM/coordinator dispatches **`qa`** on craft+place assembler; retarget `active-plan` to **#253** (`set_recipe`).

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `goal-stack/` ordered through **`assembling-machine-placed`** (and held milestone); `critic/` predicates + offline tests cover them; never achievements.
- [ ] Skill teaches unlock → craft → place → verify using only existing MCP tools; allowlisted; how-only; **no** `set_recipe`.
- [ ] `smoke_assembler_place.py` proves craft+place via MCP stdio on seed `284042001` contract; live path documented.
- [ ] Docs/skills name the assembler craft+place gate; architecture mentions #290.
- [ ] No new MCP tool / default no mod bump; PR ≪ 500 lines net; agents do not merge.
- [ ] Post-merge coordinator-dispatched **`qa`** exercises #290 (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#253](https://github.com/s1rlon/factogent/issues/253) — `set_recipe` (configure placed assembler / furnace recipes).
2. [#254](https://github.com/s1rlon/factogent/issues/254) — rotate / ground pickup.
3. [#261](https://github.com/s1rlon/factogent/issues/261) — lab smoke fixture vs 2.1 pack-tech unlock (if still open).

## Risks / open questions

- **3×3 footprint / `cannot place`:** skill must search clear tiles; smoke may use seed-stable coords — document if a hard-coded tile is used.
- **Ingredient path:** classic cost is plates + gears + electronic circuits (confirm live via `get_item` in smoke; do not hard-code wrong counts in skill beyond “read `get_item`”).
- **Bootstrap to Automation:** smoke may RCON-unlock tech for wall-clock; skill/play path stays honest `lab-research-automation`. Respect #261 if composing through pack give.
- **Issue Project Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip when convenient; not a plan gate.

## Durable why (stage for PM backport)

**Target page:** `decisions/assembler-craft-place-before-set-recipe.md`

**Decision:** Ship **craft + place `assembling-machine-1`** as a curriculum/skill/smoke gate **before** MCP `set_recipe`, reusing existing `craft`/`place`/`get_item` tools on fixed-seed QA world `284042001`.

**Why:** Consultant: a run must reach building/placing an assembler before recipe configuration. #253 alone would add recipe writes without a player-facing proof that an assembler can be obtained and stamped on the map.

**Consequences:** Implementors ship curriculum + skill + smoke only; #253 remains the next MCP write; QA can verify assembler place without `set_recipe`; recipe automation of science stays a later slice.
