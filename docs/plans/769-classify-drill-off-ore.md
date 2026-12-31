# Plan: Classify drill-off-ore place rejects

**GitHub issue:** [#769](https://github.com/s1rlon/factogent/issues/769)
**After merge:** [#1008](https://github.com/s1rlon/factogent/pull/1008) @ `ae3f717` on `main` (mod **0.3.115** / MCP **0.3.123**)
**Related:** [#506](https://github.com/s1rlon/factogent/issues/506) cannot-place taxonomy; [#655](https://github.com/s1rlon/factogent/issues/655) resource skip on occupied; [#732](https://github.com/s1rlon/factogent/issues/732) live `require_resources_to_place` fixture discovery. Consultant: ore-gated drill place is Factorio 2.1 default (`require_resources_to_place`), **WAI**. Residue is surfacing + docs.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#769](https://github.com/s1rlon/factogent/issues/769) the sole `active-plan`.** No other open Issue currently carries that label. Prefer Issue Status **`Todo`** (Cloud/App often cannot write Projects Status — PM/consultant if needed). Hold feature coding until auditor **`Plan signoff: SIGNOFF`**.

| Queue | Role |
|---|---|
| **#769 (this plan)** | Classify off-ore drill rejects; document `require_resources_to_place` |
| [#506](https://github.com/s1rlon/factogent/issues/506) / [#655](https://github.com/s1rlon/factogent/issues/655) | **Shipped** classifier — extend, do **not** reopen |
| Open `audit:` Issues | Non-gating for this slice |

## Goal

When `place` / single-point `place_preview` reject a mining drill (or other `mining-drill` prototype) because the engine `require_resources_to_place` check fails, return a classified reason that the drill **must be placed on ore**, instead of bare `cannot place` / reasonless `placeable: false`. Document that requirement and the failure mode in `setup-mining-drill` and `docs/factorio-api.md`. Done means an agent can tell “no resource in the mining area” from blocked / out of reach / character-on-pad, and does not re-file off-ore drill place as a tool bug. **Agents do not merge.**

## Today on `main` (`ae3f717`)

| Piece | Behavior |
|---|---|
| [`place_cannot_place.lua`](../../factorio-api/mod/factogent-api/place_cannot_place.lua) | After engine false: character → occupied → water/cliff/terrain → **nil** (bare `cannot place` / omitted preview `reason`) |
| Off-ore drill on clear land | Engine `can_place_entity` `manual` is **false**; classifier finds no character / blocker / water / cliff → unclassified |
| Occupied skip (#655) | `type=resource` is **not** occupied — correct; does **not** explain the off-ore reject |
| Engine | Factorio **2.1.28** [`LuaEntityPrototype.require_resources_to_place`](https://lua-api.factorio.com/latest/classes/LuaEntityPrototype.html): “If this drill requires minable resources before it can be placed.” MiningDrill only. Data-stage default **`true`** ([`MiningDrillPrototype.require_resources_to_place`](https://lua-api.factorio.com/latest/prototypes/MiningDrillPrototype.html)). `can_place_entity` stays **boolean-only** |
| Mining area | Runtime [`get_mining_drill_radius()`](https://lua-api.factorio.com/latest/classes/LuaEntityPrototype.html) / `mining_drill_radius`. Data-stage `resource_searching_radius`: burner **0.99** (2×2), electric **2.49** (5×5). `#733` preview `would_cover_resources` already uses `get_mining_drill_radius()` |
| Skills | `setup-mining-drill` teaches “place on a real ore patch” but never names the engine requirement or the off-ore failure string |
| QA #769 | 6/6 “drill place failed” correlated with no ore under the mining area; seed `1111111111` |

## Planned return shape (binding)

Keep the #506 human-readable vocabulary. Do **not** emit snake_case (`no_resource_under_footprint` was an Issue example only). Collision **footprint** is the wrong geometry: the engine gate is the drill **mining / resource-search area**.

| Surface | Success / other fail | Off-ore `require_resources_to_place` reject |
|---|---|---|
| Mod / MCP **`place`** (and `place_line` via the same helper) | Unchanged (`ok` payload; `out of range`; `missing items`; existing `cannot place: …`) | `{ok=false, error="cannot place: no resource in mining area"}` — MCP tool error text is that string (≤120) |
| Charted single-point **`place_preview`** | `placeable: true`; other classified `reason`s unchanged | `{placeable: false, reason: "no resource in mining area"}` — **no** `cannot place:` prefix |
| Uncharted single-point preview | `placeable: false`, **no** `reason` | Unchanged (fog is not a placeability class) |
| Preview scan (`radius` > 0) | `valid[]` only | Still **omit** per-hit reasons |

Docs and skills state the player rule in prose: **drills must be placed on ore** (mining area must touch a matching minable resource). The tool strings above are the classified form of that reject.

## Contract (binding)

### 1. Classifier extension (after engine false)

`can_place_entity` stays placeability SoT. After it returns false (and when `create_entity` returns nil after a true check), run the existing helper, then the new class **only if** higher-priority classes did not match.

| Priority | Condition | `place` error / preview `reason` |
|---|---|---|
| 1 | Character collides with predicted collision footprint | `cannot place: character on footprint` / `character on footprint` |
| 2 | Blocking entity overlaps footprint (`resource` still skipped) | `occupied by <name>` |
| 3 | Water / cliff / blocked land | `water` / `cliff` / `terrain` |
| 4 | **New.** Prototype is a mining drill **and** `require_resources_to_place` is true **and** no matching minable resource sits in the mining area | `cannot place: no resource in mining area` / `no resource in mining area` |
| 5 | Else | bare `cannot place` / omit `reason` |

**When class 4 applies**

- Detect drills with pcall-guarded `prototypes.entity[name].type == "mining-drill"` (same spirit as `place_preview.is_mining_drill`). Covers `burner-mining-drill`, `electric-mining-drill`, `pumpjack`, and later vanilla drills. Do **not** hard-code a name allowlist.
- Read `require_resources_to_place` with **pcall** (MiningDrill-only; strict userdata). Classify only when the read succeeds and is **true**. If the prototype sets it **false**, skip class 4.
- Mining area: snapped aim + `get_mining_drill_radius()` (dot-call; optional quality arg unused — default `normal`). Area = axis-aligned square `[x±r, y±r]`, same geometry `#733` `cover_resources` already uses. Live-verify during implement that this radius matches `can_place_entity` for burner (2×2) and, if a drill is available, electric (5×5). If live disagrees, match the engine and record the radius actually used — do **not** invent a collision-box test.
- Matching resource: `surface.find_entities_filtered{area=…, type="resource"}` (dot-style), `ent.valid`, `amount` missing or `> 0`, and resource prototype `resource_category` (pcall) is in the drill’s `resource_categories` dictionary. Wrong-category ore (burner on `crude-oil` only) is **no matching resource**.
- `find_*` calls stay **dot-style**. Guard optional prototype fields with `pcall`.

**Under-claim (binding, same as #506)**

- If a matching resource **is** found, do **not** emit class 4 — fall through to bare `cannot place` / omit `reason`.
- Charted preview: count only **charted** resources (same FoW spirit as `would_cover_resources`). If any chunk overlapping the mining-area square is uncharted, **omit** class 4 rather than guess.
- `place` is not charted-gated; it may scan resources in reach.

Do **not** change `can_place_entity` check type, spend-item / vacuum (#598), occupied skip list (#655), charted preview fog (#468), or `would_cover_resources` semantics.

### 2. Docs / versions / prompt budget

- [`docs/factorio-api.md`](../factorio-api.md) `place` + `place_preview`: state Factorio 2.1 `require_resources_to_place` (default true); drills must be placed on ore; mining area (not collision footprint) is the check; new suffix / preview `reason`; pumpjack is the same mining-drill class.
- [`factorio-mcp/README.md`](../../factorio-mcp/README.md) cannot-place paragraph: add the new suffix to the priority list.
- MCP `place` description: add the new reject to the existing `Rejects:` list **if and only if** `len(json.dumps(TOOLS))` stays **≤ 44_000** (#1000 `TestStaticPromptBudgets`). Tip `main` is **43_977 / 44_000**. If the suffix does not fit, trim other `TOOLS` prose in the same PR; do **not** raise the ceiling. Preview description already says “optional reason”; do not grow it unless budget remains.
- Patch-bump `factogent-api` **0.3.115 → 0.3.116** and MCP `SERVER_INFO` **0.3.123 → 0.3.124** (or tip-at-implement +1).

### 3. Tests

**Offline CI** — extend `test_place_cannot_place_reasons_contract`:

- Helper text contains `no resource in mining area`.
- Priority: that return appears **after** terrain returns and **before** unclassified `nil`.
- Docs + README + `setup-mining-drill` name `require_resources_to_place` (or the classified string) and state drills must be placed on ore.
- `TOOLS` byte ceiling still holds.

**Live / `FACTOGENT_LIVE`** (QA baseline seed **`1111111111`**, map-tolerant; extend `test_place_cannot_place_reasons` **or** add one method and bump `LIVE_TEST_COUNT` 88 → 89):

- Control: `stone-furnace` on a clear land tile that is **off ore** still **ok**.
- Off-ore drill: discover such a furnace-ok land tile whose mining area has **no** matching resource; `place` `burner-mining-drill` → **`cannot place: no resource in mining area`**; matching charted `place_preview` `reason` = `no resource in mining area`. Inventory unchanged.
- On-ore drill: `_nearest_placeable_ore` (or equivalent) → place **ok**.
- Priority: character standing on an off-ore drill pad → **`character on footprint`**, not the new string.
- `missing items` / `out of range` unchanged.

Pumpjack live coverage is optional / map-tolerant (oil may be locked or distant). The burner off-ore gate is required.

## In scope

1. Shared classifier class 4 in `place_cannot_place.lua`; `place` / `place_preview` / `place_line` pick it up via existing calls.
2. Docs / README / MCP prose (budget-safe); patch bumps; Offline CI guards.
3. Live gates above.
4. **Player skills** in the same implement PR.
5. **Size:** one `feat:` PR well under the CI churn cap. This plan PR is docs-only.

## Out of scope

- Changing vanilla `require_resources_to_place` or allowing off-ore drill place.
- Treating off-ore reject as occupied-by-ore (anti-goal; #655 stays).
- Scan-mode preview reasons; uncharted preview reasons.
- Fluid-mix / offshore-edge taxonomy beyond bare `cannot place`.
- Auto-aim onto the nearest patch.
- Implementing before auditor **`SIGNOFF`**.

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). No new skill ID. No allowlist / README catalog churn.

| Skill | Update |
|---|---|
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) | State the engine rule: drills **must be placed on ore** (`require_resources_to_place`, default true); mining area must touch a matching resource. Errors: `cannot place: no resource in mining area` / preview `reason` `no resource in mining area` → `observe` / `find_nearest` / `place_preview` `would_cover_resources`, re-aim onto the patch. Keep #655: ore is not occupied. |
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | One errors-table row for the new string; recovery = re-aim onto ore, do not clear the pad. Stay within the 14_000 B skill ceiling. |
| [`ghost-placement`](../../skill-library/ghost-placement/SKILL.md) | Same taxonomy one-liner (preview `reason` when present). |
| [`oil-processing-basics`](../../skill-library/oil-processing-basics/SKILL.md) | One-liner: `pumpjack` is a mining-drill; off-patch place uses the same classified reject; re-aim onto `crude-oil`. |

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan.
2. Extend `place_cannot_place.reason` with class 4 (mining-drill + `require_resources_to_place` + mining-area resource/category scan); keep priority and under-claim rules.
3. Patch-bump mod + MCP; docs/README; budget-safe MCP `place` prose.
4. Offline CI contract; live off-ore / on-ore / character-priority gates.
5. Update the skills listed above.
6. Open `feat:` PR referencing #769; different-agent review; consultant merges.

## Done when

- [ ] Off-ore burner drill `place` → **`cannot place: no resource in mining area`**; charted single-point preview `reason` → **`no resource in mining area`**; `placeable` remains false.
- [ ] On-ore drill place still succeeds; furnace on clear off-ore land still succeeds.
- [ ] Character on an off-ore drill pad still **`character on footprint`**.
- [ ] Occupied / water / cliff / terrain / bare fallback / `missing items` / `out of range` unchanged.
- [ ] Uncharted preview stays reason-less; scan still omits reasons.
- [ ] `setup-mining-drill` and `docs/factorio-api.md` state that drills must be placed on ore (`require_resources_to_place`).
- [ ] `json.dumps(TOOLS)` ≤ 44_000; Offline CI green; live/smoke recorded.
- [ ] Issue **#769** sole **`active-plan`**; auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Radius mismatch:** `get_mining_drill_radius()` vs data-stage `resource_searching_radius` vs the actual place check. Live-tune; prefer under-claim over a false “no resource” when ore is present.
- **Heuristic ≠ engine:** `can_place_entity` is still boolean. Another opaque reject on a tile that happens to lack ore must not steal a higher-priority class; class 4 runs only after 1–3 miss **and** no matching resource is found.
- **Category filter:** vanilla burner/electric share `basic-solid`; pumpjack uses fluid oil. Matching `resource_category` avoids classifying “ore present but unmineable by this drill” as success.
- **Prompt budget:** 23 B headroom on `TOOLS` at plan time — implementor must measure after any description edit.
- **Issue Status:** planner labels `active-plan`; Projects **Todo** may need PM/consultant.

## Durable why (staged for PM backport)

Cloud session: git + GitHub Issues only. Target ai-memory path `decisions/place-drill-require-resources-reason.md`.

**Decision:** Extend the #506 cannot-place classifier with a fourth named class, **`no resource in mining area`**, when a mining-drill prototype with `require_resources_to_place` fails engine place because no matching minable resource sits in `get_mining_drill_radius()`. Keep human-readable #506 strings; do not emit snake_case. Document the vanilla requirement; do not weaken the engine gate.

**Why:** Consultant ruled off-ore drill placement **WAI** (`require_resources_to_place`, default true). The remaining friction is a bare `cannot place` / `placeable: false` that agents cannot distinguish from blocked or out-of-reach, so they re-file engine behavior as a tool bug. Collision-footprint wording would mis-describe electric 5×5 mining areas.

**Consequences:** `place` / single-point `place_preview` (and `place_line`) surface the new class after character / occupied / terrain. Skills and API docs teach that drills must be placed on ore. Unclassified engine rejects stay bare `cannot place`. No change to spend, vacuum, FoW, or occupied-resource skip.
