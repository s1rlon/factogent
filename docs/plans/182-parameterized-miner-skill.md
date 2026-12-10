# Plan: Parameterized mining-drill skill (first #182 slice)

**GitHub issue:** [#182](https://github.com/s1rlon/factogent/issues/182)
**After merge:** [#263](https://github.com/s1rlon/factogent/pull/263) @ `main` tip (miner ground-dump / belt-chest how-only on `setup-burner-drill`); tree tip at plan time `8eec8ae` ([#292](https://github.com/s1rlon/factogent/pull/292)). Prior skills: burner path [#10](https://github.com/s1rlon/factogent/issues/10); how-only staging [`staging-player-skills-how-only.md`](../staging-player-skills-how-only.md).

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Active-plan / queue

**Do not steal `active-plan` from [#290](https://github.com/s1rlon/factogent/issues/290)** (assembler craft+place — already signed off). Label [#182](https://github.com/s1rlon/factogent/issues/182) **`parallel`** and treat this as an independent skill-library slice ([`docs/workflow.md`](../workflow.md) Parallel plans). Own plan-signoff Issue; implement after `SIGNOFF`.

| Queue | Why separate |
|---|---|
| **#182 miner slice (this plan)** | One parameterized drill skill — stops burner-only skill proliferation |
| #182 remainder | Smelt / plate / other burner-* consolidation — **follow-up Issue(s)** after this lands |
| #290 | Sequenced curriculum: craft+place assembling-machine-1 — keep sole `active-plan` |
| #254 | Rotate / ground pickup — helps drop facing / pile clear; do not fold in |
| #299 | Tips→skills curation — parallel; do not mix |

## Goal

Replace the burner-hardcoded OpenCode skill `setup-burner-drill` with **one** how-only skill, **`setup-mining-drill`**, that covers mining-drill entity variants via **documented parameters** (burner, electric, later types) so the player does not grow `setup-electric-drill` / etc. Done means: skill-library + allowlists + callers name the new ID; ground-dump stall + **belt/chest** (not furnace) cover guidance from [#263](https://github.com/s1rlon/factogent/pull/263) is preserved; no new MCP tools; Offline CI still green. **Agents do not merge.**

## Today on `main` (`8eec8ae` + merged #263 content)

| Piece | Behavior |
|---|---|
| Skill | [`skill-library/setup-burner-drill/SKILL.md`](../../skill-library/setup-burner-drill/SKILL.md) — hardcoded `burner-mining-drill` + fuel; dump/stall/belt/chest how-only present |
| Allowlist | `player/opencode.jsonc` allows `setup-burner-drill`; `qa` uses `skill` `*` |
| Callers | `burner-iron-plates`, `burner-copper-plates`, `goal-stack` skill text; `goal-stack/milestones.py` `burner_skills=(…)` |
| Smokes | `smoke_burner_plates.py` places `burner-mining-drill` directly (does not load OpenCode skills) |
| Docs | `skill-library/README.md`, `player/instructions.md`, `player/README.md`, `qa/instructions.md` name old ID |

## Contract (binding for implementor)

### Skill surface

| Field | Value |
|---|---|
| New skill ID / dir | `setup-mining-drill` → `skill-library/setup-mining-drill/SKILL.md` |
| Frontmatter `name` | `setup-mining-drill` |
| Old ID | **Remove** `skill-library/setup-burner-drill/` (no permanent wrapper). Update every allowlist/caller in the same PR |
| How-only | Mechanics + MCP sequence only — no goals, curriculum next-steps, or strategy ([staging how-only](../staging-player-skills-how-only.md)) |

### Parameters (documented in the skill body — not a new MCP schema)

Callers / the model supply these; skill text must name them explicitly:

| Param | Meaning | Notes |
|---|---|---|
| `entity` | Drill item/entity to `place` | At least `burner-mining-drill` and `electric-mining-drill`. Unknown later types: same place/power pattern; do not invent items |
| `resource_name` | Ore/patch filter for `observe` | e.g. `iron-ore`, `copper-ore`, `coal`, `stone` |
| Fuel (burner only) | `insert` into `fuel` | `wood` / `coal`; mine coal when missing — same as today |
| Power (electric only) | How-only note | Drill needs electricity to run; this slice does **not** add a power-pole skill or new MCP tools — state the dependency and compose existing place/observe if poles already exist; do not fake power |

### Preserve dump / cover guidance (from #263)

Must remain in the new skill (do not regress):

1. Ore dumps on the ground at `drop_position`; drill **stalls after ~1 item** until the tile is cleared.
2. Expected covers: **belt** or **chest** only — **not** a furnace input face.
3. MCP verbs: belt clears/moves (no inventories — do not `take` / `get_entity_inventory` the belt); chest uses `take` / `get_entity_inventory` via `output`.
4. Burner drills: `fuel` only; `input`/`output` → `no inventory` is expected.

### Allowlist + docs + callers (same PR)

- `player/opencode.jsonc`: replace `setup-burner-drill` allow with `setup-mining-drill`.
- `skill-library/README.md`, `player/instructions.md`, `player/README.md`, `qa/instructions.md`: rename ID.
- Plate / goal-stack skills: compose `setup-mining-drill` with `entity=burner-mining-drill` (or equivalent wording) + resource.
- `goal-stack/milestones.py`: rename skill id string(s) that list `setup-burner-drill` (keep milestone entity checks on `burner-mining-drill` unless a separate curriculum change exists — **out of scope** to require electric drills for early milestones).

### Smokes / CI

- **No** new smoke required if `smoke_burner_plates.py` still drives MCP directly with `burner-mining-drill`.
- Offline CI: no Factorio needed for markdown/allowlist edits; if `milestones.py` strings change, run existing `goal-stack` / critic offline tests.
- Do **not** expand smoke to electric drills or power grids in this PR.

### Why one reviewable PR

~1 new `SKILL.md`, delete 1 old skill dir, small allowlist/doc/caller renames, optional one-line milestone string updates. Target **≪ 200 lines net**. No mod / MCP / RCON changes.

## In scope

- New parameterized how-only `setup-mining-drill` skill as above.
- Remove `setup-burner-drill`; update allowlists, README, player/qa instructions, composing skills, milestone skill-id tuples.
- Preserve #263 dump/stall/belt/chest guidance.
- Stage durable *why* in git for PM ai-memory backport (below).

## Out of scope

- Consolidating `smelt-in-stone-furnace`, `burner-iron-plates`, `burner-copper-plates` (file follow-up Issue when this ships, or leave remainder on #182 with checklist).
- New MCP tools / composites; mod bumps; power-pole / electric grid skill.
- Changing early curriculum milestones to require electric drills.
- `#254` rotate / ground pickup implementation; `#290` assembler work; `#299` tips harvest.
- Self-signoff; merging.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** for this plan.
2. Add `skill-library/setup-mining-drill/SKILL.md` (params + dump/cover guidance); delete `setup-burner-drill/`.
3. Update `player/opencode.jsonc` + README/instructions (player, qa, skill-library) + composing skills + `goal-stack/milestones.py` skill id strings.
4. Run offline tests touched by string renames; Offline CI green.
5. Open small `feat:` / `docs:` PR referencing #182. Different-agent review; consultant merges. Do not merge as implementor.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `setup-mining-drill` exists; documents `entity` / `resource_name` / burner fuel / electric power dependency; how-only.
- [ ] Ground dump stall + belt/chest (not furnace) guidance preserved.
- [ ] `setup-burner-drill` removed; no stale allowlist/doc/caller references in live player/qa/skill-library/goal-stack paths.
- [ ] No new MCP tools; PR ≪ 500 lines (target ≪ 200); conventional commits; agents do not merge.

## Durable why (staged for PM backport)

**Target page:** `decisions/parameterized-miner-skill.md`

- **Decision:** Mining-drill setup ships as **one** OpenCode client skill (`setup-mining-drill`) parameterized by entity/resource (and fuel/power notes), not per-type burner/electric skills.
- **Why:** Consultant (#182): skills felt too entity-specific; electric and later drills should reuse the same how-only surface. Keeps skill-library growth linear with mechanics, not entity count.
- **Consequences:** Allowlists and callers must rename once; plate skills pass `entity=burner-mining-drill` until a later consolidation; electric use still needs real power in-world (no cheat).

## Risks / open questions

- **Compat:** Any external notes still saying `setup-burner-drill` break until updated — acceptable; search tree for leftover strings in this PR.
- **Electric without power skill:** Players may place a dark drill — skill must say so clearly without inventing a full electricity tutorial in this slice.
- **Issue hygiene:** After plan PR merges: Status **Todo**; label **`parallel`**; do **not** add `active-plan` while #290 holds it. PM may retarget later.
- **#182 remainder:** Comment on #182 that smelt/plates consolidation is deferred; optionally open a child Issue after implement.
