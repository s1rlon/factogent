# Plan: Tips → skills — first batch (inserters + belts)

**GitHub issue:** [#299](https://github.com/s1rlon/factogent/issues/299)
**After merge:** [#292](https://github.com/s1rlon/factogent/pull/292) @ `8eec8ae` (plan authored from current `main`). Research SoT: Project store `internal/factorio-tips-tricks.md` (FAC-169); tip **structure** cross-checked against public `wube/factorio-data` `base/prototypes/tips-and-tricks.lua` (60 base tip items @ Factorio **2.1.25** pin). **Parallel** skills program — does **not** take the `active-plan` slot ([`docs/workflow.md`](../workflow.md) Parallel plans); keep Issue label **`parallel`**. Critical-path `active-plan` remains [#290](https://github.com/s1rlon/factogent/issues/290).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Active-plan / board recommendation

| Queue | Action |
|---|---|
| **[#290](https://github.com/s1rlon/factogent/issues/290)** | Keep sole **`active-plan`** (assembler craft+place critical path). |
| **[#299](https://github.com/s1rlon/factogent/issues/299)** | Keep **`parallel`**. Plan + audit + implement via this file + its own `Plan signoff` Issue — **do not** steal `active-plan`. |
| Status | Prefer #299 Status **`Todo`** while awaiting audit (PM/consultant if Cloud lacks Projects write). |

## Goal

Ship the **first reviewable batch** of Tips-and-Tricks–sourced player skills: curated **how-only** OpenCode procedures under `skill-library/` that teach early **inserter** and **belt/splitter** mechanics, mapped to existing Factorio MCP verbs, with control tokens scrubbed and **no** Wube locale paste. Also land a **tip inventory** (ids × pack × category × skill-candidate | skip | defer) so later batches have a shared classify table. Done means: ≥2 new allowlisted skills (or 1 consolidating skill + inventory-only if auditor prefers tighter), README/allowlist updated, offline how-only / no-control-token checks green, and remaining tips explicitly queued or deferred — without blocking #290 or minting tip-per-entity skill IDs that fight [#182](https://github.com/s1rlon/factogent/issues/182).

## Binding authoring rules (every skill in this program)

| Rule | Requirement |
|---|---|
| How-only | Procedures, constraints, MCP sequences, errors — **never** goals / next steps / strategy ([`docs/staging-player-skills-how-only.md`](../staging-player-skills-how-only.md)). |
| Paraphrase | **No verbatim** Wube tip bodies / locale strings in git. Offline locale is an authoring aid only (`.cache/` / install; gitignored). |
| Control tokens | Scrub `__CONTROL__…__` / `__ALT_CONTROL__…__` / rich-text GUI bindings → name MCP tools (`observe`, `place`, `insert`, `take`, `move`, `get_entity_inventory`, …) **or** omit the tip as GUI-only skip. |
| Parameterize (#182) | Prefer **one skill per mechanic theme** with entity/item args (`get_item` / live observe). **Do not** mint `burner-inserter-*` / per-chest-type / per-belt-tier skill IDs. Do not grow existing `burner-*-plates` / `setup-mining-drill` into tip clones. |
| Version pin | Author against **`FACTORIO_VERSION` 2.1.25**; note pack = `base` for this batch. |
| No tips MCP | **No** `get_tips`, no tip remotes, no committed game data. |

## Tip inventory (program SoT for batching)

Classify using prototype **ids** (structure from `tips-and-tricks.lua`; bodies only offline for paraphrase). Legend: **candidate** = how-skill material; **skip** = GUI/binding/sim-only for MCP; **defer** = later pack or later theme batch.

### Base — this plan’s first batch (implement)

| Tip id | Category | Class | Maps into skill (this PR) |
|---|---|---|---|
| `inserters` | inserters | candidate | `inserter-mechanics` |
| `burner-inserter-refueling` | inserters | candidate | `inserter-mechanics` (fuel via `insert` `fuel`; **not** a burner-* skill ID) |
| `long-handed-inserters` | inserters | candidate | `inserter-mechanics` (parameter: reach / entity name) |
| `insertion-limits` | inserters | candidate | `inserter-mechanics` |
| `limit-chests` | inserters | candidate | `inserter-mechanics` (chest slot limits + inserter stop behavior) |
| `move-between-labs` | inserters | **defer** | Lab-to-lab logistics; wait until lab loop needs it (post-#252 / science expansion) |
| `belt-lanes` | game-interaction | candidate | `belt-lanes-and-splitters` |
| `splitters` | game-interaction | candidate | `belt-lanes-and-splitters` |

### Base — next batches (file follow-up Issues or plan revisions; **not** this PR)

| Theme | Tip ids (candidate) | Suggested later skill theme |
|---|---|---|
| Electric / steam | `steam-power`, `electric-pole-connections`, `low-power` (`electric-network`, `connect-switch` as needed) | `power-poles-and-steam` |
| Fast-replace | `fast-replace`, `fast-replace-direction`, `fast-replace-belt-splitter`, `fast-replace-belt-underground` | **one** parameterized `fast-replace` skill |
| Logistics chests / network | `passive-provider-chest`, `storage-chest`, `requester-chest`, `active-provider-chest`, `buffer-chest` (+ thin `logistic-network` intro if needed); **`personal-logistics`**, **`construction-robots`** (**defer** — logistic-network; GUI/character logistics until MCP verbs; [#304](https://github.com/s1rlon/factogent/issues/304)) | parameterized `logistic-chest-roles` (+ robot/personal logistics later) |
| Drag-building poles/belts | `drag-building`, `drag-building-poles`, `pole-dragging-coverage`, `drag-building-underground-belts`, `fast-belt-bending`, `fast-obstacle-traversing` | only where MCP has a verb; else skip |

### Base — skip (GUI / binding / planner-heavy unless MCP gains verbs)

`show-info`, `e-confirm`, `clear-cursor`, `pipette`, `stack-transfers`, `entity-transfers`, `z-dropping`, `shoot-targeting`, `bulk-crafting`, `rotating-assemblers`, `entity-flip`, `circuit-network`, `spidertron-control`, copy-paste / ghost / rail-planner family, trains family (unless a later curriculum slice needs one rail tip paraphrased).

### Expansion packs — defer

All `space-age` / `quality` / `elevated-rails` tip items until Nauvis early-mid skills catch up (unless a curriculum slice names one).

## Skills (this feature PR)

Two thin OpenCode client skills (dirs under `skill-library/`):

### 1. `inserter-mechanics`

| | |
|---|---|
| **When** | Need to place/fuel/use inserters between machines/chests/belts; understand handoff limits and burner self-fuel. |
| **Parameters** | Inserter entity/item name (`burner-inserter`, `inserter`, `long-handed-inserter`, …) via `get_item`; source/target entity positions from live `observe`. |
| **MCP compose** | `get_inventory` / `get_item` → `observe` clear footprint → `move` → `place` inserter with **`place.direction`** (Factorio 2.1 name enum already on MCP; [#254](https://github.com/s1rlon/factogent/issues/254) is post-place rotate OOS only) → for burner: `insert` fuel (`fuel`) → verify with `get_entity_inventory` / `observe`. Teach **insertion limits** and **chest limits** as live stop conditions (poll inventories; do not invent counts). |
| **Errors** | `out of range`, `missing items`, `cannot place`, `no inventory` / `cannot insert` — same recovery pattern as burner skills. |
| **#182** | Single skill for all inserter tiers; **forbid** new `burner-inserter-*` skill IDs. Cross-link fuel `insert` pattern from `setup-mining-drill` / `smelt-in-stone-furnace` without duplicating plate loops. |

### 2. `belt-lanes-and-splitters`

| | |
|---|---|
| **When** | Need transport belts / underground / splitters and correct lane / splitter behavior. |
| **Parameters** | Belt/splitter item names by tier via `get_item`; lane side and splitter priority expressed in prose + observe checks (no GUI filters). |
| **MCP compose** | `get_item` → `place` belts/splitters on clear tiles → `observe` entities/items on belts. Belts have **no** MCP fuel/input/output — do **not** `take` / `get_entity_inventory` belts (same rule as `setup-mining-drill`). Splitters: teach lane preservation / side outputs as mechanics, verified by observe, not GUI. |
| **Errors** | `cannot place` / `missing items` / `out of range`; document that belt inventory reads are expected failures. |
| **#182** | One skill for all belt tiers + splitter variants; no `transport-belt` vs `fast-transport-belt` duplicate skills. |

Each `SKILL.md`: YAML `name` + `description`; short When / Workflow / Errors; **zero** `__CONTROL__` / `__ALT_CONTROL__` strings; vanilla entity ids only; how-only.

### Allowlists / docs

- `player/opencode.jsonc` — allow the two new skill IDs only (still deny `skill` `*`).
- `qa/opencode.jsonc` — already `skill` `*`; no change required unless README count text needs sync.
- `skill-library/README.md` — add rows; restate how-only + tip-paraphrase / no-locale rule; mention #299 / #182.
- `player/instructions.md` — one line: load new skills for inserter/belt mechanics; still `factorio_*` for game actions.
- Optional one-liner in `docs/architecture.md` skill-library row: tips-sourced how-skills begin with #299 batch 1.

### Checks (offline; no Factorio required for CI)

- Grep/assert new `SKILL.md` files contain **no** `__CONTROL__` / `__ALT_CONTROL__` and no `[tips-and-tricks-item` locale keys.
- Prefer a tiny unittest or script under an existing offline suite **or** document a `rg`-based check in the feature PR + Offline CI only if a lightweight hook already fits — **do not** invent a large test framework. Minimum: reviewer/auditor can `rg` the new skills.
- **No** new no-LLM Factorio smoke required for this parallel skills-only batch (optional local place-inserter smoke left to implementor discretion; not a Done-when gate).

### Why one reviewable PR

Tip inventory lives **in this plan** (already). Feature PR: 2× `SKILL.md` + allowlist lines + README/instructions (+ optional architecture one-liner) + optional tiny offline assert. Target **≪ 350 lines net**. No mod/MCP surface; no curriculum/critic changes; does not block #290.

## Out of scope

- Remaining tip themes (power, logistics chests, fast-replace, trains, GUI tips, expansion packs) — later batches / Issues.
- Live MCP `get_tips` / tip remotes / committed Factorio locale or `.cfg` extracts.
- Verbatim Wube prose; strategy / “what next” text; goal-stack / critic milestone changes.
- [#182](https://github.com/s1rlon/factogent/issues/182) full burner-skill consolidation (align only: no new burner-* tip skills; do not rewrite `burner-iron-plates` et al. in this PR).
- [#290](https://github.com/s1rlon/factogent/issues/290) assembler craft+place; [#253](https://github.com/s1rlon/factogent/issues/253) `set_recipe`; [#254](https://github.com/s1rlon/factogent/issues/254) rotate/pickup (reference only if place orientation is incomplete).
- Optional local tip-extractor helper (install → scratch markdown) — deferred; scratch must stay gitignored if added later.
- Stealing `active-plan` from #290; merging (agents do not merge).

## Steps

1. Land **this plan file** (`docs:` PR). Keep #299 **`parallel`**; do **not** apply `active-plan`. Ask PM/consultant for Status **`Todo`**. Hand to auditor. **No feature coding in the planning session.**
2. After **`Plan signoff: SIGNOFF`**: branch from `main`; offline-read tip locale from install/`.cache` (gitignored) only as paraphrase source — never commit it.
3. Add `skill-library/inserter-mechanics/SKILL.md` and `skill-library/belt-lanes-and-splitters/SKILL.md` per contracts above; scrub all control tokens; keep how-only.
4. Allowlist both IDs in `player/opencode.jsonc`; update `skill-library/README.md` + `player/instructions.md` (+ optional architecture one-liner).
5. Offline check: no `__CONTROL__` / locale keys in new skills; Offline CI green if any test/script added.
6. Open small `feat:` PR referencing **#299** (and note #182 alignment). Different-agent review; consultant merges. Agents do not merge.
7. **After merge:** leave remaining candidate tips as follow-up batch Issues (or PM-nominated next plan on #299 if the program Issue stays open until ≥1 batch ships — prefer filing **#N batch 2** Issues when themes diverge). Do not close #299 until Issue Done-when (inventory + ≥1 batch merged + remaining tips filed/deferred) is satisfied.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before feature coding.
- [ ] Tip inventory above accepted (or revised in-plan on REQUEST CHANGES) — candidates / skips / defers cover base tip ids for batching.
- [ ] `inserter-mechanics` and `belt-lanes-and-splitters` ship as how-only paraphrases; MCP-mapped; **no** control tokens; **no** verbatim locale; allowlisted; README updated.
- [ ] Explicit **#182** alignment: no new burner-/tier-specific tip skill IDs; parameterized entity names via `get_item` / observe.
- [ ] No tips MCP; no committed game data; PR ≪ 500 lines net; agents do not merge.
- [ ] Remaining candidate themes listed as follow-ups (power / fast-replace / logistic chests / …).

## Follow-ups (queue, not this PR)

1. Batch: electric network / steam / poles (`steam-power`, `electric-pole-connections`, `low-power`, …).
2. Batch: parameterized `fast-replace` (four tip ids → one skill).
3. Batch: logistic chest roles (parameterized; align with any logistics MCP gaps).
4. [#182](https://github.com/s1rlon/factogent/issues/182) — consolidate existing burner-* skills when PM nominates (orthogonal; tips batches must not make #182 harder).
5. Optional local tip-extractor (gitignored scratch only).

## Risks / open questions

- **Place orientation / rotate:** if MCP cannot face inserters correctly, skill must document observe-and-retry / leave recovery to #254 — do not invent rotate tools.
- **Locale access on implement host:** Cloud/CI may lack `.cache/factorio` locale; paraphrase from research samples + public prototype ids is enough; never commit `.cfg`.
- **Parallel vs #290:** implement only after SIGNOFF; rebase on `main` if #290 merges mid-flight; allowlist conflicts are additive skill lines only.
- **Issue Status `Todo`:** Cloud often cannot write Projects — PM/consultant flip when convenient; not a plan gate.
- **Skill count:** `skill-library/README.md` lists **10** skills after #298 → **12** after this batch; keep README/allowlist counts honest.

## Durable why (stage for PM backport)

**Target page:** `decisions/tips-to-how-skills-offline-paraphrase.md`

**Decision:** Convert Factorio Tips and Tricks into **incremental curated how-only OpenCode skills** (paraphrase + MCP mapping + control-token scrub), starting with inserter + belt/splitter mechanics; treat install locale as offline authoring aid only; do **not** expose live tips MCP or dump Wube text; align new tip skills with [#182](https://github.com/s1rlon/factogent/issues/182) parameterization.

**Why:** Tips are the closest first-party human tutorial corpus; bodies are offline-readable but copyrighted and GUI-token-heavy. Curated skills match the player harness (how-only + Factorio MCP) and stay reviewable in small PRs.

**Consequences:** Implementors ship theme batches under `skill-library/`; auditors enforce how-only / no-locale / no-control-tokens / no tip-per-entity IDs; #299 stays `parallel` beside critical-path `active-plan`; expansion-pack and GUI tips stay deferred/skipped until MCP or curriculum needs them.
