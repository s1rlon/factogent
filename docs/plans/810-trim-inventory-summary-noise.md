# Plan: Replace capped top-20 `inventory_summary` with compact slot summary on `get_state` and remove inventory echoes from write tools

**GitHub issue:** [#810](https://github.com/s1rlon/factogent/issues/810)
**After merge:** [#899](https://github.com/s1rlon/factogent/pull/899) @ `b00de85` on `main` (mod **0.3.94** / MCP **0.3.99**)

> **Queue note:** `P3, parallel`. Self-contained cleanup across `agent.lua`, `util.lua`, `control.lua`, and write-tool response builders. Stale `#805` concurrent-landing caveat dropped (`#805` merged via PR #894). **Sequencing vs [#900](https://github.com/s1rlon/factogent/issues/900)** (`get_item` search/filter rework, in flight): the two slices share five files — `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md`, `factorio-mcp/test_offline.py`, and the live suite (`live_tests/test_live_production.py`) — whichever merges second rebases, and version pins re-sequence automatically per Contract §3 ("sequential from `main` at implement time").

## Goal

Eliminate both token bloat (~150–250 tokens per tool call) and the silent-truncation trap (`util.INV_CAP = 20` dropping low-count items once the character holds >20 distinct items):

1. **`get_state.agent.inventory`** becomes a compact 3-field slot summary: `{slots, free_slots, distinct}` (~10 tokens), so agents see backpack capacity/pressure on every poll without a misleading partial item list.
2. **Write tools stop echoing character inventory:** remove `inventory = agent.inventory_summary(character)` from `move`, `place`, `mine`, `craft`, and `pickup_items`, and remove `agent_inventory = agent.inventory_summary(character)` from `insert` / `take` (`entity_inventory.lua`).
3. **`get_inventory` is the single source of truth** for held character items (uncapped, all 5 slots: `main`, `guns`, `ammo`, `armor`, `trash`). Delete dead `agent.inventory_summary` and `util.INV_CAP`.

**No implement until auditor `Plan signoff: SIGNOFF`. Agents do not merge.**

## Today on `main` (`b00de85`)

Every caller of `agent.inventory_summary` in `factorio-api/mod/factogent-api/`:

| File & Line | Current behavior | Change |
|---|---|---|
| [`agent.lua:527`](../../factorio-api/mod/factogent-api/agent.lua) | `agent.inventory_summary(character)` — top-20 main items sorted by count | Replace with `agent.inventory_slot_summary(character)` → `{slots, free_slots, distinct}` |
| [`util.lua:6`](../../factorio-api/mod/factogent-api/util.lua) | `util.INV_CAP = 20` | Delete (no remaining callers) |
| [`control.lua:90`](../../factorio-api/mod/factogent-api/control.lua) | `get_state`: `inventory = agent.inventory_summary(character)` | Change to `inventory = agent.inventory_slot_summary(character)` |
| [`move.lua:92`](../../factorio-api/mod/factogent-api/move.lua), [`move.lua:598`](../../factorio-api/mod/factogent-api/move.lua) | Echoes `inventory = agent.inventory_summary(character)` on `arrived` / `moving` | Remove `inventory` key |
| [`place.lua:138`](../../factorio-api/mod/factogent-api/place.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`mine.lua:210`](../../factorio-api/mod/factogent-api/mine.lua), [`mine.lua:339`](../../factorio-api/mod/factogent-api/mine.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`craft.lua:107`](../../factorio-api/mod/factogent-api/craft.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`pickup_items.lua:83`](../../factorio-api/mod/factogent-api/pickup_items.lua) | Echoes `inventory = agent.inventory_summary(character)` | Remove `inventory` key |
| [`entity_inventory.lua:291`](../../factorio-api/mod/factogent-api/entity_inventory.lua) | `insert`/`take` echoes `agent_inventory = agent.inventory_summary(character)` | Remove `agent_inventory` key |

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

- Matches the exact semantics of `slots`, `free_slots`, and `distinct` in `util.inventory_contents(inv)` (`util.lua:152` function; the three fields at `:188-190`).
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
- `factorio-mcp/mcp_constants.py`, `factorio-mcp/README.md`, `docs/factorio-api.md` — update tool descriptions and docs. Implementor-facing doc rows: `docs/factorio-api.md` write-tool rows **:74 (`place`) / :75 (`insert`) / :81 (`pickup_items`) / :82 (`craft`)** document the removed `inventory` / `agent_inventory` echoes (:76 `take` says "same success shape" as `insert`) — drop those keys from the documented success shapes.
- `player/instructions.md:35` — the "(`get_state.agent.inventory` is capped top-20 main only)" line becomes the compact `{slots, free_slots, distinct}` slot summary (player-facing doc; same PR — see Player skills).
- `factorio-api/mod/factogent-api/inventory.lua:2` — header comment names `agent.inventory_summary` ("Never spawns; never aliases agent.inventory_summary or any top-N cap.") — reword (e.g. "never aliases the capped `get_state.agent.inventory` snippet or any top-N cap") so acceptance #1's `rg` over `factorio-api/` returns zero matches.
- `factorio-mcp/smoke_mine_iron.py` (`iron_count` :83 silently returns 0 on a dict; consumers :156/:159/:160/:177/:226), `factorio-mcp/smoke_burner_plates.py` (`item_count` :68; agent-inventory consumer :211 — the file's other consumers already read `get_inventory` via `inventory()` :100), `factorio-mcp/smoke_red_science.py:163` (`burner.item_count(agent.get("inventory") or [], CO)` — same silent-0 trap), `factorio-mcp/demo_join_watch_move_mine.py` (:172/:187/:193 read `agent0`/`agent.get("inventory")` through `_inv_count` :80-81, silent 0 on a dict) — switch held-item reads to **`get_inventory`** in the same PR; no exclusion justified, all four scripts would break silently otherwise.
- `docs/staging-trim-inventory-summary-noise.md` + `docs/memory.md` — stage cloud decision/fact for PM backport.
- `factorio-mcp/test_offline.py` — static/contract guards confirming `inventory_summary` and `INV_CAP` are gone, `get_state` uses `inventory_slot_summary`, and write tools do not echo `agent_inventory` / `inventory_summary`.
- `factorio-mcp/live_tests/` (`factorio-mcp/test_live.py` is a 43-line discovery shim since #832 — the real sites are below) — update existing assertions that checked `get_state.agent.inventory` as a list or `agent_inventory` on `insert`: `live_tests/test_live_production.py:1421` (`assertIn("agent_inventory", fuel_obj)` on `insert`) and `:613` (mine-settle print reads `agent.get("inventory")`); `live_tests/test_live_core.py:407-420` (starter asserts via `_inv_count(inv1, …)` on `agent1.get("inventory")`; `inv2`/`inv3` follow-ons at :438-443 / :470-480 read the same field) — assert `{slots, free_slots, distinct}` on `get_state.agent.inventory`, absence of `inventory`/`agent_inventory` on write tools, and use `get_inventory` when verifying held items.

### Out of scope
- Changing `get_inventory` response shape or `util.inventory_contents`.
- Changing `get_state.agent.crafting_queue` (`util.QUEUE_CAP`).
- Changing `skill-library/` (skills already instruct agents to use `get_inventory` for held items — grep `skill-library/` during implementation and remove any stale mention of `get_state.agent.inventory` item lists if present).

## Player skills

- `skill-library/` — **N/A**: this slice retires a response-shape field that no skill reads. Grep-verified at plan time on `main` @ `b00de85`: `rg 'inventory_summary|INV_CAP|agent\.inventory'` over the 33-skill set returns **zero** field references — skills already direct held-item reads to `get_inventory`. The only near-hit, `fast-replace/SKILL.md:18`, is prose ("returns the replaced item to the agent inventory"), not a field reference — unchanged.
- Player-facing doc change (ships in the **same** implement PR): **`player/instructions.md:35`** — "(`get_state.agent.inventory` is capped top-20 main only)" becomes the compact `{slots, free_slots, distinct}` slot summary (see Scope).
- How-only / surface-agnostic: unaffected — no skill content, allowlist, or README change.

## Acceptance & Verification

1. **Offline tests:** all offline suites pass; `rg 'inventory_summary|INV_CAP' factorio-api/` returns zero matches.
2. **Live Factorio 2.1 tests (`factorio-mcp/live_tests/`):**
   - `get_state()` (after character exists) returns `agent.inventory` as a dict with integer keys `slots > 0`, `0 <= free_slots <= slots`, `distinct >= 0` (matching `get_inventory().inventories.main`!).
   - `move`, `place`, `mine`, `craft`, `pickup_items` responses do not contain `inventory`; `insert` / `take` responses do not contain `agent_inventory`.
   - Existing live tests updated to read held items from `get_inventory` pass cleanly.
3. **Smoke/demo consumers:** held-item reads in `smoke_mine_iron.py`, `smoke_burner_plates.py`, `smoke_red_science.py`, and `demo_join_watch_move_mine.py` go through `get_inventory` — no `isinstance(..., list)` parse of `get_state.agent.inventory` remains in them (the silent-0-on-dict trap is gone).

## Risks & Notes

- **Existing live test assertions:** grep `factorio-mcp/live_tests/` and `factorio-mcp/test_offline.py` for `agent_inventory`, `["agent"]["inventory"]`, and `.get("inventory")` on write-tool responses — `live_tests/test_live_production.py:1421` is already known to assert `agent_inventory` on `insert`. Update all such assertions to use `get_inventory` or assert the new `{slots, free_slots, distinct}` contract.
- **Expected diff size:** net **negative or tiny** (~120–220 lines changed, lots of deletions) — very clean, well under the 1,000-line CI gate.
