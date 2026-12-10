# Plan: Honest `craft` errors + 2.1 red-science unlock path

**GitHub issue:** [#227](https://github.com/s1rlon/factogent/issues/227)
**After merge:** [#223](https://github.com/s1rlon/factogent/pull/223) @ `7c522ce` (reject crafter `output` inserts / #208). Hygiene nominates **#227** over a first slice of [#198](https://github.com/s1rlon/factogent/issues/198) as the sole next `play-loop-mcp` `active-plan`.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#227](https://github.com/s1rlon/factogent/issues/227) the sole `active-plan`.** Clear `active-plan` from every other Issue (including closed leftovers). Do **not** fold [#225](https://github.com/s1rlon/factogent/issues/225) / [#229](https://github.com/s1rlon/factogent/issues/229) / [#198](https://github.com/s1rlon/factogent/issues/198) / [#134](https://github.com/s1rlon/factogent/issues/134) into this feature PR.

| Queue | Why separate |
|---|---|
| **#227 (this plan)** | Opaque `missing ingredients` + wrong skill text — **phase-0 pack craft is unreachable** under Factorio **2.1.25** tech gates |
| #225 / #198 | Character read vs write / tick lifecycle — related reliability, not the craft contract |
| #229 / #199 | Lab **feed** + research-**write** after packs exist — not required for early `research_trigger` unlocks |
| #134 | Full `list_craftable` read tool — helps later; not required once `craft` errors discriminate lock vs ingredients |

## Goal

Stop lying about craft failures and restore an honest path to hold ≥1 `automation-science-pack` via Factorio MCP `craft` on Factorio **2.1.25** (Space Age enabled). Done means: (1) `craft` returns distinct short errors for **locked** / **not hand-craftable** / **true missing ingredients**; (2) `make-red-science` + `smoke_red_science` follow the **2.1 research_trigger** unlock chain so pack craft can succeed without cheats; (3) live/offline gates prove the regression; (4) after the feature PR merges, **coordinator-dispatched `qa`** runs the **QA e2e cases** below against live MCP (not a separate harness, not full-game e2e). **Agents do not merge.**

## Today on `main` (`7c522ce`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.11** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.8** |
| [`craft.lua`](../../factorio-api/mod/factogent-api/craft.lua) | `prototypes.recipe[name]` exists → `character.get_craftable_count(recipe)` → if `<1` return **`missing ingredients`**; same string if `begin_crafting` queues `0`. No force-enabled / category / ingredient discrimination. |
| QA evidence (#227) | `iron-gear-wheel` crafts OK; `automation-science-pack` / `iron-stick` / `lab` / smelting `copper-plate` all return opaque `missing ingredients` despite held plates/gears. |
| Skill ([`skill-library/make-red-science/SKILL.md`](../../skill-library/make-red-science/SKILL.md)) | Claims hand-craft pack is OK after plates → gear; treats `missing ingredients` as “gather more”. |
| Smoke ([`factorio-mcp/smoke_red_science.py`](../../factorio-mcp/smoke_red_science.py)) | Same 1.1-shaped path: plates → gear → pack (no tech unlocks). |
| Docs | [`docs/factorio-api.md`](../factorio-api.md) lists only `unknown recipe` / `missing ingredients` / `bad arguments`. |

### Root cause (binding research — Factorio **2.1.25** data)

`get_craftable_count` returns **0** for recipes that are **not force-enabled**, not only for empty inventories. `craft.lua` collapses that into `missing ingredients`.

From `wube/factorio-data` @ `2.1.25`:

| Recipe | Prototype | Unlock |
|---|---|---|
| `iron-gear-wheel` | enabled by default | always craftable when plates held |
| `automation-science-pack` | `enabled = false` | tech `automation-science-pack` (`unlock-recipe`); **prereqs** `steam-power` + `electronics`; **`research_trigger` = craft-item `lab`** |
| `lab` | `enabled = false` | tech `electronics` (trigger: craft 10× `copper-plate`) also unlocks `copper-cable` / `electronic-circuit` / inserter / pole |
| `steam-power` | — | trigger: craft 50× `iron-plate` (unlocks pipe/boiler/engine — not the pack) |
| `iron-stick` | `enabled = false` | mid-game techs (e.g. railway / logistics branches) — **not** an early hand-craft probe |
| Smelting (`copper-plate` recipe) | furnace category | never hand-craftable |

So QA’s “ingredients held but craft fails” for red packs / iron-stick is primarily **recipe locked** (and smelting = **not hand-craftable**), not a broken plate counter. The skill/smoke 1.1 assumption is false on this tree.

Early unlock path **without** a research-write MCP (those stay [#229](https://github.com/s1rlon/factogent/issues/229)):

1. Produce enough plates for trigger techs (`steam-power`, `electronics`) via existing burner/mine loops.
2. After `electronics`: craft `copper-cable` → `electronic-circuit` → `transport-belt` + gears → craft **`lab`** (item in inventory is enough for the trigger).
3. Tech `automation-science-pack` completes → recipe enables → `craft` `automation-science-pack`.

## Contract (binding for implementor)

### `craft` error taxonomy (fixed short strings, ≤120 chars)

Classify **before** or instead of the blanket `get_craftable_count < 1` → `missing ingredients` path. Prefer checking force recipe + prototype, then craftable count, then `begin_crafting`:

| Condition | Error string |
|---|---|
| No `prototypes.recipe[name]` | `unknown recipe` (unchanged) |
| Force recipe missing or `enabled ~= true` | **`recipe locked`** |
| Recipe cannot be hand-crafted by this character (category not in character `crafting_categories`, or fluid ingredients/products, or `force.get_hand_crafting_disabled_for_recipe`) | **`not hand-craftable`** |
| Enabled + hand-craftable but `get_craftable_count < 1` (or `begin_crafting` queues 0 for ingredient reasons) | **`missing ingredients`** |
| Bad args / clamp | `bad arguments` (unchanged) |

Do **not** invent long “missing: copper-plate x1” payloads in this slice (120-char clamp; keep MCP errors machine-stable). Optional one-line doc note that #134 can expose counts later.

Use `force.recipes[recipe]` (enabled flag) rather than only `prototypes.recipe`. Keep `begin_crafting{…, silent=true}` unless a live check shows silence hides a needed engine signal — do not depend on printed console text.

### Skill / smoke / curriculum honesty

- Update **`make-red-science`** (and any one-line pointers in `goal-stack` / `player` / `factorio-mcp` README that still say “plates → gear → pack”) to the **2.1 trigger chain** above. State explicitly: pack craft fails with **`recipe locked`** until a **`lab` item has been crafted** after `electronics`.
- **`iron-stick` is not** an early sanity recipe — do not teach it as “should work with iron plates.”
- Expand **`smoke_red_science.py`** (+ offline stubs) so the happy path reaches an enabled pack recipe via triggers (reuse burner/mine helpers; no `/c` recipe enable on the player path). Map-tolerant exits stay bounded; never invent items.
- Live tests may use **test-only RCON** helpers to advance triggers faster (same spirit as inventory fixtures), but must still assert: locked pack → `recipe locked`; after unlock → pack queues/completes; smelting recipe name → `not hand-craftable` (or `recipe locked` if also disabled — prefer category check so smelting is stable).

### Versions

- Mod `info.json` **0.3.11 → 0.3.12**
- MCP `SERVER_INFO` **0.3.8 → 0.3.9**; refresh offline version asserts / doc `v0.3.*` markers that pin these.

### QA e2e (binding — coordinator-dispatched `qa` after implement)

After the feature PR merges (and Offline CI / live unittests are green), the **PM/coordinator launches registered `qa`** ([`qa/instructions.md`](../../qa/instructions.md)) against this slice — **not** a separate harness, **not** completion `player/`, **not** full-game e2e. Fixture RCON may seed **preconditions only** (plates / clear inventory); happy-path **`craft` / `get_craft_queue` / `get_inventory`** must be real MCP. File findings via `file-player-feedback` if any case fails.

| # | Case | Setup (fixture OK) | Act (MCP only) | Assert |
|---|---|---|---|---|
| **Q1** | Craft succeed / fail taxonomy | (a) plates enough for `iron-gear-wheel`; (b) empty of gear ingredients; (c) optional smelting recipe name | `craft` gear (ok); `craft` gear with no plates; `craft` a furnace-only recipe (e.g. `copper-plate` / iron-plate smelt id if used) | (a) queues ≥1, queue drains, product in inventory; (b) **`missing ingredients`** only when recipe is enabled+hand-craftable; (c) **`not hand-craftable`** (never opaque false ingredients). Stress wrong args → `bad arguments` / `unknown recipe` as today. |
| **Q2** | Tech / recipe prereqs | Inventory holds direct ingredients for a **locked** early recipe (prefer `automation-science-pack` with gear+copper present, and/or `iron-stick` with plates, and/or `lab` before `electronics`) on a force where that recipe is still disabled | `craft` the locked recipe; optionally walk honest unlock path (or document live helper) then retry | While locked → **`recipe locked`** (not `missing ingredients`). After unlock → craft queues. Prereq path is visible via clear errors + successful craft only once enabled — no silent “gather forever.” |
| **Q3** | Autocraft intermediates (plates-only → red science) | Character main holds **only** `copper-plate` + `iron-plate` (no `iron-gear-wheel` / circuits / lab / packs). Two sub-runs: **(Q3a)** pack recipe still **locked**; **(Q3b)** pack recipe **unlocked** (after 2.1 trigger path / test unlock helper) | Single `craft` `automation-science-pack` `count: 1` (do **not** pre-craft gears). Poll `get_craft_queue` + `get_inventory` | **Q3a:** fails with **`recipe locked`** (not `missing ingredients`); inventory still plates-only (no partial gear cheat). **Q3b:** vanilla hand-craft **autocrafts intermediates** (`iron-gear-wheel` as prerequisite queue entries / consumed plates → gear → pack). Assert via `get_craft_queue` (prerequisite entries or gear-then-pack progression) and final ≥1 `automation-science-pack` with plates decreased accordingly. Document in `docs/factorio-api.md` / skill that unlocked pack craft from plates relies on engine intermediate crafting (`allow_intermediates`), not a factogent multi-step planner. |

**QA out of this dispatch:** lab place/feed / `set_research` (#229); character get_state vs move (#225); full `list_craftable` (#134). If Q3b cannot run because unlock helpers are missing, file a finding — do not fake pack success with RCON give.

## In scope

- [`factorio-api/mod/factogent-api/craft.lua`](../../factorio-api/mod/factogent-api/craft.lua) (+ tiny helper in `util.lua` only if it keeps `craft.lua` readable).
- Skill / smoke / short docs: `skill-library/make-red-science/SKILL.md`, `factorio-mcp/smoke_red_science.py` + `test_smoke_red_science.py`, `docs/factorio-api.md`, `factorio-mcp/README.md`, and any single-line player/goal-stack mentions that still claim the 1.1 pack path.
- Tests:
  - **Offline:** Lua source guards for the three error strings; version pins **0.3.12** / **0.3.9**; smoke unit stubs cover unlock-before-pack (or locked error if stubbing mid-path).
  - **Live (`FACTOGENT_LIVE=1`):** regression for #227 — pack with ingredients but locked → `recipe locked`; after unlock path/helper → craft pack succeeds; optional `iron-stick` while locked → `recipe locked` (not ingredients); known smelting recipe → `not hand-craftable`. Update any live craft tests that assumed `pipe`/other locked recipes always queue on a fresh save (accept `recipe locked` or ensure triggers fired). Prefer at least one live case that crafts pack from **plates-only** when unlocked (engine intermediate queue) so Q3 is not QA-only.
  - **QA e2e (post-merge):** coordinator-dispatched `qa` runs **Q1–Q3** above; implementor leaves the cases copy-pasteable in the feature PR body or a short `qa/` tip only if docs already point QA at the Issue — do **not** invent a new harness.
- **Why one PR:** one Lua classifier + skill/smoke honesty + tests/docs. Expected **≈ 200–400 lines net** (smoke expansion is the bulk). Still ≪ 500 preferred; split only if smoke blows past reviewability. QA is a **post-merge dispatch**, not extra feature-PR LOC.

## Out of scope

- New MCP read tool `list_craftable` / recipe browser — [#134](https://github.com/s1rlon/factogent/issues/134).
- Lab **place/feed**, `set_research`, research-queue writes — [#229](https://github.com/s1rlon/factogent/issues/229) / [#199](https://github.com/s1rlon/factogent/issues/199) (trigger techs do not need them for this gate).
- Character lifecycle / get_state vs move — [#225](https://github.com/s1rlon/factogent/issues/225) / [#198](https://github.com/s1rlon/factogent/issues/198).
- Auto-unlocking recipes via mod cheats / `force.recipes[].enabled = true` on the player path.
- Rich missing-ingredient inventories in the error string; assembler/belt factory automation of packs.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Implement craft error classification per Contract; bump mod **0.3.12**.
3. Update skill + smoke (+ offline stubs) for the 2.1 unlock chain **and** document plates-only intermediate autocraft when unlocked; bump MCP **0.3.9**.
4. Offline guards + live #227 regressions (include plates-only unlocked pack when practical); fix collateral live craft assumptions on locked recipes.
5. Docs (`factorio-api` craft errors + intermediate note; MCP README; skill pointers). Feature PR body lists **Q1–Q3** for the post-merge `qa` dispatch.
6. Open small `fix:` PR referencing #227. Different-agent review; consultant merges. Do not merge.
7. **After merge:** PM/coordinator dispatches **`qa`** on #227 with cases **Q1–Q3**; triage any new feedback Issues before closing #227.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Locked recipes return **`recipe locked`** (not `missing ingredients`) when ingredients are present; smelting / non-hand categories return **`not hand-craftable`**; true shortages still **`missing ingredients`**.
- [ ] After the documented 2.1 trigger path (or live unlock helper), `craft` `automation-science-pack` queues and pack appears in `get_inventory`; `make-red-science` / smoke match that path.
- [ ] Unlocked pack craft from **plates-only** autocrafts gear intermediates (engine behavior) — covered by live test and/or QA **Q3b**; locked plates-only attempt is **`recipe locked`** (**Q3a**).
- [ ] Docs list the new craft errors + intermediate autocraft note; mod **0.3.12** / MCP **0.3.9**; Offline CI green.
- [ ] Feature PR stays reviewable (≪ 500 lines net preferred); conventional commits; agents do not merge.
- [ ] Post-merge coordinator-dispatched **`qa`** completed **Q1–Q3** (pass or filed findings).

## Follow-ups (queue, not this PR)

1. [#134](https://github.com/s1rlon/factogent/issues/134) — `list_craftable` / recipe introspection read tool.
2. [#225](https://github.com/s1rlon/factogent/issues/225) / first slice of [#198](https://github.com/s1rlon/factogent/issues/198) — character ensure vs read surfaces.
3. [#229](https://github.com/s1rlon/factogent/issues/229) — lab feed + research-write after packs exist (PM spawn from #199; not a megapr).

## Risks / open questions

- **`research_trigger` counting:** triggers use force craft statistics — long-lived QA saves may already have steam/electronics/lab triggers satisfied (or partially). Live tests / QA must assert recipe lock vs unlock **via craft behavior**, not assume a blank tech tree; smoke on fresh `.cache/saves/agent.zip` is the honest path. For **Q3a**, force a locked pack (fresh save or test disable) so plates-only cannot falsely pass.
- **Intermediate autocraft:** Factorio `begin_crafting` / `get_craftable_count` chain intermediates when the recipe allows it (`allow_intermediates`). If live 2.1.25 unexpectedly does **not** queue gear as a prerequisite from plates-only when unlocked, that is a **finding** (engine vs docs) — do not paper over with a factogent multi-craft loop in this slice unless auditor amends.
- **Smoke size:** walking electronics → lab → pack can add several craft/poll steps; keep helpers shared with burner smokes; if the feature PR exceeds ~500 lines net, split “error taxonomy” and “smoke/skill path” only with a new plan amend + re-signoff (prefer one PR).
- **Issue Status / labels:** `#227` is sole **`active-plan`**, Status **`Todo`** (PM sets Project/Issue Status if token lacks Projects write). Related #225/#229 stay Backlog / not `active-plan`.

## Durable why (staged for PM backport)

**Target page:** `decisions/craft-recipe-locked-vs-missing-ingredients.md`

**Decision:** Factorio MCP `craft` must distinguish **`recipe locked`**, **`not hand-craftable`**, and **`missing ingredients`**. Phase-0 red science on Factorio 2.1 follows research_trigger unlocks (electronics → craft lab → unlock pack recipe), not the 1.1 “plates+gear ⇒ pack” assumption.

**Why:** `get_craftable_count` returns 0 for disabled recipes; collapsing that into `missing ingredients` makes agents gather forever and blocks `automation-science-held`. Space Age/2.1 data gates the pack recipe behind crafting a lab.

**Consequences:** Implementors classify in `craft.lua`; skills/smokes teach the trigger chain and plates-only intermediate autocraft; coordinator-dispatched `qa` verifies Q1–Q3 after merge; full craftable listing stays #134; lab feed / set_research stay #229.
