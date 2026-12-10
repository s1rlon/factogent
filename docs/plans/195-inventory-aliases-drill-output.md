# Plan: Fix machine-inventory aliases + drill ground-dump skills

**GitHub issue:** [#195](https://github.com/s1rlon/factogent/issues/195)
**After merge:** [#192](https://github.com/s1rlon/factogent/pull/192) @ `d0aebbe` (QA harness on `main`); tree tip at plan time `27a18fd` ([#209](https://github.com/s1rlon/factogent/pull/209)). Inventory primitives shipped via [#135](https://github.com/s1rlon/factogent/issues/135) / mod **0.3.7**. Live QA confirmation of the same drill alias: closed duplicate [#204](https://github.com/s1rlon/factogent/issues/204) (evidence retained; skill/docs ground-dump clarification from the [#204](https://github.com/s1rlon/factogent/issues/204#issuecomment-7580273849) consultant comment is **in scope here**).

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#195](https://github.com/s1rlon/factogent/issues/195) the sole `active-plan`.** Do **not** combine with [#197](https://github.com/s1rlon/factogent/issues/197) / [#196](https://github.com/s1rlon/factogent/issues/196) / [#208](https://github.com/s1rlon/factogent/issues/208) in this feature PR.

| Ordered P0 queue | Why separate |
|---|---|
| **#195 (this plan)** | Wrong `defines.inventory` fallbacks + skills teaching impossible drill `take` — blocks truthful burner mining |
| **#197 next** | `place.direction` Factorio **2.1** 16-way (different subsystem: `place.lua` / MCP schema). Needed so drills can face a collector south/west; not required to land the alias/skill fix |
| **#196 then** | Partial `insert`/`take` rollback vs lying `ok=false` — same Lua file, but a **contract** choice; safer after type-gating is honest |
| **#208 last** | Furnace `insert` into `output` accepts coal and jams smelting — filter/reject wrong-slot writes; small follow-on once aliases + transfer semantics are stable |

Combining #195+#197 would mix inventory + place domains and inflate review. Combining #195+#196 or #195+#208 would still fit line-count-wise but couples a type-map bugfix with transfer/filter contract work; keep one reviewable Issue.

## Goal

Stop `resolve_machine_inventory` from aliasing unrelated Factorio inventory constants across entity types (especially burner-drill `output` ↔ `fuel`, and mining-drill modules as `input`), and rewrite burner skills / docs / smokes so the player path treats drills as **ground-dump / drop_position collectors**, not furnace-style `take` from drill `output`. Done means: drill `get_entity_inventory` exposes `fuel` only; `insert`/`take` with `inventory="output"` (or `"input"`) on a mining drill returns `no inventory`; offline CI + live assertions match; skills never poll-and-`take` drill ore. **Agents do not merge.**

## Today on `main` (`27a18fd`; bug baseline `d0aebbe`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.7** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.4**; thirteen tools |
| [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | `output` falls through to `defines.inventory.chest` (**1** = fuel on burner drills); `input` uses `crafter_input` (**2** = modules on electric drills) with no `entity.type` gate |
| Live / smoke | [`test_live.py`](../../factorio-mcp/test_live.py) asserts drill has `"output"`; [`smoke_burner_plates.py`](../../factorio-mcp/smoke_burner_plates.py) attempts `take` from drill `output` |
| Skills | [`setup-burner-drill`](../../skill-library/setup-burner-drill/SKILL.md), [`burner-iron-plates`](../../skill-library/burner-iron-plates/SKILL.md), [`burner-copper-plates`](../../skill-library/burner-copper-plates/SKILL.md) teach drill `output` fill + `take` |
| Docs | [`docs/factorio-api.md`](../factorio-api.md) still says burner drill has ore `output` |

## Contract (binding for implementor)

### Inventory resolution (replace current map)

Keep MCP keys `fuel` / `input` / `output` only (#163 modules still OOS). Change Lua resolution to be **type-aware**:

| Key | Resolve |
|---|---|
| `fuel` | `entity.get_fuel_inventory()` only (unchanged) |
| `input` | Only for crafting / furnace / lab (and similar) types that own `defines.inventory.crafter_input`. **Never** call `crafter_input` on `mining-drill` / `pumpjack` (that constant collides with module slots). Prefer `get_inventory(defines.inventory.crafter_input)` **after** type allowlist, or nil → `no inventory` |
| `output` | Prefer `entity.get_output_inventory()`; else `crafter_output` **only** on types that have crafter output. **Gate** `defines.inventory.chest` to container-like types (`container`, `logistic-container`, and any other chest-like types already used by this codebase). **Never** chest-fallback on `mining-drill` |

**Burner mining drill (must):**

| Key | Result |
|---|---|
| `fuel` | present |
| `input` | absent → `no inventory` on insert/take; omitted from `get_entity_inventory` |
| `output` | absent → same |

**Electric mining drill:** do **not** expose module inventory as `input` (still OOS #163).

**Stone furnace:** unchanged happy path (`fuel` / `input` / `output` all present). Do **not** implement #208 output-item filtering in this PR.

### Skills / docs mental model (from #204 consultant note)

Burner drills dump ore onto the **ground at the output port** (`drop_position`). Teach:

1. Prefer **place a collector** at the drop (chest, belt, or furnace input face) and read/`take` from **that** entity; and/or
2. **Ground pickup** via existing `mine` / observe at the drop pile when no collector is placed.

Do **not** invent a new MCP “pick item-on-ground” tool in this slice if `mine` already reaches mineable ground items; if live proves a gap, file a follow-up Issue — do not expand scope here. Directional facing for drop→collector may remain imperfect until [#197](https://github.com/s1rlon/factogent/issues/197); skills may say “orient the drill so `drop_position` hits the collector” without hardcoding Factorio 1.1 `0/2/4/6` values.

## In scope

- **`factorio-api/mod/factogent-api/entity_inventory.lua`:** type-gated `resolve_machine_inventory` / `has_any_machine_inventory` as above.
- **Mod bump:** `info.json` **0.3.7 → 0.3.8** (behavior change).
- **MCP version / docs markers:** `SERVER_INFO` **0.3.4 → 0.3.5**; update offline version asserts; `docs/factorio-api.md` + `factorio-mcp/README.md` early-game table (drill = `fuel` only; ore via drop/collector — not drill `output`).
- **Tests:**
  - Offline: Lua source guards (no unguarded `chest` / `crafter_input` on drills); decoder fixture for drill inventories = `{fuel}` only; version **0.3.8**.
  - Live (`FACTOGENT_LIVE=1`): burner drill `get_entity_inventory` has `fuel`, **not** `output`/`input`; `take`/`insert` `inventory=output` → `no inventory`; electric-drill path must not treat modules as `input` if an electric drill is reachable in the fixture (otherwise offline Lua guard + comment).
  - [`smoke_burner_plates.py`](../../factorio-mcp/smoke_burner_plates.py): remove drill-`output` `take`; use collector / hand-mine fallback consistent with skills.
- **Skills:** rewrite the three burner skills above (+ any one-line cross-refs in `smelt-in-stone-furnace` if it assumes drill `take`) for ground-dump / collector.
- **Why one PR:** one Lua resolver fix + test/doc/skill alignment. Expected **≈ 200–350 lines net**. No place-direction (#197), no partial-transfer contract (#196), no furnace output filter (#208).

## Out of scope

- [#197](https://github.com/s1rlon/factogent/issues/197) Factorio 2.1 `place.direction` enum / string names.
- [#196](https://github.com/s1rlon/factogent/issues/196) partial insert/take rollback vs `ok=true` partials.
- [#208](https://github.com/s1rlon/factogent/issues/208) reject / filter inserts into furnace `output` (coal jam).
- Module inventory MCP key ([#163](https://github.com/s1rlon/factogent/issues/163)).
- New ground-item MCP tool, belt logistics network, inserters-as-required path.
- Reopening closed [#204](https://github.com/s1rlon/factogent/issues/204) (duplicate); cite it for evidence only.
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Rewrite `resolve_machine_inventory` with explicit type allowlists; confirm burner drill + furnace + chest behavior.
3. Bump mod **0.3.8** / MCP **0.3.5**; fix offline + live + smoke assertions that currently require drill `output`.
4. Update `docs/factorio-api.md`, MCP README, and the three burner skills for drop_position / collector / ground pickup.
5. Open small `fix:` PR referencing #195 (and note #204 evidence). Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] Burner-mining-drill `get_entity_inventory` returns **`fuel` only**; `insert`/`take` with `output` or `input` → `no inventory`.
- [ ] Electric-mining-drill module slots are **not** exposed as `input`.
- [ ] Chest/container `output` via gated `chest` still works where intended.
- [ ] Offline CI green (version **0.3.8**); live coverage above when `FACTOGENT_LIVE=1`.
- [ ] Skills + `docs/factorio-api.md` + smoke no longer teach `take` from drill `output`; they teach collector at drop and/or ground pickup.
- [ ] Feature PR stays reviewable (≪ 500 lines net preferred); conventional commits; agents do not merge.

## Follow-ups (queue, not this PR)

1. [#197](https://github.com/s1rlon/factogent/issues/197) — `place.direction` Factorio 2.1 (cardinals / names).
2. [#196](https://github.com/s1rlon/factogent/issues/196) — atomic rollback or honest partial transfer contract.
3. [#208](https://github.com/s1rlon/factogent/issues/208) — furnace `output` insert jam (reject non-product inserts).

## Risks / open questions

- **Chest-as-`output`:** gating must not break intentional chest unload via `output` if that path is already used in tests/docs — keep container types on the allowlist.
- **`has_any_machine_inventory`:** after removing false drill `output`, drills still qualify via `fuel`.
- **Ground pickup:** if `mine` cannot pick `item-on-ground` ore piles in live, document skill fallback (hand-mine patch / place chest) and file a tiny follow-up — do not expand this PR.
- **Issue Status / labels:** `#195` is sole **`active-plan`**, Status **`Todo`** (PM sets Project Status if token lacks write). Clear `active-plan` from any other Issue.

## Durable why (staged for PM backport)

**Target page:** `decisions/drill-output-is-drop-not-inventory.md`

**Decision:** Machine MCP `output` must not invent inventories Factorio does not expose; burner drills are ground-dump entities. Skills teach collectors / ground pickup, not furnace-style drill `take`.

**Why:** Numeric `defines.inventory` constants collide across entity types; the #135 chest fallback made drills lie (`output` ≡ `fuel`) and poisoned skills/QA.

**Consequences:** #195 before #197/#196/#208; #204 stays closed duplicate with evidence only.
