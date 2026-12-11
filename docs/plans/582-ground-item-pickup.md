# Plan: MCP F-like ground item pickup

**GitHub issue:** [#582](https://github.com/s1rlon/factogent/issues/582)  
**After merge tip at plan author:** `bfa7944` on `main` (plan #575 on tip; feature #575 not yet shipped — mod still **0.3.48** / MCP **0.3.47**).  
**Product SoT:** Issue #582 + store scoping `internal/ground-item-pickup.md`.  
**Related:** [#575](https://github.com/s1rlon/factogent/issues/575) / plan [`575-mine-pile-under-machine.md`](575-mine-pile-under-machine.md) / signoff [#580](https://github.com/s1rlon/factogent/issues/580) — cover-reject + observe pile `stack` (**OOS** new pickup verb there). Historical: [#319](https://github.com/s1rlon/factogent/issues/319) / [#334](https://github.com/s1rlon/factogent/pull/334) piles via `mine`; [#254](https://github.com/s1rlon/factogent/issues/254) ground-pickup half closed as superseded.

(No `**Status:**` line — lifecycle is Issue Status + labels + auditor signoff.)

## Queue / parallel note

**Do not steal `active-plan` from [#575](https://github.com/s1rlon/factogent/issues/575).** This plan ships as a **parallel** docs PR (`parallel` already on #582). Prefer auditor review + implement **after** the #575 feature PR merges so skills teach cover-reject + F-pickup as one clear pair; drafting + SIGNOFF in parallel is OK while #575 implement is in flight. When PM retargets `active-plan` onto #582 (after #575 leaves the board or consultant authorizes sole focus), set Issue Status **`Todo`**. Until then keep #575 as sole `active-plan`.

| Queue | Role |
|---|---|
| **#582 (this plan)** | New character-centered F-like ground-item MCP verb + skills; preferred pile path after #575 `blocked by entity` |
| [#575](https://github.com/s1rlon/factogent/issues/575) | Cover-reject + observe `stack` — **separate tool/PR**; do **not** change cover-reject semantics here |
| [#319](https://github.com/s1rlon/factogent/issues/319) / [#334](https://github.com/s1rlon/factogent/pull/334) | Closed — piles via `mine` / “no separate pickup”; **superseded for loose items** by this product request (cite, do not reopen) |

## Goal

Add a **separate** Factorio MCP / `factogent-api` tool that collects **loose items on the ground** near the agent character — vanilla **F / “Pick up items on the ground”** — instead of teaching agents to aim `mine` at individual `item-on-ground` piles. Done means: sync area collect within vanilla **`item_pickup_distance`** (default **1** tile, character-centered); buildings / resources / trees untouched; inventory-full leaves remainder on ground; offline guards that asserted “no separate pickup” flip; skills prefer the new tool for piles while `mine` stays ore / trees / intentional building pickup; #575 cover-reject unchanged. **Agents do not merge.**

## Today on `main` (`bfa7944`)

| Piece | Behavior |
|---|---|
| [`mine.lua`](../../factorio-api/mod/factogent-api/mine.lua) | Nearest minable within `MINE_RADIUS=1` of **aim** — resources, trees, `item-on-ground`, buildings; progressive `mining_state` |
| MCP `mine` description / offline CI | Explicitly: piles via `mine`; **no** separate pickup; `pickup` / `collect` ∉ `TOOLS` |
| Skills (#319 era) | `coordinates-and-terrain`, `pickup-placed-entities`, `setup-mining-drill`, burner plate skills: piles → **`mine`** |
| Vanilla F | Character prototype **`item_pickup_distance` = 1** (distinct from `reach_distance` 10, `resource_reach_distance` ≈2.7, `loot_pickup_distance` 2) |
| #575 (planned, not shipped) | Cover-reject `blocked by entity` + observe pile `stack`; OOS new pickup verb |

## Contract (binding)

### 1. Tool identity

| Knob | Binding |
|---|---|
| MCP + remote name | **`pickup_items`** (F-like wording; not `mine`, not building “pickup”) |
| Args | Optional `surface` only (default nauvis). **No** `(x,y)` aim. **No** `duration` / nested `move` |
| Center | Agent character position (`agent.ensure_agent_character`) |
| Radius | Live character / prototype **`item_pickup_distance`** when readable; else default **1.0**. Do **not** invent a larger convenience radius |
| Targets | `type == "item-entity"` / `item-on-ground` **only** — never buildings, resources, trees, corpses, characters |
| Mechanics | **Sync** collect into character **main**; **no** `mining_state`; **no** `update_selected_entity` (avoids #575 cover-selection footgun). Prefer insert-from-`LuaEntity.stack` + destroy / leave remainder — not progressive mine |
| Inventory full | Partial success: insert what fits; leave uninserted count on the pile (or a new pile); **never** free-delete |
| Empty area | `{ok: true, picked: [], remaining: 0, radius: <used>}` (stable — not an error) |
| Out of character | Existing character bootstrap errors (`no agent character` / peer) |

### 2. Return shape (binding intent)

Sync JSON:

```json
{
  "ok": true,
  "picked": [{"name": "iron-ore", "count": 12}, {"name": "copper-plate", "count": 3}],
  "remaining": 0,
  "radius": 1.0,
  "inventory": [{"name": "…", "count": N}]
}
```

| Field | Rule |
|---|---|
| `picked` | Aggregated by item `name` (optional `quality` only if cheap — omit rather than invent) |
| `remaining` | Count of still-present item-entity piles in the same radius after the call (or total leftover stack count — pick **pile count** and document it) |
| `radius` | Numeric radius actually used |
| `inventory` | Same capped main summary spirit as other agent writes (`agent.inventory_summary`) |

Errors stay short (≤120 chars): `bad arguments`, character bootstrap failures. Do **not** invent `out of range` for empty radius — empty is success with empty `picked`.

### 3. Coexistence with `mine` / #575

| Path | Role after this slice |
|---|---|
| **`pickup_items`** | Preferred for **all** loose ground piles (drill drops, recipe spill, piles under footprints **when** within `item_pickup_distance` of the character) |
| **`mine`** | Ore / trees / **intentional building pickup** (`pickup-placed-entities`). May still collect an uncovered pile if aimed; skills must prefer `pickup_items` for piles |
| **#575 cover-reject** | Unchanged — do **not** edit cover-reject / observe `stack` unless a one-line docs cross-link is required |

Covered piles that sit inside a machine box: after #575, `mine` → `blocked by entity`. Agent **`move`s** next to the pile (character within ~1 tile) and calls **`pickup_items`** — no `mining_state`, so covering buildings stay safe.

### 4. Wiring / versions

- Prefer a small domain module (e.g. `pickup_items.lua`) required from [`control.lua`](../../factorio-api/mod/factogent-api/control.lua); remote `factogent.pickup_items`.
- MCP: schema in [`mcp_constants.py`](../../factorio-mcp/mcp_constants.py); add to `TOOLS` + `ACTION_TOOLS`; add to `ANNOUNCE_TOOLS` (write action); one sentence in `SERVER_INSTRUCTIONS`: ground piles → `pickup_items` (compose `move` into `item_pickup_distance`); buildings → `mine`.
- Patch-bump `factogent-api` + `factorio-mcp` from **tip at implement time** (expect #575 may already have consumed `0.3.49` — do not hardcode colliding versions in the feature PR).
- Docs: [`docs/factorio-api.md`](../factorio-api.md), [`factorio-mcp/README.md`](../../factorio-mcp/README.md); flip mine/take wording that says “piles → mine / no separate pickup”.

## In scope

1. Mod command + MCP tool + docs/README/tool description; version bumps.
2. Flip offline guards in [`factorio-mcp/test_offline.py`](../../factorio-mcp/test_offline.py) that assert “no separate pickup” / `pickup`∉`TOOLS` / mine-only pile narrative; replace with positive `pickup_items` contract tests.
3. Live / `FACTOGENT_LIVE` smoke (seed **284042001** when cheap):
   - Uncovered piles within 1 tile of character → inventory gains stacks; buildings/resources untouched.
   - Multi-pile area collect in radius.
   - Full-inventory partial leaves remainder (if fixture cheap).
   - After #575 lands: pile under AM1 + character in range → `pickup_items` collects without destroying the machine; `mine` still `blocked by entity`.
4. **Player skills** (same feature PR) — below.
5. **Size:** one `fix:` PR ≪ 500 lines net after SIGNOFF. This plan PR is docs-only.

## Out of scope

- Changing #575 cover-reject, observe pile `stack`, or intentional `name=<machine>` mine pickup (beyond docs/skills cross-links).
- Making `take` / `get_entity_inventory` work on piles.
- Auto-pickup while walking (vanilla walk-over) as always-on behavior — this Issue is an **explicit** MCP call mirroring **F**.
- Expanding radius beyond vanilla `item_pickup_distance` without a follow-up Issue.
- Reopening #254 / #319 design threads — cite supersession only.
- Implementing in the same PR as #575.
- Nested `move` shim on the new tool (compose standalone `move`).

## Player skills

Ship in the **same** implement PR (how-only; surface-agnostic). **No new skill ID** by default (avoid sprawl).

| Skill | Update |
|---|---|
| [`coordinates-and-terrain`](../../skill-library/coordinates-and-terrain/SKILL.md) | Reach table: add **`pickup_items`** → character-centered **`item_pickup_distance` ≈ 1** (not mine `reach_distance` 10). Stand next to piles; compose `move` first. |
| [`pickup-placed-entities`](../../skill-library/pickup-placed-entities/SKILL.md) | Buildings still → `mine`; **ground piles → `pickup_items`**. Cross-link #575 `blocked by entity` → walk in range and use `pickup_items`, do not invent mining under cover. Drop “no separate pickup tool” for **ground items** (keep “no separate building-deconstruct tool”). |
| [`setup-mining-drill`](../../skill-library/setup-mining-drill/SKILL.md) | Drop-tile / uncovered piles → **`pickup_items`**, not `mine` / not `take`. |
| [`burner-iron-plates`](../../skill-library/burner-iron-plates/SKILL.md) / [`burner-copper-plates`](../../skill-library/burner-copper-plates/SKILL.md) | Same pile line: piles → `pickup_items`. |

Optional dedicated `pickup-ground-items` skill: **not** in this slice unless implementor finds the three+burner edits insufficient — prefer extending existing skills. Update `skill-library/README.md` index one-liners only if wording requires it. No allowlist churn without a new skill ID.

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan (and prefer tip that already includes shipped #575 when available).
2. Add `pickup_items` Lua module + remote; character-centered radius from `item_pickup_distance`.
3. MCP schema + `ACTION_TOOLS` + `ANNOUNCE_TOOLS` + server instructions; patch version bumps.
4. Docs (`factorio-api.md`, MCP README); flip offline “no separate pickup” assertions to positive contract tests.
5. Update the skills listed above.
6. Live/smoke gates (uncovered multi-pile + optional under-machine after #575).
7. Open small `fix:` PR referencing #582; different-agent review; consultant merges.

## Done when

- [ ] `pickup_items` listed in MCP `TOOLS` / `tools/list`; remote works; character-centered; radius ≈ vanilla `item_pickup_distance` (default 1).
- [ ] Collects only `item-entity` piles; buildings / resources / trees untouched.
- [ ] Sync; no `mining_state`; inventory-full leaves remainder; empty area is `ok` + empty `picked`.
- [ ] Skills + docs teach piles → `pickup_items`; buildings → `mine`; #575 cover-reject cross-linked where relevant.
- [ ] Offline CI green (guards flipped); live/smoke recorded; PR ≪ 500 lines net.
- [ ] #575 cover-reject **unchanged** by this PR.
- [ ] Auditor **`SIGNOFF`** consumed before coding.

## Risks / open questions

- **Soft dependency on #575:** Skills that mention `blocked by entity` → `pickup_items` assume cover-reject has landed. If implement runs before #575 merges, teach uncovered piles → `pickup_items` first and add the cover-reject cross-link in the same PR only if #575 is already on tip (otherwise a one-line follow-up is OK — prefer waiting).
- **Engine collect API:** Prefer stack insert + entity destroy over `mine_entity` if the latter can still disturb covering selection; confirm live that under-footprint piles within radius do not damage buildings.
- **`remaining` semantics:** Document pile-count vs leftover-item-count once; keep skills from depending on the exact integer beyond “non-zero means try again / free inventory”.
- **Issue Status / `active-plan`:** Cloud often lacks Projects Status write — **PM/consultant** set Status `Todo` and retarget `active-plan` when this slice becomes the sole delivery focus.

## Durable why (staged for PM backport)

See [`docs/staging-ground-item-pickup.md`](../staging-ground-item-pickup.md).
