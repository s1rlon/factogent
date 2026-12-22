# Staging: #810 retire capped top-20 `inventory_summary` → compact slot summary + write-tool echo removal

> **PM backport note:** backport this decision into `default` / `factogent` `decisions/` (suggest `decisions/trim-inventory-summary-slot-summary.md`) on the next local PM session. Cloud delivery agents stay git-only and never tunnel LAN `ai-memory`.

## Decision (plan #810 / plan PR #811 SIGNOFF 2026-12-21T16:53:47Z; implemented per plan)

1. **`get_state.agent.inventory` becomes a compact 3-field slot summary.**
   `agent.inventory_slot_summary(character)` returns
   `{slots, free_slots, distinct}` (~10 tokens): `slots = #inv`,
   `free_slots = inv.count_empty_stacks()`, `distinct` = named stacks in
   `inv.get_contents()` — the exact semantics of `util.inventory_contents`
   (no new engine-API surface; dot-calls per the LuaObject gotcha). The
   capped top-20 `agent.inventory_summary` (sorted item rows,
   `util.INV_CAP = 20`) is **deleted**, along with `util.INV_CAP`.
2. **Write tools stop echoing character inventory.** `move`, `place`, `mine`,
   `craft`, `pickup_items` no longer include `inventory`; `insert` / `take`
   (`entity_inventory.lua`) no longer include `agent_inventory` (the
   `success_payload` `character` param went with it). `get_inventory`
   (`inventory.lua`) is unchanged and remains the **single source of truth**
   for held character items (uncapped, all five slots: main/guns/ammo/armor/
   trash).
3. **Docs + consumers in the same PR.** `docs/factorio-api.md` (get_state
   agent row; place/insert/pickup_items/craft rows; pickup_items + insert/take
   prose), `factorio-mcp/README.md` (get_inventory/place/insert/craft rows;
   "Slot summary vs full inventory" paragraph), `player/instructions.md`
   (slot-summary wording), MCP `SERVER_INSTRUCTIONS` + get_state/get_inventory
   tool descriptions. Smoke/demo held-item reads (`smoke_mine_iron.py`,
   `smoke_burner_plates.py`, `smoke_red_science.py`,
   `demo_join_watch_move_mine.py`) go through `get_inventory`
   (`smoke_mine_iron.held_count` SoT helper) — the
   `isinstance(..., list)`-parse-of-`get_state.agent.inventory` silent-0 trap
   is gone. `skill-library/` N/A (grep-verified: zero field refs across the
   33-skill set; skills already direct held-item reads to `get_inventory`).
4. **Pins:** mod `0.3.95 → 0.3.96`, MCP `0.3.100 → 0.3.101` — re-sequenced
   after #900 (`get_item` rework, same shared files) merged first at
   `a190dfc` shipping `0.3.95`/`0.3.100` (tag `factogent-api-v0.3.95`):
   this slice's original `0.3.94 → 0.3.95` / `0.3.99 → 0.3.100` bump
   collapsed to a no-op in the 3-way merge, so review round 1 (2026-12-22)
   rebased onto that tip and re-sequenced from there. Shared sites only,
   no literals.

## Why

- **Token bloat:** every `get_state` poll + every write-tool reply carried a
  ≤20-row item list (~150–250 tokens/call) that agents mostly re-read via
  `get_inventory` anyway.
- **Silent-truncation trap:** once the character holds >20 distinct items,
  the top-20-by-count cap drops low-count items — a *misleading partial*
  list, worse than none (and the smoke/demo `isinstance`-list parsers turned
  the shape change into silent zeros before this PR migrated them).
- **One SoT:** `get_inventory` already returns uncapped, all-slot contents
  with the same `slots/free_slots/distinct` vocabulary; the slot summary
  gives capacity/pressure on every poll without duplicating item truth.

## Consequences

- Agents must read held items from **`get_inventory`**;
  `get_state.agent.inventory` is capacity/pressure only (never item rows).
- Write-tool responses no longer carry `inventory` / `agent_inventory`
  (breaking for any consumer that parsed them — docs + smokes/demo + live
  tests updated in the same PR; live gates pending world restart).
- Offline static guard `test_inventory_slot_summary_contract` keeps
  `inventory_summary` / `INV_CAP` out of `factorio-api/` and the echoes out
  of the write tools + MCP constants.
- `get_state.agent.crafting_queue` cap (`util.QUEUE_CAP`) intentionally
  unchanged — out of scope.