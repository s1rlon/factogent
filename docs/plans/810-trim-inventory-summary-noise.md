# Plan: Replace capped top-20 `inventory_summary` with compact slot summary on `get_state` and remove inventory echoes from write tools

**GitHub issue:** [#810](https://github.com/s1rlon/factogent/issues/810)
**After merge:** [#797](https://github.com/s1rlon/factogent/pull/797) @ `126f182` on `main` (mod **0.3.80** / MCP **0.3.79**)

> **Queue note:** `P3, parallel`. Self-contained cleanup across `agent.lua`, `util.lua`, `control.lua`, and write-tool response builders. Independent of other open slices (note minor adjacent lines in `control.lua` if `#805` lands concurrently — trivial rebase).

## Goal

Eliminate both token bloat (~150–250 tokens per tool call) and the silent-truncation trap (`util.INV_CAP = 20` dropping low-count items once the character holds >20 distinct items):

1. **`get_state.agent.inventory`** becomes a compact 3-field slot summary: `{slots, free_slots, distinct}` (~10 tokens), so agents see backpack capacity/pressure on every poll without a misleading partial item list.
2. **Write tools stop echoing character inventory:** remove `inventory = agent.inventory_summary(character)` from `move`, `place`, `mine`, `craft`, and `pickup_items`, and remove `agent_inventory = agent.inventory_summary(character)` from `insert` / `take` (`entity_inventory.lua`).
3. **`get_inventory` is the single source of truth** for held character items (uncapped, all 5 slots: `main`, `guns`, `ammo`, `armor`, `trash`). Delete dead `agent.inventory_summary` and `util.INV_CAP`.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`126f182`)

Every caller of `agent.inventory_summary` in `factorio-api/mod/factogent-api/`:

| File & Line | Current behavior | Change |
|---|---|---|
| [`agent.lua:527`](../../factorio-api/mod/factogent-api/agent.lua) | `agent.inventory_summary(character)` — top-20 main items sorted by count | Replace with `agent.inventory_slot_summary(character)` → `{slots, free_slots, distinct}` |
| [`util.lua:6`](../../factorio-api/mod/factogent-api/util.lua) | `util.INV_CAP = 20` | Delete (no remaining callers) |
| [`control.lua:85`](../../factorio-api/mod/factogent-api/control.lua) | `get_state`: `inventory = agent.inventory_summary(character)` | Change to `inventory = agent.inventory_slot_summary(character)` |
| [`move.lua:92`](../../factorio-api/mod/factogent-api/move.lua), [`move.lua:598`](../../factorio-api/mod/factogent-api/move.lua) | Echoes `inventory = agent.inventory_summary(character)` on `arrived` / `moving` | Remove `inventory` key |
| [`place.lua:138`](../../factorio-api/mod/factogent-api/place.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`mine.lua:210`](../../factorio-api/mod/factogent-api/mine.lua), [`mine.lua:339`](../../factorio-api/mod/factogent-api/mine.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`craft.lua:107`](../../factorio-api/mod/factogent-api/craft.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`pickup_items.lua:83`](../../factorio-api/mod/factogent-api/pickup_items.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`entity_inventory.lua:264`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | `insert`/`take` echoes `agent_inventory = agent.inventory_summary(character)` | Remove `agent_inventory` key |

## Contract

### 1. `agent.inventory_slot_summary(character)` (`factorio-api/mod/factogent-api/agent.lua`)

```lua
function agent.inventory_slot_summary(character)
  local inv = character and character.get_main_inventory() or nil
  if not inv then
    return { slots = 0, free_slots = 0, distinct = 0 }
  end
  local contents = inv.get_contents()
  local distinct = 0
  if contents then
    for _, stack in pairs(contents) do
      if type(stack) == "table" and stack.name then
        distinct = distinct + 1
      end
    end
  end
  return {
    slots = #inv,
    free_slots = inv.count_empty_stacks(),
    distinct = distinct,
  }
end
```

- Matches the exact semantics of `slots`, `free_slots`, and `distinct` in `util.inventory_contents(inv)` (`util.lua:182-188`).
- `get_state.agent.inventory` returns `{slots, free_slots, distinct}` (never an array of items, never truncated).

### 2. Write-tool responses

- `move`, `place`, `mine`, `craft`, `pickup_items` no longer include `inventory`.
- `insert` and `take` (`entity_inventory.lua`) no longer include `agent_inventory` (they already echo `name`, `position`, `unit_number`, `inventory`, `item`, `count`).
- `get_inventory` (`inventory.lua`) is **unchanged** and remains the authoritative, uncapped character inventory endpoint.

### 3. Version pins

- Bump `factorio-api/mod/factogent-api/info.json` patch version sequentially from `main` at implement time.
- Bump `factorio-mcp/mcp_constants.py` `SERVER_INFO` patch version sequentially from `main` at implement time; update `SERVER_INSTRUCTIONS` and tool descriptions (`get_state`, `get_inventory`, `insert`, `take`, `place`, `mine`, `craft`, `move`, `pickup_items`) to remove any mention of capped top-20 `get_state.agent.inventory` or `agent_inventory` echoes, noting `get_state.agent.inventory` is `{slots, free_slots, distinct}` and `get_inventory` returns full held items.

## Scope

### In scope
- `factorio-api/mod/factogent-api/agent.lua` — replace `agent.inventory_summary` with `agent.inventory_slot_summary`.
- `factorio-api/mod/factogent-api/util.lua` — remove unused `util.INV_CAP`.
- `factorio-api/mod/factogent-api/control.lua` — wire `agent.inventory_slot_summary(character)` in `get_state`.
- `factorio-api/mod/factogent-api/move.lua`, `place.lua`, `mine.lua`, `craft.lua`, `pickup_items.lua`, `entity_inventory.lua` — remove `inventory` / `agent_inventory` echoes.
- `factorio-api/mod/factogent-api/info.json` — sequential patch bump.
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — update tool descriptions and docs.
- `docs/staging-trim-inventory-summary-noise.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards confirming `inventory_summary` and `INV_CAP` are gone, `get_state` uses `inventory_slot_summary`, and write tools do not echo `agent_inventory` / `inventory_summary`.
- `factorio-mcp/test_live.py` — update existing assertions that checked `get_state.agent.inventory` as a list or `agent_inventory` on `insert` (e.g. `test_live.py:4731`) to assert `{slots, free_slots, distinct}` on `get_state.agent.inventory`, absence of `inventory`/`agent_inventory` on write tools, and use `get_inventory` when verifying held items.

### Out of scope
- Changing `get_inventory` response shape or `util.inventory_contents`.
- Changing `get_state.agent.crafting_queue` (`util.QUEUE_CAP`).
- Changing `skill-library/` (skills already instruct agents to use `get_inventory` for held items — grep `skill-library/` during implementation and remove any stale mention of `get_state.agent.inventory` item lists if present).

## Acceptance & Verification

1. **Offline tests:** all offline suites pass; `rg 'inventory_summary|INV_CAP' factorio-api/` returns zero matches.
2. **Live Factorio 2.1 tests (`factorio-mcp/test_live.py`):**
   - `get_state()` (after character exists) returns `agent.inventory` as a dict with integer keys `slots > 0`, `0 <= free_slots <= slots`, `distinct >= 0` (matching `get_inventory().inventories.main`!).
   - `move`, `place`, `mine`, `craft`, `pickup_items` responses do not contain `inventory`; `insert` / `take` responses do not contain `agent_inventory`.
   - Existing live tests updated to read held items from `get_inventory` pass cleanly.

## Risks & Notes

- **Existing live test assertions:** grep `factorio-mcp/test_live.py` and `factorio-mcp/test_offline.py` for `agent_inventory`, `["agent"]["inventory"]`, and `.get("inventory")` on write-tool responses — `test_live.py:4731` is already known to assert `agent_inventory` on `insert`. Update all such assertions to use `get_inventory` or assert the new `{slots, free_slots, distinct}` contract.
- **Expected diff size:** net **negative or tiny** (~120–220 lines changed, lots of deletions) — very clean, well under the 1,000-line CI gate.
