# Plan: Atomic rollback for partial insert / take

**GitHub issue:** [#196](https://github.com/s1rlon/factogent/issues/196)
**After merge:** [#215](https://github.com/s1rlon/factogent/pull/215) @ `548b805` (`place.direction` Factorio 2.1 string names / #197). Finding filed after [#192](https://github.com/s1rlon/factogent/pull/192) @ `d0aebbe`. Prior queue from [#195](https://github.com/s1rlon/factogent/issues/195) / [#197](https://github.com/s1rlon/factogent/issues/197) plans: this is the next P0 after place-direction.

(No `**Status:**` line — lifecycle is Issue Status + `active-plan` + auditor signoff.)

## Active-plan recommendation

**Make [#196](https://github.com/s1rlon/factogent/issues/196) the sole `active-plan`.** Do **not** combine with [#208](https://github.com/s1rlon/factogent/issues/208) in this feature PR.

| Ordered P0 queue | Why separate |
|---|---|
| **#196 (this plan)** | `insert` / `take` leave a partial transfer in place while returning `{ok=false, error="cannot insert"}` — lying failure breaks player/QA trust and inventory conservation |
| **#208 next** | Furnace `insert` into `output` accepts coal and jams smelting — wrong-slot **filter/reject**; keep after transfer semantics are honest so tests do not fight two bugs at once |

## Goal

Make machine `insert` / `take` **all-or-nothing** on capacity rejection: when the destination cannot accept the full requested `count`, both inventories end unchanged and the tool returns `cannot insert` (existing error string). Done means: no silent mutation on `ok=false`; docs stay “partial rejects roll back”; offline + live regression covers the `0 < moved < count` path. **Agents do not merge.**

## Today on `main` (`548b805`)

| Piece | Behavior |
|---|---|
| Mod ([`info.json`](../../factorio-api/mod/factogent-api/info.json)) | **0.3.9** |
| MCP ([`mcp_constants.py`](../../factorio-mcp/mcp_constants.py)) | `SERVER_INFO` **0.3.6**; thirteen tools |
| [`entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua) `insert` (~L228–234) | Removes `count` from character main → `inv.insert`; on `inserted < count`, returns **only** `remainder = count - inserted` to main → **`inserted` stays in the machine** + `{ok=false, error="cannot insert"}` |
| Same file `take` (~L292–298) | Removes `count` from machine → `main.insert`; on partial, returns remainder to machine → **`inserted` stays in character** + same lying `cannot insert` |
| Docs ([`docs/factorio-api.md`](../factorio-api.md) L92) | Already: *“partial rejects roll back and return `cannot insert` / `missing items`”* — implementation violates that for the partial-success case (`inserted == 0` already restores fully via remainder) |
| Origin contract ([#135](https://github.com/s1rlon/factogent/issues/135) plan) | All-or-nothing reject with rollback — **not** honest `ok=true` partials |

## Contract (binding for implementor)

**Keep the documented all-or-nothing reject.** Do **not** change the API to `ok=true` with a partial moved count in this slice (audit offered that as an alternate; reject it — callers / MCP `isError` already treat `cannot insert` as failure, and #135 / docs already promise rollback).

### `insert` failure branch (`inserted < count`)

After `main.remove(count)` succeeded and `inv.insert` returned `inserted < count`:

1. If `inserted > 0`, **`inv.remove({ name = item, count = inserted })`** (undo the machine side).
2. **`main.insert({ name = item, count = count })`** (full restore of what was taken from the character — do not only restore `remainder`).
3. Return `{ ok = false, error = "cannot insert" }`.

`inserted == 0` must also fully restore `count` to main (same branch; no special case required).

### `take` failure branch (`inserted < count` into character main)

Symmetric:

1. If `inserted > 0`, **`main.remove({ name = item, count = inserted })`**.
2. **`inv.insert({ name = item, count = count })`** (full restore into the machine).
3. Return `cannot insert`.

### Unchanged

- Pre-checks: character/machine short → `missing items` (existing remove-rollback on short remove stays).
- Error strings, reach/force/entity resolution, inventory key map (#195 type gates), success payload shape (`count` = requested full amount only on `ok=true`).
- No new MCP fields; no `ok=true` partial response shape.

### Optional (not required)

Pre-check with `inv.can_insert` / free-slot heuristics is allowed as an optimization **only if** the failure path still implements full rollback (filters / stack merges make pre-check alone insufficient). Prefer clear rollback code over clever pre-check-only.

## In scope

- [`factorio-api/mod/factogent-api/entity_inventory.lua`](../../factorio-api/mod/factogent-api/entity_inventory.lua): fix `insert` + `take` partial branches per Contract.
- **Mod bump:** `info.json` **0.3.9 → 0.3.10**.
- **MCP:** `SERVER_INFO` **0.3.6 → 0.3.7**; offline version asserts / doc markers that pin these versions.
- **Docs:** one clarifying sentence in `docs/factorio-api.md` (and MCP README if needed) that `cannot insert` means **no net transfer** (full rollback), including when the engine briefly accepted a partial stack.
- **Tests:**
  - **Offline:** Lua source guards that the `inserted < count` paths call destination `remove` (or equivalent full undo) before `cannot insert`; version **0.3.10** / MCP **0.3.7**.
  - **Live (`FACTOGENT_LIVE=1`):** fixture a nearly-full machine inventory (e.g. stone-furnace `fuel` already holding coal so only a small amount fits) → `insert` with `count` larger than free capacity → assert `ok=false` / `cannot insert` **and** character main count + machine stack unchanged vs pre-call snapshot. Mirror for `take` when character main cannot accept the full amount (fill character via existing live helpers / RCON fixture setup allowed in tests only). Map-tolerant skip only if no reachable furnace — not when conservation fails.
- **Why one PR:** two Lua branches + version/doc/test lines. Expected **≈ 80–200 lines net**. No furnace output filter (#208).

## Out of scope

- [#208](https://github.com/s1rlon/factogent/issues/208) reject coal / non-products into furnace `output` (wrong-slot jam).
- Changing success semantics to report partial moves as `ok=true`.
- Module inventory ([#163](https://github.com/s1rlon/factogent/issues/163)).
- Place-direction or drill alias work (already on `main` via #197 / #195).
- Merging (agents do not merge).

## Steps

1. Branch from `main` only after auditor **`Plan signoff: SIGNOFF`** on this plan. Do not implement in the planning session.
2. Rewrite `insert` / `take` partial-failure branches for full destination undo + full source restore.
3. Bump mod **0.3.10** / MCP **0.3.7**; refresh offline version asserts.
4. Add offline Lua guards + live conservation regression for partial capacity.
5. Doc clarify “no net transfer on `cannot insert`”.
6. Open small `fix:` PR referencing #196. Different-agent review; consultant merges. Do not merge.

## Done when

- [ ] Auditor **`Plan signoff: SIGNOFF`** consumed before coding.
- [ ] For `insert` and `take`, any `inserted < count` path restores **both** inventories to the pre-transfer state before returning `cannot insert`.
- [ ] Live (or Offline CI + documented live) proves inventory conservation on a forced partial-capacity case; no lying `ok=false` with mutated stacks.
- [ ] Docs still forbid silent partials; mod **0.3.10** / MCP **0.3.7**; Offline CI green.
- [ ] Feature PR stays reviewable (≪ 500 lines net preferred); conventional commits; agents do not merge.

## Follow-ups (queue, not this PR)

1. [#208](https://github.com/s1rlon/factogent/issues/208) — furnace `output` insert jam (reject non-product inserts).

## Risks / open questions

- **Restore insert failing:** after undoing the destination, restoring `count` into source should succeed because that space was just freed; if engine quirks intervene, fail closed (still prefer destination emptied + best-effort restore) and surface via live test — do not leave items in the destination on `cannot insert`.
- **Live fixture fragility:** nearly-full fuel/output needs careful RCON/MCP setup; reuse existing `test_live.py` entity helpers; do not expand into #208 filter tests here.
- **Issue Status / labels:** `#196` is sole **`active-plan`**, Status **`Todo`** (PM sets Project/Issue Status if token lacks write).

## Durable why (staged for PM backport)

**Target page:** `decisions/machine-inventory-transfer-all-or-nothing.md`

**Decision:** Machine `insert` / `take` stay **all-or-nothing**: capacity rejection rolls back any partial engine insert and returns `cannot insert` with **no net inventory change**. Honest `ok=true` partials are rejected for this API.

**Why:** Docs and #135 already promised rollback; LLM/player callers treat `isError` / `cannot insert` as “nothing happened.” Silent partials corrupt planning (fuel counts, jam detection) worse than a clean reject.

**Consequences:** #196 before #208; implementors fix Lua undo branches rather than inventing a partial-success envelope; #208 can assume failed inserts do not leave junk in slots.
