# Plan: Reject crafter `output` inserts (furnace coal jam)

**GitHub issue:** [#208](https://github.com/s1rlon/factogent/issues/208)
**After merge:** [#220](https://github.com/s1rlon/factogent/pull/220) @ `cd0f7b3` (atomic rollback for partial insert/take / #196). Prior queue from [#196](https://github.com/s1rlon/factogent/issues/196) plan: this is the next P0 after transfer honesty.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#208](https://github.com/s1rlon/factogent/issues/208) the sole `active-plan`.** Clear `active-plan` from [#196](https://github.com/s1rlon/factogent/issues/196) (feature shipped via #220). Do **not** combine with other open audit bugs ([#198](https://github.com/s1rlon/factogent/issues/198), [#200](https://github.com/s1rlon/factogent/issues/200), …) in this feature PR.

| Ordered P0 queue | Why separate |
|---|---|
| **#196 (done on `main`)** | All-or-nothing rollback — prerequisite so #208 rejects leave no junk |
| **#208 (this plan)** | Furnace `insert` into `output` accepts coal and jams smelting — wrong-slot **policy reject** |

## Goal

Stop the agent from jamming crafter machines by putting non-products into the result inventory: `insert` with `inventory=output` on furnaces (and the other `CRAFTER_INV_TYPES`) must return `cannot insert` with **no net transfer**. Done means: QA’s coal→furnace-`output` stress fails cleanly; fuel+ore→plates→`take` still works; chest `output` inserts stay allowed. **Agents do not merge.**

## Today on `main` (`cd0f7b3`, after #220)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.10** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.7**; thirteen tools |
| [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | Type-gated keys (#195): furnace exposes `fuel` / `input` / `output`. `#196` rollback: `inserted < count` undoes destination + fully restores source before `cannot insert`. |
| `insert` path (~L210–237) | Resolves `inv` via `resolve_machine_inventory` → `main.remove` → **`inv.insert({name, count})`** (direct `LuaInventory.insert`). No item/slot policy beyond engine inventory capacity. |
| Furnace inventories (engine) | **Fuel:** rejects non-fuels (e.g. ore→`fuel` → `cannot insert`). **Input:** rejects non-smelt ingredients (e.g. coal→`input` → `cannot insert`). **Output / result:** crafting-machine “only products here” rules live on the **entity** insert path (inserter / `LuaEntity.insert`), **not** on the raw inventory. Direct `LuaInventory.insert` therefore accepts coal (and plates) into an empty/partial result slot. |
| Jam mechanism (QA #208) | Coal in furnace `output` occupies the result slot → furnace cannot deposit `iron-plate` → smelt poll finds no plates until coal is `take`n. Recoverable by clearing output. |
| Docs | Machine tools document fuel/input/output aliases + all-or-nothing capacity rejects; **no** “crafter output is take-only” rule yet. |
| Live helpers | `_fixture_entity_output` already RCON-writes plates into output for `take` tests — player/MCP path does **not** need product inserts into furnace output. |

### Why coal succeeds (research)

Factorio applies assembler/furnace routing filters in machine code, not as inventory slot filters. Official guidance: manipulating `get_inventory(...).insert` bypasses those rules; prefer entity-level insert for “inserter-like” placement. Our API is **keyed** (`inventory=fuel|input|output`), so switching to `entity.insert` would **mis-route** (coal requested for `output` would land in `fuel`) — wrong fix. The fix is an explicit policy gate on keyed `insert` for crafter result inventories.

## Contract (binding for implementor)

**Crafter output is take-only for `insert`.**

When `inventory == "output"` **and** `entity.type` is in the existing `CRAFTER_INV_TYPES` set (`assembling-machine`, `furnace`, `lab`, `rocket-silo`):

1. Return `{ ok = false, error = "cannot insert" }`.
2. Do **not** remove items from character main (reject **before** the transfer, or fully roll back if any mutation already happened — prefer a pre-check so #196 undo is unused for this path).
3. No new error string — reuse `cannot insert` (same as capacity / wrong-slot engine rejects).

### Unchanged

- `take` from crafter `output` (plates out) — required happy path.
- `insert` into crafter `fuel` / `input` (engine still rejects wrong items).
- `insert` / `take` on **chest** `output` (`CHEST_TYPES` — chests are not crafters).
- Drill alias contract (#195): drill has no `output` → `no inventory`.
- All-or-nothing capacity rollback (#196).
- Success payload shape; reach / force / entity resolution; MCP schema enum (`fuel`/`input`/`output` stays — reject is runtime, not schema removal).

### Rejected alternatives (do not implement in this slice)

| Alternative | Why not |
|---|---|
| Allow only “current recipe products” into output | Still lets copper-plate jam an iron smelt; needs recipe introspection; live tests already RCON-fixture products. |
| Switch keyed writes to `entity.insert` / `can_insert` | Ignores the requested `inventory` key (fuel mis-route); does not express take-only output. |
| Ban `output` in MCP schema | Breaks chest `output` inserts and `get_entity_inventory` key symmetry. |

## In scope

- [`factorio-api/mod/factogent-api/entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua): gate `insert` for crafter + `output` per Contract (reuse `CRAFTER_INV_TYPES`).
- **Mod bump:** `info.json` **0.3.10 → 0.3.11**.
- **MCP:** `SERVER_INFO` **0.3.7 → 0.3.8**; offline version asserts / doc version markers that pin these.
- **Docs:** one clear sentence in [`docs/factorio-api.md`](../factorio-api.md) + [`factorio-mcp/README.md`](../../factorio-mcp/README.md) (and a short `player/` / `qa/` tip if those files already teach furnace insert): **crafter `output` is take-only — `insert` → `cannot insert`**; chests still use `output` as their inventory key.
- **Tests:**
  - **Offline:** Lua source guard that `entity_inventory.insert` rejects crafter `output` (string/marker near the gate + version **0.3.11** / MCP **0.3.8**).
  - **Live (`FACTOGENT_LIVE=1`):** place/reach stone-furnace → `insert` coal with `inventory=output` → `isError` / `cannot insert` **and** character coal count + furnace output unchanged; optional: after reject, fuel+ore still produce plates (or document that jam repro no longer applies). Keep existing fuel/input/`take` coverage. Map-tolerant skip only if no furnace — not when the reject fails.
- **Why one PR:** one Lua gate + version/doc/test lines. Expected **≈ 60–180 lines net**.

## Out of scope

- Changing #196 rollback semantics or inventing a new error string.
- Module inventory ([#163](https://github.com/s1rlon/factogent/issues/163)).
- Auto-unjam / “take whatever is in output” helpers.
- Product allowlists, recipe introspection, or assembler-specific recipe UI.
- Closing unrelated audit Issues (#198 / #200 / #202 / …).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Add crafter-`output` reject in `entity_inventory.insert` **before** character `main.remove`.
3. Bump mod **0.3.11** / MCP **0.3.8**; refresh offline version asserts.
4. Offline Lua guard + live coal→furnace-`output` reject regression.
5. Doc / README (and player/qa tip if needed) “crafter output is take-only”.
6. Open small `fix:` PR referencing #208. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] `insert` + `inventory=output` on stone-furnace (and other `CRAFTER_INV_TYPES`) returns `cannot insert` with no inventory mutation.
- [ ] Coal→furnace-`output` no longer jams smelting via the MCP path; fuel/input/`take` happy path still green.
- [ ] Chest `output` insert still allowed; drill `output` still `no inventory`.
- [ ] Docs state take-only crafter output; mod **0.3.11** / MCP **0.3.8**; Offline CI green.
- [ ] Feature PR stays reviewable (≪ 500 lines net preferred); conventional commits; agents do not merge.

## Follow-ups (queue, not this PR)

1. Open audit P0s as PM prioritizes (#198 character lifecycle, #200 MCP RCON JSON encoding, …) — not bundled here.

## Risks / open questions

- **QA fixture-style plate→output:** #208 notes MCP `insert` of `iron-plate` into furnace output currently works. After this slice it must reject; live tests must keep using RCON `_fixture_entity_output` (already the pattern) — do not “fix” tests by re-enabling product inserts.
- **Labs / silos / assemblers:** same take-only gate via shared `CRAFTER_INV_TYPES` — intentional; no separate allowlists in this PR.
- **Issue Status / labels:** `#208` is sole **`active-plan`**, Status **`Todo`** (PM sets Project Status if token lacks Projects write).

## Durable why (staged for PM backport)

**Target page:** `decisions/crafter-output-insert-take-only.md`

**Decision:** Machine `insert` into `inventory=output` is **forbidden** for crafter entity types (furnace, assembling-machine, lab, rocket-silo). Agents only **`take`** from crafter output. Chest `output` inserts remain allowed.

**Why:** Direct `LuaInventory.insert` bypasses Factorio crafting-machine result routing, so fuels like coal can occupy the result slot and block smelting. Keyed APIs cannot use `entity.insert` without ignoring the requested inventory. Take-only is simpler and safer than a product allowlist.

**Consequences:** Implementors add a pre-transfer type+key gate; live fixtures for `take` stay RCON-only; player/QA instructions teach fuel+input in, plates out via `take` only.
