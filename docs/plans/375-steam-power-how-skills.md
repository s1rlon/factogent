# Plan: Steam / power how-only skill (+ fix lab “on water”)

**GitHub issue:** [#375](https://github.com/s1rlon/factogent/issues/375)  
**After merge tip at plan write:** `53bb579` on `main` (`docs: plan move goal validation polish` [#387](https://github.com/s1rlon/factogent/issues/387)/[#389](https://github.com/s1rlon/factogent/issues/389) / [#396](https://github.com/s1rlon/factogent/pull/396)). Enablers already on tip: `inspect_terrain` / orphan FoW ([#366](https://github.com/s1rlon/factogent/issues/366)), observe ports/footprint ([#363](https://github.com/s1rlon/factogent/issues/363)), `find_nearest` ([#367](https://github.com/s1rlon/factogent/issues/367)), **`can_place`** ([#369](https://github.com/s1rlon/factogent/issues/369) / [#388](https://github.com/s1rlon/factogent/pull/388)). Tips program SoT: [#299](https://github.com/s1rlon/factogent/issues/299) / [`299-tips-skills-first-batch.md`](299-tips-skills-first-batch.md) follow-up theme **Electric / steam** → skill id **`power-poles-and-steam`**.  
**Parallel** skills program — does **not** take the `active-plan` slot ([`docs/workflow.md`](../workflow.md) Parallel plans). Keep Issue label **`parallel`**. Critical-path `active-plan` remains whatever `gh issue list --state open --label active-plan` returns (today [#387](https://github.com/s1rlon/factogent/issues/387)).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Active-plan / board recommendation

| Queue | Action |
|---|---|
| **[#387](https://github.com/s1rlon/factogent/issues/387)** (or current `active-plan`) | Keep sole **`active-plan`**. Do **not** steal it for #375. |
| **[#375](https://github.com/s1rlon/factogent/issues/375)** | Keep **`parallel`**. Plan + audit + implement via this file + its own `Plan signoff` Issue. |
| Status | Prefer #375 Status **`Todo`** while awaiting audit (PM/consultant if Cloud lacks Projects write). |

## Thinness check (logistics expansion)

Coordinator asked: expand to **logistics** how-skills **if** steam alone is thin.

| Surface | On tip `main` today |
|---|---|
| Steam / fluids / poles as a dedicated skill | **Missing** — only nested (wrong) bullets in `lab-research-automation` |
| Tip theme `power-poles-and-steam` | Named in #299 follow-ups; **not shipped** |
| Early belt / inserter how-skills | **Shipped** (#299): `belt-lanes-and-splitters`, `inserter-mechanics` |
| Logistic-chest / logistic-network tips | Mid-game; deferred in #299 until network research + MCP verbs |

**Decision for this slice:** steam/power is **not** thin — one tip-theme skill + lab rewrite is a full #299-sized batch. **Do not** fold belt/inserter compose or logistic-chest tips into #375. Early continuous machine↔lab feed without hand-carry is **Goal/SI** (separate docs PR), not a new logistics skill ID here. Optional later Issue: parameterized “machine handoff compose” that cross-links existing belt/inserter skills (still how-only; no curriculum text).

## Goal

Ship the **#299 electric/steam tip batch** as one curated **how-only** OpenCode skill under `skill-library/`, fix the wrong **`offshore-pump` “on water”** guidance in `lab-research-automation`, and wire allowlist / README / player one-liner — so agents place **coast pump (intake facing water)** vs **land boiler (piped)** correctly and compose `inspect_terrain` → `can_place` → `move`/`place` for the steam island. Done means: dedicated steam/power skill allowlisted; lab skill delegates steam and no longer says pump on water; offline how-only / no-control-token checks green — without stealing `active-plan`, without strategy text, without minting per-entity pump/boiler skill IDs.

## Binding authoring rules

Same program rules as [#299](https://github.com/s1rlon/factogent/issues/299) / [`docs/staging-player-skills-how-only.md`](../staging-player-skills-how-only.md):

| Rule | Requirement |
|---|---|
| How-only | Procedures, constraints, MCP sequences, errors — **never** goals / next steps / strategy. |
| Paraphrase | **No** verbatim Wube tip bodies / locale strings. Offline locale = authoring aid only (gitignored). |
| Control tokens | Scrub `__CONTROL__…__` / `__ALT_CONTROL__…__` → MCP verbs or omit tip. |
| Parameterize (#182) | **One** skill for the steam island + poles. **Forbid** `setup-offshore-pump` / `setup-boiler` / per-pole-tier skill IDs. Entity/item names via `get_item` + live observe. |
| Version pin | Author against **`FACTORIO_VERSION` 2.1.25**; pack = `base`. |
| No tips MCP | **No** `get_tips`, no tip remotes, no committed game data. |

## Tip inventory (this batch)

From #299 “next batches” electric/steam theme — implement these tip ids into **one** skill:

| Tip id | Class | Maps into |
|---|---|---|
| `steam-power` | candidate | `power-poles-and-steam` |
| `electric-pole-connections` | candidate | `power-poles-and-steam` |
| `low-power` | candidate | `power-poles-and-steam` (detect unpowered load via live `observe` / research stuck — not free-energy) |

Defer / skip (unchanged from #299): `electric-network` deep dive / `connect-switch` unless needed for minimal steam island prose; drag-building poles; full electric-network tip dump; logistic chests; personal logistics / robots.

## Skills (feature PR after SIGNOFF)

### 1. New: `power-poles-and-steam`

| | |
|---|---|
| **When** | Need a minimal vanilla steam island that powers an electric load (lab, assembler, …). Caller already chose that need — this skill does not pick goals. |
| **Parameters** | Pole / pipe / engine / boiler / pump item names via **`get_item`**; coast and land tiles from live **`inspect_terrain`** / **`observe`**; place facings from MCP `direction` enum. |
| **MCP compose (binding)** | 1. **Find water** — `inspect_terrain` (prefer) and/or `observe`; fail clearly if none in reach — never invent fluid. 2. **`offshore-pump`** — place on **coast / water-edge land**, **not** on water tiles; intake **`place.direction`** toward water. Prefer **`can_place`** with `directions=cardinals` (+ optional `radius`) before spending inventory; green ≠ items+reach — still `move`/`place`. 3. **`boiler`** — place on **land**, **not** on the pump shoreline slot; connect with **`pipe`** / **`pipe-to-ground`** (water → boiler → steam → engine). 4. **`insert`** fuel into boiler (`inventory=fuel`, `coal`/`wood`). 5. **`steam-engine`** adjacent/piped for steam. 6. **`small-electric-pole`** / **`medium-electric-pole`** so engine and load share one electric network; teach pole connection / coverage via observe (tip paraphrase). 7. **Verify** — observe entities + fluidboxes / machine `status` when present; unpowered load / stuck research progress ⇒ fix island or poles (`low-power`), never invent power or set `researched=true`. |
| **Errors** | `cannot place` / `missing items` / `out of range` / `no inventory` / `cannot insert` — same recovery as other how-skills; inland pump / wrong facing → re-`inspect_terrain` / `can_place` / re-place. Document boiler-on-shoreline as a **wrong site** (consultant play failure mode). |
| **#182** | Single skill for pump+boiler+engine+pipes+poles; no per-entity steam skill sprawl. |

### 2. Fix: `lab-research-automation`

| | |
|---|---|
| **Change** | Replace “place `offshore-pump` **on water**” with coast/edge + facing; **delegate** the steam island to skill **`power-poles-and-steam`** (compose, do not duplicate the full island). Keep lab place / feed / `set_research` / verify as the outer loop. |
| **Do not** | Add strategy / “automate science next” text; that belongs in Goal/SI (separate docs PR), not this skill. |

### Allowlists / docs

- `player/opencode.jsonc` — allow `power-poles-and-steam` only (still deny `skill` `*`).
- `qa/opencode.jsonc` — already `skill` `*`; no change unless README count text needs sync.
- `skill-library/README.md` — add row; restate how-only + tip-paraphrase rules; mention #375 / #299 / #182.
- `player/instructions.md` — one **how** line: load `power-poles-and-steam` for steam island / poles; still `factorio_*` for game actions. (**Not** the Goal/SI automated-science milestone note — that is a separate PR.)
- Optional architecture one-liner: tips→skills electric/steam batch lands via #375.

### Checks (offline; no Factorio required for CI)

- Grep/assert new/edited `SKILL.md` files contain **no** `__CONTROL__` / `__ALT_CONTROL__` and no `[tips-and-tricks-item` locale keys.
- Grep: `lab-research-automation` must **not** say pump “on water”; must name coast/edge or the new skill.
- Prefer tiny existing offline assert **or** reviewer `rg` — do **not** invent a large test framework.
- **No** new no-LLM Factorio smoke required for this parallel skills-only batch (optional local steam place left to implementor discretion; not a Done-when gate).

### Why one reviewable PR

Feature PR after SIGNOFF: 1× new `SKILL.md` + lab rewrite + allowlist line + README/instructions (+ optional architecture one-liner). Target **≪ 400 lines net**. No mod/MCP surface; no curriculum/critic milestone changes; does not block #387.

## Out of scope

- Logistics how-skills (belt/inserter already shipped; logistic chests / robots deferred; optional compose skill = later Issue).
- Goal/SI “next milestone = automated red science → lab, no hand-carry” — **separate** player docs PR (not this plan’s feature PR; not how-skills).
- Implementing or re-implementing [#369](https://github.com/s1rlon/factogent/issues/369) / [#358](https://github.com/s1rlon/factogent/issues/358) / [#363](https://github.com/s1rlon/factogent/issues/363) (already shipped on tip — skills **consume** them).
- Strategy / curriculum / `goal-stack` / `critic` milestone rewrites.
- Full electric-network tip dump; drag-building poles; free-energy / creative power cheats.
- Verbatim Wube prose; tips MCP; committed locale.
- Stealing `active-plan` from #387; merging (agents do not merge).

## Steps

1. Land **this plan file** (`docs:` PR). Keep #375 **`parallel`**; do **not** apply `active-plan`. Ask PM/consultant for Status **`Todo`**. Hand to auditor. **No feature coding in the planning session.**
2. After **`Plan signoff: SIGNOFF`**: branch from tip `main`; offline-read tip locale from install/`.cache` only as paraphrase source — never commit it.
3. Add `skill-library/power-poles-and-steam/SKILL.md` per contract; scrub control tokens; keep how-only.
4. Rewrite nested steam bullets in `lab-research-automation` to coast/edge + compose the new skill.
5. Allowlist `power-poles-and-steam` in `player/opencode.jsonc`; update `skill-library/README.md` + `player/instructions.md` how-line (+ optional architecture one-liner).
6. Offline check: no `__CONTROL__` / locale keys; lab skill no “on water”; Offline CI green if any test/script added.
7. Open small `feat:` PR referencing **#375** (note #299 batch 2 / #182 / #369 compose). Different-agent review; consultant merges. Agents do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] `power-poles-and-steam` ships as how-only tip paraphrase; MCP-mapped including `inspect_terrain` + `can_place`; **no** control tokens; **no** verbatim locale; allowlisted; README updated.
- [ ] Guidance clearly separates **offshore-pump (coast + facing)** vs **boiler (land + pipes)** — shoreline ≠ boiler site.
- [ ] `lab-research-automation` no longer says pump “on water”; composes/delegates the steam skill.
- [ ] Explicit **#182** alignment: no per-entity steam skill IDs.
- [ ] Cross-check with [#369](https://github.com/s1rlon/factogent/issues/369) Done-when skills line — skills teach correct roles; no conflict with shipped `can_place`.
- [ ] No tips MCP; no committed game data; PR ≪ 500 lines net; agents do not merge.
- [ ] Logistics / Goal-SI milestone left out of this feature PR (follow-ups below).

## Follow-ups (queue, not this PR)

1. **Goal/SI note (separate docs PR, planning session sibling):** player Goal / SI — next milestone **automated** red science → lab feed, **no** sustained hand-carry (not a how-skill).
2. Optional later Issue: thin how-only “machine handoff compose” cross-linking existing belt/inserter skills (still no strategy text).
3. #299 remaining tip themes: fast-replace; logistic-chest roles (when MCP/research ready).
4. [#182](https://github.com/s1rlon/factogent/issues/182) burner-* consolidation when PM nominates.

## Risks / open questions

- **Pump place still hard:** `can_place` is on tip, but agents may ignore it — skill must make the compose path primary; do not re-implement place-validity in markdown math.
- **Locale access on implement host:** Cloud/CI may lack `.cache/factorio` locale; paraphrase from tip ids + #299 research is enough; never commit `.cfg`.
- **Parallel vs #387:** implement only after SIGNOFF; rebase on `main` if critical path merges mid-flight; allowlist conflicts are additive skill lines only.
- **Issue Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip when convenient; not a plan gate.
- **Skill count:** README lists **12** skills after #299 → **13** after this batch; keep counts honest.

## Durable why (stage for PM backport)

**Target page:** `decisions/tips-to-how-skills-steam-power.md` (or amend existing tips→skills decision)

**Decision:** Ship Factorio Tips electric/steam theme as one parameterized how-only skill `power-poles-and-steam`; fix nested lab skill wrong “pump on water”; consume shipped `inspect_terrain` + `can_place` for coast placement; keep logistics tip themes and Goal/SI automation milestones out of this skills PR.

**Why:** Consultant play put boilers on pump shoreline; lab skill taught the wrong place rule; #299 already queued this tip batch; MCP place-preview now exists so skills can compose honestly without inventing water-edge math.

**Consequences:** Implementors land one skill + lab rewrite under `skill-library/`; auditors enforce how-only / coast-vs-land / no tip-per-entity IDs; #375 stays `parallel` beside critical-path `active-plan`; Goal/SI automated-science milestone ships as separate player docs.
