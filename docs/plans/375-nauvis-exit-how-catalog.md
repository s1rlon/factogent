# Plan: Nauvis-exit how-skill catalog

**GitHub issue:** [#375](https://github.com/s1rlon/factogent/issues/375) (expanded — supersedes narrow steam-only sketch)  
**After merge tip at plan write:** `53bb579` on `main`  
**Supersedes:** plan PR [#400](https://github.com/s1rlon/factogent/pull/400) (steam-only) and Goal/SI PR [#401](https://github.com/s1rlon/factogent/pull/401) (fold SI note here). Narrow [`375-steam-power-how-skills.md`](375-steam-power-how-skills.md) never landed on `main` — this file is the SoT plan.  
**Consultant choice:** **(b)** Nauvis-exit how-catalog; **larger feature PR OK**.  
**Parallel** skills program — does **not** steal `active-plan` ([`docs/workflow.md`](../workflow.md)). Keep **`parallel`**. Critical-path `active-plan` remains whatever `gh issue list --state open --label active-plan` returns (today [#387](https://github.com/s1rlon/factogent/issues/387)).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Active-plan / board recommendation

| Queue | Action |
|---|---|
| Current `active-plan` (e.g. #387) | Keep sole **`active-plan`**. |
| **#375** | Keep **`parallel`**. Retitle/body to Nauvis-exit catalog. Plan + own `Plan signoff`. Prefer Status **`Todo`** for audit (PM/consultant if Projects write needed). |
| [#400](https://github.com/s1rlon/factogent/pull/400) / [#401](https://github.com/s1rlon/factogent/pull/401) | **Closed** as superseded by this plan PR. |

## Goal

Publish a **how-only OpenCode skill catalog** sufficient for mechanical play **from early Nauvis through leaving Nauvis** in Factorio **Space Age** (rocket → space-platform starter → orbit / first departure path), then implement that catalog in **one larger reviewable feature PR** after auditor **`SIGNOFF`**.

“Leaving Nauvis” (binding scope for *skills*, not SI strategy): player can mechanically **build/power/feed a `rocket-silo`**, produce **rocket parts** (processing unit / low-density structure / rocket fuel), place a **cargo landing pad**, launch a **space platform starter pack**, and operate **shared** mid-game factory mechanics that unlock those recipes (red/green/blue science loops, oil/chem fluids, steel/concrete/engines, assemblers+`set_recipe`, logistics belts/inserters/chests as MCP allows). Platform-orbit thruster travel to another planet may be **thin how-notes** only where MCP verbs exist; full multi-planet play stays [#193](https://github.com/s1rlon/factogent/issues/193) / later Issues.

Done means: catalog table accepted; new/fixed skills ship how-only + allowlisted; wrong lab “pump on water” fixed; surface-agnostic rule enforced; offline no-control-token checks green; **no** feature coding before SIGNOFF.

## Binding rules (every skill in this program)

| Rule | Requirement |
|---|---|
| How-only | Procedures, constraints, MCP sequences, errors — **never** goals / next steps / strategy ([`docs/staging-player-skills-how-only.md`](../staging-player-skills-how-only.md)). |
| **Surface-agnostic shared mechanics** | **Do not** mint Nauvis-/Vulcanus-/Fulgora-specific skills for mechanics that are the same across surfaces (belts, inserters, assemblers, mining drills, pipes, poles, chests, lab feed patterns, …). One parameterized skill; surface is a live MCP fact (`get_state` / observe), not a skill ID. |
| **Surface-unique only when properties differ** | Separate skills **only** for unique planetary/platform properties (examples: Nauvis water-edge `offshore-pump` coast rules; Vulcanus lava/foundry/calcite; Gleba spoilables; Fulgora scrap/lightning; **space platform** foundation/hub/asteroids). Name by **mechanic**, not by “nauvis-*” prefix unless the mechanic is truly surface-bound. |
| Parameterize (#182) | Prefer **one skill per mechanic theme** with entity/item `name` via `get_item` / live observe. **Forbid** tip-per-tier / per-entity sprawl (`setup-boiler`, `burner-inserter-*`, `nauvis-belt`, …). |
| Tips paraphrase | Offline locale authoring aid only; **no** verbatim Wube bodies; scrub `__CONTROL__` / `__ALT_CONTROL__`; **no** tips MCP / committed game data. Pin **`FACTORIO_VERSION` 2.1.25**. |
| MCP honesty | Compose existing `factorio_*` only. If a mid-game action is GUI-only today, **skip or defer** with an explicit catalog row — do **not** invent rotate/robot/train/circuit tools in markdown. |

## Catalog (SoT for implement)

Legend: **ship** = this feature PR after SIGNOFF · **have** = already on tip `main` (touch only if wrong/conflict) · **fix** = edit existing · **defer** = later Issue · **skip** = GUI/MCP-gap / out of Nauvis-exit how-scope.

### A. Already shipped (keep; how-only hygiene only)

| Skill ID | Theme | Notes |
|---|---|---|
| `setup-mining-drill` | Mining place+fuel | Parameterized (#182). Surface-agnostic. |
| `smelt-in-stone-furnace` | Burner smelt | Keep; electric furnace → see new theme. |
| `burner-iron-plates` / `burner-copper-plates` | Early plate loops | Defer full #182 consolidation unless it blocks catalog size. |
| `make-red-science` | Pack unlock + craft | Keep how-only; do **not** add “automate next” text. |
| `lab-research-automation` | Lab place/feed/`set_research` | **fix** steam nest (below). |
| `craft-place-crafting-machine` | Assembler craft+place | Keep; recipe = MCP `set_recipe`. |
| `inserter-mechanics` | Inserters (#299) | Have. |
| `belt-lanes-and-splitters` | Belts/splitters (#299) | Have. |
| `goal-stack` / `critic-check` | Curriculum / verify | **Out of how-catalog ship set** — SI/curriculum; optional Goal one-liner in `player/instructions.md` only (below). |
| `file-player-feedback` | Feedback | Untouched. |

### B. Ship in this feature PR (mechanic themes)

Larger PR OK per consultant — still target **reviewable** markdown (prefer ≪ ~1500 lines net skills+docs; split only if auditor `REQUEST CHANGES` on size). Suggested skill IDs (rename OK if #182-clearer):

| Skill ID (proposed) | Mechanic | Tip / source hints | Surface rule | MCP compose (sketch) |
|---|---|---|---|---|
| `power-poles-and-steam` | Minimal steam island + poles | `steam-power`, `electric-pole-connections`, `low-power` | **Nauvis-unique water-edge** pump rules live **inside** this skill (coast + facing); do **not** create `nauvis-steam` vs `vulcanus-steam`. Other planets without water use later surface-unique power skills when needed. | `inspect_terrain` → `can_place` (`directions=cardinals`) → `place` `offshore-pump` on **coast** (not water tiles; intake toward water) → land `boiler` + pipes → `steam-engine` → poles → `insert` fuel. Never invent fluid/power. |
| *(fix)* `lab-research-automation` | Lab loop | — | Agnostic | Replace “pump **on water**”; **delegate** steam to `power-poles-and-steam`. |
| `fluid-pipe-networks` | Pipes / underground / pumps (item fluid logistics) | pipe tips if any; oil plumbing | Agnostic pipe graph; **oil ocean / pumpjack** Nauvis resource notes parameterized | `place` pipes/`pipe-to-ground`/`pump`; observe fluidboxes; never invent fluid. |
| `oil-processing-basics` | Pumpjack → refinery → chem plant (petroleum/light/heavy/gas paths needed for plastic/sulfur/acid → blue science / rocket fuel chain) | — | **Nauvis oil** is a resource fact; skill stays parameterized by recipe/entity `name` — not `nauvis-oil` ID. Vulcanus alternatives defer. | `get_item` / `get_research` → place → `set_recipe` where assembling/chem → `insert`/`observe` fluids. |
| `science-pack-crafting` | How to craft **green / blue** (and red-in-assembler) packs in machines | — | Agnostic | Parameterize pack `name`; compose assembler + `set_recipe` + inserter/belt skills; **no** “research X next”. |
| `machine-to-machine-feed` | Continuous item handoff without hand-carry | compose belts+inserters+chests | Agnostic | Cross-link `inserter-mechanics` + `belt-lanes-and-splitters`; chest `output`; verify with observe / `get_entity_inventory`. |
| `steel-and-furnaces` | Steel plate + electric furnace place/use | — | Agnostic | Parameterize furnace `name`; power dependency via poles/steam skill. |
| `concrete-and-engines` | Concrete, engine-unit / electric-engine as needed for silo gates | — | Agnostic | Assembler recipes via `set_recipe`; live unlock checks. |
| `advanced-crafting-intermediates` | Plastic, sulfur, sulfuric acid, batteries, lubricant, low-density structure, processing unit, rocket fuel — **one** parameterized intermediates skill (or split **at most two** if size forces: `chem-intermediates` + `rocket-intermediates`) | — | Agnostic recipes; Nauvis oil inputs called out as parameters | `get_item` unlock path → machines → verify inventories; never invent. |
| `rocket-silo-and-launch` | Place/power/feed silo; rocket parts; starter-pack / cargo launch mechanics **as MCP allows** | wiki Space Age silo (50 parts; red/green/blue unlock) | Silo is planetary; skill **not** named per-planet. Platform creation is the leave-Nauvis gate. | `craft-place`/`place` silo; `insert` ingredients; observe progress; document MCP/GUI gaps for launch buttons honestly. |
| `cargo-landing-pad` | Landing pad place + receive | — | Agnostic building; needed on Nauvis for rocket logistics | Place + observe; logistic requests **defer** if GUI-only. |
| `space-platform-basics` | Starter pack → hub/foundation expand; space science craft; collectors/crushers **thin** | space-age tips | **Surface-unique (platform)** — allowed separate skill | Only MCP-reachable actions; remote-view/ghost-heavy flows **defer** with explicit gap. |
| `fast-replace` | Parameterized fast-replace | four tip ids → one skill | Agnostic | Only if MCP/place path supports; else **defer**. |
| `logistic-chest-roles` | Provider/storage/requester/… | tip chest family | Agnostic roles | **Ship thin** if place+observe enough; robot network / personal logistics **defer** ([#304](https://github.com/s1rlon/factogent/issues/304) spirit) until MCP verbs. |
| `turrets-and-walls` | Early defense place/ammo feed | — | Agnostic | Optional if size allows; peaceful demos mean low urgency — **ship or defer** auditor call. |

### C. Explicit defer / skip (not this PR’s must-ship)

| Theme | Why |
|---|---|
| Trains / elevated rails / rail planner tips | GUI/planner-heavy; skip unless MCP gains verbs |
| Circuit network / combinators | Skip (GUI) |
| Construction / logistic robots full loop | Defer MCP gaps |
| Copy-paste / ghosts / blueprint (#96) | Consultant: no blueprints until needed |
| Quality / module deep-dives | Defer unless silo productivity note needs one line |
| Vulcanus / Gleba / Fulgora / Aquilo surface-unique mechanics | **After** leave-Nauvis; separate Issues; do not pre-mint `vulcanus-*` clones of shared skills |
| Multi-surface agent topology | [#193](https://github.com/s1rlon/factogent/issues/193) design — out of skills PR |
| Curriculum/`goal-stack` milestone rewrite through silo | Separate SI Issue if wanted; this PR may add **one Goal/SI sentence** only |

### D. Player Goal / SI (fold from #401)

In the **same feature PR** (docs, not a skill body): one short `player/instructions.md` Goal/SI note that after early bootstrap, SI should prefer **automated** science → lab / factory feed (**no** sustained hand-carry), and eventually Nauvis-exit via silo/platform — without turning Goal into a strategy laundry list. Skills stay how-only.

## Original #375 steam defect (must clear)

| Defect | Fix |
|---|---|
| Missing dedicated steam/power skill | Ship `power-poles-and-steam` |
| `lab-research-automation` says `offshore-pump` **on water** | Coast/edge + facing; compose steam skill |
| Boiler on shoreline confusion | Explicit land boiler vs coast pump contrast |

## Out of scope

- Implementing MCP gaps (rotate #254, robots, train tools, silo GUI launch if missing) — file/link Issues; skills document honesty.
- Stealing `active-plan`; merging; feature coding before **`Plan signoff: SIGNOFF`**.
- Per-surface skill IDs for shared mechanics; tip-per-entity sprawl (#182).
- Full other-planet catalogs; multi-agent topology (#193).
- Verbatim Wube tip locale; tips MCP.

## Steps

1. Land **this plan** (`docs:` PR). Close [#400](https://github.com/s1rlon/factogent/pull/400)/[#401](https://github.com/s1rlon/factogent/pull/401) as superseded. Retitle/comment #375. Keep **`parallel`**. Hand to auditor. **No feature coding.**
2. After **`SIGNOFF`**: branch from tip `main`; implement catalog **ship** rows (and agreed optional rows) as how-only `SKILL.md` files; fix lab skill; allowlist all new IDs in `player/opencode.jsonc`; update `skill-library/README.md` + player how-lines + Goal/SI sentence; optional architecture one-liner.
3. Offline checks: no `__CONTROL__` / locale keys; lab skill no “on water”; surface-agnostic naming audit (no `nauvis-belt` etc.); Offline CI green if tests added.
4. Open **one** larger `feat:` / `docs:` skills PR referencing **#375** (note #299 continuation, #182, #369 compose). Different-agent review; consultant merges. Agents do not merge.
5. File follow-up Issues for deferred themes / MCP gaps / other-planet unique skills.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** before feature coding.
- [ ] Catalog sections A–D accepted (or revised in-plan on REQUEST CHANGES).
- [ ] Binding surface-agnostic + surface-unique rules reflected in shipped skill IDs/bodies.
- [ ] `power-poles-and-steam` + lab coast fix shipped; #375 steam defect cleared.
- [ ] Nauvis-exit mechanic themes in **B ship** set present (or auditor-agreed deferrals documented in README/Issue).
- [ ] Goal/SI one-liner landed in `player/instructions.md`; **no** strategy text inside how-skills.
- [ ] #182: no per-entity / per-surface-shared-mechanic sprawl.
- [ ] #400/#401 superseded/closed; agents do not merge.

## Risks / open questions

- **MCP coverage vs catalog ambition:** rocket launch / platform remote build may be GUI-heavy — auditor may force more **defer** rows; prefer honest gaps over fake procedures.
- **PR size:** consultant allows larger PR; if ≫~1500 lines net, auditor may request split by theme while keeping one plan SoT.
- **Oil/chem complexity:** keep intermediates parameterized; do not fork per-recipe skills.
- **Parallel vs critical path:** rebase on `main` if #387 merges mid-flight; allowlist lines are additive.
- **Issue Status `Todo`:** PM/consultant Projects write if Cloud cannot.

## Durable why (stage for PM backport)

**Target pages:**

1. `decisions/skills-surface-agnostic-shared-mechanics.md`  
   **Decision:** Shared Factorio mechanics use **one** parameterized how-skill across surfaces; mint surface-specific skills **only** for unique planetary/platform properties.  
   **Why:** Prevents `nauvis-*` / `vulcanus-*` duplication of belts/power/assemblers and fights #182 sprawl as Space Age multi-surface arrives.  
   **Consequences:** Catalog and future planet Issues must justify uniqueness before a new surface-bound skill ID.

2. `decisions/nauvis-exit-how-catalog.md`  
   **Decision:** Expand #375 from steam-only into a Nauvis-exit how-skill catalog (through silo/platform leave path); larger skills PR OK; Goal/SI automation note stays out of skill bodies.  
   **Why:** Consultant play needs coherent mid-game how-knowledge, not drip tip batches alone; steam defect remains mandatory.  
   **Consequences:** Implementors ship theme skills under `skill-library/`; other planets get unique-property skills later; #193 topology stays separate.
