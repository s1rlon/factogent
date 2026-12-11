# Plan: Observe belt contents (`belt_contents` via `get_transport_line`)

**GitHub issue:** [#583](https://github.com/s1rlon/factogent/issues/583)  
**After merge tip at plan author:** [#586](https://github.com/s1rlon/factogent/pull/586) @ `b4b9ff7` on `main` (mod **0.3.49** / MCP **0.3.48**; #575 mine cover-reject + pile `stack` shipped)  
**Evidence:** QA baseline **HIGH FRICTION** — Project Library [`docs/belt-visibility-qa-baseline.md`](../../docs/belt-visibility-qa-baseline.md); options write-up [`docs/belt-item-visibility-options.md`](../../docs/belt-item-visibility-options.md) (Option **A**).

(No `**Status:**` line — lifecycle is Issue Status + `parallel` + auditor signoff.)

## Queue / parallel note

| Queue | Role |
|---|---|
| [#575](https://github.com/s1rlon/factogent/issues/575) | Current sole **`active-plan`** (mine cover-reject / pile stack — feature PR [#586](https://github.com/s1rlon/factogent/pull/586) merged; PM may clear / close). **Do not steal `active-plan`.** |
| **#583 (this plan)** | Belt transport-line visibility via observe enrichment + skill honesty. Label **`parallel`** (Issue already has `parallel`). May audit / implement after `SIGNOFF` without occupying `active-plan`. |
| [#582](https://github.com/s1rlon/factogent/issues/582) | F-like **ground** pickup — **OOS** (piles ≠ items on belts). Plan exists; stays queued after #575. |
| Options **B / C / E** | Denser lanes / dedicated tool / area tallies — **reserve**. Only escalate after Option A re-score fails the stop rule below. |
| Option **D** alone | Skill-only honesty **without** MCP — not a substitute for visibility; honesty lands **with** A in this PR (not a separate D-only PR). |

## Goal

Enrich **belt-family** `observe` detail rows with a compact live **`belt_contents`** summary (per-lane + total item counts from `LuaEntity.get_transport_line` → `LuaTransportLine.get_contents`) so agents can answer “is iron on this belt?” and “which lane?” from one observe poll — without RCON, without inventing inventory keys on belts, and without guessing from contradictory inserter statuses alone. Ship **how-only skill honesty** so skills stop claiming observe already shows items-on-belt before the field exists, then teach the new field. **No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`b4b9ff7`)

| Surface | Today |
|---|---|
| [`observe_entity_detail.enrich`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua) | Direction / ports / fluidboxes / footprint / catalog `orientation.belt.items_move` / item-entity `stack` (#575) — **zero** `get_transport_line` / contents |
| Repo grep | **No** `transport_line` / `get_transport_line` usage |
| `get_entity_inventory` / `take` / `insert` | Belts correctly rejected (`no inventory` / prefer inventory-bearing targets) |
| `observe_counts` | Entity/status tallies only — no belt item aggregates |
| Skills | `belt-lanes-and-splitters`, `machine-to-machine-feed`, `inserter-mechanics` tell agents to verify “items on the belt” via **`observe`** — **overclaim** |

### Proven gap (QA baseline, condition 0)

Fixture seed **`284042001`**: chest → burner-inserter → 3× `transport-belt` east → burner-inserter → chest; named belt **`(5.5, 0.5)`**. While RCON GT showed `iron-ore` on a lane, observe exposed only `status=working` (same as empty). Observe-alone answers for “iron moving?” / “where jam?” = **fail**; proxies need many MCP calls and still cannot name mid-line occupancy. Skill contradiction confirmed. **Stop rule (from options §4):** if A clears flow + jam with ≤2 observe polls (+ lane totals for optional lane task), do **not** spike B/C/E yet.

## Contract (binding)

Add optional top-level **`belt_contents`** on **detail** `observe` entity rows for **live** (non-ghost) **transport-belt-connectable** entities when the engine exposes transport lines.

### Shape

```json
"belt_contents": {
  "lanes": [
    {"index": 1, "side": "left", "items": [{"name": "iron-ore", "count": 3}]},
    {"index": 2, "side": "right", "items": []}
  ],
  "total": [{"name": "iron-ore", "count": 3}]
}
```

| Key | Rule |
|---|---|
| `lanes[]` | One object per transport-line **index** from `1` .. `get_max_transport_line_index()` that is successfully read |
| `lanes[].index` | 1-based engine index (same as `get_transport_line(index)`) |
| `lanes[].side` | Stable string derived from `defines.transport_line` name for that index: map `left_line` → `"left"`, `right_line` → `"right"`; for underground / splitter extras use the define suffix without `_line` (`left_underground`, `right_underground`, `secondary_left`, `left_split`, …). **Do not invent** sides from entity `direction` geometry in this slice — left/right are engine lane ids relative to travel. |
| `lanes[].items[]` | Aggregated `{name, count}` from `line.get_contents()` — **sum by item name** across qualities (Option A is counts, not quality). Omit `quality` unless a later Issue needs it. Empty lane → `items: []` (keep the lane row so “which lane?” is answerable). |
| `total[]` | Same `{name, count}` shape, summed across all lanes (empty belt → `[]`) |

### Eligibility / omit rules

1. **Eligible types:** any entity where `get_max_transport_line_index` / `get_transport_line` succeeds under pcall — expected vanilla: `transport-belt`, `underground-belt`, `splitter`, loaders / linked-belt / lane-splitter if present. Prefer capability probe over a hard-coded name list; a small type allowlist (`transport-belt`, `underground-belt`, `splitter`, `loader`, `loader-1x1`, `linked-belt`, `lane-splitter`) is OK as a guard if the probe is noisy.
2. **Ghosts:** omit `belt_contents` (no live lines).
3. **Non-belt entities:** omit the field entirely (sparse observe).
4. **Empty belts:** still emit `belt_contents` with empty `items` / empty `total` so agents can distinguish “API present, empty” from “not a belt”.
5. **Failure:** if max-index or a line read fails under pcall, omit that lane (or the whole object if max-index fails) — never invent contents; never throw across RCON.
6. **`observe_counts`:** unchanged (no belt item tallies — that is Option **E**, OOS).
7. **No new MCP tool** (Option **C** OOS). **No** ordered/positional dump / `get_detailed_contents` (Option **B** OOS).

### Illustrative acceptance (transport-belt)

Named belt with iron on one lane only:

- `lanes` length **2** (`left` + `right`)
- Non-empty lane carries `iron-ore` with `count ≥ 1`
- Other lane `items: []`
- `total` matches the sum

Underground / splitter: emit **all** readable indices up to max (typically 4 / 8); empty lanes keep `items: []`. Token cost accepted for A; do not truncate mid-entity. If live Factorio 2.1 shows a different max for a type, **trust the engine** — document measured max in the feature PR, do not hardcode wrong counts into skills.

### Version pins

Bump `factogent-api` patch (**0.3.49 → 0.3.50**) and MCP `SERVER_INFO` (**0.3.48 → 0.3.49**) together (shared pin site #240).

## In scope

- Mod: `belt_contents_summary` (or equivalent) in [`observe_entity_detail.lua`](../../factorio-api/mod/factogent-api/observe_entity_detail.lua); call from `enrich`; patch bump.
- MCP: `SERVER_INFO` bump; observe tool / instructions text that enumerate detail keys when they list fluidboxes / ports.
- `world-state`: parse optional `belt_contents` on `EntityRef` (typed model or opaque dict — prefer a small typed `BeltContentsRef` / lane / item rows mirroring fluidboxes style); fixtures for present / empty / omitted.
- Docs: `docs/factorio-api.md`, `factorio-mcp/README.md`, `world-state/README.md`.
- Offline CI: Lua/docs guards in `factorio-mcp/test_offline.py` (`get_transport_line`, `belt_contents`, `get_contents`); `world-state` parse round-trips.
- Live preferred (`FACTOGENT_LIVE=1` / qa per-feature): re-run baseline fixture tasks 1–2 (and optional lane task 3) against Option A; RCON GT allowed for fixture seed only.
- **Player skills** honesty + teach `belt_contents` (below).
- Short staging Decision/Why for PM backport ([`docs/staging-observe-belt-contents.md`](../staging-observe-belt-contents.md)).

Expected size: small–medium (≪ 500 lines preferred; Lua + parse/tests/docs/skills may approach ~300–600). One reviewable PR.

## Out of scope

- Options **B** (dense/positional lanes), **C** (dedicated `belt_contents` tool), **E** (area tallies on `observe_counts`).
- Skill-only **D** without MCP (honesty ships **with** A here).
- Splitter GUI filter / priority MCP writes or reads.
- Changing #575 mine cover-reject / pile `stack` (already on `main` via #586).
- #582 ground pickup design / F-like take.
- Writing items onto belts / inserting onto transport lines.
- Quality-aware lane dumps; `get_detailed_contents` positions.
- Milestone critic / red-science play as the test subject (use the **minimal** belt fixture from the baseline).

## Player skills

**Required** (MCP observe surface + belt how).

| Skill | Change in **this** feature PR |
|---|---|
| `skill-library/belt-lanes-and-splitters/SKILL.md` | **Honesty:** stop “verify with observe (items on the belt)” / “use observe for items-on-belt” as if items were already visible. **Teach:** read `belt_contents.lanes` / `total` on belt-family observe rows; empty `items` means empty lane; still no MCP inventory on belts. Lane left/right = engine `side`, relative to travel (`orientation.belt` / live `direction`). |
| `skill-library/machine-to-machine-feed/SKILL.md` | Same: verify belt flow via observe **`belt_contents`**, not bare entity rows; keep chest/machine inventory polls for endpoints. Fix compose blurb “observe-only belt flow” to name the field. |
| `skill-library/inserter-mechanics/SKILL.md` | Verify path: belts → observe **`belt_contents`**; keep `no inventory` on belts; optional note that inserter `status` alone is a weak proxy when lanes are invisible without the field. Soft taxonomy: inventory miss on belts may surface as `no entity` or `no inventory` — treat both as “not an inventory machine,” then read `belt_contents`. |

Rules: how-only; surface-agnostic; no goal/strategy. No new skill IDs / allowlist churn. Default: ship in the **same** implement PR.

## Steps

1. Land this plan file + staging stub (`docs:` PR); ensure `#583` keeps **`parallel`** (do **not** take `active-plan` from #575); Status **`Todo`** when Projects write works (else PM). Hand to auditor. **No feature coding** in the planning session.
2. After auditor **`Plan signoff: SIGNOFF`**, implementor branches from tip `main`.
3. Implement `belt_contents` enrichment; bump mod/MCP pins; update `world-state` + docs + offline asserts. Confirm live index/side map on Factorio 2.1 (transport-belt 2 / underground 4 / splitter 8 expected — document measured).
4. Update the three skills per Player skills (honesty + teach field).
5. Offline CI green; preferred live / qa per-feature re-score of baseline tasks; open small `feat:` PR referencing #583; different-agent review; consultant merges; close #583 when shipped (or leave open only if QA stop rule fails and PM opens B/C follow-up).

## Done when

- [ ] Belt-family detail `observe` rows expose **`belt_contents`** with per-lane + `total` counts from transport lines (empty belts emit empty items/total, not a missing field).
- [ ] Non-belt / ghost rows omit `belt_contents`; `observe_counts` unchanged.
- [ ] Named-belt fixture task (“is iron on this belt?”) answerable from ≤2 observe polls with correct item name/count SoT (no RCON for the agent answer).
- [ ] Jam / backlog: mid-line occupancy visible on belt rows (not only sink inserter status) — enough for A’s stop rule; denser B not required unless A fails.
- [ ] Optional lane task: which lane has iron matches `lanes[].side` / non-empty `items`.
- [ ] `world-state` parses the shape; docs list `belt_contents`.
- [ ] Offline CI green (prefer CI over hand-rerun discovers).
- [ ] Skills no longer overclaim; they teach `belt_contents` (how-only).
- [ ] Auditor **`SIGNOFF`** consumed before coding; agents do not merge.

## Risks / open questions

1. **Token cost** — every belt row on every observe page grows. Mitigate: aggregates only (no B); omit field on non-belts; accept full lane arrays for A. If dense factories blow budgets, escalate to **C** (dedicated tool) or leaner omit-empty policy in a follow-up — do not invent caps that hide occupied lanes.
2. **Side naming vs travel direction** — engine left/right are lane ids, not world compass. Skills must say so; do not rotate side labels by `direction` in this slice.
3. **`get_contents` shape (2.1)** — `ItemWithQualityCounts` may be array-of-rows not a name→count map. Normalize in Lua; offline guard cannot execute Factorio — live smoke must prove the decoder.
4. **Underground indices 3–4** — hidden underground portion; include in totals (honest occupancy). Skills may note entrance vs underground sides without inventing mechanics beyond engine indices.
5. **#575 still labeled `active-plan`** after #586 merge — PM hygiene; this plan stays **`parallel`** until PM retargets.
6. **Issue Status `Todo`:** Cloud often lacks Projects write — PM/consultant flips Backlog → Todo if needed.

## Related

- Options / QA protocol: Project Library `docs/belt-item-visibility-options.md`
- QA baseline HIGH FRICTION: Project Library `docs/belt-visibility-qa-baseline.md`
- Jam motivation without contents SoT: [#575](https://github.com/s1rlon/factogent/issues/575) (suggested “surface belt contents”)
- Ground piles ≠ belts: [#582](https://github.com/s1rlon/factogent/issues/582) / [`582-ground-item-pickup.md`](582-ground-item-pickup.md)
- Belt travel orientation only: [#546](https://github.com/s1rlon/factogent/issues/546) / [`546-get-item-placeable-orientation.md`](546-get-item-placeable-orientation.md)
- Observe enrichment pattern: [#363](https://github.com/s1rlon/factogent/issues/363), [#500](https://github.com/s1rlon/factogent/issues/500)
- Skills overclaim roots: [#299](https://github.com/s1rlon/factogent/issues/299) tip paraphrase
