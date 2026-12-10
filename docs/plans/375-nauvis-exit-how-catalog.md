# Plan: Nauvis-exit how-skill catalog (parallel Issues/PRs)

**GitHub issue (umbrella):** [#375](https://github.com/s1rlon/factogent/issues/375)  
**Plan PR:** [#402](https://github.com/s1rlon/factogent/pull/402)  
**Coherence audit:** [#423](https://github.com/s1rlon/factogent/issues/423) — stays; audit all how-skills as one unit  
**After merge tip at plan write:** `53bb579` on `main`  
**Supersedes:** [#400](https://github.com/s1rlon/factogent/pull/400), [#401](https://github.com/s1rlon/factogent/pull/401) (closed)  
**Consultant:** catalog of how-skills through leaving Nauvis + surface-unique planets/space; **each skill = its own GitHub Issue + PR**; **run skill workflows in parallel** (do **not** serialize a stack); **steam is not a gate** for other skills.  
**Parallel** vs play-loop `active-plan` — keep **`parallel`** on #375 and child Issues ([`docs/workflow.md`](../workflow.md)). Do not steal `active-plan` from the critical path (today [#387](https://github.com/s1rlon/factogent/issues/387)).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Board

| Item | Role |
|---|---|
| **#375** + **this plan / #402** | Umbrella catalog SoT — stays |
| **#423** | Coherence audit of all how-skills — stays |
| **#403–#422** | One delivery Issue per skill/docs row (filed) |
| Critical-path `active-plan` | Unchanged |

## Goal

Publish the **how-only skill catalog** (Nauvis-exit shared mechanics + surface-unique Nauvis/Vulcanus/Gleba/Fulgora/Aquilo/space), with **every skill already issued**, then **fan out parallel** plan-or-implement workflows (**one Issue → one PR** each). Catalog + coherence audit remain the coordinating artifacts.

“Leaving Nauvis” (skills scope): silo → rocket parts → landing pad → space platform starter / orbit path, plus shared mid-game factory how (science, oil/chem, steel, engines, feed loops, …). Multi-surface agent topology stays [#193](https://github.com/s1rlon/factogent/issues/193).

## Binding rules

| Rule | Requirement |
|---|---|
| How-only | No goals / next steps / strategy in skill bodies ([`docs/staging-player-skills-how-only.md`](../staging-player-skills-how-only.md)). |
| **One skill → one Issue → one PR** | No megapr; no serialized “finish steam then next” gate. |
| **Parallel workflows** | After this catalog plan is accepted / SIGNOFF’d, **fire all skill Issue workflows in parallel** (separate agents/PRs). Conflicts = rebase on `main`; allowlist lines are additive. |
| **Surface-agnostic shared mechanics** | One parameterized skill for belts/inserters/assemblers/mining/pipes/poles/chests/lab feed/… across surfaces. |
| **Surface-unique only when properties differ** | Separate skills for Nauvis / Vulcanus / Gleba / Fulgora / Aquilo / **space** unique properties only — not clones of shared mechanics. |
| #182 | No tip-per-tier / per-entity sprawl. |
| Tips | Paraphrase only; scrub control tokens; no tips MCP / committed locale. Pin Factorio **2.1.25**. |
| MCP honesty | Existing `factorio_*` only; GUI-only → document gap / defer. |

## Filed Issues (SoT list)

### Umbrella + audit

| Issue | Role |
|---|---|
| [#375](https://github.com/s1rlon/factogent/issues/375) | Catalog umbrella |
| [#423](https://github.com/s1rlon/factogent/issues/423) | **Audit:** all player how-skills as coherent unit (gaps/overlaps/surface rules) |
| [#402](https://github.com/s1rlon/factogent/pull/402) | This plan PR |

### Shared / Nauvis-exit series (parallel)

| Issue | Proposed skill / docs |
|---|---|
| [#403](https://github.com/s1rlon/factogent/issues/403) | `power-poles-and-steam` (+ lab coast fix) |
| [#404](https://github.com/s1rlon/factogent/issues/404) | Goal/SI docs (`player/instructions.md`) — not a skill body |
| [#405](https://github.com/s1rlon/factogent/issues/405) | `fluid-pipe-networks` |
| [#406](https://github.com/s1rlon/factogent/issues/406) | `machine-to-machine-feed` |
| [#407](https://github.com/s1rlon/factogent/issues/407) | `oil-processing-basics` |
| [#408](https://github.com/s1rlon/factogent/issues/408) | `science-pack-crafting` |
| [#409](https://github.com/s1rlon/factogent/issues/409) | `steel-and-furnaces` |
| [#410](https://github.com/s1rlon/factogent/issues/410) | `concrete-and-engines` |
| [#411](https://github.com/s1rlon/factogent/issues/411) | `advanced-crafting-intermediates` |
| [#412](https://github.com/s1rlon/factogent/issues/412) | `cargo-landing-pad` |
| [#413](https://github.com/s1rlon/factogent/issues/413) | `rocket-silo-and-launch` |
| [#414](https://github.com/s1rlon/factogent/issues/414) | `fast-replace` (optional) |
| [#415](https://github.com/s1rlon/factogent/issues/415) | `logistic-chest-roles` (optional) |
| [#416](https://github.com/s1rlon/factogent/issues/416) | `turrets-and-walls` (optional) |

### Surface-unique (parallel; other planets may stay `future`-labelled)

| Issue | Proposed skill ID | Surface |
|---|---|---|
| [#417](https://github.com/s1rlon/factogent/issues/417) | `nauvis-unique-properties` | Nauvis |
| [#418](https://github.com/s1rlon/factogent/issues/418) | `vulcanus-unique-properties` | Vulcanus |
| [#419](https://github.com/s1rlon/factogent/issues/419) | `gleba-unique-properties` | Gleba |
| [#420](https://github.com/s1rlon/factogent/issues/420) | `fulgora-unique-properties` | Fulgora |
| [#421](https://github.com/s1rlon/factogent/issues/421) | `aquilo-unique-properties` | Aquilo |
| [#422](https://github.com/s1rlon/factogent/issues/422) | `space-platform-basics` | Space (platform) |

## Already shipped (no new Issue)

`setup-mining-drill`, `smelt-in-stone-furnace`, `burner-iron-plates`, `burner-copper-plates`, `make-red-science`, `lab-research-automation` (**fix** with #403), `craft-place-crafting-machine`, `inserter-mechanics`, `belt-lanes-and-splitters`, `goal-stack`, `critic-check`, `file-player-feedback`.

## Skill contracts (short)

| ID | Surface rule | MCP sketch |
|---|---|---|
| `power-poles-and-steam` | Water-edge rules inside skill; no planet-prefixed twin | `inspect_terrain` → `can_place` → coast pump → land boiler → engine → poles → fuel |
| `fluid-pipe-networks` | Agnostic | pipes / underground / pump; observe fluidboxes |
| `machine-to-machine-feed` | Agnostic | compose belt + inserter skills |
| `oil-processing-basics` | Resource ≠ skill ID | pumpjack → refinery → chem |
| `science-pack-crafting` | Agnostic | pack `name` + assembler + `set_recipe` |
| `steel-and-furnaces` / `concrete-and-engines` / `advanced-crafting-intermediates` | Agnostic | parameterized recipes |
| `cargo-landing-pad` / `rocket-silo-and-launch` | Agnostic buildings | honest GUI gaps |
| `*-unique-properties` / `space-platform-basics` | **Unique only** | planet/platform-specific how; no shared clones |
| optional fast-replace / logistic chests / turrets | Agnostic | MCP-honest or stay open |

## Out of scope

- Serial “steam then stack” gating (superseded by parallel fan-out).
- One megapr for all skills.
- Closing #375 / #423 while the program runs.
- #193 multi-agent topology; blueprints (#96); inventing MCP tools in skill markdown.
- Feature coding **before** catalog **`Plan signoff: SIGNOFF`** on this plan (unless PM explicitly waives per Issue — default: wait for SIGNOFF, then parallel impl).

## Steps

1. Land **#402** (this plan). Keep #375 / #423 open.  
2. Auditor: **`Plan signoff`** on this catalog (+ run / schedule **#423** coherence audit).  
3. **PM fires parallel workflows** for Issues **#403–#422** (and #404 docs): one worker per Issue → one PR (implement against this catalog; no per-skill megaplan required unless auditor demands).  
4. Each PR: how-only `SKILL.md` (or docs for #404) + allowlist/README as needed; offline no-control-token / surface-rule check; different-agent review; consultant merges.  
5. #423 findings → fix Issues / follow-ups; close child Issues as each PR merges; close #375 when catalog Done-when met.

## Done when

- [ ] Catalog plan **SIGNOFF**; #402 merged.  
- [ ] Issues **#403–#423** filed (done) and listed above.  
- [ ] Parallel skill PRs in flight or merged (not a single serial stack).  
- [ ] Surface-agnostic vs surface-unique rules held in every skill PR.  
- [ ] #403 clears steam/lab “on water” defect.  
- [ ] #423 coherence audit filed and addressed or explicitly deferred findings.  
- [ ] Agents do not merge.

## Risks

- Parallel allowlist/README churn — rebase often; tiny additive diffs.  
- MCP gaps on silo/platform/robots — defer in-Issue rather than fake how.  
- Other-planet skills (`future`) may wait on play reach; still filed for board visibility.

## Durable why (stage for PM backport)

See [`staging-nauvis-exit-how-catalog.md`](../staging-nauvis-exit-how-catalog.md) + [`staging-skills-surface-agnostic.md`](../staging-skills-surface-agnostic.md). Amend: **parallel Issue/PR fan-out** replaces serial stack; coherence audit #423 accompanies the catalog.
