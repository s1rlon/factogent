# Plan: Nauvis-exit how-skill catalog (stacked PRs)

**GitHub issue:** [#375](https://github.com/s1rlon/factogent/issues/375) (expanded — supersedes narrow steam-only sketch)  
**After merge tip at plan write:** `53bb579` on `main`  
**Supersedes:** plan PR [#400](https://github.com/s1rlon/factogent/pull/400) (steam-only plan) and Goal/SI PR [#401](https://github.com/s1rlon/factogent/pull/401) (fold SI note into series as its own docs PR). Narrow steam plan never landed on `main` — this file is the SoT.  
**Consultant choice:** **(b)** Nauvis-exit how-catalog; **each skill = its own PR** (not one megapr); catalog lists the series; **implement steam first, then stack**.  
**Parallel** skills program — does **not** steal `active-plan` ([`docs/workflow.md`](../workflow.md)). Keep **`parallel`**. Critical-path `active-plan` remains whatever `gh issue list --state open --label active-plan` returns (today [#387](https://github.com/s1rlon/factogent/issues/387)).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Active-plan / board recommendation

| Queue | Action |
|---|---|
| Current `active-plan` (e.g. #387) | Keep sole **`active-plan`**. |
| **#375** | Keep **`parallel`**. Retitle/body to Nauvis-exit catalog. Plan + own `Plan signoff`. Prefer Status **`Todo`** for audit (PM/consultant if Projects write needed). |
| [#400](https://github.com/s1rlon/factogent/pull/400) / [#401](https://github.com/s1rlon/factogent/pull/401) | **Closed** as superseded by this plan PR. |

## Goal

Land a **how-only skill catalog** covering mechanical play **from early Nauvis through leaving Nauvis** (Space Age: silo → platform starter / orbit path), then implement it as a **stacked series of small PRs** — **one skill (or one tightly coupled fix) per PR** — starting with **steam/power**.

“Leaving Nauvis” (binding *skills* scope, not SI strategy): enough how-knowledge to **build/power/feed a `rocket-silo`**, produce **rocket parts**, place a **cargo landing pad**, launch a **space platform starter pack**, and run **shared** mid-game factory mechanics (science loops, oil/chem, steel/concrete/engines, assemblers+`set_recipe`, belts/inserters/chests as MCP allows). Full multi-planet play stays [#193](https://github.com/s1rlon/factogent/issues/193) / later Issues.

Done means: catalog + stack order accepted; surface-agnostic rule binding; steam defect cleared in **PR-1** of the series; remaining ship rows land in later stacked PRs; **no** feature coding before auditor **`SIGNOFF`** on this plan.

## Binding rules (every skill / every PR in the series)

| Rule | Requirement |
|---|---|
| How-only | Procedures, constraints, MCP sequences, errors — **never** goals / next steps / strategy ([`docs/staging-player-skills-how-only.md`](../staging-player-skills-how-only.md)). |
| **One skill → one PR** | **No megapr.** Each new skill ID (or one existing-skill fix pair that must land together) is its own reviewable PR. Catalog may list many; implementors stack them. |
| **Surface-agnostic shared mechanics** | **Do not** mint Nauvis-/Vulcanus-/Fulgora-specific skills for mechanics that are the same across surfaces (belts, inserters, assemblers, mining, pipes, poles, chests, lab feed, …). One parameterized skill; surface is a live MCP fact, not a skill ID. |
| **Surface-unique only when properties differ** | Separate skills **only** for unique planetary/platform properties (Nauvis water-edge pump rules **inside** steam skill; Vulcanus lava/foundry; Gleba spoilables; Fulgora scrap/lightning; **space platform** hub/foundation/asteroids). Name by **mechanic**, not `nauvis-*` prefix unless truly surface-bound. |
| Parameterize (#182) | One skill per mechanic theme; entity/item `name` via `get_item` / observe. **Forbid** tip-per-tier / per-entity sprawl. |
| Tips paraphrase | Offline locale aid only; no verbatim Wube; scrub `__CONTROL__` / `__ALT_CONTROL__`; no tips MCP / committed game data. Pin **`FACTORIO_VERSION` 2.1.25**. |
| MCP honesty | Compose existing `factorio_*` only; GUI-only → defer/skip with catalog row. |

## Stacked PR series (implement order)

After plan **`SIGNOFF`**, ship in this order (stack on tip `main`; each PR ≪ 500 lines net preferred). Rename skill IDs OK if #182-clearer; do **not** merge themes into one PR.

| Order | PR focus | Skill / docs | Notes |
|---|---|---|---|
| **1 (first)** | Steam / power + lab coast fix | **New** `power-poles-and-steam`; **fix** `lab-research-automation` (delegate steam; no “on water”); allowlist + README + player how one-liner | Clears original #375 defect. Coast pump vs land boiler. Compose `inspect_terrain` → `can_place` → `place`. |
| **2** | Goal / SI note | `player/instructions.md` only | Automated science → lab / factory feed, no sustained hand-carry; Nauvis-exit via silo/platform as SI horizon — **not** a skill body. |
| **3** | Pipe fluids | `fluid-pipe-networks` | Surface-agnostic pipe graph. |
| **4** | Machine feed | `machine-to-machine-feed` | Compose existing belt/inserter skills; no hand-carry loops. |
| **5** | Oil processing | `oil-processing-basics` | Parameterized; not `nauvis-oil` ID. |
| **6** | Science packs | `science-pack-crafting` | Green/blue (+ red-in-assembler); parameterized pack `name`. |
| **7** | Steel / furnaces | `steel-and-furnaces` | Electric furnace parameterized. |
| **8** | Concrete / engines | `concrete-and-engines` | Silo gate intermediates. |
| **9** | Chem / rocket intermediates | `advanced-crafting-intermediates` (or split to **9a** `chem-intermediates` + **9b** `rocket-intermediates` if one PR would bloat) | Still one theme per PR if split. |
| **10** | Landing pad | `cargo-landing-pad` | |
| **11** | Rocket silo / launch | `rocket-silo-and-launch` | Honest MCP/GUI gaps. |
| **12** | Space platform | `space-platform-basics` | **Surface-unique (platform)** — allowed. |
| **13+** | Optional / soft | `fast-replace`, `logistic-chest-roles`, `turrets-and-walls` | Ship only if MCP-honest; else defer Issues. |

Each feature PR: `SKILL.md` + allowlist line + README row + player how one-liner as needed; offline no-control-token check; different-agent review; consultant merges. Agents do not merge.

## Catalog detail

Legend: **series** = stacked PR above · **have** = tip `main` · **fix** = with PR-1 · **defer** / **skip** = not in series must-ship.

### A. Already shipped

| Skill ID | Theme | Notes |
|---|---|---|
| `setup-mining-drill` | Mining | #182; surface-agnostic |
| `smelt-in-stone-furnace` | Burner smelt | Electric → series #7 |
| `burner-iron-plates` / `burner-copper-plates` | Early plates | #182 consolidation defer |
| `make-red-science` | Pack unlock/craft | Keep how-only |
| `lab-research-automation` | Lab loop | **fix** in PR-1 |
| `craft-place-crafting-machine` | Assembler craft+place | Have |
| `inserter-mechanics` / `belt-lanes-and-splitters` | #299 | Have |
| `goal-stack` / `critic-check` | Curriculum | Not how-catalog ship; SI via PR-2 |
| `file-player-feedback` | Feedback | Untouched |

### B. Series skills (MCP compose sketches)

| Skill ID | Surface rule | MCP compose (sketch) |
|---|---|---|
| `power-poles-and-steam` | Water-edge pump rules **inside** this skill; no `nauvis-steam` twin | `inspect_terrain` → `can_place` (`directions=cardinals`) → coast `offshore-pump` (intake to water) → land `boiler` + pipes → `steam-engine` → poles → `insert` fuel |
| `fluid-pipe-networks` | Agnostic | `place` pipe / `pipe-to-ground` / `pump`; observe fluidboxes |
| `machine-to-machine-feed` | Agnostic | Cross-link inserter + belt skills; chest `output`; observe |
| `oil-processing-basics` | Resource fact ≠ skill ID | pumpjack → refinery → chem; `set_recipe` / observe fluids |
| `science-pack-crafting` | Agnostic | pack `name` + assembler + `set_recipe` + feed skills |
| `steel-and-furnaces` | Agnostic | furnace `name`; power via steam/poles |
| `concrete-and-engines` | Agnostic | assembler recipes |
| `advanced-crafting-intermediates` | Agnostic | plastic→LDS/PU/rocket fuel chain parameterized |
| `cargo-landing-pad` | Agnostic building | place + observe |
| `rocket-silo-and-launch` | Not per-planet ID | place/feed silo; document launch GUI gaps |
| `space-platform-basics` | **Platform-unique** | starter pack / hub / foundation; MCP-only honesty |
| `fast-replace` / `logistic-chest-roles` / `turrets-and-walls` | Agnostic | optional 13+ |

### C. Defer / skip

Trains, circuits, full robots, blueprints (#96), quality deep-dives, other-planet unique mechanics (later Issues; no shared-mechanic clones), [#193](https://github.com/s1rlon/factogent/issues/193) topology, full `goal-stack` rewrite through silo.

### D. Original #375 steam defect (PR-1 must clear)

| Defect | Fix in PR-1 |
|---|---|
| Missing steam/power skill | Add `power-poles-and-steam` |
| Lab says pump **on water** | Coast/edge + facing; compose steam skill |
| Boiler on shoreline | Explicit land boiler vs coast pump |

## Out of scope

- One megapr dumping the whole catalog.
- Feature coding before **`Plan signoff: SIGNOFF`**.
- Stealing `active-plan`; merging.
- Per-surface IDs for shared mechanics; #182 sprawl.
- Implementing MCP gaps inside skill PRs (file Issues; document honesty).
- Other-planet catalogs; #193.

## Steps

1. Land **this plan** (`docs:` PR). #400/#401 already closed as superseded. Retitle/comment #375. Keep **`parallel`**. Hand to auditor. **No feature coding.**
2. After **`SIGNOFF`**: implement **PR-1 steam** on tip `main` (skill + lab fix + allowlist/README/player how-line). Review → consultant merge.
3. Continue **stack** PR-2, PR-3, … per table (one skill per PR). Rebase each on tip `main`.
4. After each merge: offline how-only / no-control-token / surface-agnostic naming checks as needed.
5. When series complete (or auditor-agreed deferrals filed): close #375 Done-when; file leftover theme/MCP Issues.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** before any series feature PR.
- [ ] Catalog + **stacked PR order** accepted (or revised in-plan on REQUEST CHANGES).
- [ ] Surface-agnostic vs surface-unique rules binding for every series PR.
- [ ] **PR-1** ships `power-poles-and-steam` + lab coast fix; steam defect cleared.
- [ ] Remaining **series** rows ship as **separate PRs** (or explicit defer Issues).
- [ ] Goal/SI lands as **PR-2** (docs only); no strategy text in how-skills.
- [ ] #182: no per-entity / per-surface-shared-mechanic sprawl.
- [ ] #400/#401 superseded/closed; agents do not merge.

## Risks / open questions

- **MCP vs later series rows:** silo launch / platform remote may force defer — prefer honest gaps.
- **Stack discipline:** do not batch “just one more skill” into an open PR; open the next.
- **Intermediates split:** PR-9 may become 9a/9b if size smells.
- **Parallel vs #387:** rebase series PRs on `main`; allowlist lines additive.
- **Issue Status `Todo`:** PM/consultant if Cloud cannot write Projects.

## Durable why (stage for PM backport)

**Target pages:**

1. `decisions/skills-surface-agnostic-shared-mechanics.md` — shared mechanics = one parameterized skill; surface-unique only when properties differ.  
2. `decisions/nauvis-exit-how-catalog.md` — #375 expands to Nauvis-exit catalog; **each skill its own stacked PR**; steam first; Goal/SI separate docs PR; how-only.
